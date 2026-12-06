"""Prepare leakage-free Colab training tensors strictly from human-approved annotations.

This script enforces the Sign X human-verification gate:
1. Only rows with explicit human approval (`Approval status == "Approved"`,
   `Gesture visually confirmed? == "Yes"`, `Correct ISL meaning? == "Yes"`,
   and a non-empty, non-placeholder `Final verified label`) are admitted.
2. OCR candidate labels are NEVER used as training targets.
3. Proposed boundary trims are NEVER silently auto-applied without explicit
   human confirmation (`Use Proposed Boundaries? == "Yes"` or explicit
   `Confirmed Start Time (sec)` / `Confirmed End Time (sec)`).
4. Train/Val/Test splits are grouped strictly by `video_id` BEFORE any
   training-only augmentation.
5. Exports `(N, T, 140)` tensors, `(N, T, 139)` unmasked-length tensors,
   exact sequence `lengths_*.npy`, and boolean `masks_*.npy`, plus class weights
   and single-signer warnings in metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from config import INVENTORY_DIR, LANDMARKS_DIR, PROCESSED_DIR
from preprocess_dataset import (
    DEFAULT_SEED,
    DEFAULT_SEQ_LEN,
    NUM_FEATURES_PER_FRAME,
    augment_training_sequence,
    build_frame_features,
    resample_or_pad_sequence,
)


LOGGER = logging.getLogger("signx.prepare_approved_dataset")

DEFAULT_APPROVED_FILE = (
    PROCESSED_DIR / "human_review_v2" / "approved_annotations_template.csv"
)
DEFAULT_OUT_DIR = PROCESSED_DIR / "colab_ready_approved"

PLACEHOLDER_VALUES = {
    "",
    "nan",
    "none",
    "null",
    "tbd",
    "pending",
    "pending human confirmation",
    "uncertain",
    "n/a",
    "na",
}

NOMASK_FEATURE_INDICES = list(range(136)) + [137, 138, 139]


def _clean_str(value: Any) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    s = str(value).strip()
    return "" if s.lower() == "nan" else s


def _parse_optional_float(value: Any) -> float | None:
    s = _clean_str(value)
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return None if np.isnan(v) else float(v)


def load_annotations_table(approved_file: Path, sheet_name: str = "U_and_Y_Intervals") -> pd.DataFrame:
    """Load an approved-annotations CSV or Excel workbook."""
    if not approved_file.exists():
        raise FileNotFoundError(f"Approved annotations file not found: {approved_file}")

    suffix = approved_file.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        xl = pd.ExcelFile(approved_file)
        target_sheet = sheet_name if sheet_name in xl.sheet_names else xl.sheet_names[0]
        return pd.read_excel(approved_file, sheet_name=target_sheet)
    if suffix == ".csv":
        return pd.read_csv(approved_file)
    raise ValueError(f"Unsupported annotation file extension: {approved_file.suffix}")


def _load_video_durations(inventory_csv: Path | None) -> dict[str, float]:
    if inventory_csv is None or not inventory_csv.exists():
        return {}
    inv = pd.read_csv(inventory_csv)
    if "video_id" not in inv.columns or "duration_sec" not in inv.columns:
        return {}
    return {
        str(row["video_id"]).strip(): float(row["duration_sec"])
        for _, row in inv.iterrows()
        if pd.notna(row["video_id"]) and pd.notna(row["duration_sec"])
    }


def _find_landmark_parquet(landmarks_dir: Path, video_id: str) -> Path:
    matches = sorted(landmarks_dir.glob(f"{video_id}_*hand_landmarks.parquet"))
    if not matches:
        matches = sorted(landmarks_dir.glob(f"{video_id}*.parquet"))
    if not matches:
        raise FileNotFoundError(
            f"No landmark parquet file found for {video_id} in {landmarks_dir}"
        )
    return matches[0]


def resolve_row_boundaries(row: pd.Series) -> tuple[float, float, str, str | None]:
    """Resolve and validate timestamps without ever auto-applying unconfirmed trims.

    Returns (start_sec, end_sec, boundary_source, rejection_reason).
    """
    orig_start = _parse_optional_float(
        row.get("Original Start Time (Preserved)", row.get("Start Time (sec)"))
    )
    orig_end = _parse_optional_float(
        row.get("Original End Time (Preserved)", row.get("End Time (sec)"))
    )
    prop_start = _parse_optional_float(row.get("Proposed Start Time (sec)"))
    prop_end = _parse_optional_float(row.get("Proposed End Time (sec)"))
    conf_start = _parse_optional_float(row.get("Confirmed Start Time (sec)"))
    conf_end = _parse_optional_float(row.get("Confirmed End Time (sec)"))

    use_proposed = _clean_str(row.get("Use Proposed Boundaries?")).lower()
    proposed_action = _clean_str(row.get("Proposed Boundary Action")).lower()

    if (conf_start is None) != (conf_end is None):
        return 0.0, 0.0, "invalid", "Partial Confirmed Start/End Time supplied"
    if conf_start is not None and conf_end is not None:
        return conf_start, conf_end, "human_confirmed_custom", None

    if use_proposed == "yes":
        if prop_start is None or prop_end is None:
            return (
                0.0,
                0.0,
                "invalid",
                "Use Proposed Boundaries?='Yes' but Proposed Start/End Time missing",
            )
        return prop_start, prop_end, "human_confirmed_proposed", None

    if use_proposed == "no":
        if orig_start is None or orig_end is None:
            return 0.0, 0.0, "invalid", "Original Start/End Time missing"
        return orig_start, orig_end, "human_confirmed_original", None

    # Require explicit decision whenever a boundary trim or rejection differs from original
    differs_from_orig = (
        prop_start is not None
        and prop_end is not None
        and (
            orig_start is None
            or orig_end is None
            or abs(prop_start - orig_start) > 1e-4
            or abs(prop_end - orig_end) > 1e-4
        )
    )
    if proposed_action in {"trim needed", "rejected"} or differs_from_orig:
        return (
            0.0,
            0.0,
            "unconfirmed_boundary",
            (
                f"Proposed boundary action ({proposed_action or 'trim'}) requires explicit "
                "Use Proposed Boundaries? ('Yes'/'No') or Confirmed Start/End Time (sec)"
            ),
        )

    if orig_start is None or orig_end is None:
        return 0.0, 0.0, "invalid", "Missing Start/End Time (sec)"
    return orig_start, orig_end, "original_clean", None


def filter_approved_rows(
    df: pd.DataFrame,
    video_durations: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Strictly separate human-approved rows from excluded/unverified rows."""
    if "Sample ID" in df.columns:
        non_empty_ids = [
            _clean_str(v) for v in df["Sample ID"].tolist() if _clean_str(v)
        ]
        if len(non_empty_ids) != len(set(non_empty_ids)):
            dupes = sorted(
                {sid for sid in non_empty_ids if non_empty_ids.count(sid) > 1}
            )
            raise ValueError(f"Duplicate Sample ID values detected: {dupes}")

    approved_records: list[dict[str, Any]] = []
    excluded_records: list[dict[str, Any]] = []
    durations = video_durations or {}

    for idx, row in df.iterrows():
        sample_id = _clean_str(row.get("Sample ID")) or f"ROW_{idx}"
        video_id = _clean_str(row.get("Video ID"))
        approval = _clean_str(row.get("Approval status"))
        visually_confirmed = _clean_str(row.get("Gesture visually confirmed?"))
        correct_isl = _clean_str(row.get("Correct ISL meaning?"))
        final_label = _clean_str(row.get("Final verified label"))

        reasons: list[str] = []
        if approval.lower() != "approved":
            reasons.append(f"Approval status='{approval or 'BLANK'}' (must be 'Approved')")
        if visually_confirmed.lower() != "yes":
            reasons.append(
                f"Gesture visually confirmed?='{visually_confirmed or 'BLANK'}' (must be 'Yes')"
            )
        if correct_isl.lower() != "yes":
            reasons.append(
                f"Correct ISL meaning?='{correct_isl or 'BLANK'}' (must be 'Yes')"
            )
        if final_label.lower() in PLACEHOLDER_VALUES:
            reasons.append("Final verified label is blank or placeholder")
        if not video_id:
            reasons.append("Video ID missing")

        start_s, end_s, boundary_src, boundary_err = resolve_row_boundaries(row)
        if boundary_err is not None:
            reasons.append(boundary_err)
        else:
            if not (0.0 <= start_s < end_s):
                reasons.append(f"Invalid timestamp bounds: start={start_s}, end={end_s}")
            elif video_id in durations and end_s > durations[video_id] + 1e-6:
                reasons.append(
                    f"end_sec={end_s:.3f} exceeds video duration={durations[video_id]:.3f}"
                )

        if reasons:
            excluded_records.append(
                {
                    "sample_id": sample_id,
                    "video_id": video_id,
                    "approval_status": approval or "BLANK",
                    "final_verified_label": final_label,
                    "exclusion_reason": "; ".join(reasons),
                }
            )
            continue

        signer_val = _clean_str(row.get("Signer ID")) or "@silentsigns111"
        approved_records.append(
            {
                "sample_id": sample_id,
                "video_id": video_id,
                "track_id": row.get("Track ID"),
                "signer_id": signer_val,
                "final_verified_label": final_label,
                "candidate_label_unverified": _clean_str(
                    row.get("Candidate Label (Unverified)")
                ),
                "start_sec": round(float(start_s), 3),
                "end_sec": round(float(end_s), 3),
                "duration_sec": round(float(end_s - start_s), 3),
                "boundary_source": boundary_src,
                "reviewer_notes": _clean_str(row.get("Reviewer notes")),
            }
        )

    return pd.DataFrame(approved_records), pd.DataFrame(excluded_records)


def choose_approved_video_split(
    samples_df: pd.DataFrame,
) -> tuple[dict[str, set[str]], list[str]]:
    """Find a leakage-free video_id split for Train/Val/Test before augmentation."""
    warnings: list[str] = []
    videos = sorted(samples_df["video_id"].unique().tolist())
    labels = sorted(samples_df["final_verified_label"].unique().tolist())
    n_total = len(samples_df)

    if len(videos) < 3:
        raise ValueError(
            f"Cannot form non-overlapping Train/Val/Test video splits with only "
            f"{len(videos)} distinct source video(s): {videos}. Need >= 3 distinct videos."
        )

    # First pass: seek a split where Train covers all classes and Val/Test have 0 unseen classes
    best_zero_unseen: dict[str, set[str]] | None = None
    best_zero_score = -1e9
    all_lbl_set = set(labels)

    for nv in range(1, len(videos) - 1):
        for nt in range(1, len(videos) - nv):
            for val_c in itertools.combinations(videos, nv):
                vs = set(val_c)
                rem = [v for v in videos if v not in vs]
                for test_c in itertools.combinations(rem, nt):
                    ts = set(test_c)
                    trs = set(videos) - vs - ts
                    tr_lbl = set(
                        samples_df.loc[samples_df["video_id"].isin(trs), "final_verified_label"]
                    )
                    if tr_lbl != all_lbl_set:
                        continue
                    va_lbl = set(
                        samples_df.loc[samples_df["video_id"].isin(vs), "final_verified_label"]
                    )
                    te_lbl = set(
                        samples_df.loc[samples_df["video_id"].isin(ts), "final_verified_label"]
                    )
                    if not (va_lbl.issubset(tr_lbl) and te_lbl.issubset(tr_lbl)):
                        continue

                    n_tr = int(samples_df["video_id"].isin(trs).sum())
                    n_va = int(samples_df["video_id"].isin(vs).sum())
                    n_te = int(samples_df["video_id"].isin(ts).sum())
                    ratio_err = (
                        abs(n_tr / n_total - 0.65)
                        + abs(n_va / n_total - 0.175)
                        + abs(n_te / n_total - 0.175)
                    )
                    score = (
                        2.0 * len(va_lbl & te_lbl)
                        + len(va_lbl)
                        + len(te_lbl)
                        - 5.0 * ratio_err
                    )
                    if score > best_zero_score:
                        best_zero_score = score
                        best_zero_unseen = {"train": trs, "val": vs, "test": ts}

    if best_zero_unseen is not None:
        return best_zero_unseen, warnings

    # Fallback: preserve strict video disjointness while maximizing train class coverage
    warnings.append(
        "No video-grouped split achieves 0 unseen classes across Val and Test; "
        "using best video-disjoint split with partial class overlap."
    )
    best_fallback: dict[str, set[str]] | None = None
    best_fb_score = -1e9
    for nv in range(1, len(videos) - 1):
        for nt in range(1, len(videos) - nv):
            for val_c in itertools.combinations(videos, nv):
                vs = set(val_c)
                rem = [v for v in videos if v not in vs]
                for test_c in itertools.combinations(rem, nt):
                    ts = set(test_c)
                    trs = set(videos) - vs - ts
                    tr_lbl = set(
                        samples_df.loc[samples_df["video_id"].isin(trs), "final_verified_label"]
                    )
                    va_lbl = set(
                        samples_df.loc[samples_df["video_id"].isin(vs), "final_verified_label"]
                    )
                    te_lbl = set(
                        samples_df.loc[samples_df["video_id"].isin(ts), "final_verified_label"]
                    )
                    unseen_count = len(va_lbl - tr_lbl) + len(te_lbl - tr_lbl)
                    score = 10.0 * len(tr_lbl) - 20.0 * unseen_count + len(va_lbl & tr_lbl) + len(te_lbl & tr_lbl)
                    if score > best_fb_score:
                        best_fb_score = score
                        best_fallback = {"train": trs, "val": vs, "test": ts}

    assert best_fallback is not None
    return best_fallback, warnings


def _compute_valid_length(seq: np.ndarray) -> int:
    """Compute non-padded temporal length in frames (at least 1)."""
    active = np.any(seq != 0.0, axis=1)
    idx = np.where(active)[0]
    return int(idx[-1] + 1) if len(idx) > 0 else 1


def prepare_approved_dataset(
    approved_file: Path = DEFAULT_APPROVED_FILE,
    landmarks_dir: Path = LANDMARKS_DIR,
    inventory_csv: Path | None = INVENTORY_DIR / "dataset_inventory.csv",
    out_dir: Path = DEFAULT_OUT_DIR,
    sheet_name: str = "U_and_Y_Intervals",
    seq_len: int = DEFAULT_SEQ_LEN,
    train_aug_copies: int = 4,
    min_hand_frames: int = 5,
    seed: int = DEFAULT_SEED,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate approved annotations and export leakage-free Colab-ready arrays."""
    raw_df = load_annotations_table(approved_file, sheet_name=sheet_name)
    durations = _load_video_durations(inventory_csv)
    approved_df, excluded_df = filter_approved_rows(raw_df, video_durations=durations)

    if len(approved_df) == 0:
        LOGGER.warning(
            "Human verification gate blocked export: 0 approved rows out of %d total rows.",
            len(raw_df),
        )
        return {
            "status": "blocked_no_approved_samples",
            "total_input_rows": int(len(raw_df)),
            "approved_count": 0,
            "excluded_count": int(len(excluded_df)),
            "excluded_samples": excluded_df.to_dict(orient="records"),
            "dry_run": dry_run,
            "out_dir": str(out_dir),
        }

    # Extract 3D palm-normalized landmark sequences
    parquet_cache: dict[str, pd.DataFrame] = {}
    base_sequences: list[np.ndarray] = []
    base_lengths: list[int] = []
    base_masks: list[np.ndarray] = []
    kept_rows: list[dict[str, Any]] = []
    extraction_excluded: list[dict[str, Any]] = []

    for _, row in approved_df.iterrows():
        vid = str(row["video_id"])
        if vid not in parquet_cache:
            pq_path = _find_landmark_parquet(landmarks_dir, vid)
            parquet_cache[vid] = pd.read_parquet(pq_path)
        lm_df = parquet_cache[vid]

        sub_lm = lm_df[
            (lm_df["timestamp_sec"] >= float(row["start_sec"]) - 1e-6)
            & (lm_df["timestamp_sec"] <= float(row["end_sec"]) + 1e-6)
        ].sort_values("frame_index")

        if len(sub_lm) == 0:
            extraction_excluded.append(
                {
                    "sample_id": row["sample_id"],
                    "video_id": vid,
                    "approval_status": "Approved",
                    "final_verified_label": row["final_verified_label"],
                    "exclusion_reason": "0 landmark frames in approved timestamp window",
                }
            )
            continue

        feats = build_frame_features(sub_lm, palm_scale_mode="3d")
        hand_frames = int((feats[:, 136] > 0.5).sum())
        if hand_frames < min_hand_frames:
            extraction_excluded.append(
                {
                    "sample_id": row["sample_id"],
                    "video_id": vid,
                    "approval_status": "Approved",
                    "final_verified_label": row["final_verified_label"],
                    "exclusion_reason": (
                        f"Only {hand_frames} frames with hands (< min_hand_frames={min_hand_frames})"
                    ),
                }
            )
            continue

        valid_len = min(len(feats), seq_len)
        seq = resample_or_pad_sequence(feats, seq_len=seq_len)
        mask = np.arange(seq_len) < valid_len

        base_sequences.append(seq.astype(np.float32))
        base_lengths.append(int(valid_len))
        base_masks.append(mask.astype(bool))

        rec = dict(row.to_dict())
        rec["raw_frames"] = int(len(feats))
        rec["frames_with_hands"] = hand_frames
        rec["sequence_valid_length"] = int(valid_len)
        rec["is_augmented"] = False
        rec["source_sample_id"] = row["sample_id"]
        kept_rows.append(rec)

    if len(kept_rows) == 0:
        all_excl = excluded_df.to_dict(orient="records") + extraction_excluded
        return {
            "status": "blocked_no_usable_sequences",
            "total_input_rows": int(len(raw_df)),
            "approved_count": 0,
            "excluded_count": len(all_excl),
            "excluded_samples": all_excl,
            "dry_run": dry_run,
            "out_dir": str(out_dir),
        }

    samples_df = pd.DataFrame(kept_rows)
    base_X = np.stack(base_sequences, axis=0).astype(np.float32)
    base_lengths_arr = np.array(base_lengths, dtype=np.int64)
    base_masks_arr = np.stack(base_masks, axis=0).astype(bool)

    unique_labels = sorted(samples_df["final_verified_label"].unique().tolist())
    label_to_idx = {lbl: i for i, lbl in enumerate(unique_labels)}
    idx_to_label = {str(i): lbl for i, lbl in enumerate(unique_labels)}
    samples_df["class_index"] = samples_df["final_verified_label"].map(label_to_idx)

    vid_splits, split_warnings = choose_approved_video_split(samples_df)
    vid_to_split = {
        vid: split_name for split_name, vid_set in vid_splits.items() for vid in vid_set
    }
    samples_df["split"] = samples_df["video_id"].map(vid_to_split)

    # Sanity check: 0 video overlap across splits
    tr_vids = set(samples_df.loc[samples_df["split"] == "train", "video_id"])
    va_vids = set(samples_df.loc[samples_df["split"] == "val", "video_id"])
    te_vids = set(samples_df.loc[samples_df["split"] == "test", "video_id"])
    assert not (tr_vids & va_vids), "Video leakage between train and val!"
    assert not (tr_vids & te_vids), "Video leakage between train and test!"
    assert not (va_vids & te_vids), "Video leakage between val and test!"

    tr_mask = (samples_df["split"] == "train").to_numpy()
    va_mask = (samples_df["split"] == "val").to_numpy()
    te_mask = (samples_df["split"] == "test").to_numpy()

    X_train_base = base_X[tr_mask]
    y_train_base = samples_df.loc[tr_mask, "class_index"].to_numpy(dtype=np.int64)
    len_train_base = base_lengths_arr[tr_mask]
    mask_train_base = base_masks_arr[tr_mask]

    X_val = base_X[va_mask]
    y_val = samples_df.loc[va_mask, "class_index"].to_numpy(dtype=np.int64)
    lengths_val = base_lengths_arr[va_mask]
    masks_val = base_masks_arr[va_mask]

    X_test = base_X[te_mask]
    y_test = samples_df.loc[te_mask, "class_index"].to_numpy(dtype=np.int64)
    lengths_test = base_lengths_arr[te_mask]
    masks_test = base_masks_arr[te_mask]

    # Augmentation strictly AFTER video split and strictly on training set
    rng = np.random.default_rng(seed)
    train_aug_X = [X_train_base]
    train_aug_y = [y_train_base]
    train_aug_len = [len_train_base]
    train_aug_mask = [mask_train_base]
    manifest_rows = samples_df.to_dict(orient="records")
    tr_base_df = samples_df[tr_mask].reset_index(drop=True)

    for copy_idx in range(1, train_aug_copies + 1):
        aug_seqs = [augment_training_sequence(seq, rng) for seq in X_train_base]
        aug_batch = np.stack(aug_seqs, axis=0).astype(np.float32)
        aug_lens = np.array([_compute_valid_length(s) for s in aug_batch], dtype=np.int64)
        aug_masks = np.array(
            [np.arange(seq_len) < l for l in aug_lens], dtype=bool
        )
        train_aug_X.append(aug_batch)
        train_aug_y.append(y_train_base)
        train_aug_len.append(aug_lens)
        train_aug_mask.append(aug_masks)

        for row_i, (_, trow) in enumerate(tr_base_df.iterrows()):
            aug_rec = dict(trow.to_dict())
            aug_rec["sample_id"] = f"{trow['sample_id']}_aug{copy_idx}"
            aug_rec["is_augmented"] = True
            aug_rec["sequence_valid_length"] = int(aug_lens[row_i])
            manifest_rows.append(aug_rec)

    X_train = np.concatenate(train_aug_X, axis=0).astype(np.float32)
    y_train = np.concatenate(train_aug_y, axis=0).astype(np.int64)
    lengths_train = np.concatenate(train_aug_len, axis=0).astype(np.int64)
    masks_train = np.concatenate(train_aug_mask, axis=0).astype(bool)

    # Inverse-frequency class weights from unaugmented train counts
    class_counts = {
        idx_to_label[str(i)]: int((y_train_base == i).sum())
        for i in range(len(unique_labels))
    }
    n_tr_base = max(1, len(y_train_base))
    class_weights = {
        idx_to_label[str(i)]: round(
            n_tr_base / (len(unique_labels) * max(1, class_counts[idx_to_label[str(i)]])),
            6,
        )
        for i in range(len(unique_labels))
    }

    summary = {
        "status": "ready" if not dry_run else "dry_run_ready",
        "dry_run": dry_run,
        "out_dir": str(out_dir),
        "total_input_rows": int(len(raw_df)),
        "approved_count": int(len(kept_rows)),
        "excluded_count": int(len(excluded_df) + len(extraction_excluded)),
        "excluded_samples": excluded_df.to_dict(orient="records") + extraction_excluded,
        "num_classes": len(unique_labels),
        "classes": unique_labels,
        "base_counts": {
            "train": int(tr_mask.sum()),
            "val": int(va_mask.sum()),
            "test": int(te_mask.sum()),
        },
        "exported_shapes": {
            "X_train": list(X_train.shape),
            "X_val": list(X_val.shape),
            "X_test": list(X_test.shape),
            "X_train_nomask": [int(X_train.shape[0]), seq_len, len(NOMASK_FEATURE_INDICES)],
            "lengths_train": list(lengths_train.shape),
            "masks_train": list(masks_train.shape),
        },
        "source_videos_per_split": {k: sorted(list(v)) for k, v in vid_splits.items()},
        "train_class_counts_base": class_counts,
        "inverse_frequency_class_weights": class_weights,
        "warnings": split_warnings
        + [
            "Single-creator dataset (@silentsigns111): signer-independent generalization is NOT tested."
        ],
    }

    if dry_run:
        return summary

    out_dir.mkdir(parents=True, exist_ok=True)
    # 140-D full tensors + 139-D nomask tensors + sequence length & boolean padding masks
    np.save(out_dir / "X_train.npy", X_train)
    np.save(out_dir / "X_val.npy", X_val)
    np.save(out_dir / "X_test.npy", X_test)
    np.save(out_dir / "X_train_nomask.npy", X_train[:, :, NOMASK_FEATURE_INDICES])
    np.save(out_dir / "X_val_nomask.npy", X_val[:, :, NOMASK_FEATURE_INDICES])
    np.save(out_dir / "X_test_nomask.npy", X_test[:, :, NOMASK_FEATURE_INDICES])
    np.save(out_dir / "y_train.npy", y_train)
    np.save(out_dir / "y_val.npy", y_val)
    np.save(out_dir / "y_test.npy", y_test)
    np.save(out_dir / "lengths_train.npy", lengths_train)
    np.save(out_dir / "lengths_val.npy", lengths_val)
    np.save(out_dir / "lengths_test.npy", lengths_test)
    np.save(out_dir / "masks_train.npy", masks_train)
    np.save(out_dir / "masks_val.npy", masks_val)
    np.save(out_dir / "masks_test.npy", masks_test)

    class_mapping = {
        "num_classes": len(unique_labels),
        "label_to_index": label_to_idx,
        "index_to_label": idx_to_label,
        "train_class_counts_base": class_counts,
        "inverse_frequency_class_weights": class_weights,
        "class_weights_ordered": [
            class_weights[idx_to_label[str(i)]] for i in range(len(unique_labels))
        ],
    }
    (out_dir / "class_mapping.json").write_text(
        json.dumps(class_mapping, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    approved_file_sha256 = hashlib.sha256(approved_file.read_bytes()).hexdigest()
    approved_signature = sorted(
        [
            [
                str(r["sample_id"]),
                str(r["video_id"]),
                str(r["final_verified_label"]),
                round(float(r["start_sec"]), 3),
                round(float(r["end_sec"]), 3),
            ]
            for _, r in samples_df.iterrows()
        ]
    )
    distinct_signers = sorted(samples_df["signer_id"].unique().tolist())

    prep_config = {
        "sequence_length": seq_len,
        "num_features_full": NUM_FEATURES_PER_FRAME,
        "num_features_nomask": len(NOMASK_FEATURE_INDICES),
        "nomask_feature_indices": NOMASK_FEATURE_INDICES,
        "palm_scale_mode": "3d",
        "split_grouping": "video_id",
        "train_augmentation_copies": train_aug_copies,
        "augmentation_applied_to": ["train"],
        "horizontal_flip_applied": False,
        "single_signer": len(distinct_signers) <= 1,
        "distinct_signers": distinct_signers,
        "signer_id": ", ".join(distinct_signers),
        "approved_file_name": approved_file.name,
        "approved_file_sha256": approved_file_sha256,
        "approved_signature": approved_signature,
        "random_seed": seed,
        "source_videos_per_split": summary["source_videos_per_split"],
        "warnings": summary["warnings"],
    }
    (out_dir / "preprocessing_config.json").write_text(
        json.dumps(prep_config, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    manifest_df = pd.DataFrame(manifest_rows)
    manifest_df.to_csv(out_dir / "split_manifest.csv", index=False, encoding="utf-8")
    (out_dir / "approved_dataset_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    report_lines = [
        "# Sign X — Approved Dataset Export Report",
        "",
        f"- **Approved Base Sequences:** `{summary['approved_count']}` across `{len(unique_labels)}` verified class(es)",
        f"- **Excluded Input Rows:** `{summary['excluded_count']}` (unverified, rejected, or unconfirmed boundary)",
        f"- **Train / Val / Test Base Counts:** `{summary['base_counts']['train']}` / `{summary['base_counts']['val']}` / `{summary['base_counts']['test']}`",
        f"- **Source Videos per Split:** Train=`{summary['source_videos_per_split']['train']}`, Val=`{summary['source_videos_per_split']['val']}`, Test=`{summary['source_videos_per_split']['test']}`",
        f"- **Tensors Exported:** `X_*.npy` (`{seq_len}x140`), `X_*_nomask.npy` (`{seq_len}x139`), `lengths_*.npy`, `masks_*.npy`",
        "",
        "## Warnings & Limitations",
    ] + [f"- {w}" for w in summary["warnings"]]
    (out_dir / "approved_dataset_report.md").write_text(
        "\n".join(report_lines) + "\n", encoding="utf-8"
    )

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare leakage-free Colab tensors strictly from human-approved Sign X annotations."
    )
    parser.add_argument("--approved-file", type=Path, default=DEFAULT_APPROVED_FILE)
    parser.add_argument("--sheet-name", type=str, default="U_and_Y_Intervals")
    parser.add_argument("--landmarks-dir", type=Path, default=LANDMARKS_DIR)
    parser.add_argument(
        "--inventory-csv", type=Path, default=INVENTORY_DIR / "dataset_inventory.csv"
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--seq-len", type=int, default=DEFAULT_SEQ_LEN)
    parser.add_argument("--train-aug-copies", type=int, default=4)
    parser.add_argument("--min-hand-frames", type=int, default=5)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    res = prepare_approved_dataset(
        approved_file=args.approved_file,
        landmarks_dir=args.landmarks_dir,
        inventory_csv=args.inventory_csv,
        out_dir=args.out_dir,
        sheet_name=args.sheet_name,
        seq_len=args.seq_len,
        train_aug_copies=args.train_aug_copies,
        min_hand_frames=args.min_hand_frames,
        seed=args.seed,
        dry_run=args.dry_run,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
