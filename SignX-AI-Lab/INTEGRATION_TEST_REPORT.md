# Sign X — Backend & Frontend Integration Test Report

**Execution Date:** 2026-12-06  
**Notice:** Test-only mock adapter outputs (`is_mock: true`) verify API plumbing, thresholding, schema, and buffering behavior only — **zero live ISL classification accuracy or real webcam recognition accuracy is claimed**.

---

## 1. Executed Test Suites

| Suite | Command | Passed | Failed | Skipped | Duration |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`SignX-AI-Lab` Python Suite** | `python -m pytest tests/ -v` | **`22`** | `0` | `0` | `31.51s` |
| **`Sign_Language-main` Backend Pytest** | `python -m pytest tests/backend -v` | **`22`** | `0` | `0` | `13.13s` |
| **`Sign_Language-main` Frontend Node Tests** | `node --test tests/frontend/run_frontend_checks.mjs` | **`5`** | `0` | `0` | `0.15s` |
| **`Sign_Language-main` Frontend `vite build` (`tsc`)** | `npm run build` | *Blocked* | — | — | `frontend/node_modules` not installed locally (`'tsc' is not recognized`) |

---

## 2. Backend & Mock API Verification (`tests/backend/test_end_to_end_integration.py`)
All **`22/22`** tests passed:
- **Test-Only Mock Temporal API (`test_sequence_interface_and_mock_api_schema_validation`, `is_mock=True`):**
  - Verifies uninitialized `TemporalSignAdapter.predict_landmark_sequence` refuses to fabricate predictions (`status: "model_not_loaded"`).
  - Verifies HTTP `422` on empty `sequence: []`, malformed `5`-point landmarks (`!= 21`), and out-of-range `confidence_threshold: 1.5`, plus HTTP `400` on empty requests.
  - Verifies `/api/translate/sequence` handles mixed sequences containing missing-hand frames, returns `no_detection` when all frames lack hands, `insufficient_frames` (`valid_frames=2`) below `min_valid_frames=5`, `recognized` (`label="MOCK_U"`, `confidence=0.91`, `valid_frames=5`) above threshold, and `uncertain` (`label=None`) when `confidence_threshold=0.95`.
- **Real Bundle Mechanics & Cross-Repo Parity:**
  - `test_default_model_loading_preserves_rf_fallback` (RF `.joblib` preserved untouched, `94.65%` from `evaluation_metrics.json`).
  - `test_temporal_bundle_loading_lstm_and_gru` (`signx_temporal_model.pt` for both LSTM and GRU).
  - `test_cross_repo_139_feature_parity_with_signx_ai_lab` (live backend feature vector matches `SignX-AI-Lab` `build_frame_features(..., palm_scale_mode="3d")` minus col `136` to `atol=1e-5` on `V05` parquet).
  - `test_sequence_padding_and_missing_streak_reset`, `test_feature_shape_normalization_and_missing_hands`, and `test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip` (`V09_T006_clip.mp4` frames accepted via `/api/translate/frame`).

---

## 3. Frontend Contract Verification (`tests/frontend/run_frontend_checks.mjs`)
All **`5/5`** Node checks passed:
- `Translation types` enforce `{ success, detected, label, confidence, status, message, sign }`.
- `translatorService.ts` maps `/api/translate/predict`, `/api/translate/sequence`, `/api/translate/session/reset`, timeouts, `uncertain`, `insufficient_frames`, and `no_detection` cleanly.
- `useCamera.ts` handles `navigator.permissions`, `NotAllowedError`, `NotFoundError`, `permissionState`, and `captureFrame`.
- `useMediaPipeHands.ts` & `Translator.tsx` implement `temporalBufferRef`, `emptyStreakRef`, `low_confidence`, `buffering`, `no_detection`, cooldown/duplicate suppression, and have removed stale `signx_model.h5` wording.
