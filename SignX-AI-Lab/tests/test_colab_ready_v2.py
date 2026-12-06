"""Verification tests for the fixed 3D palm-scale normalization, augmentation, and colab_ready_v2."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "scripts"))

from preprocess_dataset import (  # noqa: E402
    NUM_FEATURES_PER_FRAME,
    augment_training_sequence,
    build_frame_features,
    resample_or_pad_sequence,
)


V1_DIR = PROJECT_DIR / "dataset" / "processed" / "colab_ready"
V2_DIR = PROJECT_DIR / "dataset" / "processed" / "colab_ready_v2"
LANDMARKS_DIR = PROJECT_DIR / "dataset" / "processed" / "landmarks"


def test_3d_palm_scale_prevents_foreshortening_explosion() -> None:
    # V13_T012 had 2D scale=0.004239 causing -28.76 under legacy_2d, vs 3D scale=0.085955
    pq = next(LANDMARKS_DIR.glob("V13_*_hand_landmarks.parquet"))
    lm_df = pd.read_parquet(pq)
    sub = lm_df[(lm_df["timestamp_sec"] >= 16.0) & (lm_df["timestamp_sec"] <= 19.5)]
    feats_3d = build_frame_features(sub, palm_scale_mode="3d", min_palm_scale=0.02)

    assert np.isfinite(feats_3d).all()
    assert float(np.min(feats_3d[:, 10:136])) > -5.0
    assert float(np.max(feats_3d[:, 10:136])) < 5.0

    # Wrist-relative origin (10:13 left, 73:76 right) must be strictly zero
    assert np.all(feats_3d[:, 10:13] == 0.0)
    assert np.all(feats_3d[:, 73:76] == 0.0)


def test_augmentation_keeps_wrist_relative_origin_zero_and_masks_intact() -> None:
    X_tr = np.load(V2_DIR / "X_train.npy")
    assert np.all(X_tr[:, :, 10:13] == 0.0)
    assert np.all(X_tr[:, :, 73:76] == 0.0)

    rng = np.random.default_rng(123)
    aug = augment_training_sequence(X_tr[0], rng)
    assert np.all(aug[:, 10:13] == 0.0)
    assert np.all(aug[:, 73:76] == 0.0)

    no_l = aug[:, 137] == 0.0
    no_r = aug[:, 138] == 0.0
    no_b = aug[:, 139] == 0.0
    assert np.all(aug[no_l, 0:3] == 0.0) and np.all(aug[no_l, 10:73] == 0.0)
    assert np.all(aug[no_r, 3:6] == 0.0) and np.all(aug[no_r, 73:136] == 0.0)
    assert np.all(aug[no_b, 6:10] == 0.0)


def test_colab_ready_v2_shapes_ranges_and_split_integrity() -> None:
    X_tr = np.load(V2_DIR / "X_train.npy")
    X_va = np.load(V2_DIR / "X_val.npy")
    X_te = np.load(V2_DIR / "X_test.npy")
    y_tr = np.load(V2_DIR / "y_train.npy")
    y_va = np.load(V2_DIR / "y_val.npy")
    y_te = np.load(V2_DIR / "y_test.npy")

    for X in (X_tr, X_va, X_te):
        assert X.ndim == 3 and X.shape[1:] == (30, NUM_FEATURES_PER_FRAME)
        assert np.isfinite(X).all()
        assert float(np.min(X[:, :, 10:136])) > -5.0
        assert float(np.max(X[:, :, 10:136])) < 5.0
        assert np.all(X[:, :, 10:13] == 0.0)
        assert np.all(X[:, :, 73:76] == 0.0)

    assert len(X_tr) == len(y_tr) == 85
    assert len(X_va) == len(y_va) == 6
    assert len(X_te) == len(y_te) == 9

    cmap = json.loads((V2_DIR / "class_mapping.json").read_text(encoding="utf-8"))
    assert cmap["num_classes"] == 12
    assert set(y_va.tolist()).issubset(set(y_tr.tolist()))
    assert set(y_te.tolist()).issubset(set(y_tr.tolist()))

    man = pd.read_csv(V2_DIR / "split_manifest.csv", keep_default_na=False)
    tr_v = set(man.loc[man["split"] == "train", "video_id"])
    va_v = set(man.loc[man["split"] == "val", "video_id"])
    te_v = set(man.loc[man["split"] == "test", "video_id"])
    assert tr_v.isdisjoint(va_v) and tr_v.isdisjoint(te_v) and va_v.isdisjoint(te_v)
    assert not man.loc[man["split"] == "val", "is_augmented"].astype(bool).any()
    assert not man.loc[man["split"] == "test", "is_augmented"].astype(bool).any()

    # Verify val & test match unaugmented 3D extraction directly
    for sp, X_arr in (("val", X_va), ("test", X_te)):
        sp_rows = man[man["split"] == sp].reset_index(drop=True)
        for idx, row in sp_rows.iterrows():
            pq = next(LANDMARKS_DIR.glob(f"{row['video_id']}_*_hand_landmarks.parquet"))
            lm_df = pd.read_parquet(pq)
            sub = lm_df[
                (lm_df["timestamp_sec"] >= float(row["start_sec"]))
                & (lm_df["timestamp_sec"] <= float(row["end_sec"]))
            ]
            expected = resample_or_pad_sequence(build_frame_features(sub, palm_scale_mode="3d"), seq_len=30)
            assert np.allclose(X_arr[idx], expected, atol=1e-6)


def test_old_colab_ready_v1_preserved_untouched() -> None:
    # Ensure v1 still has its original untouched arrays
    X_v1_te = np.load(V1_DIR / "X_test.npy")
    assert X_v1_te.shape == (9, 30, 140)
    assert float(X_v1_te.min()) < -50.0
