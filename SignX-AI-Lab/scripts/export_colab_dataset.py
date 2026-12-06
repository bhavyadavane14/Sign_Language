"""Phase 2 & 3: Export a compact, leakage-free experimental dataset for Google Colab."""

import argparse
import itertools
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import LANDMARKS_DIR, PROCESSED_DIR
from preprocess_dataset import (
    DEFAULT_SEED,
    DEFAULT_SEQ_LEN,
    NUM_FEATURES_PER_FRAME,
    augment_training_sequence,
    build_frame_features,
    resample_or_pad_sequence,
)


LOGGER = logging.getLogger("signx.export_colab_dataset")

DEFAULT_VALIDATED_XLSX = PROCESSED_DIR / "validated_annotations.xlsx"
DEFAULT_AI_REVIEW_XLSX = PROCESSED_DIR / "priority1_ai_review" / "ai_review_summary.xlsx"
DEFAULT_OUT_DIR = PROCESSED_DIR / "colab_ready"


def find_zero_unseen_video_split(sub_df: pd.DataFrame) -> dict[str, set[str]]:
    """Find a video-level split where Train covers all classes and Val/Test have 0 unseen classes."""
    mv_labels = set(sub_df["candidate_label"].unique())
    vids = sorted(sub_df["video_id"].unique().tolist())
    n_total = len(sub_df)

    best_score = -1e9
    best_split: dict[str, set[str]] | None = None

    for nv in (2, 3, 4):
        for nt in (2, 3, 4):
            if nv + nt >= len(vids):
                continue
            for val_c in itertools.combinations(vids, nv):
                vs = set(val_c)
                rem = [v for v in vids if v not in vs]
                for test_c in itertools.combinations(rem, nt):
                    ts = set(test_c)
                    trs = set(vids) - vs - ts

                    tr_lbl = set(sub_df.loc[sub_df["video_id"].isin(trs), "candidate_label"])
                    if tr_lbl != mv_labels:
                        continue
                    va_lbl = set(sub_df.loc[sub_df["video_id"].isin(vs), "candidate_label"])
                    te_lbl = set(sub_df.loc[sub_df["video_id"].isin(ts), "candidate_label"])
                    if not (va_lbl.issubset(tr_lbl) and te_lbl.issubset(tr_lbl)):
                        continue

                    n_tr = int(sub_df["video_id"].isin(trs).sum())
                    n_va = int(sub_df["video_id"].isin(vs).sum())
                    n_te = int(sub_df["video_id"].isin(ts).sum())
                    ratio_err = (
                        abs(n_tr / n_total - 0.65)
                        + abs(n_va / n_total - 0.175)
                        + abs(n_te / n_total - 0.175)
                    )
                    score = (
                        len(va_lbl)
                        + len(te_lbl)
                        + 2.0 * len(va_lbl & te_lbl)
                        - 5.0 * ratio_err
                    )
                    if score > best_score:
                        best_score = score
                        best_split = {"train": trs, "val": vs, "test": ts}

    if best_split is None:
        raise RuntimeError("Could not find a video-level split with 0 unseen val/test classes.")
    return best_split


def _audit_existing_outputs() -> dict[str, Any]:
    """Phase 1 audit of existing sequences and manifests (strictly read-only)."""
    seq_dir = PROCESSED_DIR / "sequences"
    meta_dir = PROCESSED_DIR / "metadata"

    X_tr = np.load(seq_dir / "X_train.npy")
    X_va = np.load(seq_dir / "X_val.npy")
    X_te = np.load(seq_dir / "X_test.npy")
    y_tr = np.load(seq_dir / "y_train.npy")
    y_va = np.load(seq_dir / "y_val.npy")
    y_te = np.load(seq_dir / "y_test.npy")
    cmap = json.loads((meta_dir / "class_mapping.json").read_text(encoding="utf-8"))
    manifest = pd.read_csv(meta_dir / "split_manifest.csv")

    tr_c, va_c, te_c = set(y_tr.tolist()), set(y_va.tolist()), set(y_te.tolist())
    tr_vids = set(manifest.loc[manifest["split"] == "train", "video_id"])
    va_vids = set(manifest.loc[manifest["split"] == "val", "video_id"])
    te_vids = set(manifest.loc[manifest["split"] == "test", "video_id"])

    return {
        "existing_shapes": {
            "X_train": list(X_tr.shape),
            "X_val": list(X_va.shape),
            "X_test": list(X_te.shape),
        },
        "all_finite": bool(all(np.isfinite(a).all() for a in (X_tr, X_va, X_te))),
        "existing_num_classes": int(cmap["num_classes"]),
        "train_classes": len(tr_c),
        "val_classes": len(va_c),
        "test_classes": len(te_c),
        "val_unseen_in_train": len(va_c - tr_c),
        "test_unseen_in_train": len(te_c - tr_c),
        "classes_in_all_3_splits": [cmap["index_to_label"][str(i)] for i in sorted(tr_c & va_c & te_c)],
        "video_leakage_detected": not (
            tr_vids.isdisjoint(va_vids) and tr_vids.isdisjoint(te_vids) and va_vids.isdisjoint(te_vids)
        ),
    }


def export_colab_dataset(
    validated_xlsx: Path = DEFAULT_VALIDATED_XLSX,
    ai_review_xlsx: Path = DEFAULT_AI_REVIEW_XLSX,
    landmarks_dir: Path = LANDMARKS_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
    seq_len: int = DEFAULT_SEQ_LEN,
    min_hand_frames: int = 5,
    min_samples_detected: int = 2,
    min_distinct_videos: int = 2,
    train_aug_copies: int = 4,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Audit, filter, split by video, and export Colab-ready arrays & docs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    phase1_audit = _audit_existing_outputs()

    val_df = pd.read_excel(validated_xlsx, keep_default_na=False)
    ai_map: dict[tuple[str, int], dict[str, Any]] = {}
    if ai_review_xlsx.exists():
        ai_df = pd.read_excel(ai_review_xlsx, sheet_name="Priority1_AI_Review", keep_default_na=False)
        ai_map = ai_df.set_index(["Video ID", "Track ID"]).to_dict(orient="index")

    # Preserve exact Candidate Label strings (never merge 'You' and 'YOU')
    val_df["exact_label"] = val_df["Candidate Label"].astype(str).str.strip()
    val_df["frames_hands_int"] = val_df["Frames With Hands"].astype(int)
    val_df["samples_int"] = val_df["Samples Detected"].astype(int)

    # First-pass sample eligibility across all 720 validated rows
    def _sample_exclusion_reason(row: pd.Series) -> str:
        if not bool(row["Time Checks Passed"]):
            return "invalid_timestamps"
        if str(row["exact_label"]) == "":
            return "empty_candidate_label"
        if str(row["Caption Category"]) not in {"individual_sign", "multi_sign_phrase"}:
            return f"excluded_category:{row['Caption Category']}"
        if str(row["Manual Training Flag"]) == "No":
            return "manual_training_flag_no"
        if int(row["samples_int"]) < min_samples_detected:
            return f"fewer_than_{min_samples_detected}_detected_samples"
        if int(row["frames_hands_int"]) < min_hand_frames:
            return f"fewer_than_{min_hand_frames}_hand_frames"
        return ""

    val_df["base_excl_reason"] = val_df.apply(_sample_exclusion_reason, axis=1)
    eligible_pool = val_df[val_df["base_excl_reason"] == ""].copy()

    # Count distinct source videos per exact-case candidate label
    vid_counts = eligible_pool.groupby("exact_label")["Video ID"].nunique().to_dict()

    lm_cache: dict[str, pd.DataFrame] = {}
    for vid in sorted(eligible_pool["Video ID"].unique()):
        pq = next(landmarks_dir.glob(f"{vid}_*_hand_landmarks.parquet"))
        lm_cache[vid] = pd.read_parquet(pq)

    metadata_rows: list[dict[str, Any]] = []
    selected_records: list[dict[str, Any]] = []
    selected_sequences: list[np.ndarray] = []

    for _, row in val_df.iterrows():
        vid = str(row["Video ID"])
        tid = int(row["Track ID"])
        lbl = str(row["exact_label"])
        start_s = float(row["Start Time"])
        end_s = float(row["End Time"])
        reason = str(row["base_excl_reason"])

        if reason == "":
            n_vids = int(vid_counts.get(lbl, 0))
            if n_vids < min_distinct_videos:
                reason = f"single_video_only ({n_vids} < {min_distinct_videos} distinct videos)"

        ai_info = ai_map.get((vid, tid), {})
        ai_cat = str(ai_info.get("Preliminary visual category", ""))
        ai_cons = str(ai_info.get("Cross-video consistency", ""))

        seq_ok = False
        if reason == "":
            lm_df = lm_cache[vid]
            sub_lm = lm_df[(lm_df["timestamp_sec"] >= start_s) & (lm_df["timestamp_sec"] <= end_s)]
            if len(sub_lm) < min_hand_frames:
                reason = f"landmark_overlap_fewer_than_{min_hand_frames}_frames"
            else:
                feats = build_frame_features(sub_lm)
                seq = resample_or_pad_sequence(feats, seq_len=seq_len)
                if not np.isfinite(seq).all():
                    reason = "non_finite_sequence_values"
                else:
                    seq_ok = True
                    sample_id = f"{vid}_T{tid:03d}"
                    selected_sequences.append(seq)
                    selected_records.append(
                        {
                            "sample_id": sample_id,
                            "source_sample_id": sample_id,
                            "video_id": vid,
                            "filename": str(row["Filename"]),
                            "track_id": tid,
                            "start_sec": start_s,
                            "end_sec": end_s,
                            "duration_sec": round(end_s - start_s, 3),
                            "candidate_label": lbl,
                            "caption_category": str(row["Caption Category"]),
                            "ocr_confidence": float(row["OCR Confidence"]),
                            "samples_detected": int(row["samples_int"]),
                            "frames_with_hands": int(row["frames_hands_int"]),
                            "review_status": str(row["Review Status"]),
                            "ai_visual_category": ai_cat,
                            "ai_cross_video_consistency": ai_cons,
                            "is_augmented": False,
                        }
                    )

        metadata_rows.append(
            {
                "video_id": vid,
                "track_id": tid,
                "start_sec": start_s,
                "end_sec": end_s,
                "candidate_label": lbl,
                "caption_category": str(row["Caption Category"]),
                "samples_detected": int(row["samples_int"]),
                "frames_with_hands": int(row["frames_hands_int"]),
                "ocr_confidence": float(row["OCR Confidence"]),
                "review_status": str(row["Review Status"]),
                "ai_visual_category": ai_cat,
                "included_in_colab_dataset": seq_ok,
                "exclusion_reason": reason if not seq_ok else "",
            }
        )

    metadata_df = pd.DataFrame(metadata_rows)
    samples_df = pd.DataFrame(selected_records)
    base_X = np.stack(selected_sequences, axis=0).astype(np.float32)

    # Encode exact candidate labels deterministically
    unique_labels = sorted(samples_df["candidate_label"].unique().tolist())
    label_to_idx = {lbl: i for i, lbl in enumerate(unique_labels)}
    idx_to_label = {str(i): lbl for i, lbl in enumerate(unique_labels)}
    samples_df["class_index"] = samples_df["candidate_label"].map(label_to_idx)

    # Video-level split with 0 unseen classes in Val and Test
    vid_splits = find_zero_unseen_video_split(samples_df)
    vid_to_split = {v: s for s, vset in vid_splits.items() for v in vset}
    samples_df["split"] = samples_df["video_id"].map(vid_to_split)

    tr_mask = (samples_df["split"] == "train").to_numpy()
    va_mask = (samples_df["split"] == "val").to_numpy()
    te_mask = (samples_df["split"] == "test").to_numpy()

    X_train_base = base_X[tr_mask]
    y_train_base = samples_df.loc[tr_mask, "class_index"].to_numpy(dtype=np.int64)
    X_val = base_X[va_mask]
    y_val = samples_df.loc[va_mask, "class_index"].to_numpy(dtype=np.int64)
    X_test = base_X[te_mask]
    y_test = samples_df.loc[te_mask, "class_index"].to_numpy(dtype=np.int64)

    # Post-split augmentation strictly on X_train
    rng = np.random.default_rng(seed)
    aug_X_list = [X_train_base]
    aug_y_list = [y_train_base]
    manifest_rows = samples_df.to_dict(orient="records")
    tr_rows = samples_df[tr_mask].reset_index(drop=True)

    for copy_idx in range(1, train_aug_copies + 1):
        aug_batch = np.stack(
            [augment_training_sequence(seq, rng) for seq in X_train_base],
            axis=0,
        ).astype(np.float32)
        aug_X_list.append(aug_batch)
        aug_y_list.append(y_train_base)
        for _, trow in tr_rows.iterrows():
            rec = dict(trow.to_dict())
            rec["sample_id"] = f"{trow['sample_id']}_aug{copy_idx}"
            rec["is_augmented"] = True
            manifest_rows.append(rec)

    X_train = np.concatenate(aug_X_list, axis=0).astype(np.float32)
    y_train = np.concatenate(aug_y_list, axis=0).astype(np.int64)
    manifest_df = pd.DataFrame(manifest_rows)

    # Assertions before writing
    assert np.isfinite(X_train).all() and np.isfinite(X_val).all() and np.isfinite(X_test).all()
    assert X_train.shape[1:] == X_val.shape[1:] == X_test.shape[1:] == (seq_len, NUM_FEATURES_PER_FRAME)
    assert len(X_train) == len(y_train) and len(X_val) == len(y_val) and len(X_test) == len(y_test)
    assert set(y_val.tolist()).issubset(set(y_train.tolist()))
    assert set(y_test.tolist()).issubset(set(y_train.tolist()))

    # Save arrays and metadata into dataset/processed/colab_ready/
    np.save(out_dir / "X_train.npy", X_train)
    np.save(out_dir / "X_val.npy", X_val)
    np.save(out_dir / "X_test.npy", X_test)
    np.save(out_dir / "y_train.npy", y_train)
    np.save(out_dir / "y_val.npy", y_val)
    np.save(out_dir / "y_test.npy", y_test)

    class_mapping = {
        "num_classes": len(unique_labels),
        "case_sensitive_preserved": True,
        "labels_verified": False,
        "label_to_index": label_to_idx,
        "index_to_label": idx_to_label,
    }
    (out_dir / "class_mapping.json").write_text(
        json.dumps(class_mapping, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    prep_cfg = {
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
        "selection_criteria": {
            "categories": ["individual_sign", "multi_sign_phrase"],
            "min_frames_with_hands": min_hand_frames,
            "min_samples_detected": min_samples_detected,
            "min_distinct_source_videos": min_distinct_videos,
            "preserve_exact_case": True,
        },
        "split_strategy": "video_id_grouped_zero_unseen_val_test",
        "palm_scale_mode": "3d",
        "min_palm_scale": 0.02,
        "wrist_relative_origin_pinned_zero": True,
        "source_videos_per_split": {k: sorted(list(v)) for k, v in vid_splits.items()},
        "train_aug_copies": train_aug_copies,
        "augmentation_applied_to": ["train_only"],
        "horizontal_flip_applied": False,
        "random_seed": seed,
    }
    (out_dir / "preprocessing_config.json").write_text(
        json.dumps(prep_cfg, indent=2), encoding="utf-8"
    )

    metadata_df.to_csv(out_dir / "dataset_metadata.csv", index=False, encoding="utf-8")
    manifest_df.to_csv(out_dir / "split_manifest.csv", index=False, encoding="utf-8")

    # Compute per-class split distribution table
    split_class_rows = []
    for lbl in unique_labels:
        sub = samples_df[samples_df["candidate_label"] == lbl]
        split_class_rows.append(
            {
                "candidate_label": lbl,
                "class_index": label_to_idx[lbl],
                "train_base": int((sub["split"] == "train").sum()),
                "train_with_aug": int((sub["split"] == "train").sum()) * (1 + train_aug_copies),
                "val": int((sub["split"] == "val").sum()),
                "test": int((sub["split"] == "test").sum()),
                "distinct_videos": int(sub["video_id"].nunique()),
                "videos": ", ".join(sorted(sub["video_id"].unique().tolist())),
                "ai_flags": ", ".join(sorted(set(sub["ai_visual_category"]) - {""})),
            }
        )
    split_class_df = pd.DataFrame(split_class_rows)

    excl_summary = (
        metadata_df[metadata_df["included_in_colab_dataset"] == False]["exclusion_reason"]  # noqa: E712
        .value_counts()
        .to_dict()
    )

    _write_colab_report(
        phase1_audit=phase1_audit,
        metadata_df=metadata_df,
        samples_df=samples_df,
        split_class_df=split_class_df,
        excl_summary=excl_summary,
        vid_splits=vid_splits,
        X_train=X_train,
        X_val=X_val,
        X_test=X_test,
        out_md=out_dir / "colab_dataset_report.md",
    )

    result = {
        "out_dir": str(out_dir),
        "num_classes": len(unique_labels),
        "labels": unique_labels,
        "base_samples": len(samples_df),
        "X_train_shape": list(X_train.shape),
        "X_val_shape": list(X_val.shape),
        "X_test_shape": list(X_test.shape),
        "base_split_counts": {
            "train": int(tr_mask.sum()),
            "val": int(va_mask.sum()),
            "test": int(te_mask.sum()),
        },
        "source_videos_per_split": {k: sorted(list(v)) for k, v in vid_splits.items()},
        "excluded_counts": excl_summary,
    }
    LOGGER.info("Exported Colab-ready dataset -> %s", result)
    return result


def _write_colab_report(
    phase1_audit: dict[str, Any],
    metadata_df: pd.DataFrame,
    samples_df: pd.DataFrame,
    split_class_df: pd.DataFrame,
    excl_summary: dict[str, int],
    vid_splits: dict[str, set[str]],
    X_train: np.ndarray,
    X_val: np.ndarray,
    X_test: np.ndarray,
    out_md: Path,
) -> None:
    lines = [
        "# Sign X — Compact Google Colab Experimental Dataset Report",
        "",
        "## 1. Phase 1 Audit of Original Dataset (`dataset/processed/sequences/`)",
        f"- **Existing shapes:** `X_train={phase1_audit['existing_shapes']['X_train']}`, `X_val={phase1_audit['existing_shapes']['X_val']}`, `X_test={phase1_audit['existing_shapes']['X_test']}` (`all_finite={phase1_audit['all_finite']}`, `video_leakage={phase1_audit['video_leakage_detected']}`).",
        f"- **Why the original split is unsuitable for multi-class training:** Out of `{phase1_audit['existing_num_classes']}` unverified OCR classes, `{phase1_audit['val_unseen_in_train']}/{phase1_audit['val_classes']}` validation classes and `{phase1_audit['test_unseen_in_train']}/{phase1_audit['test_classes']}` test classes are **unseen in training**, and only **`{len(phase1_audit['classes_in_all_3_splits'])}`** class (`{phase1_audit['classes_in_all_3_splits']}`) spans all three splits.",
        "- **Label verification status:** None of the 163 classes are human-verified ISL signs; labels are OCR candidates.",
        "",
        f"## 2. Phase 2 Compact Multi-Video Experimental Dataset (`{out_md.parent.name}/`)",
        "- **Normalization:** Full 3D wrist-to-middle-MCP palm scale (`min_palm_scale=0.02`); wrist-relative origin indices `10:13` and `73:76` pinned to `0.0` (including after train augmentation).",
        f"- **Eligibility criteria:** `individual_sign` or `multi_sign_phrase`, `>= 5` frames with hands, `>= 2` detected samples, finite valid sequence, non-empty exact-case `Candidate Label`, and `>= 2` distinct source videos (`You` and `YOU` kept separate).",
        f"- **Selected classes:** **`{len(split_class_df)}`** exact-case OCR candidate labels across **`{samples_df['video_id'].nunique()}`** source videos.",
        f"- **Base sequences:** `{len(samples_df)}` (`Train={int((samples_df['split']=='train').sum())}`, `Val={int((samples_df['split']=='val').sum())}`, `Test={int((samples_df['split']=='test').sum())}`).",
        f"- **Exported tensors:** `X_train={list(X_train.shape)}` (with 4x train-only augmentation), `X_val={list(X_val.shape)}` (unaugmented), `X_test={list(X_test.shape)}` (unaugmented).",
        f"- **Video-level splits (zero video leakage, 0 unseen val/test classes):**",
        f"  - `Train`: `{sorted(list(vid_splits['train']))}`",
        f"  - `Val`: `{sorted(list(vid_splits['val']))}`",
        f"  - `Test`: `{sorted(list(vid_splits['test']))}`",
        "",
        "## 3. Class Distribution Per Split",
        "",
        "| Idx | Candidate Label | Train (Base) | Train (w/ Aug) | Val | Test | Videos | Source Videos | AI Visual Review Flags |",
        "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |",
    ]
    for _, r in split_class_df.iterrows():
        lines.append(
            f"| {int(r['class_index'])} | `{r['candidate_label']}` | {int(r['train_base'])} | "
            f"{int(r['train_with_aug'])} | {int(r['val'])} | {int(r['test'])} | "
            f"{int(r['distinct_videos'])} | {r['videos']} | {r['ai_flags']} |"
        )

    lines.extend(
        [
            "",
            "## 4. Excluded Intervals & Reasons (From 720 Total Validated Intervals)",
            "",
        ]
    )
    for reason, cnt in excl_summary.items():
        lines.append(f"- `{reason}`: `{cnt}` intervals")

    lines.extend(
        [
            "",
            "## 5. Honest Assessment & Limitations",
            "- **Proof-of-Concept Readiness Only:** This 12-class, 32-base-sample dataset is **ready only for a small experimental / pipeline-sanity training run** in Colab, **NOT** for a production or publishable multi-class ISL model.",
            "- **Two-Video Ceiling:** 11 of the 12 classes appear in only `2` source videos (`A` appears in `3`), so under strict video-level splitting a 2-video class can appear in `Train + Val` OR `Train + Test`, never all three splits simultaneously.",
            "- **Unverified OCR Labels & Noise:** Labels `How` and `Is` (and single clips of `A`, `2`, `5`) were flagged in `priority1_ai_review` as possible intro/connector fragments or t-shirt OCR noise.",
            "- **Single-Creator Dataset:** All videos come from `@silentsigns111`; signer-independent generalization cannot be claimed.",
        ]
    )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export compact Colab-ready experimental dataset.")
    parser.add_argument("--validated-xlsx", type=Path, default=DEFAULT_VALIDATED_XLSX)
    parser.add_argument("--ai-review-xlsx", type=Path, default=DEFAULT_AI_REVIEW_XLSX)
    parser.add_argument("--landmarks-dir", type=Path, default=LANDMARKS_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--seq-len", type=int, default=DEFAULT_SEQ_LEN)
    parser.add_argument("--train-aug-copies", type=int, default=4)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    export_colab_dataset(
        validated_xlsx=args.validated_xlsx,
        ai_review_xlsx=args.ai_review_xlsx,
        landmarks_dir=args.landmarks_dir,
        out_dir=args.out_dir,
        seq_len=args.seq_len,
        train_aug_copies=args.train_aug_copies,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
