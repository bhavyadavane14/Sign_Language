# Sign X — Complete Project Status Report

**Audit Date:** 2026-12-06  
**Workspace 1 (Dataset & ML Lab):** `SignX-AI-Lab`  
**Workspace 2 (Application):** `Sign_Language-main\Sign_Language-main`  
**Audit Scope:** Direct inspection of all 17 videos, 17 Parquet landmark files, workbooks, CSVs, notebooks, backend FastAPI code, frontend React+TS code, and test suites (zero files modified during audit).

---

## 1. Component-by-Component Real State

| Component | Exact Location | Actual Observed State | Blockers / Limitations |
| :--- | :--- | :--- | :--- |
| **Raw Video Corpus** | `SignX-AI-Lab/dataset/raw_videos/` | **`17` MP4 files** (`video_01.mp4`–`video_17.mp4`, `879.83s`, `25,831` frames). All readable. | **Single creator only (`@silentsigns111`)** across all 17 videos. |
| **Landmark Extractions** | `SignX-AI-Lab/dataset/processed/landmarks/` | **`17 / 17` Parquet files** (`18,652,726` bytes total), **`25,831 / 25,831` rows (`100%`)**, `23,056` hand frames (`89.26%`). | Complete and valid; cartoon diagrams (`V09`/`V15`) trigger occasional overlay hand detections (`435` conflict frames). |
| **Annotations & Review Workbooks** | `validated_annotations.xlsx`, `global_annotation_audit.xlsx`, `signx_human_verification_batch.xlsx`, `human_review_v2/` | `720` OCR intervals audited (`718` `needs_review`, `2` `verified_no`). `6` `U`/`Y` clips visually inspected (`human_review_v2`), with `5` proposed edits (`4` `Trim Needed`, `1` `Rejected`). | **`0` human-approved annotations** (`approved_annotations_template.csv`: `0/6` `Approved`). |
| **Approved Dataset Export** | `scripts/prepare_approved_dataset.py` | **Functional & tested** (`dry-run` returns `blocked_no_approved_samples`, `approved_count=0`). `dataset/processed/colab_ready_approved/` does **not** exist (`False`). | Waiting on genuine human ISL sign-off (`>= 1` approved class across `>= 3` videos recommended). |
| **Historical Unverified Tensors** | `dataset/processed/colab_ready/`, `colab_ready_v2/`, `sequences/` | Intact historical baselines (`colab_ready_v2` 3D palm-normalized). **Unverified OCR labels**; Experiment 2 achieved `0/9` Test accuracy externally. | Explicitly **quarantined**; never loaded by approved notebooks. |
| **Colab Notebooks** | `notebooks/` | `SignX_Experiment3_Approved.ipynb`, `SignX_Final_Experiments_3_4.ipynb`, `SignX_Final_Experiments_3_4_v2.ipynb`, `SignX_Colab_Ready_v3.ipynb`. | Needs unified **`SignX_Production_Training.ipynb`** handling `SignX-AI-Lab (1)` Drive folder + all 15 final cells. |
| **Trained Model Weights (`SignX-AI-Lab`)** | `models/` | Contains **only `hand_landmarker.task`**. Zero `.pt`/`.pth` Bi-LSTM/Bi-GRU weights saved locally. | Real training blocked on `approved_count == 0`. |
| **FastAPI Backend (`Sign_Language-main`)** | `backend/app/main.py`, `api/translator.py`, `ml/` | Runs (`/health` `200`, `/api/model/info` `200`, `22/22` pytest pass). Currently loads **Legacy Random Forest fallback** (`sign_language_rf_model.joblib`, `40` classes, `72` features) because `backend/model/signx_temporal/` has only `README.md`. | Development/legacy fallback mode until a validated real `signx_temporal_model.pt` is exported & copied. |
| **React + Vite + Capacitor Frontend** | `frontend/src/` | `useCamera.ts`, `useMediaPipeHands.ts`, `translatorService.ts`, `Translator.tsx` updated (`5/5` Node contract tests pass). **`frontend/node_modules/` is NOT installed**. | `npm install` + `npm run build` & live browser webcam testing still pending locally. |
