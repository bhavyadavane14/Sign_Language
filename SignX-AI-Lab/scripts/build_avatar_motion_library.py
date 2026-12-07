"""Study all 17 SignX-AI-Lab videos (Pose + 21-joint Hand landmarks) into a word-by-word Human Avatar library.

Reads:
- SignX-AI-Lab/dataset/processed/word_by_word_segments.csv
- SignX-AI-Lab/dataset/processed/landmarks/V01..V17_hand_landmarks.parquet
- SignX-AI-Lab/dataset/raw_videos/video_01..17.mp4
- model/isl_bilstm/pose_landmarker.task

Outputs:
- frontend/src/data/avatarSignLibrary.json (compact normalized upper-body + 21-joint left/right hand keyframes)
"""

from __future__ import annotations

import argparse
import json
import logging
import math
from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
import numpy as np
import pandas as pd
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from config import LANDMARKS_DIR, PROCESSED_DIR, RAW_VIDEOS_DIR


LOGGER = logging.getLogger("signx.build_avatar_motion_library")

REPO_ROOT = Path(__file__).resolve().parents[2]
POSE_MODEL_PATH = REPO_ROOT / "model" / "isl_bilstm" / "pose_landmarker.task"
DEFAULT_OUT_JSON = REPO_ROOT / "frontend" / "src" / "data" / "avatarSignLibrary.json"

TARGET_KEYFRAMES = 10


PREFERRED_TEACHING_WINDOWS: dict[str, tuple[str, float, float]] = {
    "A": ("V03", 9.0, 10.5),
    "B": ("V03", 17.5, 19.2),
    "C": ("V03", 26.5, 27.8),
    "D": ("V03", 31.5, 32.5),
    "I": ("V06", 4.0, 6.4),
    "O": ("V17", 39.5, 44.0),
    "U": ("V09", 6.0, 8.0),
    "V": ("V09", 15.2, 17.3),
    "W": ("V09", 27.3, 30.8),
    "Y": ("V11", 16.2, 19.2),
}


def _pick_best_segment(group: pd.DataFrame) -> pd.Series:
    """Select the cleanest segment for a word across all 17 videos."""
    word = str(group["word"].iloc[0]).upper()
    if word in PREFERRED_TEACHING_WINDOWS:
        p_vid, p_s, p_e = PREFERRED_TEACHING_WINDOWS[word]
        pref = group[
            (group["video_id"] == p_vid)
            & (group["start_sec"] >= p_s - 0.8)
            & (group["start_sec"] <= p_e + 0.8)
        ]
        if not pref.empty:
            return pref.sort_values("hand_valid_frames", ascending=False).iloc[0]

    ranked = group.copy()
    ranked["is_isolated"] = (ranked["tokens_in_source_phrase"] == 1).astype(int)
    # Prefer dedicated alphabet/word demos over conversational filler (e.g. "A" in V03 over V07)
    is_short_filler = (ranked["video_id"].isin(["V07", "V12"])) & (ranked["word"].isin(["A", "I", "ON", "A-R"]))
    is_name_spell = ranked["source_phrase_raw"].astype(str).str.contains("A-", na=False)
    ranked["score"] = (
        ranked["is_isolated"] * 100.0
        + ranked["hand_valid_frames"].clip(upper=90)
        + ranked["two_hand_frames"].clip(upper=40) * 0.25
        + ranked["duration_sec"].clip(upper=4.0) * 5.0
        - is_short_filler.astype(float) * 80.0
        - is_name_spell.astype(float) * 90.0
    )
    return ranked.sort_values(["score", "hand_valid_frames"], ascending=False).iloc[0]


def _extract_hand_21(row: pd.Series, side: str) -> list[list[float]] | None:
    if not bool(row.get(f"{side}_present", False)):
        return None
    pts: list[list[float]] = []
    for idx in range(21):
        x = float(row[f"{side}_lm{idx:02d}_x"])
        y = float(row[f"{side}_lm{idx:02d}_y"])
        z = float(row[f"{side}_lm{idx:02d}_z"])
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            return None
        pts.append([x, y, z])
    return pts


def _normalize_hand_offsets(
    hand_pts: list[list[float]],
    shoulder_span: float,
) -> list[list[float]]:
    """Convert 21 image-space landmarks into wrist-relative avatar space scaled cleanly."""
    arr = np.asarray(hand_pts, dtype=np.float32)
    wrist = arr[0].copy()
    rel = arr - wrist
    palm_len = float(np.linalg.norm(rel[9, :2]))
    if palm_len < 1e-4:
        palm_len = 0.08
    # Desired hand palm length is ~0.20 of shoulder width (natural human proportion ~0.38 wrist-to-tip)
    target_palm = 0.20
    scale = target_palm / (palm_len / max(shoulder_span, 0.12))
    scale = max(0.55, min(scale, 1.45)) / max(shoulder_span, 0.12)
    norm_rel = rel * scale
    return [[round(float(p[0]), 3), round(float(p[1]), 3), round(float(p[2]), 3)] for p in norm_rel]


def _default_pose_frame() -> dict[str, list[float]]:
    return {
        "head": [0.0, -0.58, 0.0],
        "ls": [0.50, 0.0, 0.0],
        "rs": [-0.50, 0.0, 0.0],
        "le": [0.64, 0.62, -0.05],
        "re": [-0.64, 0.62, -0.05],
        "lw": [0.48, 1.05, -0.15],
        "rw": [-0.48, 1.05, -0.15],
    }


def _wrist_to_elbow_ik(
    shoulder: list[float],
    wrist: list[float],
    side: str,
) -> list[float]:
    """Compute a natural anatomical elbow between shoulder and wrist."""
    dir_x = 1.0 if side == "left" else -1.0
    mx = 0.5 * (shoulder[0] + wrist[0]) + 0.22 * dir_x
    my = max(shoulder[1], wrist[1]) + 0.34
    mz = 0.5 * (shoulder[2] + wrist[2]) - 0.04
    return [round(float(mx), 3), round(float(my), 3), round(float(mz), 3)]


def _pose_from_hand_wrists(
    lh_raw: list[list[float]] | None,
    rh_raw: list[list[float]] | None,
) -> dict[str, list[float]]:
    """Derive grounded upper-body wrist/elbow kinematics from Parquet hand coordinates."""
    pose = _default_pose_frame()
    if lh_raw is not None:
        wx, wy, wz = lh_raw[0]
        # Map camera image x,y ([0,1]) smoothly around chest-level signing space
        lw = [
            round(float(np.clip((wx - 0.50) * 1.9, -0.75, 1.05)), 3),
            round(float(np.clip((wy - 0.42) * 1.9, -0.75, 1.15)), 3),
            round(float(np.clip(wz - 0.12, -0.45, 0.15)), 3),
        ]
        pose["lw"] = lw
        pose["le"] = _wrist_to_elbow_ik(pose["ls"], lw, "left")
    if rh_raw is not None:
        wx, wy, wz = rh_raw[0]
        rw = [
            round(float(np.clip((wx - 0.50) * 1.9, -1.05, 0.75)), 3),
            round(float(np.clip((wy - 0.42) * 1.9, -0.75, 1.15)), 3),
            round(float(np.clip(wz - 0.12, -0.45, 0.15)), 3),
        ]
        pose["rw"] = rw
        pose["re"] = _wrist_to_elbow_ik(pose["rs"], rw, "right")
    return pose


def _normalize_pose(pose_lms: Any) -> tuple[dict[str, list[float]], float, dict[str, list[float]], bool]:
    """Normalize upper-body joints and validate anatomical upright torso orientation."""
    ls = pose_lms[11]
    rs = pose_lms[12]
    nose = pose_lms[0]
    span = math.hypot(ls.x - rs.x, ls.y - rs.y)

    # Reject cropped/inverted pose hallucinations (shoulders crossed/too narrow or head below shoulders)
    if (
        ls.x <= rs.x + 0.10
        or span < 0.18
        or span > 0.85
        or abs(ls.y - rs.y) > 0.45 * span
        or nose.y >= min(ls.y, rs.y) - 0.08
    ):
        return _default_pose_frame(), 0.38, {"lw": [0.65, 0.72], "rw": [0.35, 0.72]}, False

    cx = 0.5 * (ls.x + rs.x)
    cy = 0.5 * (ls.y + rs.y)
    cz = 0.5 * (ls.z + rs.z)

    def to_local(lm: Any, clamp_x: float = 1.4, clamp_y: float = 1.4) -> list[float]:
        return [
            round(float(np.clip((float(lm.x) - cx) / span, -clamp_x, clamp_x)), 3),
            round(float(np.clip((float(lm.y) - cy) / span, -clamp_y, clamp_y)), 3),
            round(float(np.clip((float(lm.z) - cz) / span, -0.6, 0.4)), 3),
        ]

    pose_dict = {
        "head": [
            round(float(np.clip((float(nose.x) - cx) / span, -0.25, 0.25)), 3),
            round(float(np.clip((float(nose.y) - cy) / span, -0.82, -0.35)), 3),
            0.0,
        ],
        "ls": [0.5, round(float(np.clip((float(ls.y) - cy) / span, -0.15, 0.15)), 3), 0.0],
        "rs": [-0.5, round(float(np.clip((float(rs.y) - cy) / span, -0.15, 0.15)), 3), 0.0],
        "le": to_local(pose_lms[13], 1.25, 1.35),
        "re": to_local(pose_lms[14], 1.25, 1.35),
        "lw": to_local(pose_lms[15], 1.25, 1.35),
        "rw": to_local(pose_lms[16], 1.25, 1.35),
    }
    raw_wrists = {
        "lw": [float(pose_lms[15].x), float(pose_lms[15].y)],
        "rw": [float(pose_lms[16].x), float(pose_lms[16].y)],
    }
    return pose_dict, span, raw_wrists, True


def build_library(
    segments_csv: Path = PROCESSED_DIR / "word_by_word_segments.csv",
    landmarks_dir: Path = LANDMARKS_DIR,
    raw_videos_dir: Path = RAW_VIDEOS_DIR,
    out_json: Path = DEFAULT_OUT_JSON,
) -> dict[str, Any]:
    if not segments_csv.exists():
        raise FileNotFoundError(f"Missing word_by_word_segments.csv: {segments_csv}")

    seg_df = pd.read_csv(segments_csv)
    usable_df = seg_df[seg_df["hand_valid_frames"] > 0].copy()
    chosen_rows: list[pd.Series] = []
    for _, grp in usable_df.groupby("word"):
        chosen_rows.append(_pick_best_segment(grp))

    # Group chosen segments by video so each mp4 is decoded in a single sorted pass
    by_video: dict[str, list[pd.Series]] = {}
    for r in chosen_rows:
        by_video.setdefault(str(r["video_id"]), []).append(r)

    pose_options = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(POSE_MODEL_PATH)),
        running_mode=vision.RunningMode.IMAGE,
        num_poses=1,
    )
    pose_detector = vision.PoseLandmarker.create_from_options(pose_options)

    signs_payload: dict[str, Any] = {}
    try:
        for vid, seg_list in sorted(by_video.items()):
            parquet_matches = sorted(landmarks_dir.glob(f"{vid}_*_hand_landmarks.parquet"))
            if not parquet_matches:
                continue
            lm_df = pd.read_parquet(parquet_matches[0]).sort_values("timestamp_sec").reset_index(drop=True)
            video_path = raw_videos_dir / str(seg_list[0]["filename"])
            cap = cv2.VideoCapture(str(video_path))
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

            # Precompute nearest parquet row + target frame_idx for all segments in this video
            seg_plans: list[tuple[pd.Series, float, float, list[tuple[pd.Series, int]]]] = []
            needed_frame_indices: set[int] = set()
            for seg in seg_list:
                start_s = float(seg["start_sec"])
                end_s = max(float(seg["end_sec"]), start_s + 0.45)
                sample_times = np.linspace(start_s, end_s, TARGET_KEYFRAMES)
                win_df = lm_df[(lm_df["timestamp_sec"] >= start_s) & (lm_df["timestamp_sec"] <= end_s)]
                valid_win = win_df[win_df["left_present"].astype(bool) | win_df["right_present"].astype(bool)]
                if valid_win.empty:
                    valid_win = lm_df[
                        (lm_df["timestamp_sec"] >= start_s - 0.3)
                        & (lm_df["timestamp_sec"] <= end_s + 0.3)
                        & (lm_df["left_present"].astype(bool) | lm_df["right_present"].astype(bool))
                    ]
                src_df = valid_win if not valid_win.empty else lm_df
                src_ts = src_df["timestamp_sec"].to_numpy(dtype=np.float64)
                steps: list[tuple[pd.Series, int]] = []
                for t in sample_times:
                    near_pos = int(np.argmin(np.abs(src_ts - float(t))))
                    lm_row = src_df.iloc[near_pos]
                    actual_t = float(lm_row["timestamp_sec"])
                    frame_idx = int(np.clip(round(actual_t * fps), 0, max(total_frames - 1, 0)))
                    needed_frame_indices.add(frame_idx)
                    steps.append((lm_row, frame_idx))
                seg_plans.append((seg, start_s, end_s, steps))

            # Single fast sequential pass through the video to extract Pose for only needed frames
            pose_cache: dict[int, tuple[dict[str, list[float]], float, dict[str, list[float]], bool]] = {}
            max_needed = max(needed_frame_indices) if needed_frame_indices else -1
            cur_idx = 0
            while cur_idx <= max_needed:
                ok, frame = cap.read()
                if not ok:
                    break
                if cur_idx in needed_frame_indices and frame is not None:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    pres = pose_detector.detect(mp_img)
                    if pres.pose_landmarks:
                        pose_cache[cur_idx] = _normalize_pose(pres.pose_landmarks[0])
                cur_idx += 1
            cap.release()

            for seg, start_s, end_s, steps in seg_plans:
                word = str(seg["word"]).upper()
                keyframes: list[dict[str, Any]] = []
                last_pose = _default_pose_frame()
                last_span = 0.36
                last_raw_wrists = {"lw": [0.65, 0.72], "rw": [0.35, 0.72]}
                last_lh: list[list[float]] | None = None
                last_rh: list[list[float]] | None = None

                for lm_row, frame_idx in steps:
                    pose_dict = last_pose
                    span = last_span
                    raw_wrists = last_raw_wrists
                    pose_valid = False
                    cached = pose_cache.get(frame_idx)
                    if cached is not None:
                        cand_pose, cand_span, cand_wrists, pose_valid = cached
                        if pose_valid:
                            pose_dict = cand_pose
                            span = cand_span
                            raw_wrists = cand_wrists
                            last_pose = pose_dict
                            last_span = span
                            last_raw_wrists = raw_wrists

                    # 3) Map Parquet left/right 21-joint hands to matching Pose wrists (closest wrist prevents swapped sides)
                    lh_raw = _extract_hand_21(lm_row, "left")
                    rh_raw = _extract_hand_21(lm_row, "right")
                    if not pose_valid:
                        pose_dict = _pose_from_hand_wrists(lh_raw, rh_raw)
                        last_pose = pose_dict
                    lh_out = last_lh
                    rh_out = last_rh

                    if lh_raw is not None and rh_raw is not None:
                        # Assign cleanly by 2D distance to pose left wrist (15) vs right wrist (16)
                        d_ll = math.hypot(lh_raw[0][0] - raw_wrists["lw"][0], lh_raw[0][1] - raw_wrists["lw"][1])
                        d_lr = math.hypot(lh_raw[0][0] - raw_wrists["rw"][0], lh_raw[0][1] - raw_wrists["rw"][1])
                        if d_lr < d_ll:
                            lh_raw, rh_raw = rh_raw, lh_raw
                    elif lh_raw is not None:
                        d_ll = math.hypot(lh_raw[0][0] - raw_wrists["lw"][0], lh_raw[0][1] - raw_wrists["lw"][1])
                        d_lr = math.hypot(lh_raw[0][0] - raw_wrists["rw"][0], lh_raw[0][1] - raw_wrists["rw"][1])
                        if d_lr < d_ll:
                            rh_raw, lh_raw = lh_raw, None
                    elif rh_raw is not None:
                        d_rl = math.hypot(rh_raw[0][0] - raw_wrists["lw"][0], rh_raw[0][1] - raw_wrists["lw"][1])
                        d_rr = math.hypot(rh_raw[0][0] - raw_wrists["rw"][0], rh_raw[0][1] - raw_wrists["rw"][1])
                        if d_rl < d_rr:
                            lh_raw, rh_raw = rh_raw, None

                    if lh_raw is not None:
                        lh_out = _normalize_hand_offsets(lh_raw, span)
                        last_lh = lh_out
                    if rh_raw is not None:
                        rh_out = _normalize_hand_offsets(rh_raw, span)
                        last_rh = rh_out

                    keyframes.append(
                        {
                            "p": pose_dict,
                            "lh": lh_out,
                            "rh": rh_out,
                        }
                    )

                has_l = any(k["lh"] is not None for k in keyframes)
                has_r = any(k["rh"] is not None for k in keyframes)
                signs_payload[word] = {
                    "word": word,
                    "videoId": vid,
                    "filename": str(seg["filename"]),
                    "startSec": round(start_s, 2),
                    "endSec": round(end_s, 2),
                    "handMode": "Two Hands" if (has_l and has_r) else "One Hand",
                    "frames": keyframes,
                }
    finally:
        pose_detector.close()

    # Add convenient exact aliases for natural phrasing without inventing signs
    aliases = {
        "THANKS": "THANK",
        "HI": "HELLO",
        "GREETINGS": "HELLO",
    }
    for alias, target in aliases.items():
        if alias not in signs_payload and target in signs_payload:
            copied = dict(signs_payload[target])
            copied["word"] = alias
            copied["aliasOf"] = target
            signs_payload[alias] = copied

    bundle = {
        "version": "1.0.0",
        "source": "SignX-AI-Lab 17 @silentsigns111 videos (Pose + 21-joint MediaPipe Hands)",
        "wordCount": len(signs_payload),
        "words": dict(sorted(signs_payload.items())),
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(bundle, separators=(",", ":")), encoding="utf-8")
    LOGGER.info(
        "Built avatar motion library with %d words -> %s (%.1f KB)",
        len(signs_payload),
        out_json,
        out_json.stat().st_size / 1024.0,
    )
    return bundle


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Build 17-video human avatar motion library JSON.")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON)
    args = parser.parse_args()
    build_library(out_json=args.out_json)


if __name__ == "__main__":
    main()
