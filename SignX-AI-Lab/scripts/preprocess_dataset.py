"""Step 3 Preprocessing & Splitting: build leakage-free temporal hand-landmark sequences."""

import argparse
import itertools
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import LANDMARKS_DIR, PROCESSED_DIR, ensure_processed_dirs


LOGGER = logging.getLogger("signx.preprocess_dataset")

NUM_LANDMARKS = 21
NUM_FEATURES_PER_FRAME = 140  # 6 wrist + 4 inter-hand + 63 left + 63 right + 4 masks

DEFAULT_SEQ_LEN = 30
DEFAULT_SEED = 42


def normalize_label(text: Any) -> str:
    """Normalize whitespace and case without inventing or altering sign meaning."""
    if pd.isna(text):
        return ""
    return " ".join(str(text).strip().lower().split())


def _extract_hand_arrays(sub_df: pd.DataFrame, side: str) -> tuple[np.ndarray, np.ndarray]:
    """Return (present[T], coords[T, 21, 3]) with NaNs preserved where absent."""
    present = sub_df[f"{side}_present"].astype(bool).to_numpy()
    cols = [
        f"{side}_lm{idx:02d}_{axis}"
        for idx in range(NUM_LANDMARKS)
        for axis in ("x", "y", "z")
    ]
    coords = sub_df[cols].to_numpy(dtype=np.float32).reshape(len(sub_df), NUM_LANDMARKS, 3)
    return present, coords


def build_frame_features(
    sub_df: pd.DataFrame,
    palm_scale_mode: str = "3d",
    min_palm_scale: float = 0.02,
) -> np.ndarray:
    """Convert raw MediaPipe landmark rows into spatial-preserving [N, 140] features.

    Feature layout per frame (140 dims):
      [0:3]     left wrist (x, y, z) in frame-normalized space (0 if absent)
      [3:6]     right wrist (x, y, z) in frame-normalized space (0 if absent)
      [6:10]    inter-hand displacement (rw - lw xyz) and Euclidean distance (0 if <2 hands)
      [10:73]   left palm-normalized 21x3 landmarks ((lm - lw) / 3d_palm_scale; 0 if absent)
      [73:136]  right palm-normalized 21x3 landmarks ((lm - rw) / 3d_palm_scale; 0 if absent)
      [136:140] masks: [frame_valid, left_present, right_present, both_present]

    Uses per-frame full 3D wrist-to-middle-MCP distance (with min_palm_scale=0.02 floor)
    so Z-foreshortening when hands point toward the camera does not explode X/Y/Z offsets.
    """
    n_frames = len(sub_df)
    feats = np.zeros((n_frames, NUM_FEATURES_PER_FRAME), dtype=np.float32)
    if n_frames == 0:
        return feats

    l_pres, l_xyz = _extract_hand_arrays(sub_df, "left")
    r_pres, r_xyz = _extract_hand_arrays(sub_df, "right")
    both_pres = l_pres & r_pres

    feats[:, 136] = 1.0  # frame_valid_mask
    feats[:, 137] = l_pres.astype(np.float32)
    feats[:, 138] = r_pres.astype(np.float32)
    feats[:, 139] = both_pres.astype(np.float32)

    if l_pres.any():
        l_wrist = l_xyz[l_pres, 0, :]  # [Nl, 3]
        l_mid_mcp = l_xyz[l_pres, 9, :]
        if palm_scale_mode == "legacy_2d":
            l_scale = np.linalg.norm(l_mid_mcp[:, :2] - l_wrist[:, :2], axis=1, keepdims=True)
            l_scale = np.maximum(l_scale, 1e-4)[..., np.newaxis]
        else:
            l_scale = np.linalg.norm(l_mid_mcp - l_wrist, axis=1, keepdims=True)
            l_scale = np.maximum(l_scale, min_palm_scale)[..., np.newaxis]
        l_rel = (l_xyz[l_pres] - l_wrist[:, np.newaxis, :]) / l_scale
        feats[l_pres, 0:3] = l_wrist
        feats[l_pres, 10:73] = l_rel.reshape(-1, NUM_LANDMARKS * 3)

    if r_pres.any():
        r_wrist = r_xyz[r_pres, 0, :]  # [Nr, 3]
        r_mid_mcp = r_xyz[r_pres, 9, :]
        if palm_scale_mode == "legacy_2d":
            r_scale = np.linalg.norm(r_mid_mcp[:, :2] - r_wrist[:, :2], axis=1, keepdims=True)
            r_scale = np.maximum(r_scale, 1e-4)[..., np.newaxis]
        else:
            r_scale = np.linalg.norm(r_mid_mcp - r_wrist, axis=1, keepdims=True)
            r_scale = np.maximum(r_scale, min_palm_scale)[..., np.newaxis]
        r_rel = (r_xyz[r_pres] - r_wrist[:, np.newaxis, :]) / r_scale
        feats[r_pres, 3:6] = r_wrist
        feats[r_pres, 73:136] = r_rel.reshape(-1, NUM_LANDMARKS * 3)

    if both_pres.any():
        disp = feats[both_pres, 3:6] - feats[both_pres, 0:3]
        dist = np.linalg.norm(disp, axis=1, keepdims=True)
        feats[both_pres, 6:9] = disp
        feats[both_pres, 9:10] = dist

    return feats


def resample_or_pad_sequence(features: np.ndarray, seq_len: int) -> np.ndarray:
    """Resample (>= seq_len) or right-pad (< seq_len) to fixed [seq_len, F]."""
    n_frames, n_feat = features.shape
    out = np.zeros((seq_len, n_feat), dtype=np.float32)
    if n_frames == 0:
        return out

    if n_frames >= seq_len:
        indices = np.round(np.linspace(0, n_frames - 1, seq_len)).astype(int)
        out[:] = features[indices]
    else:
        out[:n_frames] = features
        # Remaining rows stay 0.0 with frame_valid_mask (col 136) == 0.0
    return out


def augment_training_sequence(
    seq: np.ndarray,
    rng: np.random.Generator,
    coord_jitter_std: float = 0.005,
    scale_range: tuple[float, float] = (0.95, 1.05),
    shift_std: float = 0.015,
    rotation_max_deg: float = 6.0,
    frame_drop_prob: float = 0.05,
) -> np.ndarray:
    """Apply label-preserving augmentation ONLY to a single training sequence.

    Includes temporal speed jitter, mild frame dropping (for clips >= 10 frames),
    small 2D wrist-centered camera tilt/rotation, isotropic scale, small translation,
    and Gaussian coordinate noise. Never applies horizontal mirroring (which swaps
    left/right sign handedness). Preserves exact 0.0 values on padded frames and
    absent hands, and pins wrist-relative origin landmarks [10:13] and [73:76] to 0.0.
    """
    aug = seq.copy()
    valid_mask = aug[:, 136] > 0.5
    if not valid_mask.any():
        return aug

    # 1. Mild temporal speed jitter + occasional single-frame drop on long valid clips
    valid_idx = np.where(valid_mask)[0]
    if len(valid_idx) >= 6:
        n_v = len(valid_idx)
        warp = np.linspace(0, n_v - 1, n_v) + rng.normal(0.0, 0.35, size=n_v)
        warp = np.clip(np.round(np.sort(warp)).astype(int), 0, n_v - 1)
        aug[valid_idx] = aug[valid_idx[warp]]

    if len(valid_idx) >= 10 and frame_drop_prob > 0.0:
        keep = rng.random(len(valid_idx)) >= frame_drop_prob
        # Ensure at least 6 valid frames remain and start/end stay anchored
        keep[0] = True
        keep[-1] = True
        kept_idx = valid_idx[keep]
        if 6 <= len(kept_idx) < len(valid_idx):
            packed = aug[kept_idx]
            aug[valid_idx] = 0.0
            aug[: len(packed)] = packed

    # Refresh masks after any frame packing
    l_mask = (aug[:, 136] > 0.5) & (aug[:, 137] > 0.5)
    r_mask = (aug[:, 136] > 0.5) & (aug[:, 138] > 0.5)
    b_mask = (aug[:, 136] > 0.5) & (aug[:, 139] > 0.5)

    # 2. Small isotropic scale + small 2D camera-plane rotation + tiny wrist translation + jitter
    scale = float(rng.uniform(*scale_range))
    dx, dy = rng.normal(0.0, shift_std, size=2).astype(np.float32)
    theta = np.deg2rad(float(rng.uniform(-rotation_max_deg, rotation_max_deg)))
    c_rot, s_rot = np.float32(np.cos(theta)), np.float32(np.sin(theta))
    rot_2d = np.array([[c_rot, -s_rot], [s_rot, c_rot]], dtype=np.float32)

    if l_mask.any():
        aug[l_mask, 0] += dx
        aug[l_mask, 1] += dy
        aug[l_mask, 0:3] += rng.normal(0.0, coord_jitter_std, size=(l_mask.sum(), 3)).astype(np.float32)
        l_rel = aug[l_mask, 13:73].reshape(-1, 20, 3) * scale
        l_rel[:, :, :2] = l_rel[:, :, :2] @ rot_2d.T
        aug[l_mask, 10:13] = 0.0
        aug[l_mask, 13:73] = (
            l_rel.reshape(-1, 60)
            + rng.normal(0.0, coord_jitter_std, size=(l_mask.sum(), 60)).astype(np.float32)
        )

    if r_mask.any():
        aug[r_mask, 3] += dx
        aug[r_mask, 4] += dy
        aug[r_mask, 3:6] += rng.normal(0.0, coord_jitter_std, size=(r_mask.sum(), 3)).astype(np.float32)
        r_rel = aug[r_mask, 76:136].reshape(-1, 20, 3) * scale
        r_rel[:, :, :2] = r_rel[:, :, :2] @ rot_2d.T
        aug[r_mask, 73:76] = 0.0
        aug[r_mask, 76:136] = (
            r_rel.reshape(-1, 60)
            + rng.normal(0.0, coord_jitter_std, size=(r_mask.sum(), 60)).astype(np.float32)
        )

    # Recompute inter-hand displacement consistently where both hands present
    aug[:, 6:10] = 0.0
    if b_mask.any():
        disp = aug[b_mask, 3:6] - aug[b_mask, 0:3]
        aug[b_mask, 6:9] = disp
        aug[b_mask, 9:10] = np.linalg.norm(disp, axis=1, keepdims=True)

    return aug


def choose_video_group_split(
    samples_df: pd.DataFrame,
    val_videos_target: int = 3,
    test_videos_target: int = 3,
) -> dict[str, set[str]]:
    """Split strictly by source video_id, maximizing shared class overlap with ~70/15/15 target."""
    videos = sorted(samples_df["video_id"].unique().tolist())
    n_videos = len(videos)
    if n_videos < 3:
        raise ValueError(f"Need at least 3 source videos to split, found {n_videos}")

    vid_labels = {
        v: set(samples_df.loc[samples_df["video_id"] == v, "normalized_label"])
        for v in videos
    }
    vid_counts = samples_df["video_id"].value_counts().to_dict()
    total_samples = len(samples_df)

    val_n = min(val_videos_target, max(1, round(n_videos * 0.15)))
    test_n = min(test_videos_target, max(1, round(n_videos * 0.15)))
    if val_n + test_n >= n_videos:
        val_n = 1
        test_n = 1

    best_score = -1e9
    best_split: dict[str, set[str]] | None = None

    for val_combo in itertools.combinations(videos, val_n):
        val_set = set(val_combo)
        rem = [v for v in videos if v not in val_set]
        for test_combo in itertools.combinations(rem, test_n):
            test_set = set(test_combo)
            train_set = set(videos) - val_set - test_set

            train_lbls = set().union(*(vid_labels[v] for v in train_set))
            val_lbls = set().union(*(vid_labels[v] for v in val_set))
            test_lbls = set().union(*(vid_labels[v] for v in test_set))

            overlap_val = len(train_lbls & val_lbls)
            overlap_test = len(train_lbls & test_lbls)
            overlap_all = len(train_lbls & val_lbls & test_lbls)

            train_ratio = sum(vid_counts[v] for v in train_set) / total_samples
            val_ratio = sum(vid_counts[v] for v in val_set) / total_samples
            test_ratio = sum(vid_counts[v] for v in test_set) / total_samples
            ratio_penalty = (
                abs(train_ratio - 0.70) + abs(val_ratio - 0.15) + abs(test_ratio - 0.15)
            )

            score = (3.0 * overlap_all) + (1.5 * overlap_val) + (1.5 * overlap_test) - (2.0 * ratio_penalty)
            if score > best_score:
                best_score = score
                best_split = {"train": train_set, "val": val_set, "test": test_set}

    assert best_split is not None
    return best_split


def run_preprocessing(
    validated_xlsx: Path = PROCESSED_DIR / "validated_annotations.xlsx",
    landmarks_dir: Path = LANDMARKS_DIR,
    output_dir: Path = PROCESSED_DIR,
    seq_len: int = DEFAULT_SEQ_LEN,
    min_samples_detected: int = 2,
    min_hand_frames: int = 5,
    include_phrases: bool = True,
    train_aug_copies: int = 2,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Build fixed-length sequence tensors, metadata, and preprocessing report."""
    ensure_processed_dirs()
    seq_dir = output_dir / "sequences"
    meta_dir = output_dir / "metadata"
    seq_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    val_df = pd.read_excel(validated_xlsx)
    allowed_cats = {"individual_sign", "multi_sign_phrase"} if include_phrases else {"individual_sign"}

    eligible = val_df[
        val_df["Caption Category"].isin(allowed_cats)
        & (val_df["Manual Training Flag"].astype(str) != "No")
        & (val_df["Samples Detected"] >= min_samples_detected)
        & (val_df["Frames With Hands"] >= min_hand_frames)
        & (val_df["Time Checks Passed"] == True)  # noqa: E712
    ].copy()

    eligible["normalized_label"] = eligible["Candidate Label"].apply(normalize_label)
    eligible = eligible[eligible["normalized_label"] != ""].reset_index(drop=True)

    if eligible.empty:
        raise RuntimeError("No eligible samples matched the preprocessing criteria.")

    # Load landmark parquet files once per video
    lm_cache: dict[str, pd.DataFrame] = {}
    for vid in sorted(eligible["Video ID"].unique()):
        matches = sorted(landmarks_dir.glob(f"{vid}_*_hand_landmarks.parquet"))
        if not matches:
            raise FileNotFoundError(f"Missing landmark parquet for {vid} in {landmarks_dir}")
        lm_cache[vid] = pd.read_parquet(matches[0])

    # Build base unaugmented sequence for every eligible interval
    base_records: list[dict[str, Any]] = []
    base_sequences: list[np.ndarray] = []

    for idx, row in eligible.iterrows():
        vid = str(row["Video ID"])
        start_s = float(row["Start Time"])
        end_s = float(row["End Time"])
        lm_df = lm_cache[vid]
        sub_lm = lm_df[(lm_df["timestamp_sec"] >= start_s) & (lm_df["timestamp_sec"] <= end_s)]
        if len(sub_lm) < min_hand_frames:
            continue

        frame_feats = build_frame_features(sub_lm)
        seq = resample_or_pad_sequence(frame_feats, seq_len=seq_len)
        if not np.isfinite(seq).all():
            raise ValueError(f"Non-finite values generated for {vid} track {row['Track ID']}")

        sample_id = f"{vid}_T{int(row['Track ID']):03d}"
        base_sequences.append(seq)
        base_records.append(
            {
                "sample_id": sample_id,
                "source_sample_id": sample_id,
                "video_id": vid,
                "filename": str(row["Filename"]),
                "track_id": int(row["Track ID"]),
                "start_sec": start_s,
                "end_sec": end_s,
                "duration_sec": round(end_s - start_s, 3),
                "raw_candidate_label": str(row["Candidate Label"]),
                "normalized_label": str(row["normalized_label"]),
                "caption_category": str(row["Caption Category"]),
                "review_status": str(row["Review Status"]),
                "label_source": "ocr_candidate_unverified",
                "raw_landmark_frames": int(len(sub_lm)),
                "frames_with_hands": int(row["Frames With Hands"]),
                "is_augmented": False,
            }
        )

    samples_df = pd.DataFrame(base_records)
    base_X = np.stack(base_sequences, axis=0).astype(np.float32)

    # Encode labels deterministically (sorted canonical strings)
    unique_labels = sorted(samples_df["normalized_label"].unique().tolist())
    label_to_idx = {lbl: i for i, lbl in enumerate(unique_labels)}
    idx_to_label = {str(i): lbl for i, lbl in enumerate(unique_labels)}
    samples_df["class_index"] = samples_df["normalized_label"].map(label_to_idx)

    # Group split by source video_id BEFORE any augmentation
    vid_splits = choose_video_group_split(samples_df)
    vid_to_split = {
        vid: split_name
        for split_name, vid_set in vid_splits.items()
        for vid in vid_set
    }
    samples_df["split"] = samples_df["video_id"].map(vid_to_split)

    # Extract split arrays (val and test remain strictly unaugmented)
    train_mask = (samples_df["split"] == "train").to_numpy()
    val_mask = (samples_df["split"] == "val").to_numpy()
    test_mask = (samples_df["split"] == "test").to_numpy()

    X_train_base = base_X[train_mask]
    y_train_base = samples_df.loc[train_mask, "class_index"].to_numpy(dtype=np.int64)
    X_val = base_X[val_mask]
    y_val = samples_df.loc[val_mask, "class_index"].to_numpy(dtype=np.int64)
    X_test = base_X[test_mask]
    y_test = samples_df.loc[test_mask, "class_index"].to_numpy(dtype=np.int64)

    # Post-split augmentation ONLY on X_train
    rng = np.random.default_rng(seed)
    train_aug_X: list[np.ndarray] = [X_train_base]
    train_aug_y: list[np.ndarray] = [y_train_base]
    manifest_rows = samples_df.to_dict(orient="records")

    train_base_rows = samples_df[train_mask].reset_index(drop=True)
    for copy_idx in range(1, train_aug_copies + 1):
        aug_batch = np.stack(
            [augment_training_sequence(seq, rng) for seq in X_train_base],
            axis=0,
        ).astype(np.float32)
        train_aug_X.append(aug_batch)
        train_aug_y.append(y_train_base)
        for _, trow in train_base_rows.iterrows():
            aug_rec = dict(trow.to_dict())
            aug_rec["sample_id"] = f"{trow['sample_id']}_aug{copy_idx}"
            aug_rec["is_augmented"] = True
            manifest_rows.append(aug_rec)

    X_train = np.concatenate(train_aug_X, axis=0).astype(np.float32)
    y_train = np.concatenate(train_aug_y, axis=0).astype(np.int64)

    manifest_df = pd.DataFrame(manifest_rows)

    # Save sequence tensors
    np.save(seq_dir / "X_train.npy", X_train)
    np.save(seq_dir / "X_val.npy", X_val)
    np.save(seq_dir / "X_test.npy", X_test)
    np.save(seq_dir / "y_train.npy", y_train)
    np.save(seq_dir / "y_val.npy", y_val)
    np.save(seq_dir / "y_test.npy", y_test)

    # Save metadata files
    class_mapping = {
        "num_classes": len(unique_labels),
        "label_to_index": label_to_idx,
        "index_to_label": idx_to_label,
    }
    (meta_dir / "class_mapping.json").write_text(
        json.dumps(class_mapping, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    prep_config = {
        "sequence_length": seq_len,
        "num_features_per_frame": NUM_FEATURES_PER_FRAME,
        "feature_layout": {
            "left_wrist_xyz": [0, 3],
            "right_wrist_xyz": [3, 6],
            "inter_hand_displacement_and_dist": [6, 10],
            "left_palm_normalized_21x3": [10, 73],
            "right_palm_normalized_21x3": [73, 136],
            "masks_frame_left_right_both": [136, 140],
        },
        "include_phrases": include_phrases,
        "min_samples_detected": min_samples_detected,
        "min_hand_frames": min_hand_frames,
        "split_grouping": "video_id",
        "train_augmentation_copies": train_aug_copies,
        "augmentation_applied_to": ["train"],
        "horizontal_flip_applied": False,
        "random_seed": seed,
    }
    (meta_dir / "preprocessing_config.json").write_text(
        json.dumps(prep_config, indent=2), encoding="utf-8"
    )

    manifest_df.to_csv(meta_dir / "split_manifest.csv", index=False, encoding="utf-8")

    # Analyze split & class sufficiency
    vid_per_class = samples_df.groupby("normalized_label")["video_id"].nunique()
    insufficient_classes = sorted(vid_per_class[vid_per_class < 2].index.tolist())
    multi_video_classes = sorted(vid_per_class[vid_per_class >= 2].index.tolist())

    train_classes = set(samples_df.loc[train_mask, "normalized_label"])
    val_classes = set(samples_df.loc[val_mask, "normalized_label"])
    test_classes = set(samples_df.loc[test_mask, "normalized_label"])

    summary = {
        "total_base_sequences": int(len(samples_df)),
        "total_train_sequences_after_aug": int(len(X_train)),
        "total_val_sequences": int(len(X_val)),
        "total_test_sequences": int(len(X_test)),
        "sequence_shape": [seq_len, NUM_FEATURES_PER_FRAME],
        "num_classes": len(unique_labels),
        "source_videos_per_split": {
            k: sorted(list(v)) for k, v in vid_splits.items()
        },
        "base_sample_counts_per_split": {
            "train": int(train_mask.sum()),
            "val": int(val_mask.sum()),
            "test": int(test_mask.sum()),
        },
        "base_sample_pct_per_split": {
            "train": round(100.0 * float(train_mask.sum()) / len(samples_df), 2),
            "val": round(100.0 * float(val_mask.sum()) / len(samples_df), 2),
            "test": round(100.0 * float(test_mask.sum()) / len(samples_df), 2),
        },
        "unique_classes_per_split": {
            "train": len(train_classes),
            "val": len(val_classes),
            "test": len(test_classes),
        },
        "val_classes_unseen_in_train": sorted(list(val_classes - train_classes)),
        "test_classes_unseen_in_train": sorted(list(test_classes - train_classes)),
        "classes_with_ge2_source_videos": multi_video_classes,
        "classes_with_insufficient_independent_examples_count": len(insufficient_classes),
        "classes_with_insufficient_independent_examples": insufficient_classes,
        "limitations": [
            "Single-creator dataset (@silentsigns111): signer-independent generalization cannot be claimed.",
            "All V02-V17 labels and V01 row-shifted intervals are unverified OCR candidates (needs_review).",
            f"{len(insufficient_classes)}/{len(unique_labels)} classes appear in only 1 source video, causing unseen-in-train classes in video-grouped val/test splits.",
        ],
    }
    (meta_dir / "dataset_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    _write_preprocessing_report(summary, samples_df, output_dir / "preprocessing_report.md")
    LOGGER.info(
        "Preprocessing complete: X_train=%s, X_val=%s, X_test=%s, classes=%d",
        X_train.shape,
        X_val.shape,
        X_test.shape,
        len(unique_labels),
    )
    return summary


def _write_preprocessing_report(
    summary: dict[str, Any],
    samples_df: pd.DataFrame,
    report_path: Path,
) -> None:
    lines = [
        "# Sign X — Step 3 Preprocessing & Splitting Report",
        "",
        "## 1. Sequence Dataset Dimensions",
        f"- **Base unaugmented sequences:** `{summary['total_base_sequences']}` across `17` videos",
        f"- **Sequence shape:** `{summary['sequence_shape']}` (`T=30` frames, `F=140` spatial-preserving features)",
        f"- **Total classes (normalized candidate labels):** `{summary['num_classes']}`",
        "",
        "## 2. Leakage-Free Video-Grouped Splits",
        "",
        "| Split | Source Videos | Base Sequences | Base % | Exported Sequences (w/ Aug) | Unique Classes |",
        "| :--- | :--- | ---: | ---: | ---: | ---: |",
        f"| Train | `{', '.join(summary['source_videos_per_split']['train'])}` | {summary['base_sample_counts_per_split']['train']} | {summary['base_sample_pct_per_split']['train']}% | {summary['total_train_sequences_after_aug']} | {summary['unique_classes_per_split']['train']} |",
        f"| Val | `{', '.join(summary['source_videos_per_split']['val'])}` | {summary['base_sample_counts_per_split']['val']} | {summary['base_sample_pct_per_split']['val']}% | {summary['total_val_sequences']} | {summary['unique_classes_per_split']['val']} |",
        f"| Test | `{', '.join(summary['source_videos_per_split']['test'])}` | {summary['base_sample_counts_per_split']['test']} | {summary['base_sample_pct_per_split']['test']}% | {summary['total_test_sequences']} | {summary['unique_classes_per_split']['test']} |",
        "",
        "## 3. Class Sufficiency & Generalization Limitations",
        f"- **Classes appearing in >= 2 source videos (`{len(summary['classes_with_ge2_source_videos'])}`):** `{summary['classes_with_ge2_source_videos']}`",
        f"- **Classes with insufficient independent examples (`1` source video only):** `{summary['classes_with_insufficient_independent_examples_count']}/{summary['num_classes']}`",
        f"- **Val classes unseen in Train (`{len(summary['val_classes_unseen_in_train'])}`):** `{summary['val_classes_unseen_in_train']}`",
        f"- **Test classes unseen in Train (`{len(summary['test_classes_unseen_in_train'])}`):** `{summary['test_classes_unseen_in_train']}`",
        "",
        "### Engineering Notes",
        "- Augmentation (`2` copies/train sequence: mild temporal warp + `sigma=0.005` coordinate jitter + `0.95–1.05` scale) was applied **strictly after** the `video_id` split and **only** to `X_train`.",
        "- No horizontal flipping was applied (preserves ISL left/right hand identity).",
        "- Missing hands remain `0.0` explicitly gated by `left_present`, `right_present`, `both_present`, and `frame_valid_mask`.",
    ]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Step 3 preprocessing and splitting.")
    parser.add_argument(
        "--validated-xlsx", type=Path, default=PROCESSED_DIR / "validated_annotations.xlsx"
    )
    parser.add_argument("--landmarks-dir", type=Path, default=LANDMARKS_DIR)
    parser.add_argument("--output-dir", type=Path, default=PROCESSED_DIR)
    parser.add_argument("--seq-len", type=int, default=DEFAULT_SEQ_LEN)
    parser.add_argument("--min-samples", type=int, default=2)
    parser.add_argument("--min-hand-frames", type=int, default=5)
    parser.add_argument("--individual-only", action="store_true")
    parser.add_argument("--train-aug-copies", type=int, default=2)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    run_preprocessing(
        validated_xlsx=args.validated_xlsx,
        landmarks_dir=args.landmarks_dir,
        output_dir=args.output_dir,
        seq_len=args.seq_len,
        min_samples_detected=args.min_samples,
        min_hand_frames=args.min_hand_frames,
        include_phrases=not args.individual_only,
        train_aug_copies=args.train_aug_copies,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
