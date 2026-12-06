"""Track grouped subtitle blocks across sampled frames and classify candidate ISL labels."""

import argparse
import logging
import math
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import pandas as pd

from config import (
    OCR_GROUPED_DIR,
    SUBTITLES_TRACKED_DIR,
    PipelineConfig,
    ensure_processed_dirs,
)


LOGGER = logging.getLogger("signx.track_subtitles")

TRACKED_COLUMNS = [
    "video_id",
    "filename",
    "track_id",
    "start_sec",
    "end_sec",
    "duration_sec",
    "subtitle_candidate",
    "samples_detected",
    "avg_confidence",
    "min_confidence",
    "vertical_zone",
    "bbox_x1",
    "bbox_y1",
    "bbox_x2",
    "bbox_y2",
    "norm_center_x",
    "norm_center_y",
    "max_line_height_norm",
    "is_prominent",
    "caption_category",
    "review_status",
    "include_in_training_default",
    "review_notes",
    "verified_sign_label",
]

INTRO_PATTERNS = (
    re.compile(r"^(hi+|hey|hello|yo)(\s+guys)?$", re.IGNORECASE),
    re.compile(r"silent\s+signs?", re.IGNORECASE),
    re.compile(r"\bi[\s']*m\s+here\b", re.IGNORECASE),
    re.compile(r"\blet['’]?s?\s*learn\b", re.IGNORECASE),
    re.compile(r"\bi\s+will\s+teach\s+you\b", re.IGNORECASE),
    re.compile(r"\bwe['’]?re\s+learning\b", re.IGNORECASE),
    re.compile(r"\bhow\s+to\s+say\b", re.IGNORECASE),
    re.compile(r"\bthank\s+you\s*bye+\b", re.IGNORECASE),
    re.compile(r"\bthanks?\s+for\s+watching\b", re.IGNORECASE),
    re.compile(r"\bfollow\s+(me|for)\b", re.IGNORECASE),
    re.compile(r"\busefull?\s+words?\b", re.IGNORECASE),
)

INSTRUCTION_PATTERNS = (
    re.compile(r"^note\s*:", re.IGNORECASE),
    re.compile(r"\bwatch\s+my\s+hand\b", re.IGNORECASE),
    re.compile(r"\brepeat\s+with\s+me\b", re.IGNORECASE),
    re.compile(r"\bcircle\s+in\s+ai[rt]?\b", re.IGNORECASE),
    re.compile(r"\bletter\s*&\s*then\b", re.IGNORECASE),
)

DEMO_NOTE_PATTERNS = (
    re.compile(r"^bonus(\s+word)?$", re.IGNORECASE),
    re.compile(r"^here$", re.IGNORECASE),
    re.compile(r"^let['’]?s\s+make\b", re.IGNORECASE),
    re.compile(r"^(basic\s+words|time\s+words|days\s+of(\s+the)?\s+week|numbers)$", re.IGNORECASE),
    re.compile(r"\bthree\s+usefull?\b", re.IGNORECASE),
)

X_FOR_WORD_PATTERN = re.compile(r"^[A-Z0-9]\s+FOR\s+[A-Z0-9-]+$", re.IGNORECASE)


def _norm_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s'-]", " ", str(text).lower())
    return " ".join(cleaned.split())


def _text_similarity(a: str, b: str) -> float:
    na, nb = _norm_text(a), _norm_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    s_space = SequenceMatcher(None, na, nb).ratio()
    sa, sb = na.replace(" ", ""), nb.replace(" ", "")
    s_nospace = SequenceMatcher(None, sa, sb).ratio()
    return max(s_space, s_nospace)


def _bbox_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    denom = area_a + area_b - inter
    return inter / denom if denom > 0 else 0.0


def _choose_representative_text(observations: list[dict[str, Any]]) -> str:
    scores: dict[str, float] = defaultdict(float)
    for obs in observations:
        text = str(obs["grouped_text"]).strip()
        conf = float(obs["avg_confidence"])
        word_bonus = 1.0 + 0.06 * min(len(text.split()), 6)
        # Penalize stray pipe/paren artifacts if cleaner variant exists
        punct_penalty = 0.88 if any(ch in text for ch in "|[]{}") else 1.0
        scores[text] += conf * word_bonus * punct_penalty
    return max(scores.items(), key=lambda kv: kv[1])[0]


def _classify_track(
    text: str,
    avg_conf: float,
    samples: int,
    is_prominent: bool,
    config: PipelineConfig,
) -> tuple[str, str, str, str]:
    """Return (caption_category, review_status, include_default, review_notes)."""
    cleaned = " ".join(text.split()).strip()
    norm = _norm_text(cleaned)
    words = norm.split()
    notes: list[str] = []

    if avg_conf < config.uncertain_confidence_threshold:
        notes.append(f"Low OCR confidence ({avg_conf:.2f})")
    if not is_prominent:
        notes.append("Non-prominent text size/region")
    if samples == 1:
        notes.append("Single sampled frame detection")

    if any(pat.search(cleaned) for pat in INSTRUCTION_PATTERNS):
        notes.append("Matched instructional overlay pattern")
        return "explanatory_instruction", "likely_non_sign", "No", "; ".join(notes)

    if any(pat.search(cleaned) for pat in INTRO_PATTERNS):
        notes.append("Matched intro/greeting/channel pattern")
        return "introductory_sentence", "likely_non_sign", "No", "; ".join(notes)

    if any(pat.search(cleaned) for pat in DEMO_NOTE_PATTERNS):
        notes.append("Matched demonstration/section note pattern")
        return "demonstration_note", "likely_non_sign", "No", "; ".join(notes)

    # Check uncertainty before assigning sign/phrase categories
    is_clean_single_char = len(norm) == 1 and norm.isalnum()
    if avg_conf < config.uncertain_confidence_threshold or (
        not is_prominent and (samples == 1 or not is_clean_single_char)
    ):
        notes.append("Needs human verification before labeling")
        return "uncertain", "needs_review", "Review", "; ".join(notes)

    if samples == 1 and (avg_conf < 0.85 or is_clean_single_char):
        notes.append("Single-frame detection; verify whether real sign or transient noise")
        return "uncertain", "needs_review", "Review", "; ".join(notes)

    if X_FOR_WORD_PATTERN.match(cleaned) or len(words) <= 2:
        notes.append("Candidate individual sign; verify gesture boundaries")
        status = "candidate_sign" if samples >= 2 or avg_conf >= 0.85 else "needs_review"
        include = "Review" if status == "needs_review" else "Candidate"
        return "individual_sign", status, include, "; ".join(notes)

    notes.append("Multi-word phrase; check whether composed of multiple signs")
    return "multi_sign_phrase", "needs_review", "Review", "; ".join(notes)


def track_grouped_file(
    grouped_csv_path: Path,
    config: PipelineConfig,
    output_dir: Path = SUBTITLES_TRACKED_DIR,
    force: bool = False,
) -> Path:
    """Track coherent subtitle blocks across time and save candidate intervals."""
    ensure_processed_dirs()
    output_dir.mkdir(parents=True, exist_ok=True)

    base_name = grouped_csv_path.stem.replace("_grouped_subtitles", "")
    csv_path = output_dir / f"{base_name}_tracked_subtitles.csv"
    xlsx_path = output_dir / f"{base_name}_tracked_subtitles.xlsx"

    if not force and csv_path.exists() and xlsx_path.exists():
        LOGGER.info("Skipping already tracked subtitles: %s", csv_path.name)
        return csv_path

    df = pd.read_csv(grouped_csv_path)
    if not df.empty:
        df = df[df["kept_for_tracking"] == True].copy()  # noqa: E712

    tracks: list[dict[str, Any]] = []
    active_tracks: list[dict[str, Any]] = []

    if not df.empty:
        df = df.sort_values(["timestamp_sec", "norm_center_y", "norm_x1"]).reset_index(drop=True)

        for ts, frame_df in df.groupby("timestamp_sec", sort=True):
            curr_ts = float(ts)
            still_active = []
            for tr in active_tracks:
                if curr_ts - tr["end_sec"] <= config.track_max_gap_sec:
                    still_active.append(tr)
                else:
                    tracks.append(tr)
            active_tracks = still_active

            used_tracks: set[int] = set()
            for _, row in frame_df.iterrows():
                curr_text = str(row["grouped_text"]).strip()
                curr_cx = float(row["norm_center_x"])
                curr_cy = float(row["norm_center_y"])
                curr_box = (
                    float(row["norm_x1"]),
                    float(row["norm_y1"]),
                    float(row["norm_x2"]),
                    float(row["norm_y2"]),
                )
                curr_words = len(_norm_text(curr_text).split())

                best_idx = -1
                best_score = -1.0
                for idx, tr in enumerate(active_tracks):
                    if idx in used_tracks:
                        continue
                    dist = math.hypot(curr_cx - tr["last_cx"], curr_cy - tr["last_cy"])
                    iou = _bbox_iou(curr_box, tr["last_box"])
                    if dist > config.track_center_dist_max and iou < 0.15:
                        continue

                    sim = _text_similarity(curr_text, tr["last_text"])
                    tr_words = len(_norm_text(tr["last_text"]).split())
                    # Prevent merging short root words into full multi-word phrases
                    if abs(curr_words - tr_words) >= 2 and min(curr_words, tr_words) <= 2 and sim < 0.85:
                        continue

                    if sim >= config.track_similarity_threshold:
                        score = sim - 0.15 * dist + 0.1 * iou
                        if score > best_score:
                            best_score = score
                            best_idx = idx

                if best_idx >= 0:
                    tr = active_tracks[best_idx]
                    used_tracks.add(best_idx)
                    tr["end_sec"] = curr_ts
                    tr["last_cx"] = curr_cx
                    tr["last_cy"] = curr_cy
                    tr["last_box"] = curr_box
                    tr["last_text"] = curr_text
                    tr["observations"].append(row.to_dict())
                else:
                    new_tr = {
                        "video_id": row["video_id"],
                        "filename": row["filename"],
                        "start_sec": curr_ts,
                        "end_sec": curr_ts,
                        "last_cx": curr_cx,
                        "last_cy": curr_cy,
                        "last_box": curr_box,
                        "last_text": curr_text,
                        "observations": [row.to_dict()],
                    }
                    active_tracks.append(new_tr)
                    used_tracks.add(len(active_tracks) - 1)

        tracks.extend(active_tracks)

    tracks.sort(key=lambda t: (t["start_sec"], t["observations"][0]["norm_center_y"]))

    rows: list[dict[str, Any]] = []
    for tid, tr in enumerate(tracks, start=1):
        obs = tr["observations"]
        rep_text = _choose_representative_text(obs)
        confs = [float(o["avg_confidence"]) for o in obs]
        avg_conf = sum(confs) / len(confs)
        min_conf = min(float(o["min_confidence"]) for o in obs)
        prominent_ratio = sum(1 for o in obs if bool(o["is_prominent"])) / len(obs)
        is_prom = prominent_ratio >= 0.5

        category, review_status, include_def, notes = _classify_track(
            rep_text, avg_conf, len(obs), is_prom, config
        )

        # Aggregate spatial metadata across track
        x1 = min(float(o["x1"]) for o in obs)
        y1 = min(float(o["y1"]) for o in obs)
        x2 = max(float(o["x2"]) for o in obs)
        y2 = max(float(o["y2"]) for o in obs)
        ncx = sum(float(o["norm_center_x"]) for o in obs) / len(obs)
        ncy = sum(float(o["norm_center_y"]) for o in obs) / len(obs)
        max_h = max(float(o["max_line_height_norm"]) for o in obs)
        zone = "Top" if ncy < 1 / 3 else ("Middle" if ncy < 2 / 3 else "Bottom")

        rows.append(
            {
                "video_id": tr["video_id"],
                "filename": tr["filename"],
                "track_id": tid,
                "start_sec": round(tr["start_sec"], 2),
                "end_sec": round(tr["end_sec"], 2),
                "duration_sec": round(tr["end_sec"] - tr["start_sec"], 2),
                "subtitle_candidate": rep_text,
                "samples_detected": len(obs),
                "avg_confidence": round(avg_conf, 4),
                "min_confidence": round(min_conf, 4),
                "vertical_zone": zone,
                "bbox_x1": round(x1, 1),
                "bbox_y1": round(y1, 1),
                "bbox_x2": round(x2, 1),
                "bbox_y2": round(y2, 1),
                "norm_center_x": round(ncx, 4),
                "norm_center_y": round(ncy, 4),
                "max_line_height_norm": round(max_h, 4),
                "is_prominent": is_prom,
                "caption_category": category,
                "review_status": review_status,
                "include_in_training_default": include_def,
                "review_notes": notes,
                "verified_sign_label": "",
            }
        )

    out_df = pd.DataFrame(rows, columns=TRACKED_COLUMNS)
    out_df.to_csv(csv_path, index=False, encoding="utf-8")
    out_df.to_excel(xlsx_path, index=False)
    LOGGER.info("Tracked %s -> %d intervals saved to %s", grouped_csv_path.name, len(out_df), xlsx_path.name)
    return csv_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Track grouped subtitles across frames.")
    parser.add_argument("--grouped-dir", type=Path, default=OCR_GROUPED_DIR)
    parser.add_argument("--output-dir", type=Path, default=SUBTITLES_TRACKED_DIR)
    parser.add_argument("--video-id", type=str, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = PipelineConfig()
    grouped_files = sorted(args.grouped_dir.glob("*_grouped_subtitles.csv"))
    if args.video_id:
        grouped_files = [
            p for p in grouped_files if p.name.upper().startswith(args.video_id.upper() + "_")
        ]

    for gfile in grouped_files:
        track_grouped_file(gfile, config, output_dir=args.output_dir, force=args.force)


if __name__ == "__main__":
    main()
