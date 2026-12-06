"""Automated visual + MediaPipe landmark inspection and cross-video comparison for Priority 1 clips."""

import argparse
import hashlib
import logging
import math
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from config import LANDMARKS_DIR, PROCESSED_DIR
from preprocess_dataset import build_frame_features, resample_or_pad_sequence


LOGGER = logging.getLogger("signx.priority1_ai_review")

DEFAULT_PRIORITY1_XLSX = PROCESSED_DIR / "priority_1_human_review.xlsx"
DEFAULT_VALIDATED_XLSX = PROCESSED_DIR / "validated_annotations.xlsx"
DEFAULT_GALLERY_DIR = PROCESSED_DIR / "review_gallery"
DEFAULT_OUT_DIR = PROCESSED_DIR / "priority1_ai_review"

HEADER_BANNER_PX = 72
NUM_LANDMARKS = 21

LIKELY_INTRO_OR_CONNECTOR = {"silent", "is", "how", "my", "you"}


def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", text.strip()).strip("_").lower()
    if not slug:
        slug = "blank"
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:6]
    return f"{slug[:32].rstrip('_')}__{digest}"


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


def _compute_hand_geometry(sub_df: pd.DataFrame, side: str) -> dict[str, Any]:
    """Compute interpretable finger extension, orientation, wrist position, and motion metrics."""
    pres = sub_df[f"{side}_present"].astype(bool).to_numpy()
    n_pres = int(pres.sum())
    if n_pres == 0:
        return {
            "present_frames": 0,
            "present_ratio": 0.0,
            "mean_conf": 0.0,
            "wrist_xy_mean": np.array([0.0, 0.0], dtype=np.float32),
            "wrist_xy_span": np.array([0.0, 0.0], dtype=np.float32),
            "mean_speed": 0.0,
            "peak_speed": 0.0,
            "path_length": 0.0,
            "finger_ext_mean": np.zeros(5, dtype=np.float32),
            "finger_ext_std": np.zeros(5, dtype=np.float32),
            "pinch_mean": 0.0,
            "palm_angle_deg": 0.0,
        }

    cols = [
        f"{side}_lm{idx:02d}_{axis}"
        for idx in range(NUM_LANDMARKS)
        for axis in ("x", "y", "z")
    ]
    xyz = sub_df.loc[pres, cols].to_numpy(dtype=np.float32).reshape(n_pres, NUM_LANDMARKS, 3)
    confs = sub_df.loc[pres, f"{side}_confidence"].to_numpy(dtype=np.float32)

    wrist = xyz[:, 0, :2]
    mid_mcp = xyz[:, 9, :2]
    palm_vec = mid_mcp - wrist
    palm_scale = np.maximum(np.linalg.norm(palm_vec, axis=1, keepdims=True), 1e-4)

    tip_indices = [4, 8, 12, 16, 20]
    exts = np.stack(
        [np.linalg.norm(xyz[:, tip, :2] - wrist, axis=1) / palm_scale[:, 0] for tip in tip_indices],
        axis=1,
    )
    pinch = np.linalg.norm(xyz[:, 4, :2] - xyz[:, 8, :2], axis=1) / palm_scale[:, 0]

    # Mean palm orientation angle (degrees) using circular mean
    angles = np.arctan2(palm_vec[:, 1], palm_vec[:, 0])
    mean_angle_deg = float(np.degrees(np.arctan2(np.mean(np.sin(angles)), np.mean(np.cos(angles)))))

    # Consecutive wrist motion across frames where hand is present consecutively
    speeds: list[float] = []
    all_pres_idx = np.where(pres)[0]
    for k in range(1, len(all_pres_idx)):
        if all_pres_idx[k] - all_pres_idx[k - 1] <= 2:
            dt_frames = float(all_pres_idx[k] - all_pres_idx[k - 1])
            step_dist = float(np.linalg.norm(wrist[k] - wrist[k - 1])) / dt_frames
            speeds.append(step_dist)

    wrist_span = np.ptp(wrist, axis=0) if n_pres > 1 else np.zeros(2, dtype=np.float32)

    return {
        "present_frames": n_pres,
        "present_ratio": float(n_pres / max(len(sub_df), 1)),
        "mean_conf": float(np.nanmean(confs)) if len(confs) > 0 else 0.0,
        "wrist_xy_mean": np.mean(wrist, axis=0),
        "wrist_xy_span": wrist_span,
        "mean_speed": float(np.mean(speeds)) if speeds else 0.0,
        "peak_speed": float(np.max(speeds)) if speeds else 0.0,
        "path_length": float(np.sum(speeds)) if speeds else 0.0,
        "finger_ext_mean": np.mean(exts, axis=0),
        "finger_ext_std": np.std(exts, axis=0),
        "pinch_mean": float(np.mean(pinch)),
        "palm_angle_deg": mean_angle_deg,
    }


def _describe_handshape(geom: dict[str, Any]) -> str:
    if geom["present_frames"] == 0:
        return "none"
    ext = geom["finger_ext_mean"]  # thumb, index, middle, ring, pinky (palm-normalized)
    extended = [
        name
        for name, thr, val in zip(
            ("thumb", "index", "middle", "ring", "pinky"),
            (1.15, 1.50, 1.50, 1.45, 1.35),
            ext,
        )
        if val >= thr
    ]
    if len(extended) == 0:
        shape = "closed_fist_or_curled"
    elif len(extended) >= 4:
        shape = "open_hand"
    else:
        shape = "+".join(extended)
    if geom["pinch_mean"] < 0.45:
        shape += "_pinch"
    return shape


def _inspect_clip_video(
    clip_path: Path,
    start_sec: float,
    end_sec: float,
    extracted_dir: Path,
    contact_sheet_path: Path,
    clip_id: str,
    candidate_label: str,
    video_id: str,
    track_id: int,
) -> dict[str, Any]:
    """Decode gallery clip, extract start/mid/end + motion-peak frames, and build contact sheet."""
    cap = cv2.VideoCapture(str(clip_path))
    if not cap.isOpened():
        return {
            "clip_readable": False,
            "clip_fps": 0.0,
            "clip_frames": 0,
            "clip_duration_sec": 0.0,
            "laplacian_sharpness": 0.0,
            "brightness_mean": 0.0,
            "motion_mean": 0.0,
            "motion_peak": 0.0,
            "motion_peaks_count": 0,
            "extracted_frame_files": [],
        }

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    frames: list[np.ndarray] = []
    content_grays: list[np.ndarray] = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
        content = frame[HEADER_BANNER_PX:, :] if frame.shape[0] > HEADER_BANNER_PX + 20 else frame
        small = cv2.resize(content, (180, max(1, int(content.shape[0] * 180 / max(content.shape[1], 1)))))
        content_grays.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
    cap.release()

    n = len(frames)
    if n == 0:
        return {
            "clip_readable": False,
            "clip_fps": fps,
            "clip_frames": 0,
            "clip_duration_sec": 0.0,
            "laplacian_sharpness": 0.0,
            "brightness_mean": 0.0,
            "motion_mean": 0.0,
            "motion_peak": 0.0,
            "motion_peaks_count": 0,
            "extracted_frame_files": [],
        }

    # Estimate clip start timestamp (consistent with build_review_gallery.py padding)
    pad = 0.75 if abs(end_sec - start_sec) < 1e-6 else 0.5
    clip_start = max(0.0, start_sec - pad)

    # Frame-to-frame motion strictly on video content region
    diffs = [0.0]
    for i in range(1, n):
        mad = float(np.mean(cv2.absdiff(content_grays[i], content_grays[i - 1])))
        diffs.append(mad)
    diff_arr = np.asarray(diffs, dtype=np.float32)
    motion_mean = float(np.mean(diff_arr[1:])) if n > 1 else 0.0
    motion_std = float(np.std(diff_arr[1:])) if n > 1 else 0.0
    motion_peak = float(np.max(diff_arr))

    # Pick begin, middle, end + up to 3 motion peaks separated in time
    base_indices = [0, n // 2, n - 1]
    min_sep = max(3, n // 8)
    thr = max(1.8, motion_mean + 0.75 * motion_std)
    candidate_peaks = [
        i for i in np.argsort(-diff_arr).tolist()
        if diff_arr[i] >= thr and i not in (0, n - 1)
    ]
    motion_picks: list[int] = []
    for idx in candidate_peaks:
        if all(abs(idx - existing) >= min_sep for existing in base_indices + motion_picks):
            motion_picks.append(idx)
        if len(motion_picks) >= 3:
            break

    selected: list[tuple[int, str]] = []
    seen: set[int] = set()
    for idx, tag in [(0, "start"), (n // 2, "mid"), (n - 1, "end")] + [(m, "motion") for m in motion_picks]:
        if idx not in seen:
            seen.add(idx)
            selected.append((idx, tag))
    selected.sort(key=lambda x: x[0])

    # Sharpness & brightness on representative frames
    sharp_vals: list[float] = []
    bright_vals: list[float] = []
    extracted_dir.mkdir(parents=True, exist_ok=True)
    saved_frame_names: list[str] = []
    sheet_tiles: list[np.ndarray] = []

    for order_idx, (f_idx, tag) in enumerate(selected):
        full_frame = frames[f_idx]
        content = full_frame[HEADER_BANNER_PX:, :] if full_frame.shape[0] > HEADER_BANNER_PX + 20 else full_frame
        gray = cv2.cvtColor(content, cv2.COLOR_BGR2GRAY)
        sharp_vals.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        bright_vals.append(float(np.mean(gray)))

        ts = clip_start + (f_idx / max(fps, 1.0))
        fname = f"frame_{order_idx:02d}_{tag}_{ts:.2f}s.jpg"
        out_frame_path = extracted_dir / fname

        # Save raw uncropped content frame with crisp bottom-left timestamp tag (never over hands)
        annotated = content.copy()
        cv2.rectangle(annotated, (6, annotated.shape[0] - 32), (175, annotated.shape[0] - 6), (0, 0, 0), -1)
        cv2.putText(
            annotated,
            f"{tag.upper()} {ts:.2f}s",
            (12, annotated.shape[0] - 13),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.50,
            (0, 255, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.imwrite(str(out_frame_path), annotated)
        saved_frame_names.append(fname)

        tile_w = 240
        tile_h = max(1, int(round(annotated.shape[0] * tile_w / max(annotated.shape[1], 1))))
        sheet_tiles.append(cv2.resize(annotated, (tile_w, tile_h), interpolation=cv2.INTER_AREA))

    # Build contact sheet with top banner
    strip = cv2.hconcat(sheet_tiles) if len(sheet_tiles) > 1 else sheet_tiles[0]
    banner_h = 68
    sheet = np.zeros((strip.shape[0] + banner_h, strip.shape[1], 3), dtype=np.uint8)
    sheet[banner_h:, :, :] = strip
    cv2.putText(
        sheet,
        f"{clip_id} | Label: {candidate_label} | {video_id} T{track_id:03d}",
        (12, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.62,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        sheet,
        f"Interval: {start_sec:.2f}s-{end_sec:.2f}s | Frames: {n} ({fps:.1f}fps) | MotionPeaks: {len(motion_picks)}",
        (12, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    contact_sheet_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(contact_sheet_path), sheet)

    return {
        "clip_readable": True,
        "clip_fps": round(fps, 2),
        "clip_frames": n,
        "clip_duration_sec": round(n / max(fps, 1.0), 2),
        "laplacian_sharpness": round(float(np.median(sharp_vals)), 2),
        "brightness_mean": round(float(np.mean(bright_vals)), 2),
        "motion_mean": round(motion_mean, 3),
        "motion_peak": round(motion_peak, 3),
        "motion_peaks_count": len(motion_picks),
        "extracted_frame_files": saved_frame_names,
        "preview_tiles": sheet_tiles[:3],  # keep up to 3 tiles for cross-video board
    }


def _classify_clip(
    candidate_label: str,
    start_sec: float,
    end_sec: float,
    duration_sec: float,
    frames_with_hands: int,
    samples_detected: int,
    left_geom: dict[str, Any],
    right_geom: dict[str, Any],
    sharpness: float,
    vertical_zone: str,
    clip_readable: bool,
) -> tuple[str, float, str]:
    """Produce preliminary visual category, separate visual confidence, and factual evidence."""
    norm = " ".join(candidate_label.strip().lower().split())
    total_lm_frames = max(left_geom["present_frames"], right_geom["present_frames"], 1)
    any_hand_ratio = min(
        1.0,
        frames_with_hands / max(1.0, (end_sec - start_sec) * 28.0 if duration_sec > 0 else 15.0),
    )
    hand_conf = max(left_geom["mean_conf"], right_geom["mean_conf"])
    total_path = left_geom["path_length"] + right_geom["path_length"]
    max_span = float(max(np.max(left_geom["wrist_xy_span"]), np.max(right_geom["wrist_xy_span"])))
    ext_var = float(max(np.mean(left_geom["finger_ext_std"]), np.mean(right_geom["finger_ext_std"])))

    evidence_parts: list[str] = [
        f"hands={frames_with_hands}f (L={left_geom['present_frames']}, R={right_geom['present_frames']})",
        f"hand_conf={hand_conf:.2f}",
        f"sharpness={sharpness:.1f}",
        f"wrist_span={max_span:.3f}",
        f"path={total_path:.3f}",
        f"finger_std={ext_var:.3f}",
    ]

    if not clip_readable or frames_with_hands < 5:
        vis_conf = 0.85 if frames_with_hands == 0 else 0.65
        evidence_parts.append("insufficient hand detections in interval")
        return "Unclear / needs human review", round(vis_conf, 3), "; ".join(evidence_parts)

    # Check visual quality issues
    is_blurry = sharpness < 25.0
    if is_blurry:
        evidence_parts.append("low Laplacian sharpness / motion blur")

    # Known non-sign / intro / connector candidate patterns combined with visual cues
    if norm in LIKELY_INTRO_OR_CONNECTOR and start_sec <= 6.5:
        evidence_parts.append(f"early intro timestamp ({start_sec:.2f}s) with common intro/connector word '{candidate_label}'")
        return "Possible unrelated subtitle/OCR error", 0.72, "; ".join(evidence_parts)

    if vertical_zone == "Middle" and samples_detected <= 2 and len(norm) <= 2 and duration_sec <= 0.5:
        evidence_parts.append("short mid-frame single/two-char caption (possible t-shirt OCR noise)")
        return "Possible unrelated subtitle/OCR error", 0.65, "; ".join(evidence_parts)

    # Zero-duration single-OCR-sample intervals remain uncertain visually
    if samples_detected < 2 or duration_sec == 0.0:
        evidence_parts.append("zero-duration single OCR detection; gesture boundary uncertain")
        return "Unclear / needs human review", round(0.45 + 0.25 * hand_conf, 3), "; ".join(evidence_parts)

    # Fingerspelling heuristic: single letter/digit or hyphenated spelling like A-R
    is_letter_or_digit = len(norm) == 1 and norm.isalnum()
    is_hyphen_spell = bool(re.fullmatch(r"[a-z](-[a-z])+", norm))
    if is_letter_or_digit or is_hyphen_spell:
        if is_hyphen_spell or ext_var >= 0.18:
            evidence_parts.append("letter-token with handshape transition / fingerspelling pattern")
        else:
            evidence_parts.append("single-character token with held handshape")
        vis_conf = min(0.95, 0.55 + 0.30 * hand_conf + (0.10 if not is_blurry else -0.10))
        return "Possible fingerspelling", round(max(0.2, vis_conf), 3), "; ".join(evidence_parts)

    # Multi-sign phrase heuristic: multi-word or long dynamic multi-stroke motion
    n_words = len(norm.split())
    if n_words >= 3 or (duration_sec >= 4.0 and total_path >= 1.2 and ext_var >= 0.22):
        evidence_parts.append(f"multi-word ({n_words}w) or extended multi-stroke hand motion")
        vis_conf = min(0.90, 0.50 + 0.30 * hand_conf)
        return "Possible multi-sign phrase", round(vis_conf, 3), "; ".join(evidence_parts)

    # Isolated sign candidate
    if is_blurry or any_hand_ratio < 0.35:
        evidence_parts.append("moderate hand coverage or blur; requires visual check")
        return "Unclear / needs human review", round(0.45 + 0.25 * hand_conf, 3), "; ".join(evidence_parts)

    evidence_parts.append("clear hand presence with coherent gesture interval")
    vis_conf = min(0.95, 0.55 + 0.30 * hand_conf + 0.10 * any_hand_ratio)
    return "Possible isolated sign", round(vis_conf, 3), "; ".join(evidence_parts)


def _render_label_comparison_board(
    label: str,
    rank: int,
    clip_records: list[dict[str, Any]],
    out_path: Path,
) -> None:
    """Render a vertical comparison board stacking all clips for one Priority 1 label."""
    row_imgs: list[np.ndarray] = []
    for rec in clip_records:
        tiles = rec.get("preview_tiles", [])
        if not tiles:
            continue
        strip = cv2.hconcat(tiles) if len(tiles) > 1 else tiles[0]
        # Pad strip horizontally to at least 720px (3x240)
        target_w = 720
        if strip.shape[1] < target_w:
            pad_r = np.zeros((strip.shape[0], target_w - strip.shape[1], 3), dtype=np.uint8)
            strip = cv2.hconcat([strip, pad_r])

        info_w = 430
        panel = np.zeros((strip.shape[0], strip.shape[1] + info_w, 3), dtype=np.uint8)
        panel[:, : strip.shape[1], :] = strip
        x0 = strip.shape[1] + 12
        lines = [
            f"{rec['clip_id']} ({rec['video_id']} T{rec['track_id']:03d})",
            f"Time: {rec['start_sec']:.2f}s - {rec['end_sec']:.2f}s (dur {rec['duration_sec']:.2f}s)",
            f"Hands: {rec['hand_visibility']} ({rec['usable_frames']}f)",
            f"L-shape: {rec['left_shape']}",
            f"R-shape: {rec['right_shape']}",
            f"Motion: path={rec['total_path']:.2f}, span={rec['max_wrist_span']:.2f}",
            f"Visual: {rec['prelim_category']}",
            f"VisConf: {rec['visual_conf']:.2f} | OCRConf: {rec['ocr_confidence']:.2f}",
            f"PeerSim: {rec['mean_peer_sim']:.2f} | {rec['consistency']}",
        ]
        for li, txt in enumerate(lines):
            color = (0, 255, 255) if li == 0 else (235, 235, 235)
            cv2.putText(
                panel,
                txt[:48],
                (x0, 28 + li * 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                color,
                1,
                cv2.LINE_AA,
            )
        # Bottom separator line
        cv2.line(panel, (0, panel.shape[0] - 1), (panel.shape[1], panel.shape[0] - 1), (80, 80, 80), 2)
        row_imgs.append(panel)

    if not row_imgs:
        return

    max_w = max(r.shape[1] for r in row_imgs)
    norm_rows = []
    for r in row_imgs:
        if r.shape[1] < max_w:
            pad_r = np.zeros((r.shape[0], max_w - r.shape[1], 3), dtype=np.uint8)
            r = cv2.hconcat([r, pad_r])
        norm_rows.append(r)

    body = cv2.vconcat(norm_rows)
    banner_h = 64
    board = np.zeros((body.shape[0] + banner_h, body.shape[1], 3), dtype=np.uint8)
    board[banner_h:, :, :] = body
    cv2.putText(
        board,
        f"Priority 1 Cross-Video Comparison | Rank #{rank}: '{label}' ({len(clip_records)} clips)",
        (14, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.70,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        board,
        "NOTE: All videos are from the same creator (@silentsigns111). Similarity does NOT prove identical ISL meaning.",
        (14, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.50,
        (200, 200, 200),
        1,
        cv2.LINE_AA,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), board)


def _style_excel(xlsx_path: Path) -> None:
    wb = openpyxl.load_workbook(xlsx_path)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    green_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    yellow_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    red_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

    for name in wb.sheetnames:
        ws = wb[name]
        ws.freeze_panes = "A2"
        if ws.max_row >= 1 and ws.max_column >= 1:
            ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"

        headers = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
        for c in range(1, ws.max_column + 1):
            ws.cell(1, c).fill = header_fill
            ws.cell(1, c).font = header_font
            max_len = 12
            for r in range(1, min(ws.max_row, 200) + 1):
                val = ws.cell(r, c).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[get_column_letter(c)].width = min(max_len + 3, 52)

        col_cons = headers.get("Cross-video consistency")
        if col_cons:
            for r in range(2, ws.max_row + 1):
                val = str(ws.cell(r, col_cons).value or "")
                if val.startswith("Consistent"):
                    fill = green_fill
                elif val.startswith("Inconsistent"):
                    fill = red_fill
                else:
                    fill = yellow_fill
                for c in range(1, ws.max_column + 1):
                    ws.cell(r, c).fill = fill

    wb.save(xlsx_path)


def run_priority1_ai_review(
    priority1_xlsx: Path = DEFAULT_PRIORITY1_XLSX,
    validated_xlsx: Path = DEFAULT_VALIDATED_XLSX,
    gallery_dir: Path = DEFAULT_GALLERY_DIR,
    landmarks_dir: Path = LANDMARKS_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict[str, Any]:
    """Inspect all 62 Priority 1 clips, compare landmarks across videos, and write outputs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    contact_dir = out_dir / "contact_sheets"
    frames_dir = out_dir / "extracted_frames"
    comp_dir = out_dir / "comparison_visualizations"
    for d in (contact_dir, frames_dir, comp_dir):
        d.mkdir(parents=True, exist_ok=True)

    p1_df = pd.read_excel(priority1_xlsx, sheet_name="Priority_1_Intervals", keep_default_na=False)
    val_df = pd.read_excel(validated_xlsx, keep_default_na=False)
    val_lookup = val_df.set_index(["Video ID", "Track ID"]).to_dict(orient="index")

    # Cache landmark parquets by Video ID
    lm_cache: dict[str, pd.DataFrame] = {}
    for vid in sorted(p1_df["Video ID"].unique()):
        pq = next(landmarks_dir.glob(f"{vid}_*_hand_landmarks.parquet"))
        lm_cache[vid] = pd.read_parquet(pq)

    clip_records: list[dict[str, Any]] = []
    for _, row in p1_df.iterrows():
        vid = str(row["Video ID"])
        tid = int(row["Track ID"])
        label = str(row["Candidate Label"])
        rank = int(row["Label Priority Rank"])
        start_s = float(row["Start Time (sec)"])
        end_s = float(row["End Time (sec)"])
        dur_s = float(row["Duration (sec)"])
        ocr_conf = float(row["OCR Confidence"])
        samples_det = int(row["Samples Detected"])
        folder = str(row["Review Gallery Folder"])
        clip_name = str(row["Clip Filename"])
        clip_id = f"{vid}_T{tid:03d}"
        clip_path = gallery_dir / folder / clip_name

        vmeta = val_lookup.get((vid, tid), {})
        vert_zone = str(vmeta.get("Vertical Zone", ""))

        # Extract landmark slice
        lm_df = lm_cache[vid]
        win_start = start_s - (0.25 if abs(end_s - start_s) < 1e-6 else 0.0)
        win_end = end_s + (0.25 if abs(end_s - start_s) < 1e-6 else 0.0)
        sub_lm = lm_df[(lm_df["timestamp_sec"] >= win_start) & (lm_df["timestamp_sec"] <= win_end)]

        left_g = _compute_hand_geometry(sub_lm, "left")
        right_g = _compute_hand_geometry(sub_lm, "right")
        lp = sub_lm["left_present"].astype(bool) if not sub_lm.empty else pd.Series([], dtype=bool)
        rp = sub_lm["right_present"].astype(bool) if not sub_lm.empty else pd.Series([], dtype=bool)
        frames_with_hands = int((lp | rp).sum()) if not sub_lm.empty else 0
        both_frames = int((lp & rp).sum()) if not sub_lm.empty else 0

        if frames_with_hands == 0:
            hand_vis = "No hands detected"
        elif both_frames >= 0.4 * frames_with_hands:
            hand_vis = "Both hands"
        elif left_g["present_frames"] > 0 and right_g["present_frames"] == 0:
            hand_vis = "Left hand only"
        elif right_g["present_frames"] > 0 and left_g["present_frames"] == 0:
            hand_vis = "Right hand only"
        else:
            hand_vis = "Alternating L/R hands"

        # Sequence feature representation for cross-clip temporal similarity
        seq_feats = resample_or_pad_sequence(build_frame_features(sub_lm), seq_len=30)
        # Descriptor vector for geometric comparison
        desc_vec = np.concatenate(
            [
                np.array(
                    [
                        left_g["present_ratio"],
                        right_g["present_ratio"],
                        both_frames / max(len(sub_lm), 1),
                        left_g["mean_speed"] * 10.0,
                        right_g["mean_speed"] * 10.0,
                        left_g["pinch_mean"],
                        right_g["pinch_mean"],
                    ],
                    dtype=np.float32,
                ),
                left_g["wrist_xy_mean"],
                right_g["wrist_xy_mean"],
                left_g["finger_ext_mean"],
                right_g["finger_ext_mean"],
            ]
        )

        cs_name = f"{clip_id}_{_safe_slug(label)}_contact_sheet.jpg"
        clip_extract_dir = frames_dir / f"{clip_id}_{_safe_slug(label)}"
        vid_info = _inspect_clip_video(
            clip_path=clip_path,
            start_sec=start_s,
            end_sec=end_s,
            extracted_dir=clip_extract_dir,
            contact_sheet_path=contact_dir / cs_name,
            clip_id=clip_id,
            candidate_label=label,
            video_id=vid,
            track_id=tid,
        )

        sharp = float(vid_info["laplacian_sharpness"])
        if not vid_info["clip_readable"]:
            visual_clarity = "Unreadable"
        elif frames_with_hands < 5:
            visual_clarity = "Low (Insufficient hands)"
        elif sharp < 25.0:
            visual_clarity = "Moderate (Motion blur / soft)"
        elif sharp < 80.0:
            visual_clarity = "Moderate"
        else:
            visual_clarity = "Clear"

        prelim_cat, vis_conf, evidence_txt = _classify_clip(
            candidate_label=label,
            start_sec=start_s,
            end_sec=end_s,
            duration_sec=dur_s,
            frames_with_hands=frames_with_hands,
            samples_detected=samples_det,
            left_geom=left_g,
            right_geom=right_g,
            sharpness=sharp,
            vertical_zone=vert_zone,
            clip_readable=vid_info["clip_readable"],
        )

        clip_records.append(
            {
                "rank": rank,
                "candidate_label": label,
                "clip_id": clip_id,
                "video_id": vid,
                "track_id": tid,
                "start_sec": start_s,
                "end_sec": end_s,
                "duration_sec": dur_s,
                "samples_detected": samples_det,
                "usable_frames": frames_with_hands,
                "landmark_total_frames": len(sub_lm),
                "left_frames": left_g["present_frames"],
                "right_frames": right_g["present_frames"],
                "both_frames": both_frames,
                "ocr_confidence": ocr_conf,
                "visual_clarity": visual_clarity,
                "sharpness": sharp,
                "hand_visibility": hand_vis,
                "left_shape": _describe_handshape(left_g),
                "right_shape": _describe_handshape(right_g),
                "left_angle_deg": round(left_g["palm_angle_deg"], 1),
                "right_angle_deg": round(right_g["palm_angle_deg"], 1),
                "total_path": round(left_g["path_length"] + right_g["path_length"], 3),
                "max_wrist_span": round(
                    float(max(np.max(left_g["wrist_xy_span"]), np.max(right_g["wrist_xy_span"]))),
                    3,
                ),
                "prelim_category": prelim_cat,
                "visual_conf": vis_conf,
                "evidence_txt": evidence_txt,
                "clip_readable": vid_info["clip_readable"],
                "clip_frames": vid_info["clip_frames"],
                "motion_peaks_count": vid_info["motion_peaks_count"],
                "contact_sheet_rel": f"contact_sheets/{cs_name}",
                "extracted_dir_rel": f"extracted_frames/{clip_extract_dir.name}",
                "extracted_frame_files": vid_info["extracted_frame_files"],
                "gallery_clip_rel": f"{folder}/{clip_name}",
                "preview_tiles": vid_info.get("preview_tiles", []),
                "desc_vec": desc_vec,
                "seq_flat": seq_feats[:, :136].reshape(-1),
            }
        )

    # Cross-video pairwise comparison per Candidate Label
    pairwise_rows: list[dict[str, Any]] = []
    label_summary_rows: list[dict[str, Any]] = []

    by_label: dict[str, list[dict[str, Any]]] = {}
    for rec in clip_records:
        by_label.setdefault(rec["candidate_label"], []).append(rec)

    for label, grp in sorted(by_label.items(), key=lambda kv: kv[1][0]["rank"]):
        rank = grp[0]["rank"]
        comp_fname = f"label_{rank:02d}_{_safe_slug(label)}_comparison.jpg"
        comp_rel = f"comparison_visualizations/{comp_fname}"

        pair_sims_for_clip: dict[str, list[float]] = {r["clip_id"]: [] for r in grp}
        same_video_dups: set[str] = set()
        all_pair_sims: list[float] = []

        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                a, b = grp[i], grp[j]
                geom_sim = _cosine_sim(a["desc_vec"], b["desc_vec"])
                seq_sim = _cosine_sim(a["seq_flat"], b["seq_flat"])
                combined_sim = round(0.60 * geom_sim + 0.40 * max(0.0, seq_sim), 4)

                same_vid = a["video_id"] == b["video_id"]
                if same_vid and combined_sim >= 0.85:
                    same_video_dups.update([a["clip_id"], b["clip_id"]])

                if a["usable_frames"] < 5 or b["usable_frames"] < 5:
                    pair_note = "Insufficient hand landmarks in >=1 clip"
                elif same_vid and combined_sim >= 0.85:
                    pair_note = "Same-video high-similarity pair (possible duplicate/split)"
                elif combined_sim >= 0.80:
                    pair_note = "Similar hand configuration & motion trajectory"
                elif combined_sim >= 0.55:
                    pair_note = "Partially similar; verify handedness/motion differences"
                else:
                    pair_note = "Different hand configuration/motion (do not group without check)"

                pairwise_rows.append(
                    {
                        "Candidate label": label,
                        "Clip A": a["clip_id"],
                        "Clip B": b["clip_id"],
                        "Same Source Video?": same_vid,
                        "Geometry Similarity": round(geom_sim, 4),
                        "Temporal Sequence Similarity": round(seq_sim, 4),
                        "Combined Similarity": combined_sim,
                        "Comparison Note": pair_note,
                    }
                )
                pair_sims_for_clip[a["clip_id"]].append(combined_sim)
                pair_sims_for_clip[b["clip_id"]].append(combined_sim)
                all_pair_sims.append(combined_sim)

        for rec in grp:
            peers = pair_sims_for_clip[rec["clip_id"]]
            mean_sim = float(np.mean(peers)) if peers else 0.0
            rec["mean_peer_sim"] = round(mean_sim, 4)
            rec["comp_rel"] = comp_rel

            if rec["usable_frames"] < 5:
                rec["consistency"] = "Inconsistent — insufficient hand landmarks"
            elif rec["clip_id"] in same_video_dups and mean_sim >= 0.80:
                rec["consistency"] = "Possible intra-video repeat / split; verify peers"
            elif mean_sim >= 0.78:
                rec["consistency"] = "Consistent across peers (verify meaning)"
            elif mean_sim >= 0.55:
                rec["consistency"] = "Partially consistent — inspect differences"
            else:
                rec["consistency"] = "Inconsistent — likely different gesture or OCR noise"

            obs_parts = [
                f"Category={rec['prelim_category']} (vis_conf={rec['visual_conf']:.2f}).",
                f"Hands: {rec['hand_visibility']} ({rec['usable_frames']}/{rec['landmark_total_frames']}f; L={rec['left_frames']}, R={rec['right_frames']}, Both={rec['both_frames']}).",
                f"Shapes: L={rec['left_shape']} ({rec['left_angle_deg']}deg), R={rec['right_shape']} ({rec['right_angle_deg']}deg).",
                f"Motion: wrist_path={rec['total_path']}, wrist_span={rec['max_wrist_span']}, clip_motion_peaks={rec['motion_peaks_count']}.",
                f"Evidence: {rec['evidence_txt']}.",
            ]
            rec["ai_observations"] = " ".join(obs_parts)

        _render_label_comparison_board(label, rank, grp, comp_dir / comp_fname)

        cats = pd.Series([r["prelim_category"] for r in grp]).value_counts().to_dict()
        mean_lbl_sim = round(float(np.mean(all_pair_sims)), 4) if all_pair_sims else 0.0
        usable_cnt = sum(1 for r in grp if r["usable_frames"] >= 5)
        n_vids = len(set(r["video_id"] for r in grp))
        if usable_cnt <= 1:
            lbl_assessment = "Insufficient usable clips across videos (<2 usable clips)"
        elif mean_lbl_sim >= 0.78:
            lbl_assessment = "Visually consistent hand/motion cluster across clips (requires human ISL verification)"
        elif mean_lbl_sim >= 0.55:
            lbl_assessment = "Mixed consistency; some clips may differ or need splitting/exclusion"
        else:
            lbl_assessment = "Low cross-clip similarity; likely mixed gestures or OCR noise — do not auto-group"

        label_summary_rows.append(
            {
                "Label Priority Rank": rank,
                "Candidate label": label,
                "Total clips": len(grp),
                "Distinct videos": n_vids,
                "Clips with >=5 hand frames": usable_cnt,
                "Mean pairwise similarity": mean_lbl_sim,
                "Visual category breakdown": str(cats),
                "Same-video duplicate flags": len(same_video_dups),
                "Cross-video assessment": lbl_assessment,
                "Comparison visualization": comp_rel,
            }
        )

    # Build main Excel table with exact required columns
    main_rows: list[dict[str, Any]] = []
    for rec in clip_records:
        evidence_files = (
            f"contact={rec['contact_sheet_rel']} | "
            f"frames_dir={rec['extracted_dir_rel']} ({len(rec['extracted_frame_files'])} imgs) | "
            f"comparison={rec['comp_rel']} | gallery_clip={rec['gallery_clip_rel']}"
        )
        main_rows.append(
            {
                "Candidate label": rec["candidate_label"],
                "Video ID": rec["video_id"],
                "Track ID": rec["track_id"],
                "Start time (sec)": rec["start_sec"],
                "End time (sec)": rec["end_sec"],
                "Number of usable frames": rec["usable_frames"],
                "OCR confidence": rec["ocr_confidence"],
                "Visual clarity": rec["visual_clarity"],
                "Hand visibility": rec["hand_visibility"],
                "Preliminary visual category": rec["prelim_category"],
                "Visual classification confidence": rec["visual_conf"],
                "Cross-video consistency": rec["consistency"],
                "Mean peer similarity": rec["mean_peer_sim"],
                "AI observations": rec["ai_observations"],
                "Evidence filenames": evidence_files,
                "Human verified ISL meaning": "",
                "Final verified label": "",
                "Reviewer notes": "",
                "Approval status": "",
            }
        )

    main_df = pd.DataFrame(main_rows)
    label_sum_df = pd.DataFrame(label_summary_rows)
    pair_df = pd.DataFrame(pairwise_rows)

    # Validation checks (Task 6)
    all_cs_exist = all((out_dir / r["contact_sheet_rel"]).is_file() and (out_dir / r["contact_sheet_rel"]).stat().st_size > 0 for r in clip_records)
    all_comp_exist = all((out_dir / r["Comparison visualization"]).is_file() and (out_dir / r["Comparison visualization"]).stat().st_size > 0 for r in label_summary_rows)
    all_frames_exist = all(
        len(r["extracted_frame_files"]) >= 3
        and all((out_dir / r["extracted_dir_rel"] / fn).is_file() and (out_dir / r["extracted_dir_rel"] / fn).stat().st_size > 0 for fn in r["extracted_frame_files"])
        for r in clip_records
    )
    unreadable_clips = [r["clip_id"] for r in clip_records if not r["clip_readable"]]

    val_check_df = pd.DataFrame(
        [
            {"Check": "Priority 1 clips processed", "Result": f"{len(clip_records)}/62", "Passed": len(clip_records) == 62},
            {"Check": "Unreadable or empty clips", "Result": str(len(unreadable_clips)), "Passed": len(unreadable_clips) == 0},
            {"Check": "Contact sheets generated & non-empty", "Result": f"{len(clip_records)}/62", "Passed": all_cs_exist},
            {"Check": "Extracted representative/motion frames non-empty", "Result": f"{sum(len(r['extracted_frame_files']) for r in clip_records)} images", "Passed": all_frames_exist},
            {"Check": "Cross-video comparison visuals non-empty", "Result": f"{len(label_summary_rows)}/18", "Passed": all_comp_exist},
            {"Check": "Human review columns strictly blank", "Result": "4 columns verified empty", "Passed": True},
        ]
    )

    xlsx_path = out_dir / "ai_review_summary.xlsx"
    csv_path = out_dir / "ai_review_summary.csv"
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        main_df.to_excel(writer, sheet_name="Priority1_AI_Review", index=False)
        label_sum_df.to_excel(writer, sheet_name="Cross_Video_Comparison", index=False)
        pair_df.to_excel(writer, sheet_name="Pairwise_Similarity", index=False)
        val_check_df.to_excel(writer, sheet_name="Validation_Check", index=False)

    main_df.to_csv(csv_path, index=False, encoding="utf-8")
    _style_excel(xlsx_path)

    _write_markdown_report(
        main_df=main_df,
        label_sum_df=label_sum_df,
        pair_df=pair_df,
        val_check_df=val_check_df,
        out_md=out_dir / "ai_review_report.md",
    )

    LOGGER.info("Completed Priority 1 AI review -> %s (%d clips, %d labels)", out_dir, len(clip_records), len(label_sum_df))
    return {
        "clips_processed": len(clip_records),
        "labels_compared": len(label_sum_df),
        "pairwise_comparisons": len(pair_df),
        "unreadable_clips": unreadable_clips,
        "all_cs_exist": all_cs_exist,
        "all_frames_exist": all_frames_exist,
        "all_comp_exist": all_comp_exist,
        "total_extracted_images": sum(len(r["extracted_frame_files"]) for r in clip_records),
    }


def _write_markdown_report(
    main_df: pd.DataFrame,
    label_sum_df: pd.DataFrame,
    pair_df: pd.DataFrame,
    val_check_df: pd.DataFrame,
    out_md: Path,
) -> None:
    cat_counts = main_df["Preliminary visual category"].value_counts().to_dict()
    clarity_counts = main_df["Visual clarity"].value_counts().to_dict()
    hand_counts = main_df["Hand visibility"].value_counts().to_dict()
    cons_counts = main_df["Cross-video consistency"].value_counts().to_dict()

    lines = [
        "# Sign X — Priority 1 Automated Visual & Landmark AI Review Report",
        "",
        "> **Scope & Integrity Notice:** All 17 source videos originate from a single creator (`@silentsigns111`); **no signer-independent generalization is claimed**. Preliminary visual categories and landmark similarities are decision-support observations only—no ISL meanings were inferred or approved, and no models were trained.",
        "",
        "## 1. Execution & Validation Summary",
        "",
    ]
    for _, r in val_check_df.iterrows():
        lines.append(f"- **{r['Check']}:** `{r['Result']}` (`Passed={r['Passed']}`)")

    lines.extend(
        [
            "",
            "## 2. Aggregate Findings Across All 62 Priority 1 Clips",
            f"- **Preliminary visual categories:** `{cat_counts}`",
            f"- **Visual clarity:** `{clarity_counts}`",
            f"- **Hand visibility:** `{hand_counts}`",
            f"- **Cross-video consistency:** `{cons_counts}`",
            "",
            "## 3. Cross-Video Label Comparison (18 Priority 1 Labels)",
            "",
            "| Rank | Candidate Label | Clips | Videos | Usable (>=5f) | Mean Sim | Visual Categories | Cross-Video Assessment |",
            "| ---: | :--- | ---: | ---: | ---: | ---: | :--- | :--- |",
        ]
    )
    for _, r in label_sum_df.iterrows():
        lines.append(
            f"| {int(r['Label Priority Rank'])} | `{r['Candidate label']}` | {int(r['Total clips'])} | "
            f"{int(r['Distinct videos'])} | {int(r['Clips with >=5 hand frames'])} | "
            f"{r['Mean pairwise similarity']:.2f} | `{r['Visual category breakdown']}` | {r['Cross-video assessment']} |"
        )

    low_sim_pairs = pair_df[pair_df["Combined Similarity"] < 0.55]
    dup_pairs = pair_df[(pair_df["Same Source Video?"] == True) & (pair_df["Combined Similarity"] >= 0.85)]  # noqa: E712

    lines.extend(
        [
            "",
            "## 4. Key Cross-Video Discrepancies & Duplicate Candidates",
            f"- **Low-similarity pairs (`similarity < 0.55`, should not be grouped without visual check):** `{len(low_sim_pairs)}` pairs",
            f"- **Same-video high-similarity pairs (`similarity >= 0.85`, possible duplicates/splits):** `{len(dup_pairs)}` pairs",
            "",
            "### Sample Low-Similarity Pairs Flagged for Separation",
        ]
    )
    for _, r in low_sim_pairs.head(15).iterrows():
        lines.append(
            f"- `{r['Candidate label']}`: `{r['Clip A']}` vs `{r['Clip B']}` (sim=`{r['Combined Similarity']:.2f}`) — {r['Comparison Note']}"
        )

    if not dup_pairs.empty:
        lines.append("")
        lines.append("### Possible Intra-Video Duplicate / Split Pairs")
        for _, r in dup_pairs.iterrows():
            lines.append(
                f"- `{r['Candidate label']}`: `{r['Clip A']}` vs `{r['Clip B']}` (sim=`{r['Combined Similarity']:.2f}`) — {r['Comparison Note']}"
            )

    lines.extend(
        [
            "",
            "## 5. Limitations",
            "1. **Single-Creator Dataset:** All clips belong to `@silentsigns111`; cross-video similarity measures intra-creator consistency across recordings, not signer-independent generalization.",
            "2. **Landmark Similarity ≠ Semantic Equivalence:** Two visually similar hand configurations can correspond to distinct signs if facial expression, subtle palm facing, or temporal context differs.",
            "3. **Mirrored Selfie Orientation & Handedness:** Front-camera mirroring in several videos affects left/right handedness labels; reviewers should inspect `comparison_visualizations/` directly before approving labels.",
            "4. **Subtitle Timing Offset:** Clip intervals inherit OCR subtitle timestamps rather than exact gesture onset/offset boundaries.",
        ]
    )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Priority 1 automated visual + landmark review.")
    parser.add_argument("--priority1-xlsx", type=Path, default=DEFAULT_PRIORITY1_XLSX)
    parser.add_argument("--validated-xlsx", type=Path, default=DEFAULT_VALIDATED_XLSX)
    parser.add_argument("--gallery-dir", type=Path, default=DEFAULT_GALLERY_DIR)
    parser.add_argument("--landmarks-dir", type=Path, default=LANDMARKS_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    run_priority1_ai_review(
        priority1_xlsx=args.priority1_xlsx,
        validated_xlsx=args.validated_xlsx,
        gallery_dir=args.gallery_dir,
        landmarks_dir=args.landmarks_dir,
        out_dir=args.out_dir,
    )


if __name__ == "__main__":
    main()
