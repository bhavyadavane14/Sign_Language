# Sign X — Model Retraining, Accuracy Audit & Live Detection Final Report

**Date:** 2026-12-06  
**Repository:** `https://github.com/bhavyadavane14/Sign_Language` (branch `main`)

---

## 1. Phase 1 Audit: Original Model & Root Causes of Detection Issues

- **Currently Deployed Production Model on Website:** Legacy scikit-learn Random Forest (`backend/model/trained_model/sign_language_rf_model.joblib`, `35,291,499` bytes / `33.66 MB`, `40` classes, evaluated in `backend/model/trained_model/evaluation_metrics.json` on `41,629` static frames from `5` legacy videos).
- **Bi-LSTM / Bi-GRU Checkpoints on Disk:**
  - `model/isl_bilstm/isl_bilstm_best.pth`: **Absent** both locally and in `origin/main` (only `label_map.json`, `landmark_mean.npy`, `landmark_std.npy`, `live_test.py`, and `.task` files exist).
  - `backend/model/signx_temporal/signx_temporal_model.pt`: **Absent** (`backend/model/signx_temporal/` contains only `README.md`).
- **Root Causes of Unreliable & Inconsistent Live Detection:**
  1. **No Validated Temporal Weights Exist:** The website currently runs only the static single-frame RF fallback (`40` legacy classes, no temporal sequence modeling across `@silentsigns111` dynamic signs), exposed non-silently via `/health` (`temporal_model_ready: false`, `deployment_mode: "development_legacy_fallback"`) and console warning telemetry.
  2. **Clothing / Background False Hand Locks:** `useMediaPipeHands.ts` previously ran `modelComplexity: 0` (`hand_landmark_lite.tflite`) with `minDetectionConfidence: 0.50`, `minTrackingConfidence: 0.50`, and no `multiHandedness[idx].score` or anatomical hand validation, allowing shirt collars, neck shadows, and clothing folds to trigger green reticles and predictions.
  3. **Feature / Training Pipeline Status:** Temporal training expects `139` non-mask 3D palm-normalized features matching `backend/app/ml/temporal_adapter.py` (`build_signx_frame_features_139`).

---

## 2. Phase 2 Audit: Dataset Sample Count, Class Distribution & Blocker

All **17 source videos** (`V01`–`V17`, `71.22 MB` total) in `SignX-AI-Lab/dataset/raw_videos/` come from **1 single creator (`@silentsigns111`)**, so signer-independent generalization cannot be established from this dataset alone.

### Approved vs. Unverified Annotation Counts
- **`SignX-AI-Lab/dataset/processed/human_review_v2/approved_annotations_template.csv`:** `6` priority `U`/`Y` candidate rows (`3 Trim Needed`, `1 Rejected`, `1 Pending`, `1 Trim Needed`) — **`0` Approved**.
- **`SignX-AI-Lab/dataset/processed/validated_annotations.csv`:** `720` OCR-tracked intervals (`718 needs_review`, `2 verified_no`) — **`0` human-approved labels** (`Manual Training Flag`: `708 Unverified`, `10 Review`, `2 No`).
- **`SignX-AI-Lab/human_annotation_review.xlsx`:** `0` approved rows in `Priority_U_Y_Verification` (`6`) and `Likely_Valid_Isolated_77` (`77`).
- **Approval Gate Dry-Run (`prepare_approved_dataset.py --dry-run`):** Returned `status: "blocked_no_approved_samples"`, `total_input_rows: 6`, `approved_count: 0`, `excluded_count: 6`.

### Class Distribution Across `Likely_Valid_Isolated` (`77` Unverified OCR Intervals, `63` Candidate Classes)
| Distinct Source Videos | Number of Candidate Classes | Example Classes & Video Coverage | Suitability for 3-Way Video Split (`Train/Val/Test`) |
| :---: | :---: | :--- | :--- |
| **`>= 3` videos** | **`0`** | None | **0 classes eligible** |
| **`2` videos** | **`2`** | `U` (`4` raw / `3` usable in `V05, V09`), `Y` (`2` in `V05, V11`) | Pilot only after human approval; cannot populate all 3 splits |
| **`1` video** | **`61`** | `0`, `CAN`, `K`, `M`, `N`, `P`, `Shocked`, `Today`, `V`, `W` (`2` ea in single video); `1–10`, `A–X` rest (`1` ea) | **Cannot be cross-video validated**; requires `>= 2` additional independent videos & new signers per class |

**Training Gate Outcome (Strict Compliance):** Supervised retraining of Bi-LSTM and Bi-GRU on `SignX-AI-Lab` **was intentionally halted (`approved_count == 0`)**. Unverified OCR subtitles (`colab_ready/`, `colab_ready_v2/`, `sequences/`) were NOT promoted to ground truth, and no synthetic or fabricated labels were created.

---

## 3. Phases 3 & 4: Feature Extraction Parity & Training-Only Augmentation

- **17-Video 139-D Feature Parity Check:** Tested `SignX-AI-Lab/scripts/preprocess_dataset.py::build_frame_features` (`139` non-mask slice) against `backend/app/ml/temporal_adapter.py::build_signx_frame_features_139` across `170` hand frames sampled from all `17` `@silentsigns111` Parquet files: **`max_abs_diff = 0.00000024`** (`139` features unchanged; `72` RF features unchanged).
- **Training-Only Augmentation (`SignX-AI-Lab/scripts/preprocess_dataset.py::augment_training_sequence`):** Updated to include small 2D camera-plane rotation (`±6°` around each wrist center) and mild frame dropping (`frame_drop_prob = 0.05` on sequences with `>= 10` valid frames, packing remaining valid frames cleanly) alongside temporal speed warp, isotropic scale `(0.95, 1.05)`, translation (`shift_std = 0.015`), and Gaussian noise (`0.005`), without horizontal mirroring so left/right handedness stays intact. Augmentation runs **only** on training splits after video-disjoint grouping.

---

## 4. Phases 5 & 6: Model Configuration, Comparison & CPU Latency

Because `approved_count == 0` blocks real-data supervised training, **zero trained Bi-LSTM/Bi-GRU accuracy metrics, confusion matrices, or per-class F1 scores are claimed**. Infrastructure specs and measured CPU inference latency:

- **Configured Notebook (`SignX-AI-Lab/notebooks/SignX_Production_Training.ipynb`):**
  - `MaskedRecurrentSignClassifier` (`LayerNorm(139)` -> 2-layer Bidirectional `LSTM` or `GRU` -> masked mean + max pooling -> linear classifier)
  - Optimizer `AdamW` (`lr=1e-3`, `weight_decay=1e-3`), `ReduceLROnPlateau`, early stopping (`patience=15`, `max_epochs=100` up to 150 budget), gradient clipping (`1.0`), `SEED=42`, best-validation checkpoint selection.
- **Measured CPU Latency (Single-Sample Sequence/Frame Benchmark):**
  - Active RF Fallback (`backend/model/trained_model/sign_language_rf_model.joblib`, `40` classes, `33.66 MB`): **`34.904 ms`** per frame.
  - `MaskedRecurrentSignClassifier('lstm')` (`69,912` params, untrained latency benchmark only): **`1.655 ms`** per 30-frame sequence.
  - `MaskedRecurrentSignClassifier('gru')` (`52,568` params, untrained latency benchmark only): **`3.647 ms`** per 30-frame sequence.
- **Production Model Status:** No synthetic/unverified `signx_temporal_model.pt` was placed in `backend/model/signx_temporal/`. The active `.joblib` RF fallback remains explicitly declared via `/health`, `/api/model/info`, and frontend console warnings (never disguised as a temporal Bi-LSTM/GRU model).

---

## 5. Phases 7 & 8: Live Camera Detection, Interference Fix & Scenario Results

- **Frontend Pipeline Fixes (`frontend/src/hooks/useMediaPipeHands.ts`, `frontend/src/services/handGestureRecognizer.ts`):**
  - Switched MediaPipe Hands to `modelComplexity: 1` (`hand_landmark_full.tflite`), `minDetectionConfidence: 0.72`, `minTrackingConfidence: 0.68`.
  - Added empirical hand geometry & confidence filter `isValidDetectedHand` (`handednessScore >= 0.68`, `>= 16/21` landmarks in frame, `0.028 <= palmScale <= 0.48`, `0.045 <= bboxMax <= 0.75`, `bboxMin >= 0.018`, `aspect <= 6.5`, non-collapsed finger bone chains).
  - Added `2`-frame entry confirmation (`entryConfirmStreakRef >= 2`), EMA smoothing (`alpha = 0.65`) with anti-teleport reset, `2`-vote dominant prediction agreement (`maxCount >= 2`), and automatic buffer + `/api/translate/session/reset` cleanup on hand exit.
- **Backend Preprocessing Fixes (`backend/app/ml/preprocessing.py`, `temporal_adapter.py`, `inference.py`):**
  - Raised MediaPipe detection thresholds to `0.65` and added `is_valid_hand_landmarks` + collapsed-span rejection.
- **Live Camera & Scenario Test Results (`tests/backend/test_interference_prevention.py` + Live Chromium Y4M Tests):**
  - **User Collar/Shirt Screenshot (No Hand):** `predict_calls=0`, no green reticle overlay, UI remained `"Waiting for sign..."`.
  - **Dark/Light Clothing, Plain Background & 2-Hand Real Video Frames (`video_01.mp4`, `video_07.mp4`):** Valid landmarks extracted cleanly into `(1, 72)` and `(139,)` representations.
  - **Dark/Light Striped Shirt Texture & Zero-Hand Torso Frames:** Returned `hand_detected=False`, `prediction_status="no_detection"`, `sign=None`.
  - **Partial Edge-Clipped Hand / Collapsed Collar Landmarks / Low Confidence (`0.51`):** Rejected before inference (`no_detection`).
  - **Hand Entering & Leaving Frame:** Live Chromium dark-clothing sequence ran `predict` during active two-hand frames (`5` calls) and triggered `/api/translate/session/reset` (`3` calls) cleanly after exit.

---

## 6. Automated Test Results (After Final Code Edits)

| Suite | Command | Outcome |
|---|---|---|
| Backend + AI-Lab tests | `python -m pytest -v tests/ SignX-AI-Lab/tests/` | **69 passed, 0 failed** (`49.03s`) |
| TypeScript & Vite build | `cd frontend && npm run build` | **Passed** (`0` errors in `10.09s`) |
| Frontend contract checks | `node tests/frontend/run_frontend_checks.mjs` | **8 passed, 0 failed** (`34.39ms`) |
| Live Chromium E2E tests | Y4M collar no-hand + dark-clothing enter/leave | **Passed** (`predict=0` on collar; `predict=5, reset=3` on dark enter/leave) |

---

## 7. Exact Paths, GitHub Push & Remaining Blockers

- **Active Fallback Checkpoint:** `backend/model/trained_model/sign_language_rf_model.joblib`
- **Target Temporal Production Path (Awaiting Real Training After Approvals):** `backend/model/signx_temporal/` (`signx_temporal_model.pt`)
- **UI Preservation:** Zero changes made to UI layout, colors, typography, buttons, logo, animations, or navigation.
- **Git Status:** Changes committed cleanly on local `main` (without `.env`, secrets, `node_modules`, `.venv`, `__pycache__`, or >300 MB regenerable review PNG caches). Outbound push from this host depends on `github.com:443` network reachability.
- **Blockers & Required Manual Next Steps:**
  1. Complete human visual review and explicitly mark `Approval status = Approved` with verified ISL labels in `SignX-AI-Lab/dataset/processed/human_review_v2/approved_annotations_template.csv` / `human_annotation_review.xlsx`.
  2. Collect recordings from `>= 2–3` additional distinct signers across `>= 3` videos per target class so 3-way video/signer splits can be evaluated reliably.
  3. Re-run `prepare_approved_dataset.py` -> execute `SignX_Production_Training.ipynb` on Colab T4 GPU -> export real `signx_temporal_model.pt` + metrics into `backend/model/signx_temporal/`.
  4. Push local `main` commits to GitHub once internet access to `github.com:443` is available, then perform a physical webcam smoke test in Chrome.
