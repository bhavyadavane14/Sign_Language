# Sign X — End-to-End API & Integration Test Report

**Test Date:** 2026-12-06  
**Python Runtime:** `Python 3.14.4` (`fastapi 0.136.1`, `httpx 0.28.1`, `torch 2.15.0+cpu`, `scikit-learn 1.9.0`, `opencv-python 5.1.0`, `mediapipe 1.0.1`, `pytest 9.0.3`)

---

## 1. Execution Summary

| Project Suite | Command | Result |
| :--- | :--- | :--- |
| **`SignX-AI-Lab`** | `python -m pytest tests/ -v` | **`20 passed in 30.00s`** (`0` failed, `0` skipped) |
| **`Sign_Language-main` (`backend`)** | `python -m pytest tests/backend -v` | **`21 passed in 11.72s`** (`0` failed, `0` skipped) |
| **`Sign_Language-main` (`frontend build`)** | `npm run build` | **Blocked locally (`tsc` missing)**: `frontend/node_modules/` is not installed yet. |

---

## 2. Detailed Backend & API Endpoint Test Coverage (`test_end_to_end_integration.py` + Legacy Suite)

| Requirement Verified | Test Case | Verified Result |
| :--- | :--- | :--- |
| **1. Model Loading & Safe Fallback** | `test_default_model_loading_preserves_rf_fallback`, `test_temporal_bundle_loading_lstm_and_gru` | Default preserves RF `.joblib` (`40` classes, `94.65%` in metrics); isolated `tmp_path` validates both `lstm` & `gru` `.pt` bundles cleanly. |
| **2. Feature Shape, Normalization & Parity** | `test_feature_shape_normalization_and_missing_hands`, `test_cross_repo_139_feature_parity_with_signx_ai_lab` | Exact `(139,)` shape, wrist origin pinned `[0,0,0]`, exact numeric match (`atol=1e-5`) against `preprocess_dataset.py::build_frame_features` minus col `136` on real `V05` parquet frames. |
| **3. Missing-Hand Handling & Streak Reset** | `test_feature_shape_normalization_and_missing_hands`, `test_sequence_padding_and_missing_streak_reset` | Right-only / left-only zero out missing hand & inter-hand dims; empty `(None, None)` returns `hand_detected=False`; `5` consecutive empty frames reset temporal buffer. |
| **4. Sequence Padding & Valid Lengths** | `test_sequence_padding_and_missing_streak_reset` | Zero-pads `(30, 139)` cleanly after `valid_len`; boolean mask exact (`True` for `<7`, `False` for `>=7`). |
| **5. Incomplete Gesture Blocking** | `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` | Frames `1..4` return `prediction_status="insufficient_frames"`, `sign=None`, `accepted=False`. |
| **6. Configurable Confidence Threshold** | `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` | Setting `confidence_threshold=0.999` forces `prediction_status="uncertain"`, `sign=None`, `accepted=False`. |
| **7. No-Detection Blank Image Frame** | `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` | Black JPEG posted to `/api/translate/frame` returns `hand_detected=False`, `prediction_status="no_hand"`. |
| **8. Duplicate Prediction Suppression** | `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` | Repeated high-confidence frames accept `1` sign on stability trigger and return `prediction_status="duplicate_suppressed"` on subsequent frames within cooldown. |
| **9. Repeatable Recorded Clip API Inference** | `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` | Real frames extracted via OpenCV from `dataset/processed/review_gallery/u__b2c7c0/V09_T006_clip.mp4` (`U`) posted to `POST /api/translate/frame` returned `200 OK` with `hand_detected=True` frames. |
| **10. Prediction Schema, Status & Reset** | `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` | Verified `/api/translate/status` and `/api/translate/session/reset`, plus `/health` (`200 OK`) & `/api/model/info` (`200 OK`). |
| **11. Frontend API Service Contract** | `test_frontend_contract_files_present_and_compatible` | Verified `translatorService.ts`, `useMediaPipeHands.ts`, and `useCamera.ts` retain `/api/translate/predict`, `multiHandedness`, `insufficient_frames`, `getUserMedia`, and `captureFrame`. |
| **12. Notebook Pipeline & Gate Tests** | `SignX-AI-Lab/tests/test_final_notebook_and_parity.py` (`3` tests) | Verified notebook JSON/AST, explicit `RuntimeError` stop on missing `colab_ready_approved/`, and full LSTM + GRU synthetic training/export/inference loop (`20/20` passed). |
