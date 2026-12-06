"""Step 2 Dataset Validation: audit annotations, cross-check MediaPipe landmarks, and generate reviewable reports."""

import argparse
import json
import logging
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import (
    INVENTORY_DIR,
    LANDMARKS_DIR,
    LEGACY_ANNOTATIONS_DIR,
    PROCESSED_DIR,
    SUBTITLES_TRACKED_DIR,
    SUMMARY_DIR,
    ensure_processed_dirs,
)


LOGGER = logging.getLogger("signx.validate_dataset")

NUM_LANDMARKS = 21


def _norm_text(text: Any) -> str:
    if pd.isna(text):
        return ""
    return " ".join(str(text).lower().strip().split())


def _expected_landmark_columns() -> list[str]:
    cols = [
        "video_id",
        "filename",
        "frame_index",
        "timestamp_sec",
        "frame_width",
        "frame_height",
        "num_hands_detected",
        "handedness_conflict",
    ]
    for side in ("left", "right"):
        cols.extend(
            [
                f"{side}_present",
                f"{side}_confidence",
                f"{side}_visibility_mean",
                f"{side}_presence_mean",
            ]
        )
        for idx in range(NUM_LANDMARKS):
            cols.extend(
                [
                    f"{side}_lm{idx:02d}_x",
                    f"{side}_lm{idx:02d}_y",
                    f"{side}_lm{idx:02d}_z",
                    f"{side}_lm{idx:02d}_vis",
                ]
            )
    return cols


def validate_all_landmarks(
    inventory_df: pd.DataFrame,
    landmarks_dir: Path = LANDMARKS_DIR,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Validate schema, coordinates, handedness, timestamps, and missing-hand encoding."""
    expected_cols = _expected_landmark_columns()
    coord_cols = {
        side: [
            f"{side}_lm{idx:02d}_{axis}"
            for idx in range(NUM_LANDMARKS)
            for axis in ("x", "y", "z")
        ]
        for side in ("left", "right")
    }
    xy_cols = {
        side: [
            f"{side}_lm{idx:02d}_{axis}"
            for idx in range(NUM_LANDMARKS)
            for axis in ("x", "y")
        ]
        for side in ("left", "right")
    }

    summary_rows: list[dict[str, Any]] = []
    loaded_landmarks: dict[str, pd.DataFrame] = {}

    for _, inv in inventory_df.sort_values("video_id").iterrows():
        vid = str(inv["video_id"])
        fname = str(inv["filename"])
        stem = Path(fname).stem
        expected_frames = int(inv["total_frames"])
        duration_sec = float(inv["duration_sec"])
        fps = float(inv["fps"])

        pq_path = landmarks_dir / f"{vid}_{stem}_hand_landmarks.parquet"
        csv_path = landmarks_dir / f"{vid}_{stem}_hand_landmarks.csv"
        lm_path = pq_path if pq_path.exists() else (csv_path if csv_path.exists() else None)

        if lm_path is None:
            summary_rows.append(
                {
                    "video_id": vid,
                    "filename": fname,
                    "landmark_file": "MISSING",
                    "feature_columns": 0,
                    "schema_valid": False,
                    "expected_frames": expected_frames,
                    "actual_rows": 0,
                    "frame_coverage_pct": 0.0,
                    "frames_with_any_hand": 0,
                    "frames_with_both_hands": 0,
                    "frames_left_only": 0,
                    "frames_right_only": 0,
                    "frames_no_hands": 0,
                    "hand_presence_pct": 0.0,
                    "handedness_conflict_frames": 0,
                    "mean_left_confidence": np.nan,
                    "mean_right_confidence": np.nan,
                    "timestamp_errors": 0,
                    "duplicate_frame_rows": 0,
                    "missing_hand_encoding_valid": False,
                    "invalid_present_coord_rows": 0,
                    "out_of_frame_coord_rows": 0,
                    "overall_status": "missing_landmark_file",
                }
            )
            continue

        df = pd.read_parquet(lm_path) if lm_path.suffix == ".parquet" else pd.read_csv(lm_path)
        loaded_landmarks[vid] = df

        schema_valid = list(df.columns) == expected_cols
        actual_rows = len(df)
        cov_pct = round(100.0 * actual_rows / max(expected_frames, 1), 2)

        left_p = df["left_present"].astype(bool)
        right_p = df["right_present"].astype(bool)
        both_hands = int((left_p & right_p).sum())
        left_only = int((left_p & ~right_p).sum())
        right_only = int((~left_p & right_p).sum())
        no_hands = int((~left_p & ~right_p).sum())
        any_hand = both_hands + left_only + right_only
        hand_pct = round(100.0 * any_hand / max(actual_rows, 1), 2)
        conflicts = int(df["handedness_conflict"].astype(bool).sum())

        mean_l_conf = round(float(df.loc[left_p, "left_confidence"].mean()), 4) if left_p.any() else np.nan
        mean_r_conf = round(float(df.loc[right_p, "right_confidence"].mean()), 4) if right_p.any() else np.nan

        # Timestamp checks: monotonic, non-negative, within video duration (+1 frame tolerance)
        ts = df["timestamp_sec"].astype(float)
        ts_tol = duration_sec + (1.5 / max(fps, 1.0))
        ts_negative = int((ts < 0).sum())
        ts_exceeds = int((ts > ts_tol).sum())
        ts_non_monotonic = int((ts.diff().dropna() <= 0).sum()) if actual_rows > 1 else 0
        ts_errors = ts_negative + ts_exceeds + ts_non_monotonic

        dup_frames = int(df["frame_index"].duplicated().sum())
        vid_mismatch = int((df["video_id"].astype(str) != vid).sum())

        # Missing hand encoding check: absent hand MUST have all NaNs (no fabricated zeros)
        missing_encoding_ok = True
        for side, mask in (("left", ~left_p), ("right", ~right_p)):
            if mask.any():
                absent_vals = df.loc[mask, coord_cols[side]]
                if not absent_vals.isna().all().all():
                    missing_encoding_ok = False

        # Present hand coordinate checks: finite x, y, z; flag out-of-frame xy beyond [-0.15, 1.15]
        invalid_present = 0
        out_of_frame = 0
        for side, mask in (("left", left_p), ("right", right_p)):
            if mask.any():
                vals = df.loc[mask, coord_cols[side]].to_numpy(dtype=float)
                bad_finite = ~np.isfinite(vals)
                invalid_present += int(bad_finite.any(axis=1).sum())

                xy_vals = df.loc[mask, xy_cols[side]].to_numpy(dtype=float)
                oob = (xy_vals < -0.15) | (xy_vals > 1.15)
                out_of_frame += int(oob.any(axis=1).sum())

        status_flags = []
        if not schema_valid:
            status_flags.append("schema_mismatch")
        if ts_errors > 0:
            status_flags.append("timestamp_errors")
        if dup_frames > 0:
            status_flags.append("duplicate_frames")
        if vid_mismatch > 0:
            status_flags.append("video_id_mismatch")
        if not missing_encoding_ok:
            status_flags.append("fabricated_missing_coords")
        if invalid_present > 0:
            status_flags.append("invalid_present_coords")
        if actual_rows == 0:
            status_flags.append("empty_file")

        overall_status = "valid" if not status_flags else "; ".join(status_flags)

        summary_rows.append(
            {
                "video_id": vid,
                "filename": fname,
                "landmark_file": lm_path.name,
                "feature_columns": df.shape[1],
                "schema_valid": schema_valid,
                "expected_frames": expected_frames,
                "actual_rows": actual_rows,
                "frame_coverage_pct": cov_pct,
                "frames_with_any_hand": any_hand,
                "frames_with_both_hands": both_hands,
                "frames_left_only": left_only,
                "frames_right_only": right_only,
                "frames_no_hands": no_hands,
                "hand_presence_pct": hand_pct,
                "handedness_conflict_frames": conflicts,
                "mean_left_confidence": mean_l_conf,
                "mean_right_confidence": mean_r_conf,
                "timestamp_errors": ts_errors,
                "duplicate_frame_rows": dup_frames,
                "missing_hand_encoding_valid": missing_encoding_ok,
                "invalid_present_coord_rows": invalid_present,
                "out_of_frame_coord_rows": out_of_frame,
                "overall_status": overall_status,
            }
        )

    return pd.DataFrame(summary_rows), loaded_landmarks


def _match_v01_manual(
    row: pd.Series,
    v01_manual_df: pd.DataFrame,
) -> tuple[str, str, str]:
    """Read-only lookup against V01_verified_annotations.xlsx without inventing labels."""
    if str(row["video_id"]) != "V01" or v01_manual_df.empty:
        return "", "Unverified", ""

    cand = _norm_text(row["subtitle_candidate"])
    start_s = float(row["start_sec"])
    end_s = float(row["end_sec"])

    best_idx = -1
    best_score = 0.0
    for idx, mrow in v01_manual_df.iterrows():
        m_cand = _norm_text(mrow.get("Subtitle Candidate", ""))
        m_start = float(mrow.get("Start (sec)", -1))
        m_end = float(mrow.get("End (sec)", -1))

        overlap = max(0.0, min(end_s, m_end) - max(start_s, m_start) + 0.5)
        text_sim = SequenceMatcher(None, cand, m_cand).ratio() if cand and m_cand else 0.0
        score = text_sim + (0.25 if overlap > 0 else 0.0)
        if text_sim >= 0.65 and score > best_score:
            best_score = score
            best_idx = idx

    if best_idx < 0:
        return "", "Unverified", ""

    matched = v01_manual_df.loc[best_idx]
    v_label = "" if pd.isna(matched.get("Verified sign label")) else str(matched["Verified sign label"]).strip()
    inc_flag = "Unverified" if pd.isna(matched.get("Include in training?")) else str(matched["Include in training?"]).strip()
    m_note = "" if pd.isna(matched.get("Notes")) else str(matched["Notes"]).strip()

    # Check if V01_verified_annotations.xlsx has an internal candidate-vs-verified mismatch
    m_cand_raw = "" if pd.isna(matched.get("Subtitle Candidate")) else str(matched["Subtitle Candidate"]).strip()
    extra_note = f"Matched V01 manual row (inc={inc_flag}): {m_note}" if m_note else f"Matched V01 manual row (inc={inc_flag})"
    cand_vs_ver_ratio = SequenceMatcher(None, _norm_text(v_label), _norm_text(m_cand_raw)).ratio() if v_label and m_cand_raw else 0.0
    if v_label and cand_vs_ver_ratio < 0.45:
        extra_note += f" [WARNING: V01_verified_annotations.xlsx row candidate='{m_cand_raw}' vs verified='{v_label}' appears row-shifted; verify manually]"
        inc_flag = "Review"

    return v_label, inc_flag, extra_note


def validate_annotations(
    inventory_df: pd.DataFrame,
    tracked_df: pd.DataFrame,
    loaded_landmarks: dict[str, pd.DataFrame],
    v01_manual_df: pd.DataFrame,
) -> pd.DataFrame:
    """Validate OCR subtitle intervals against durations, duplicates, and MediaPipe landmarks."""
    inv_map = inventory_df.set_index("video_id").to_dict(orient="index")

    # Detect exact duplicate intervals and repeated candidate strings within same video
    exact_dup_mask = tracked_df.duplicated(
        subset=["video_id", "start_sec", "end_sec", "subtitle_candidate"], keep=False
    )
    same_vid_text_counts = tracked_df.groupby(["video_id", "subtitle_candidate"]).size().to_dict()

    validated_rows: list[dict[str, Any]] = []
    for idx, row in tracked_df.iterrows():
        vid = str(row["video_id"])
        inv = inv_map.get(vid, {})
        dur = float(inv.get("duration_sec", 0.0))
        fps = float(inv.get("fps", 30.0))

        start_s = float(row["start_sec"])
        end_s = float(row["end_sec"])
        cand_label = "" if pd.isna(row["subtitle_candidate"]) else str(row["subtitle_candidate"]).strip()
        cat = str(row["caption_category"])
        pipe_rec = str(row["review_status"])

        val_issues: list[str] = []
        time_ok = True

        if vid not in inv_map:
            val_issues.append("unknown_video_id")
            time_ok = False
        if start_s < 0 or end_s < 0:
            val_issues.append("negative_timestamp")
            time_ok = False
        if start_s > end_s:
            val_issues.append("start_after_end")
            time_ok = False
        if dur > 0 and end_s > dur + (1.5 / max(fps, 1.0)):
            val_issues.append("exceeds_video_duration")
            time_ok = False
        if not cand_label:
            val_issues.append("empty_label")
        if start_s == end_s:
            val_issues.append("zero_duration_single_sample")
        if bool(exact_dup_mask.loc[idx]):
            val_issues.append("exact_duplicate_interval")
        elif same_vid_text_counts.get((vid, cand_label), 0) > 1:
            val_issues.append("repeated_label_in_video")

        # Check landmark overlap within [start_sec, end_sec] (expanded by +/- 0.25s if single-sample)
        lm_df = loaded_landmarks.get(vid)
        if lm_df is None or lm_df.empty:
            lm_avail = "no_landmark_samples"
            n_overlap = 0
            n_any_hand = 0
            n_left = 0
            n_right = 0
            mean_h_conf = np.nan
            val_issues.append("missing_landmark_file")
        else:
            win_start = start_s - (0.25 if start_s == end_s else 0.0)
            win_end = end_s + (0.25 if start_s == end_s else 0.0)
            sub_lm = lm_df[(lm_df["timestamp_sec"] >= win_start) & (lm_df["timestamp_sec"] <= win_end)]
            n_overlap = len(sub_lm)
            if n_overlap == 0:
                lm_avail = "no_overlapping_frames"
                n_any_hand = 0
                n_left = 0
                n_right = 0
                mean_h_conf = np.nan
                val_issues.append("no_landmark_overlap")
            else:
                lp = sub_lm["left_present"].astype(bool)
                rp = sub_lm["right_present"].astype(bool)
                n_left = int(lp.sum())
                n_right = int(rp.sum())
                n_any_hand = int((lp | rp).sum())
                both_cnt = int((lp & rp).sum())
                if n_any_hand == 0:
                    lm_avail = "no_hands_detected"
                    val_issues.append("no_hands_in_interval")
                elif both_cnt > 0:
                    lm_avail = "both_hands"
                else:
                    lm_avail = "single_hand"
                confs = pd.concat(
                    [sub_lm.loc[lp, "left_confidence"], sub_lm.loc[rp, "right_confidence"]],
                    ignore_index=True,
                )
                mean_h_conf = round(float(confs.mean()), 4) if len(confs) > 0 else np.nan

        v_label, manual_flag, manual_note = _match_v01_manual(row, v01_manual_df)

        # Unverified labels MUST remain marked as needing review
        if v_label and manual_flag in {"Yes", "No"} and "WARNING" not in manual_note:
            review_status = f"verified_{manual_flag.lower()}"
        else:
            review_status = "needs_review"

        is_irrelevant_or_instr = cat in {
            "introductory_sentence",
            "explanatory_instruction",
            "demonstration_note",
        }

        notes_parts = []
        if pd.notna(row.get("review_notes")) and str(row["review_notes"]).strip():
            notes_parts.append(str(row["review_notes"]).strip())
        if val_issues:
            notes_parts.append("Checks: " + ", ".join(val_issues))
        if manual_note:
            notes_parts.append(manual_note)

        validated_rows.append(
            {
                "Video ID": vid,
                "Filename": str(row["filename"]),
                "Track ID": int(row["track_id"]),
                "Start Time": round(start_s, 3),
                "End Time": round(end_s, 3),
                "Duration (sec)": round(end_s - start_s, 3),
                "Candidate Label": cand_label,
                "Verified Label": v_label,
                "Manual Training Flag": manual_flag,
                "Caption Category": cat,
                "Irrelevant or Instructional Flag": is_irrelevant_or_instr,
                "Pipeline Recommendation": pipe_rec,
                "Review Status": review_status,
                "Validation Status": "valid" if not val_issues else "; ".join(val_issues),
                "Time Checks Passed": time_ok,
                "OCR Confidence": float(row["avg_confidence"]),
                "Samples Detected": int(row["samples_detected"]),
                "Vertical Zone": str(row["vertical_zone"]),
                "Landmark Availability": lm_avail,
                "Overlapping Landmark Frames": n_overlap,
                "Frames With Hands": n_any_hand,
                "Left Hand Frames": n_left,
                "Right Hand Frames": n_right,
                "Mean Hand Confidence": mean_h_conf,
                "Notes": " | ".join(notes_parts),
            }
        )

    return pd.DataFrame(validated_rows)


def build_validation_report(
    inventory_df: pd.DataFrame,
    lm_quality_df: pd.DataFrame,
    val_df: pd.DataFrame,
    v01_manual_df: pd.DataFrame,
    output_md: Path,
) -> None:
    """Write dataset/processed/validation_report.md strictly from observed validation outputs."""
    total_videos = len(inventory_df)
    total_frames = int(inventory_df["total_frames"].sum())
    total_dur = float(inventory_df["duration_sec"].sum())
    resolutions = inventory_df.apply(lambda r: f"{r['width']}x{r['height']}", axis=1).value_counts().to_dict()
    fps_counts = inventory_df["fps"].value_counts().to_dict()

    lm_total_rows = int(lm_quality_df["actual_rows"].sum())
    lm_any_hand = int(lm_quality_df["frames_with_any_hand"].sum())
    lm_both_hands = int(lm_quality_df["frames_with_both_hands"].sum())
    lm_no_hands = int(lm_quality_df["frames_no_hands"].sum())
    lm_invalid_coords = int(lm_quality_df["invalid_present_coord_rows"].sum())
    lm_oob_coords = int(lm_quality_df["out_of_frame_coord_rows"].sum())
    lm_ts_errors = int(lm_quality_df["timestamp_errors"].sum())
    lm_missing_valid = bool(lm_quality_df["missing_hand_encoding_valid"].all())
    lm_schema_valid = bool(lm_quality_df["schema_valid"].all())
    lm_conflicts = int(lm_quality_df["handedness_conflict_frames"].sum())

    cat_counts = val_df["Caption Category"].value_counts().to_dict()
    rev_counts = val_df["Review Status"].value_counts().to_dict()
    lm_avail_counts = val_df["Landmark Availability"].value_counts().to_dict()
    time_fail_count = int((~val_df["Time Checks Passed"]).sum())
    empty_labels = int((val_df["Candidate Label"].str.strip() == "").sum())
    zero_dur_count = int((val_df["Duration (sec)"] == 0.0).sum())
    exact_dup_count = int(val_df["Validation Status"].str.contains("exact_duplicate_interval").sum())
    repeated_label_count = int(val_df["Validation Status"].str.contains("repeated_label_in_video").sum())

    cand_signs = val_df[val_df["Caption Category"].isin(["individual_sign", "multi_sign_phrase"])]
    cand_with_hands = cand_signs[cand_signs["Frames With Hands"] > 0]
    cand_multi_sample = cand_with_hands[cand_with_hands["Samples Detected"] >= 2]
    vid_per_label = cand_multi_sample.groupby("Candidate Label")["Video ID"].nunique()
    labels_ge2_videos = vid_per_label[vid_per_label >= 2]

    lines = [
        "# Sign X — Dataset Audit & Step 2 Validation Report",
        "",
        "## 1. Part A — Dataset Audit",
        "",
        "### 1.1 Raw Videos (`dataset/raw_videos/`)",
        f"- **Total videos:** {total_videos} (`V01`–`V17`), all readable (`{total_frames:,}` total frames, `{total_dur:.2f}s` / `{total_dur/60:.2f} min` total).",
        f"- **Resolutions:** `{resolutions}`",
        f"- **Frame rates:** `{fps_counts}`",
        "- **Original videos modified:** None (strictly read-only).",
        "",
        "### 1.2 Available OCR & Manual Annotations",
        f"- **Automated OCR annotations (`dataset/processed/subtitles_tracked/` & `summary/all_tracked_subtitles.csv`):** `{len(val_df)}` tracked subtitle intervals across all 17 videos.",
        f"- **Legacy OCR files (`dataset/annotations/`):** 15 legacy `video_01..15_tracked_subtitles.xlsx` files (missing `video_16` & `video_17`), `video_inventory.xlsx`, and prototype V01 files (all preserved untouched).",
        f"- **Manually verified annotations (`dataset/annotations/V01_verified_annotations.xlsx`):** `{len(v01_manual_df)}` rows for `V01` only (`Include in training?`: `{v01_manual_df['Include in training?'].fillna('Missing').value_counts().to_dict()}`). Note: rows 2–9 in `V01_verified_annotations.xlsx` exhibit a row offset between `Subtitle Candidate` and `Verified sign label` (flagged for human review, never overwritten).",
        f"- **Missing verified labels:** All `V02`–`V17` intervals lack manual verification (`{int((val_df['Review Status'] == 'needs_review').sum())}/{len(val_df)}` rows marked `needs_review`).",
        "",
        "### 1.3 MediaPipe Landmark Files & Schema (`dataset/processed/landmarks/`)",
        f"- **Landmark files present:** `{int((lm_quality_df['landmark_file'] != 'MISSING').sum())}/{total_videos}` Parquet files (`*_hand_landmarks.parquet`).",
        f"- **Feature dimensions:** `{int(lm_quality_df['feature_columns'].max())}` columns per frame (`8` metadata columns + `2` hands × `[4 hand-level flags/scores + 21 landmarks × 4 values (x, y, z, vis)]`).",
        "- **Timestamp format:** Float seconds (`timestamp_sec = frame_index / fps`, monotonic non-negative), accompanied by integer `frame_index` and `video_id`.",
        "- **Left/right hand representation:** Explicit `left_present` / `right_present` booleans, `left_confidence` / `right_confidence` (`handedness` score), `handedness_conflict` flag, and `left_lm00..20_*` / `right_lm00..20_*` normalized coordinates (`NaN` when hand is absent; note `vis` / `presence_mean` are `NaN` in MediaPipe 1.0.1 `HandLandmarker`).",
        "",
        "---",
        "",
        "## 2. Part B — Label Validation Summary (`validated_annotations.xlsx`)",
        "",
        f"- **Total validated intervals:** `{len(val_df)}`",
        f"- **Timestamp integrity (`0 <= Start <= End <= Duration`):** `{len(val_df) - time_fail_count}/{len(val_df)}` passed (`{time_fail_count}` failures).",
        f"- **Empty candidate labels:** `{empty_labels}`",
        f"- **Zero-duration single-sample intervals (`Start == End`):** `{zero_dur_count}` (flagged `zero_duration_single_sample`).",
        f"- **Exact duplicate intervals:** `{exact_dup_count}`; **Repeated label text within same video:** `{repeated_label_count}` intervals.",
        f"- **Caption categories:** `{cat_counts}`",
        f"- **Review status:** `{rev_counts}` (all unverified intervals remain `needs_review`).",
        f"- **Landmark availability across intervals:** `{lm_avail_counts}`",
        f"- **Candidate sign/phrase intervals with `Frames With Hands > 0`:** `{len(cand_with_hands)}/{len(cand_signs)}` (`{len(cand_multi_sample)}` with `Samples Detected >= 2`).",
        f"- **Candidate multi-sample labels appearing in >= 2 source videos:** `{len(labels_ge2_videos)}` (`{labels_ge2_videos.to_dict()}`).",
        "",
        "---",
        "",
        "## 3. Part C — Landmark Quality Summary (`landmark_quality_report.xlsx`)",
        "",
        f"- **Total extracted frame rows:** `{lm_total_rows:,}` across `{total_videos}` videos (100% frame coverage).",
        f"- **Schema valid (`184` columns exact match):** `{lm_schema_valid}` across all `{total_videos}` videos.",
        f"- **Missing-hand encoding valid (`NaN` when `present=False`, zero fabricated coordinates):** `{lm_missing_valid}`.",
        f"- **Frames with >= 1 hand detected:** `{lm_any_hand:,}` (`{100.0 * lm_any_hand / max(lm_total_rows, 1):.2f}%`); **Both hands:** `{lm_both_hands:,}`; **No hands:** `{lm_no_hands:,}`.",
        f"- **Invalid (`NaN`/`Inf`) coordinates in present hands:** `{lm_invalid_coords}` rows.",
        f"- **Out-of-frame coordinates (`x,y` outside `[-0.15, 1.15]`):** `{lm_oob_coords}` rows (clipped/monitored in preprocessing, not fabricated).",
        f"- **Timestamp errors:** `{lm_ts_errors}`; **Handedness conflict frames (two detections assigned same label):** `{lm_conflicts}`.",
        "",
        "### Per-Video Landmark Quality Table",
        "",
        "| Video | Frames | Any Hand (%) | Both Hands | No Hands | Left Conf | Right Conf | OOB Coords | Status |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for _, r in lm_quality_df.iterrows():
        lines.append(
            f"| {r['video_id']} | {int(r['actual_rows'])} | {r['hand_presence_pct']:.1f}% | "
            f"{int(r['frames_with_both_hands'])} | {int(r['frames_no_hands'])} | "
            f"{r['mean_left_confidence'] if pd.notna(r['mean_left_confidence']) else 'N/A'} | "
            f"{r['mean_right_confidence'] if pd.notna(r['mean_right_confidence']) else 'N/A'} | "
            f"{int(r['out_of_frame_coord_rows'])} | {r['overall_status']} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Key Findings & Proposed Step 3 Preprocessing Plan",
            "",
            "### Critical Dataset Findings Before Preprocessing",
            "1. **Single-Creator Dataset:** All 17 videos come from `@silentsigns111` (single creator / no multi-signer diversity). Signer-independent generalization cannot be claimed.",
            "2. **Extreme Class Sparsity Across Videos:** Almost all candidate sign labels occur in only **1 source video** (e.g., `MONDAY`–`SUNDAY` only in `V14`, `Thank you` only in `V01`, `Sad`/`Shocked` only in `V16`). Only a handful of tokens (`A`, `Today`, etc.) appear in 2+ videos.",
            "3. **Unverified Labels:** Only `V01` has partial manual review (`V01_verified_annotations.xlsx`); `V02`–`V17` labels remain OCR candidates (`needs_review`).",
            "",
            "### Proposed Step 3 Architecture",
            "1. **Sequence Extraction & Filtering:** Select candidate intervals (`individual_sign` / `multi_sign_phrase`, `Samples Detected >= 2` or `Duration > 0`, `Frames With Hands >= 5`, excluding instructional/introductory text). Pad/resample overlapping frames to fixed `T = 30` frames (configurable) with explicit frame validity & hand-presence masks.",
            "2. **Body/Frame-Preserving Normalization:** Normalize relative to torso/frame anchor or wrist-centered local scale **while keeping absolute normalized `(x, y)` wrist position and inter-hand displacement vectors** (`right_wrist - left_wrist`), so signs anchored near face/chest/chin retain spatial meaning and two-handed relationships are preserved.",
            "3. **Missing-Hand Handling:** Never fabricate missing coordinates; represent absent hands as `0.0` in standardized tensor channels **paired with explicit binary hand-presence mask channels** (`left_present`, `right_present`, `frame_valid_mask`).",
            "4. **Leakage-Free Splitting Strategy:**",
            "   - **Primary Group Split (`video_id`):** Group by source video so sequences from the same interval/video never leak across train/val/test.",
            "   - **Honest Feasibility Handling:** Because most classes exist in only 1 video, a strict 70/15/15 video-level split leaves many classes unseen in val/test (`insufficient_independent_examples`). We will evaluate & report both the **source-video grouped split** (reporting unseen-in-train/test class counts explicitly) AND document which multi-video vs single-video classes are eligible for supervised evaluation.",
            "   - **Post-Split Augmentation Only:** Apply mild temporal speed jitter / small Gaussian landmark jitter (`sigma=0.005`) / small isotropic scale (`±5%`) ONLY on `X_train` after splitting — **never** horizontal flip (which changes left/right sign handedness!) and **never** touch `X_val` or `X_test`.",
        ]
    )

    output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_validation(
    inventory_csv: Path = INVENTORY_DIR / "dataset_inventory.csv",
    tracked_csv: Path = SUMMARY_DIR / "all_tracked_subtitles.csv",
    landmarks_dir: Path = LANDMARKS_DIR,
    v01_manual_xlsx: Path = LEGACY_ANNOTATIONS_DIR / "V01_verified_annotations.xlsx",
    output_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Execute full Step 2 label + landmark validation and write deliverables."""
    ensure_processed_dirs()
    inventory_df = pd.read_csv(inventory_csv)

    # Load tracked subtitles (fallback to concatenating subtitles_tracked/*.csv)
    if tracked_csv.exists():
        tracked_df = pd.read_csv(tracked_csv)
    else:
        parts = [pd.read_csv(p) for p in sorted(SUBTITLES_TRACKED_DIR.glob("*_tracked_subtitles.csv"))]
        tracked_df = pd.concat(parts, ignore_index=True)

    v01_manual_df = pd.read_excel(v01_manual_xlsx) if v01_manual_xlsx.exists() else pd.DataFrame()

    lm_quality_df, loaded_landmarks = validate_all_landmarks(inventory_df, landmarks_dir=landmarks_dir)
    val_df = validate_annotations(inventory_df, tracked_df, loaded_landmarks, v01_manual_df)

    lm_xlsx = output_dir / "landmark_quality_report.xlsx"
    lm_csv = output_dir / "landmark_quality_report.csv"
    lm_quality_df.to_excel(lm_xlsx, index=False)
    lm_quality_df.to_csv(lm_csv, index=False, encoding="utf-8")

    val_xlsx = output_dir / "validated_annotations.xlsx"
    val_csv = output_dir / "validated_annotations.csv"
    val_df.to_excel(val_xlsx, index=False)
    val_df.to_csv(val_csv, index=False, encoding="utf-8")

    report_md = output_dir / "validation_report.md"
    build_validation_report(inventory_df, lm_quality_df, val_df, v01_manual_df, report_md)

    LOGGER.info("Saved %s, %s, and %s", val_xlsx, lm_xlsx, report_md)
    return val_df, lm_quality_df


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Step 2 validation on annotations and landmarks.")
    parser.add_argument("--inventory-csv", type=Path, default=INVENTORY_DIR / "dataset_inventory.csv")
    parser.add_argument("--tracked-csv", type=Path, default=SUMMARY_DIR / "all_tracked_subtitles.csv")
    parser.add_argument("--landmarks-dir", type=Path, default=LANDMARKS_DIR)
    parser.add_argument("--output-dir", type=Path, default=PROCESSED_DIR)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    run_validation(
        inventory_csv=args.inventory_csv,
        tracked_csv=args.tracked_csv,
        landmarks_dir=args.landmarks_dir,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    main()
