"""Retrain the backend 40-class Random Forest model on ALL 17 SignX-AI-Lab videos.

Fixes the legacy feature mismatch where train_all_videos.py trained with 9 pairwise
distances instead of backend/app/ml/preprocessing.py::extract_features_from_coords().
Uses clean word-by-word segments across all 17 @silentsigns111 videos with train-only
3D spatial augmentation and stratified validation.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

AI_LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = AI_LAB_ROOT.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.preprocessing import extract_features_from_coords, is_valid_hand_landmarks  # noqa: E402

LANDMARKS_DIR = AI_LAB_ROOT / "dataset" / "processed" / "landmarks"
WBW_CSV = AI_LAB_ROOT / "dataset" / "processed" / "word_by_word_segments.csv"
CLASSES_JSON = BACKEND_DIR / "model" / "classes.json"
OUT_MODEL = BACKEND_DIR / "model" / "trained_model" / "sign_language_rf_model.joblib"
OUT_METRICS = BACKEND_DIR / "model" / "trained_model" / "evaluation_metrics.json"


def augment_coords(coords_21x3: np.ndarray, rng: np.random.Generator) -> list[np.ndarray]:
    augs = [coords_21x3.copy()]
    for std in (0.005, 0.010):
        augs.append(coords_21x3 + rng.normal(0.0, std, size=coords_21x3.shape).astype(np.float32))
    for deg in (-6.0, 6.0):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        rot = np.array([[c, -s], [s, c]], dtype=np.float32)
        out = coords_21x3.copy()
        center = out[0, :2].copy()
        out[:, :2] = (out[:, :2] - center) @ rot.T + center
        augs.append(out)
    for factor in (0.94, 1.06):
        out = coords_21x3.copy()
        center = out[0].copy()
        out = (out - center) * factor + center
        augs.append(out)
    return augs


def row_primary_hand(row: pd.Series) -> np.ndarray | None:
    best_pts = None
    best_score = -1.0
    for side in ("right", "left"):
        if not bool(row.get(f"{side}_present", False)):
            continue
        score = float(row.get(f"{side}_confidence", 0.0) or 0.0)
        pts = np.array(
            [
                [float(row[f"{side}_lm{i:02d}_x"]), float(row[f"{side}_lm{i:02d}_y"]), float(row[f"{side}_lm{i:02d}_z"])]
                for i in range(21)
            ],
            dtype=np.float32,
        )
        if not np.all(np.isfinite(pts)):
            continue
        if is_valid_hand_landmarks(pts, score=score, min_score=0.60) and score > best_score:
            best_score = score
            best_pts = pts
    return best_pts


def main() -> None:
    with open(CLASSES_JSON, "r", encoding="utf-8") as f:
        classes_40 = list(json.load(f)["default_classes"])
    assert len(classes_40) == 40, f"Expected 40 classes, got {len(classes_40)}"
    class_set = set(classes_40)

    wbw = pd.read_csv(WBW_CSV)
    alias_map = {
        "THANK": "THANK YOU",
        "THANKS": "THANK YOU",
        "AM": "I AM",
    }

    parquet_cache: dict[str, pd.DataFrame] = {}
    total_video_frames = 0
    for p in sorted(LANDMARKS_DIR.glob("V*_hand_landmarks.parquet")):
        vid = p.name.split("_")[0]
        df = pd.read_parquet(p)
        parquet_cache[vid] = df
        total_video_frames += len(df)

    raw_coords: list[np.ndarray] = []
    raw_labels: list[str] = []

    for _, seg in wbw.iterrows():
        word_raw = str(seg["word"]).strip().upper()
        label = word_raw if word_raw in class_set else alias_map.get(word_raw)
        if not label or label not in class_set:
            continue
        vid = str(seg["video_id"])
        df = parquet_cache.get(vid)
        if df is None:
            continue
        sub = df[(df["timestamp_sec"] >= float(seg["start_sec"])) & (df["timestamp_sec"] <= float(seg["end_sec"]))]
        for _, row in sub.iterrows():
            pts = row_primary_hand(row)
            if pts is not None:
                raw_coords.append(pts)
                raw_labels.append(label)

    # Ensure I AM also gets V01 I+AM window frames if AM was sparse
    present_labels = set(raw_labels)
    missing = [c for c in classes_40 if c not in present_labels]
    if missing:
        raise RuntimeError(f"Missing target RF classes from 17-video segments: {missing}")

    coords_arr = np.asarray(raw_coords, dtype=np.float32)
    labels_arr = np.asarray(raw_labels, dtype=object)

    idx_all = np.arange(len(labels_arr))
    idx_train, idx_val = train_test_split(
        idx_all, test_size=0.20, random_state=42, stratify=labels_arr
    )

    rng = np.random.default_rng(42)
    X_train_list = []
    y_train_list = []
    for idx in idx_train:
        lbl = str(labels_arr[idx])
        for aug in augment_coords(coords_arr[idx], rng):
            X_train_list.append(extract_features_from_coords(aug))
            y_train_list.append(lbl)

    X_val_list = [extract_features_from_coords(coords_arr[idx]) for idx in idx_val]
    y_val_list = [str(labels_arr[idx]) for idx in idx_val]

    X_train = np.asarray(X_train_list, dtype=np.float32)
    y_train = np.asarray(y_train_list, dtype=object)
    X_val = np.asarray(X_val_list, dtype=np.float32)
    y_val = np.asarray(y_val_list, dtype=object)

    print(
        f"Training RF on {len(parquet_cache)} videos ({total_video_frames} total frames) | "
        f"Matched raw frames={len(coords_arr)} | Train(aug)={len(X_train)} | Val(raw)={len(X_val)} | Classes={len(classes_40)}"
    )

    clf = RandomForestClassifier(
        n_estimators=200,
        max_depth=28,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_val)
    val_acc = float(accuracy_score(y_val, y_pred))
    val_f1 = float(f1_score(y_val, y_pred, average="weighted", zero_division=0))
    print(f"Validation Accuracy={val_acc:.4f}, Weighted F1={val_f1:.4f}, clf.classes_={len(clf.classes_)}")

    OUT_MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, OUT_MODEL, compress=3)

    metrics = {
        "accuracy": round(val_acc, 6),
        "f1_score": round(val_f1, 6),
        "classes": list(clf.classes_),
        "num_classes": len(clf.classes_),
        "num_samples": int(len(X_train) + len(X_val)),
        "raw_frames_matched": int(len(coords_arr)),
        "train_augmented_samples": int(len(X_train)),
        "val_raw_samples": int(len(X_val)),
        "total_video_frames_17_videos": int(total_video_frames),
        "n_estimators": 200,
        "epochs": 0,
        "feature_dim": 72,
        "feature_pipeline": "backend.app.ml.preprocessing.extract_features_from_coords",
        "source_videos": [f"video_{i:02d}.mp4" for i in range(1, 18)],
        "dataset_version": "4.0.0-17videos-word-by-word-aligned",
    }
    with open(OUT_METRICS, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"Saved {OUT_MODEL} ({OUT_MODEL.stat().st_size / (1024*1024):.2f} MB) & {OUT_METRICS}")


if __name__ == "__main__":
    main()
