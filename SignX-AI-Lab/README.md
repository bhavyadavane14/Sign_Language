# SignX-AI-Lab — Dataset Automation, OCR & Hand-Landmark Pipeline

A modular, resumable CPU-optimized computer vision pipeline for extracting candidate Indian Sign Language (ISL) subtitle annotations and MediaPipe hand landmarks from tutorial videos (`dataset/raw_videos/`).

> **Safety & Integrity Guarantees**
> - `dataset/raw_videos/` (original 17 MP4 files) is **never modified**.
> - `dataset/annotations/` (including `V01_verified_annotations.xlsx` and legacy outputs) is **never overwritten or deleted**.
> - Original 6 prototype scripts are preserved verbatim inside `scripts/legacy/`.
> - All new pipeline outputs are written strictly inside `dataset/processed/`.

---

## 1. Folder Structure

```text
SignX-AI-Lab/
├── AUDIT_REPORT.md                  # Detailed audit of legacy scripts, annotations & root causes
├── README.md                        # Usage guide, commands, schemas & limitations
├── models/
│   └── hand_landmarker.task         # MediaPipe HandLandmarker model (downloaded by extract_landmarks.py)
├── dataset/
│   ├── raw_videos/                  # Original 17 MP4 videos (read-only)
│   ├── annotations/                 # Legacy Excel files & V01_verified_annotations.xlsx (read-only)
│   └── processed/                   # All outputs from the improved pipeline
│       ├── inventory/               # dataset_inventory.xlsx / .csv
│       ├── ocr_raw/                 # Per-video full-frame raw OCR observations + resume checkpoints
│       ├── ocr_grouped/             # Per-video spatially grouped blocks + filtered artifact log
│       ├── subtitles_tracked/       # Per-video tracked intervals with ISL category & review status
│       ├── landmarks/               # Per-video MediaPipe 21-point dual-hand landmarks (.parquet/.csv/.json)
│       ├── summary/                 # dataset_summary.xlsx / .json and all_tracked_subtitles.xlsx
│       └── logs/                    # pipeline.log
└── scripts/
    ├── config.py                    # Central configuration & path constants
    ├── inspect_dataset.py           # Video inventory & frame readability verifier
    ├── extract_ocr_observations.py  # Adaptive full-frame EasyOCR with checkpoint/resume
    ├── group_subtitles.py           # Resolution-adaptive spatial grouping & artifact tagging
    ├── track_subtitles.py           # Position-aware temporal tracking & ISL role classification
    ├── process_dataset.py           # End-to-end resumable orchestrator & summary builder
    ├── extract_landmarks.py         # MediaPipe HandLandmarker (21 landmarks x 2 hands)
    └── legacy/                      # Verbatim copies of the 6 original scripts
```

---

## 2. Environment Setup

All required packages (`opencv-python`, `easyocr`, `mediapipe==1.0.1`, `torch`, `pandas`, `openpyxl`, `pyarrow`, `tqdm`) are installed in Python 3.14.4:

```powershell
$PY = "C:\Users\Bhavya Davane\AppData\Local\Python\pythoncore-3.14-64\python.exe"
```

*(Note: `.venv/` in the project root contains only `pip`; run the commands below using `$PY` or your configured Python 3.14.4 environment.)*

---

## 3. Exact Commands

### A. Run the Full End-to-End OCR & Subtitle Pipeline (All 17 Videos)
Resumes automatically from checkpoints and skips already-completed videos:
```powershell
& $PY scripts\process_dataset.py --workers 3 --threads 4
```

Run on specific videos only or force re-processing:
```powershell
& $PY scripts\process_dataset.py --video-ids V01 V04 V14 --force
```

Single-worker sequential mode (uses 8 PyTorch threads):
```powershell
& $PY scripts\process_dataset.py --workers 1 --threads 8
```

Dense fixed-interval sampling instead of adaptive boundary refinement:
```powershell
& $PY scripts\process_dataset.py --mode dense --sample-interval 0.5 --workers 3 --threads 4
```

### B. Run Individual Pipeline Stages
1. **Inspect raw videos (`dataset_inventory.xlsx`)**:
   ```powershell
   & $PY scripts\inspect_dataset.py
   ```
2. **Extract raw full-frame OCR observations**:
   ```powershell
   & $PY scripts\extract_ocr_observations.py --video-id V01
   ```
3. **Group OCR detections into coherent lines & blocks**:
   ```powershell
   & $PY scripts\group_subtitles.py --force
   ```
4. **Track captions over time & classify ISL review status**:
   ```powershell
   & $PY scripts\track_subtitles.py --force
   ```

### C. Extract MediaPipe Hand Landmarks (Separate Module)
Extract 21 landmarks for both hands (with `--download-model` on first run):
```powershell
# Single video (Parquet, full FPS)
& $PY scripts\extract_landmarks.py --video-id V01 --format parquet --download-model

# All 17 videos (Parquet, full FPS)
& $PY scripts\extract_landmarks.py --format parquet --download-model

# Faster uniform sampling (e.g., 15 FPS) saved as CSV or JSON
& $PY scripts\extract_landmarks.py --sample-fps 15 --format csv
```

### D. Step 2 Validation & Step 3 Preprocessing
```powershell
# Step 2: Validate OCR annotations and extracted MediaPipe landmarks
& $PY scripts\validate_dataset.py

# Step 3: Build (30, 140) sequence arrays, video-grouped splits, and metadata
& $PY scripts\preprocess_dataset.py

# Run verification tests (dimensions, masks, bijection, zero split leakage, reproducibility)
& $PY -m pytest -v tests\test_preprocessing.py
```

### E. Google Colab Training Preparation (Data Loading Only — No Model Trained Here)
Upload `dataset/processed/sequences/` and `dataset/processed/metadata/` to Google Drive (e.g. `MyDrive/SignX-AI-Lab/processed/`) and load cleanly in Colab:
```python
from google.colab import drive
drive.mount("/content/drive")

import json, numpy as np, pandas as pd
from pathlib import Path

BASE = Path("/content/drive/MyDrive/SignX-AI-Lab/processed")
X_train = np.load(BASE / "sequences/X_train.npy")  # (435, 30, 140)
y_train = np.load(BASE / "sequences/y_train.npy")
X_val   = np.load(BASE / "sequences/X_val.npy")    # (37, 30, 140)
y_val   = np.load(BASE / "sequences/y_val.npy")
X_test  = np.load(BASE / "sequences/X_test.npy")   # (36, 30, 140)
y_test  = np.load(BASE / "sequences/y_test.npy")

class_map = json.loads((BASE / "metadata/class_mapping.json").read_text())
manifest  = pd.read_csv(BASE / "metadata/split_manifest.csv")
```

---

## 4. Pipeline Design Highlights

1. **Full-Frame, Resolution- & Color-Agnostic OCR (`extract_ocr_observations.py`)**:
   - Uses sequential `cap.grab()` + selective `cap.retrieve()` instead of slow per-frame `CAP_PROP_POS_MSEC` seeking.
   - Runs EasyOCR at native video resolution (`canvas_size=1280`, `low_text=0.4`, `min_size=5`, `quantize=False`) — eliminating the 4x pixel-area `2x` upscaling and harsh `convertScaleAbs` contrast distortion that previously caused ~3–4x CPU slowdown and t-shirt noise hallucinations.
   - **Adaptive Boundary Refinement**: Evaluates coarse frames every `1.0s` (skipping identical static frames via thumbnail MAD) and automatically evaluates buffered intermediate `0.5s` frames whenever text changes, giving `0.5s` timestamp precision with ~35–40% fewer EasyOCR calls.
   - **Incremental Checkpointing**: Streams per-frame results to `*.partial.jsonl` so `KeyboardInterrupt` / restarts resume from the last processed frame.

2. **Spatial Grouping & Non-Caption Artifact Tagging (`group_subtitles.py`)**:
   - Tags (and separates into `kept_for_tracking=False` with `filter_reason`) `@silentsigns111` watermarks, upper-corner `LEFT HAND`/`RIGHT HAND` badges, very low-confidence fragments (`< 0.30`), and mid-torso low-confidence t-shirt noise — while preserving every raw detection for auditability.
   - Groups remaining boxes horizontally into lines (normalized Y & X thresholds) and vertically into coherent multi-line blocks while keeping distinct banners (e.g., `Repeat With Me`) separate from sign labels.

3. **Position-Aware Tracking & ISL Sign Validation (`track_subtitles.py`)**:
   - Tracks blocks across frames using both normalized spatial proximity/IoU and text similarity so concurrent top-bar instructions and bottom-bar sign captions never merge.
   - Prevents merging short root signs into progressive longer phrases (`Nice` vs `Nice to meet you`).
   - Classifies each interval into `individual_sign`, `multi_sign_phrase`, `introductory_sentence`, `explanatory_instruction`, `demonstration_note`, or `uncertain`, with `review_status` (`candidate_sign`, `needs_review`, `likely_non_sign`) and a blank `verified_sign_label` column for human annotation.

4. **Dual-Hand Landmark Extraction (`extract_landmarks.py`)**:
   - Uses `mediapipe.tasks.python.vision.HandLandmarker` (`RunningMode.VIDEO`, `num_hands=2`).
   - Outputs 184 columns per sampled frame: `video_id`, `filename`, `frame_index`, `timestamp_sec`, `num_hands_detected`, `handedness_conflict`, per-hand `present`, `confidence`, and all 21 `(x, y, z, vis)` normalized landmarks for `left` and `right` hands (`NaN` when absent).

---

## 5. Remaining Limitations

1. **Subtitle Intervals ≠ Exact Gesture Boundaries**: On-screen captions often appear slightly before or linger after the signer's hand articulation; human review is required to mark exact sign onset/offset frames before model training.
2. **Mirrored Selfie Videos & Handedness**: Several `@silentsigns111` videos are front-camera mirrored (visible in backwards t-shirt text and explicit `LEFT HAND`/`RIGHT HAND` labels). MediaPipe `HandLandmarker` predicts unmirrored camera handedness; downstream training must account for camera mirroring consistently.
3. **Graphic / Sticker & T-Shirt Text**: Decorative stickers (e.g., `CAN WE GO ON A DATE` collage, cat speech bubbles) or high-confidence mirrored t-shirt letters can still enter as `uncertain` (`needs_review`) intervals and must be filtered during human verification.
4. **MediaPipe `visibility` / `presence` Per-Landmark Fields**: In MediaPipe `1.0.1` `HandLandmarker`, `NormalizedLandmark.visibility` and `.presence` return `None` (`NaN` in output); per-hand reliability is tracked via `left_confidence` / `right_confidence` (from `handedness` score) and `left_present` / `right_present`.
5. **CPU Execution Speed**: Full-frame CRAFT+CRNN on CPU (`torch 2.15.0+cpu`) still takes ~1.5–4.5s per OCR call depending on thread/worker count; GPU acceleration (`ocr_gpu=True`) is recommended when processing much larger datasets.
