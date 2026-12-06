"""Verification tests for Step 2 landmarks and Step 3 preprocessed ML datasets."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "scripts"))

from preprocess_dataset import (  # noqa: E402
    NUM_FEATURES_PER_FRAME,
    build_frame_features,
    resample_or_pad_sequence,
    run_preprocessing,
)


PROCESSED = PROJECT_DIR / "dataset" / "processed"
SEQ_DIR = PROCESSED / "sequences"
META_DIR = PROCESSED / "metadata"
LANDMARKS_DIR = PROCESSED / "landmarks"


def test_landmark_dimensions_and_missing_encoding() -> None:
    parquet_files = sorted(LANDMARKS_DIR.glob("*_hand_landmarks.parquet"))
    assert len(parquet_files) == 17
    for pfile in parquet_files:
        df = pd.read_parquet(pfile)
        assert df.shape[1] == 184
        for side in ("left", "right"):
            coord_cols = [
                f"{side}_lm{i:02d}_{ax}" for i in range(21) for ax in ("x", "y", "z")
            ]
            assert all(c in df.columns for c in coord_cols)
            absent = ~df[f"{side}_present"].astype(bool)
            if absent.any():
                assert df.loc[absent, coord_cols].isna().all().all()


def test_sequence_shapes_and_label_counts() -> None:
    X_train = np.load(SEQ_DIR / "X_train.npy")
    X_val = np.load(SEQ_DIR / "X_val.npy")
    X_test = np.load(SEQ_DIR / "X_test.npy")
    y_train = np.load(SEQ_DIR / "y_train.npy")
    y_val = np.load(SEQ_DIR / "y_val.npy")
    y_test = np.load(SEQ_DIR / "y_test.npy")

    for arr in (X_train, X_val, X_test):
        assert arr.ndim == 3
        assert arr.shape[1:] == (30, NUM_FEATURES_PER_FRAME)
        assert np.isfinite(arr).all()

    assert len(X_train) == len(y_train) > 0
    assert len(X_val) == len(y_val) > 0
    assert len(X_test) == len(y_test) > 0

    manifest = pd.read_csv(META_DIR / "split_manifest.csv")
    assert len(manifest[manifest["split"] == "train"]) == len(y_train)
    assert len(manifest[manifest["split"] == "val"]) == len(y_val)
    assert len(manifest[manifest["split"] == "test"]) == len(y_test)


def test_label_encoding_and_decoding_bijection() -> None:
    mapping = json.loads((META_DIR / "class_mapping.json").read_text(encoding="utf-8"))
    l2i = mapping["label_to_index"]
    i2l = mapping["index_to_label"]
    assert len(l2i) == len(i2l) == mapping["num_classes"]

    for lbl, idx in l2i.items():
        assert i2l[str(idx)] == lbl

    manifest = pd.read_csv(META_DIR / "split_manifest.csv")
    for _, row in manifest.iterrows():
        idx = int(row["class_index"])
        assert i2l[str(idx)] == row["normalized_label"]
        assert l2i[row["normalized_label"]] == idx

    for split_name in ("train", "val", "test"):
        y = np.load(SEQ_DIR / f"y_{split_name}.npy")
        assert all(str(int(v)) in i2l for v in y)


def test_missing_hand_masks_in_sequences() -> None:
    for split_name in ("train", "val", "test"):
        X = np.load(SEQ_DIR / f"X_{split_name}.npy")
        valid = X[:, :, 136]
        l_pres = X[:, :, 137]
        r_pres = X[:, :, 138]
        b_pres = X[:, :, 139]

        assert np.isin(valid, [0.0, 1.0]).all()
        assert np.isin(l_pres, [0.0, 1.0]).all()
        assert np.isin(r_pres, [0.0, 1.0]).all()
        assert np.isin(b_pres, [0.0, 1.0]).all()

        # Padded frames must be all zeros
        pad_mask = valid == 0.0
        if pad_mask.any():
            assert np.all(X[pad_mask] == 0.0)

        # Absent left hand must have zeroed left wrist and left pose
        no_l = l_pres == 0.0
        assert np.all(X[no_l, 0:3] == 0.0)
        assert np.all(X[no_l, 10:73] == 0.0)

        # Absent right hand must have zeroed right wrist and right pose
        no_r = r_pres == 0.0
        assert np.all(X[no_r, 3:6] == 0.0)
        assert np.all(X[no_r, 73:136] == 0.0)

        # <2 hands must have zeroed inter-hand displacement
        no_both = b_pres == 0.0
        assert np.all(X[no_both, 6:10] == 0.0)


def test_no_split_leakage_and_no_val_test_augmentation() -> None:
    manifest = pd.read_csv(META_DIR / "split_manifest.csv")
    train_vids = set(manifest.loc[manifest["split"] == "train", "video_id"])
    val_vids = set(manifest.loc[manifest["split"] == "val", "video_id"])
    test_vids = set(manifest.loc[manifest["split"] == "test", "video_id"])

    assert train_vids.isdisjoint(val_vids)
    assert train_vids.isdisjoint(test_vids)
    assert val_vids.isdisjoint(test_vids)

    train_srcs = set(manifest.loc[manifest["split"] == "train", "source_sample_id"])
    val_srcs = set(manifest.loc[manifest["split"] == "val", "source_sample_id"])
    test_srcs = set(manifest.loc[manifest["split"] == "test", "source_sample_id"])
    assert train_srcs.isdisjoint(val_srcs)
    assert train_srcs.isdisjoint(test_srcs)
    assert val_srcs.isdisjoint(test_srcs)

    # Val and test must contain ZERO augmented rows
    assert not manifest.loc[manifest["split"] == "val", "is_augmented"].astype(bool).any()
    assert not manifest.loc[manifest["split"] == "test", "is_augmented"].astype(bool).any()

    # Verify X_test tensors match unaugmented extraction from source landmarks
    X_test = np.load(SEQ_DIR / "X_test.npy")
    test_rows = manifest[manifest["split"] == "test"].reset_index(drop=True)
    for idx, row in test_rows.iterrows():
        pq = next(LANDMARKS_DIR.glob(f"{row['video_id']}_*_hand_landmarks.parquet"))
        lm_df = pd.read_parquet(pq)
        sub = lm_df[
            (lm_df["timestamp_sec"] >= float(row["start_sec"]))
            & (lm_df["timestamp_sec"] <= float(row["end_sec"]))
        ]
        # Original sequences/X_test.npy was generated before the v2 3D palm-scale fix and is preserved untouched
        expected = resample_or_pad_sequence(
            build_frame_features(sub, palm_scale_mode="legacy_2d"), seq_len=30
        )
        assert np.allclose(X_test[idx], expected, atol=1e-6)


def test_reproducibility_with_fixed_seed(tmp_path: Path) -> None:
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"
    run_preprocessing(output_dir=out_a, seed=42)
    run_preprocessing(output_dir=out_b, seed=42)

    for fname in ("X_train.npy", "X_val.npy", "X_test.npy", "y_train.npy", "y_val.npy", "y_test.npy"):
        arr_a = np.load(out_a / "sequences" / fname)
        arr_b = np.load(out_b / "sequences" / fname)
        assert np.array_equal(arr_a, arr_b)
