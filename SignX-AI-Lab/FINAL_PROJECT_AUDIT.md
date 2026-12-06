# Sign X — Complete Two-Project Engineering Audit

**Audit Date:** 2026-12-06  
**Audited Directly From Source Files & Live Execution (Zero Assumptions)**  
**Project 1 (ML / Dataset Lab):** `C:\Users\Bhavya Davane\OneDrive\Desktop\Bhavya\Capstone Project\SignX-AI-Lab`  
**Project 2 (Sign X App):** `C:\Users\Bhavya Davane\OneDrive\Desktop\Bhavya\Capstone Project\Sign_Language-main\Sign_Language-main`  
*(Note: `Sign_Language-main` is nested inside an outer zip extraction wrapper `../Sign_Language-main/Sign_Language-main/`. `../Sign_language/` contains only `Sign_language_website.zip`.)*

---

## 1. Executive Summary of True Project State

| Subsystem | Documented / Claimed State | Verified Reality | Risk / Action Required |
| :--- | :--- | :--- | :--- |
| **Approved Training Data (`SignX-AI-Lab`)** | `6` `U`/`Y` candidates inspected in `human_review_v2`; `77` `Likely_Valid_Isolated` candidates overall | **`0` human-approved samples.** `signx_u_y_review_summary_v2.xlsx` and `approved_annotations_template.csv` have blank `Final verified label` and `Correct ISL meaning? = Pending human confirmation`. | Human review sign-off + multi-video/multi-signer collection needed before final model training. |
| **Trained LSTM V1 / V2 Checkpoints** | Referenced in Experiment 1 & Experiment 2 reports (`colab_ready/`, `colab_ready_v2/`) | **No trained `.pt`/`.pth` checkpoints exist anywhere locally.** `SignX-AI-Lab/models/` contains only `hand_landmarker.task`. Experiment 2 (`colab_ready_v2`) scored `0/9` (`0%`) on held-out test due to OCR label errors (`4/9`), boundary mismatches (`5/9`), padding-length leakage (`col 136`), and class imbalance. | Keep Experiment 1/2 assets untouched as historical baseline; build Experiment 3/4 training pipeline strictly gated on approved data. |
| **Sign X Backend ML Adapter (`Sign_Language-main`)** | `MODEL_STATUS.md` claims TensorFlow `.h5` (36 classes); `README.md` claims PyTorch Bi-LSTM (`isl_bilstm_best.pth`, 61 classes, `225` features) | **Active loaded model is Random Forest (`backend/model/trained_model/sign_language_rf_model.joblib`, `40` classes, `72` single-frame features).** Both `signx_model.h5` and `isl_bilstm_best.pth` are **absent on disk**. Furthermore, `scikit-learn`/`joblib` are missing from `backend/requirements.txt` and `asyncpg` is absent (SQLite fallback active). | Preserve `.joblib` RF fallback untouched; add clean sequence-model adapter supporting validated `SignX-AI-Lab` PyTorch `(T, 139)` / `(T, 140)` temporal checkpoints via `SIGNX_SEQUENCE_MODEL_DIR` / `MODEL_PATH` without breaking existing `/api/*` contracts. |
| **Sign X Frontend (`Sign_Language-main`)** | React 18 + TypeScript + Vite + Capacitor UI (`Translator.tsx`, `useMediaPipeHands.ts`, `ModelInformation.tsx`) | **`node_modules/` is not installed locally** (`npm run build` fails on missing `tsc`). `useMediaPipeHands.ts` runs MediaPipe (`maxNumHands: 2`), draws green skeletons, runs an **8-sign client-side heuristic** (`handGestureRecognizer.ts`), and sends **only 1 hand (`21` landmarks)** throttled every `180ms` to `/api/translate/predict`. `ModelInformation.tsx` still hardcodes stale "36 classes / TensorFlow CNN" copy. | Forward two-hand landmark packets + handedness cleanly alongside legacy single-hand `landmarks`, handle `uncertain` / `no_hand` / cooldown states cleanly, and expose real backend `/api/model/info`. |
| **Backend Automated Tests (`Sign_Language-main`)** | `14` tests across `tests/backend/` pass in `0.47s` | **All `14` existing tests are empty `assert True` stubs** (verified by reading `test_health.py`, `test_translator.py`, `test_model_adapter.py`). | Keep existing files or upgrade them cleanly and add comprehensive real API, model-adapter, thresholding, duplicate-suppression, and end-to-end tests. |

---

## 2. Detailed Component Inspection

### 2.1 Project 1: `SignX-AI-Lab`
- **Raw Data & Landmarks:** `17` videos (`V01`–`V17`, `25,831` frames) in `dataset/raw_videos/` paired with validated parquet files in `dataset/processed/landmarks/`. All `17` videos come from a single creator (`@silentsigns111`).
- **Preprocess & Historical Experiments:**
  - `scripts/preprocess_dataset.py` fixes the earlier 2D-vs-3D palm-scale bug (`palm_scale_mode="3d"`, `min_palm_scale=0.02`, wrist-relative origins pinned at `0.0`, `140` features per frame: `0:3` left wrist, `3:6` right wrist, `6:10` inter-hand displacement+distance, `10:73` left palm 21x3, `73:136` right palm 21x3, `136` `frame_valid_mask`, `137:140` hand-presence masks).
  - `dataset/processed/colab_ready/` (v1) and `dataset/processed/colab_ready_v2/` (v2, 3D normalized) remain intact and untouched. Both use unverified OCR labels.
  - `SignX-AI-Lab` existing pytest suite: **`17 passed in 19.31s`** (`tests/test_colab_ready_v2.py`, `tests/test_human_review_and_approved_pipeline.py`, `tests/test_preprocessing.py`).
- **Human Verification v2 (`dataset/processed/human_review_v2/`):**
  - Audited `6` candidate `U`/`Y` intervals against raw `25/30fps` frames: `V05_T022` (`Trim Needed` `40.85–43.75s`), `V05_T026` (`Rejected`, rapid `Y->O->U`), `V09_T006` (`Pending` `6.00–7.50s`), `V09_T012` (`Trim Needed` `10.70–11.40s`), `V05_T019` (`Trim Needed` `32.50–35.00s`), `V11_T008` (`Trim Needed` `17.15–18.85s`).
  - **Approved Pipeline (`scripts/prepare_approved_dataset.py`)**: Dry-run verified against `approved_annotations_template.csv` and `signx_u_y_review_summary_v2.xlsx`: returns `status: "blocked_no_approved_samples"`, `approved_count: 0`, `excluded_count: 6`.
  - **Colab Notebook Scaffold**: `notebooks/SignX_Experiment3_Approved.ipynb` exists (valid JSON nbformat v4.5, unexecuted); supersedes into complete `SignX_Final_Experiments_3_4.ipynb`.

### 2.2 Project 2: `Sign_Language-main/Sign_Language-main`
- **Backend Entry & Endpoints (`backend/app/main.py`, `backend/app/api/*.py`):**
  - `GET /` and `GET /health` -> `200 {'status': 'healthy', 'model_status': 'loaded', 'version': '1.0.0'}`
  - `POST /api/translate/frame` & `POST /api/translate/predict` -> accepts `FrameRequest(frame: str | None, image: str | None, landmarks: Any | None, session_id: str | None)`
  - `POST /api/translate/session/reset` -> clears `SentenceBuilder`
  - `GET /api/translate/status` -> returns engine status, model info, sentence state
  - `GET /api/model/info` -> returns `{'success': True, ...model_info}`
  - `GET /api/isl/resources`, `/api/auth/*`, `/api/chat/*`, `/api/speech/*`, `/api/history/*`, `/api/users/*`
- **Inference Flow (`backend/app/ml/`):**
  - `InferenceEngine.process_frame()` decodes base64 JPEG -> extracts `21x3` single hand via `HandLandmarker`/`mp.solutions.hands` -> computes `72` single-hand invariant features (`canonicalize_landmarks`) -> predicts via RF `.joblib`.
  - `InferenceEngine.process_landmarks()` currently reads only **one hand (`21x3`)** and returns early on low confidence **without resetting** `SentenceBuilder` (`_current_count` stays stale!).
  - **`ConfidenceManager`**: default `0.6`, instantiated at `0.4` inside `InferenceEngine`.
  - **`SentenceBuilder`**: stability threshold (`2` in engine, `5` default class), consecutive duplicate suppression + cooldown (`1.0s`).
  - **Feature Schema Gap for SignX-AI-Lab Temporal Models:** `SignX-AI-Lab` Experiments 3 & 4 use **2-hand `(T=30, 139)` 3D-palm-normalized temporal sequences** (`build_frame_features` without mask col `136` + valid sequence lengths), NOT single-frame single-hand `72` features or legacy `225` hand+pose vectors. A **temporal sequence compatibility adapter + frame landmark buffer** is required so existing `POST /api/translate/predict` works seamlessly with both temporal `.pt` bundles and legacy `.joblib` fallback.
- **Frontend Capture & API Integration (`frontend/src/`):**
  - `useCamera.ts`: enumerates `videoinput` devices, filters virtual cameras (`OBS`, `Smart Connect`, etc.), starts WebRTC stream (`640x480@30fps`) with fallback to `facingMode: 'user'`.
  - `useMediaPipeHands.ts`: loads `@mediapipe/hands@0.4.1675469240` (`maxNumHands: 2`), overlays green reticle, votes across `handGestureRecognizer.ts` (client heuristic) and `/api/translate/predict` (`primaryHand` only, ignoring 2nd hand and handedness!).
  - `Translator.tsx`: auto-starts camera on mount, applies a `600ms` hold-to-confirm UI timer + `3s` duplicate cooldown + speech synthesis + local history persistence.
