# Sign X — Google Colab Training Preparation Guide

This guide explains how to upload, load, and verify the compact multi-video experimental dataset located at `dataset/processed/colab_ready/` for a small Google Colab training run.

> **Critical Warnings Before Training**
> 1. **Unverified OCR Labels:** None of the 12 candidate classes have completed manual ISL verification. Labels `How` and `Is` (and some individual clips of `A`, `2`, `5`) were flagged in [ai_review_report.md](dataset/processed/priority1_ai_review/ai_review_report.md) as possible intro/connector fragments or t-shirt OCR noise.
> 2. **Small Proof-of-Concept Size:** The dataset contains `32` base intervals (`85` training sequences with 4x train-only augmentation, `6` validation sequences, `9` test sequences) across `12` classes. It is suitable **only** for a small experimental / pipeline-sanity run — not a production ISL classifier.
> 3. **Single-Creator Dataset:** All 17 source videos come from `@silentsigns111`. Do **not** claim signer-independent generalization from experiments on this dataset.
> 4. **Two-Video Class Ceiling:** 11 of the 12 classes appear in only 2 source videos (`A` appears in 3). Under strict video-level splitting (zero video leakage), `Train` covers all `12` classes (`0` unseen classes in `Val` or `Test`), while `Val` (`5` classes) and `Test` (`7` classes) evaluate complementary subsets of those `12` classes (`A` appears in both `Val` and `Test`).

---

## 1. Files to Upload to Google Drive

Upload the entire folder `dataset/processed/colab_ready/` (or zip it first) to Google Drive, e.g. `MyDrive/SignX-AI-Lab/colab_ready/`:

```text
colab_ready/
├── X_train.npy                 # float32, shape (85, 30, 140)
├── X_val.npy                   # float32, shape (6, 30, 140)
├── X_test.npy                  # float32, shape (9, 30, 140)
├── y_train.npy                 # int64,   shape (85,)
├── y_val.npy                   # int64,   shape (6,)
├── y_test.npy                  # int64,   shape (9,)
├── class_mapping.json          # 12 candidate classes (exact-case preserved)
├── dataset_metadata.csv        # All 720 validated intervals (included vs excluded + reason)
├── preprocessing_config.json   # Feature layout, thresholds, split videos, seed=42
├── split_manifest.csv          # Provenance of every exported sequence (is_augmented, video_id)
└── colab_dataset_report.md     # Audit, split counts, and exclusion breakdown
```

Local PowerShell zip helper (optional):
```powershell
Compress-Archive -Path dataset\processed\colab_ready\* -DestinationPath dataset\processed\signx_colab_ready.zip -Force
```

---

## 2. Loading Arrays in Google Colab

```python
from google.colab import drive
drive.mount("/content/drive")

import json
from pathlib import Path
import numpy as np
import pandas as pd

DATA_DIR = Path("/content/drive/MyDrive/SignX-AI-Lab/colab_ready")
# If you uploaded a zip instead:
# !mkdir -p /content/colab_ready && unzip -q "/content/drive/MyDrive/SignX-AI-Lab/signx_colab_ready.zip" -d /content/colab_ready
# DATA_DIR = Path("/content/colab_ready")

X_train = np.load(DATA_DIR / "X_train.npy")
y_train = np.load(DATA_DIR / "y_train.npy")
X_val   = np.load(DATA_DIR / "X_val.npy")
y_val   = np.load(DATA_DIR / "y_val.npy")
X_test  = np.load(DATA_DIR / "X_test.npy")
y_test  = np.load(DATA_DIR / "y_test.npy")

class_map = json.loads((DATA_DIR / "class_mapping.json").read_text(encoding="utf-8"))
prep_cfg  = json.loads((DATA_DIR / "preprocessing_config.json").read_text(encoding="utf-8"))
manifest  = pd.read_csv(DATA_DIR / "split_manifest.csv")

print("X_train:", X_train.shape, "y_train:", y_train.shape)
print("X_val:  ", X_val.shape,   "y_val:  ", y_val.shape)
print("X_test: ", X_test.shape,  "y_test: ", y_test.shape)
print("Num classes:", class_map["num_classes"], "Labels:", list(class_map["label_to_index"].keys()))
assert np.isfinite(X_train).all() and np.isfinite(X_val).all() and np.isfinite(X_test).all()
```

---

## 3. Tensor Shape, Feature Layout & Model Input Dimensions

- **Input tensor shape:** `(batch_size, 30, 140)` (`T = 30` time steps, `F = 140` features/frame, `float32`)
- **Output classes:** `12` (`['0', '2', '5', 'A', 'A-R', 'ARPITA', 'How', 'Is', 'T', 'Today', 'U', 'Y']`)
- **Suggested model input dimensions:** `input_shape = (30, 140)` (e.g., BiLSTM / GRU / 1D-CNN / Temporal Transformer with `in_features=140`, `seq_len=30`, `num_classes=12`).
  - You can pass column `136` (`frame_valid_mask`) as a padding mask (`src_key_padding_mask = (X[:, :, 136] == 0)` in PyTorch or `Masking` in Keras).

| Feature Indices | Dims | Description |
| :--- | ---: | :--- |
| `0:3` | 3 | Left wrist `(x, y, z)` in frame space (`0` when absent) |
| `3:6` | 3 | Right wrist `(x, y, z)` in frame space (`0` when absent) |
| `6:10` | 4 | Inter-hand displacement `(rw - lw)` `(dx, dy, dz)` + Euclidean distance (`0` if `<2` hands) |
| `10:73` | 63 | Left hand `21 x (x, y, z)` palm-scale-normalized pose (`0` when absent) |
| `73:136` | 63 | Right hand `21 x (x, y, z)` palm-scale-normalized pose (`0` when absent) |
| `136:140` | 4 | Binary masks: `[frame_valid_mask, left_present, right_present, both_present]` |

---

## 4. Sample Counts & Splits Summary

- **Train:** `7` source videos (`V03, V04, V09, V10, V11, V13, V15`) → `17` base sequences → **`85` sequences** (with 4x train-only augmentation), covering all **`12 / 12`** classes.
- **Validation:** `2` source videos (`V05, V07`) → **`6` unaugmented sequences**, covering `5` seen classes (`0, A, How, U, Y`).
- **Test:** `3` source videos (`V08, V12, V16`) → **`9` unaugmented sequences**, covering `7` seen classes (`2, 5, A, A-R, Is, T, Today`).

---

## 5. Exact Local Reproduction Command

```powershell
$PY = "C:\Users\Bhavya Davane\AppData\Local\Python\pythoncore-3.14-64\python.exe"
& $PY scripts\export_colab_dataset.py
```
