# Sign X — Complete System Architecture (`SIGNX_SYSTEM_ARCHITECTURE.md`)

**Date:** 2026-12-06  
**Project Root:** `Sign_Language-main/Sign_Language-main`  
**AI Lab Workspace:** `SignX-AI-Lab/` (integrated inside project root)  
**Active Corpus:** 17 videos from single creator `@silentsigns111` (`SignX-AI-Lab/dataset/raw_videos/video_01.mp4` .. `video_17.mp4`)  
**Temporal Model Readiness:** `false` (`development_legacy_fallback` active until human-approved Colab training produces genuine `signx_temporal_model.pt` weights)

---

## 1. End-to-End Architecture Overview

```text
+-----------------------------------------------------------------------------------+
|                        React + TypeScript + Vite + Capacitor                      |
|                                                                                   |
|  [Translator.tsx]                                  [LearnFromHere.tsx]            |
|   ├── useCamera.ts (getUserMedia, permissions)      ├── 17-video selector grid    |
|   ├── useMediaPipeHands.ts (2-hand + handedness)    ├── HTML5 <video> + error UI  |
|   ├── 30-frame client buffer & session_id           └── Fetches /api/learning/*   |
|   ├── Hold-to-confirm (600ms) + anti-ping-pong                                    |
|   └── ttsService.ts (Web Speech API / gTTS)                                       |
+-----------------------------------------+-----------------------------------------+
                                          | HTTPS / REST (Axios)
                                          v
+-----------------------------------------------------------------------------------+
|                              FastAPI Backend (backend/app/)                       |
|                                                                                   |
|  [main.py] -> /health (reports temporal_model_ready & deployment_mode)            |
|  [api/learning.py] -> GET /api/learning/videos, /api/learning/videos/{id}/stream  |
|  [api/translator.py] -> /translate/predict, /translate/frame, /translate/sequence |
|                         /translate/status, /translate/session/reset, /model/info  |
|                                                                                   |
|  [ml/inference.py] (Session-scoped SentenceBuilder & TemporalSessionBuffer)       |
|   ├── Priority 1: ml/temporal_adapter.py (139-D 3D palm-scale + Bi-LSTM / Bi-GRU) |
|   └── Priority 2 (Active Fallback): sign_language_rf_model.joblib (40 classes)    |
+-----------------------------------------+-----------------------------------------+
                                          ^
                                          | Drop-in export (5 verified artifacts)
+-----------------------------------------+-----------------------------------------+
|                    SignX-AI-Lab Training & Governance Workspace                   |
|                                                                                   |
|  dataset/raw_videos/ (17 MP4s, @silentsigns111, read-only)                        |
|  dataset/processed/landmarks/ (17 verified 184-col MediaPipe Parquet files)       |
|  human_annotation_review.xlsx + approved_annotations_template.csv (0 approved)    |
|  scripts/prepare_approved_dataset.py (SHA-256 + video-disjoint (N,30,139) export) |
|  notebooks/SignX_Production_Training.ipynb (Colab T4 GPU Bi-LSTM vs Bi-GRU)       |
+-----------------------------------------------------------------------------------+
```

---

## 2. Frontend Layer (`frontend/src/`)

- **UI Preservation**: All existing layouts, color palette (`#FAF7F2` cream, coral, forest, charcoal), typography (`Plus Jakarta Sans`), spacing, cards, navigation drawers, and responsive breakpoints are preserved unchanged.
- **Live Camera & MediaPipe (`hooks/useCamera.ts`, `hooks/useMediaPipeHands.ts`)**:
  - Tracks camera permissions (`prompt`, `granted`, `denied`, `unavailable`).
  - Runs MediaPipe Hands (`maxNumHands: 2`) in-browser, capturing `multiHandLandmarks` + `multiHandedness` into a 30-frame rolling buffer.
  - Probes `/health` to detect backend reachability and `temporal_model_ready` state.
  - When backend is reachable, uses backend predictions exclusively (preventing client heuristic overrides); handles `insufficient_frames`, `uncertain`, `model_not_loaded`, and `recognized` states cleanly.
  - Calls `translatorService.resetSession()` when clearing the sentence in `Translator.tsx`.
- **Learning Section (`pages/LearnFromHere.tsx`)**:
  - Lists and streams all 17 `@silentsigns111` videos (`V01`–`V17`) through the existing 5-column card grid and player layout.
  - Displays verified timestamps for `V01`, `V02`, `V03`, `V04`, and `V17`, and honest verification-pending notices for `V05`–`V16` without using OCR captions as verified sign labels.

---

## 3. Backend Layer (`backend/app/`)

- **Inference & Model Selection (`ml/model_adapter.py`, `ml/temporal_adapter.py`, `ml/inference.py`)**:
  - **Priority 1 (Validated Temporal Bundle)**: `backend/model/signx_temporal/` (`signx_temporal_model.pt`, `class_mapping.json`, `preprocessing_config.json`, `inference_config.json`, `experiment_metrics.json`). Enforces `allow_synthetic=False` so synthetic smoke checkpoints can never activate in production.
  - **Priority 2 (Active Legacy Fallback)**: `backend/model/trained_model/sign_language_rf_model.joblib` (40 classes, 72-D vector). Used while `backend/model/signx_temporal/` awaits genuine Colab-trained weights.
  - **139-D Feature Parity**: `build_signx_frame_features_139()` computes `[0:3]` left wrist, `[3:6]` right wrist, `[6:10]` inter-hand displacement + Euclidean distance, `[10:73]` 3D palm-normalized left hand, `[73:136]` 3D palm-normalized right hand, `[136:139]` `[left_present, right_present, both_present]` — numerically matching `SignX-AI-Lab/scripts/preprocess_dataset.py` (excluding `frame_valid_mask` col 136, which is tracked via `lengths`/`masks`).
  - **Two-Hand Image Extraction (`ml/preprocessing.py`)**: `_get_two_hand_detector()` initializes MediaPipe with `num_hands=2` for base64 image frames when temporal inference is active.
- **Learning Content Service (`api/learning.py`)**:
  - Serves metadata for all 17 videos (`GET /api/learning/videos`) and byte-range MP4 streams (`GET /api/learning/videos/{video_id}/stream`, HTTP `200`/`206`) directly from `SignX-AI-Lab/dataset/raw_videos/`.

---

## 4. Dataset & Training Governance (`backend/dataset/` & `SignX-AI-Lab/`)

- **Legacy Backup**: Original 5-video training scripts (`process_and_train.py`, `train_all_videos.py`, `train_two_videos.py`) and metrics snapshots were verified and archived to `backend/dataset/legacy_backup/` with SHA-256 checksums (`BACKUP_MANIFEST.json`).
- **Active Dataset Configuration**: `backend/dataset/active_dataset_config.json` and `backend/dataset/prepare_active_dataset.py` point exclusively to the 17-video `@silentsigns111` corpus in `SignX-AI-Lab/` (`single_signer: true`).
- **Training Pipeline**: `SignX_Production_Training.ipynb` enforces live human-approval checks (`approved_count > 0`), signer documentation, boundary verification, SHA-256 checksum matching, and video-disjoint splits before training `MaskedRecurrentSignClassifier` (`Bi-LSTM` vs `Bi-GRU`).
