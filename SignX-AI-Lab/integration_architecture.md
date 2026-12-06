# Sign X — Integration Architecture Document

**ML Lab Project:** `SignX-AI-Lab`  
**Application Project:** `Sign_Language-main\Sign_Language-main` (`FastAPI` backend + `React + TypeScript + Vite + Capacitor` frontend)

---

## 1. Design Principles & Isolation Boundaries
1. **No Destructive Merging:** `SignX-AI-Lab` and `Sign_Language-main` remain completely separate directories. Only validated deployment assets (`signx_temporal_model.pt`, `class_mapping.json`, `preprocessing_config.json`, `inference_config.json`, `experiment_metrics.json`) belong in `backend/model/signx_temporal/` — never raw videos, parquet landmarks, notebooks, or scratch files.
2. **Preserve Existing Contracts & Fallbacks:** `/health`, `/api/model/info`, `/api/translate/frame`, `/api/translate/predict`, `/api/translate/status`, and `/api/translate/session/reset` preserve all existing response fields (`success`, `sign`, `confidence`, `sentence`, `signs`, `status`, `model_loaded`, `hand_detected`, `frame_number`, `accepted`, `top_predictions`). Legacy Random Forest (`.joblib`) stays intact when no validated temporal bundle is installed.
3. **Zero V1/V2 Deployment:** Unvalidated LSTM V1/V2 weights are excluded; `TemporalSignAdapter` activates only for validated Experiments 3 & 4 PyTorch bundles (`architecture` = `"lstm"` or `"gru"`, `input_dim = 139`).

---

## 2. Backend Inference Flow (`Sign_Language-main/backend/app/ml/`)

```text
Client Request (/api/translate/predict or /api/translate/frame)
  ├── Payload: { hands: [{landmarks, handedness}], landmarks, frame, session_id, confidence_threshold }
  │
  ├── [Active Model Check: ModelAdapter]
  │     ├── Priority 1: Validated bundle at backend/model/signx_temporal/ (TemporalSignAdapter)
  │     │     1. Parse left_hand (21x3) & right_hand (21x3) via parse_hands_payload() or extract_two_hands_from_image()
  │     │     2. build_signx_frame_features_139() -> exact 3D palm-scale normalization matching SignX-AI-Lab minus col 136
  │     │     3. Push into session-scoped TemporalSessionBuffer (max_seq_len=30, resets after 5 consecutive empty frames)
  │     │     4. Gate: valid_len < min_valid_frames (5) -> return status="insufficient_frames" (no fake prediction)
  │     │     5. MaskedRecurrentSignClassifier(seq [1,30,139], valid_len, mask) -> softmax probabilities
  │     └── Priority 2 (Current Default Fallback): sign_language_rf_model.joblib (72 single-hand features)
  │
  └── [Post-Processing & Suppression]
        ├── Confidence threshold check -> prediction_status="uncertain", resets SentenceBuilder streak cleanly
        └── SentenceBuilder(stability_threshold, cooldown_seconds) -> prediction_status="recognized" | "stabilizing" | "duplicate_suppressed"
```

### Updated & Added Backend Modules
- `backend/app/ml/temporal_adapter.py`: Self-contained `MaskedRecurrentSignClassifier`, `build_signx_frame_features_139()`, `parse_hands_payload()`, `TemporalSessionBuffer`, and `TemporalSignAdapter`.
- `backend/app/ml/model_adapter.py`: Adds Priority 1 validated temporal bundle detection via `SIGNX_TEMPORAL_MODEL_DIR` / `backend/model/signx_temporal/`, fixes RF `get_model_info()` to read real `evaluation_metrics.json`, and keeps `.joblib` fallback intact.
- `backend/app/ml/preprocessing.py`: Preserves 72-D RF extraction and adds `extract_two_hands_from_image()` (`max_num_hands=2` + handedness) for temporal image frames.
- `backend/app/ml/inference.py` & `backend/app/api/translator.py`: Session-scoped buffers & builders (`session_id`), configurable per-request `confidence_threshold`, low-confidence streak reset bug fix, structured `prediction_status` (`recognized`, `uncertain`, `insufficient_frames`, `no_hand`, `model_not_loaded`, `duplicate_suppressed`), and backwards-compatible response fields.
- `backend/model/signx_temporal/README.md`: Bundle directory specification and loading instructions.

---

## 3. Frontend Integration (`Sign_Language-main/frontend/src/`)
- `frontend/src/types/translation.ts`: Adds optional `predictionStatus`, `handDetected`, `accepted`, `sentence`, `validFrames`, `status` to `RecognitionResult`.
- `frontend/src/services/translatorService.ts`: Forwards `{ landmarks, hands, session_id, confidence_threshold }` to `POST /api/translate/predict` and exposes `resetSession(sessionId)`.
- `frontend/src/hooks/useMediaPipeHands.ts`: Sends all detected hands + MediaPipe `multiHandedness` labels + stable `session_id`, surfaces buffering status (`insufficient_frames`), and enforces a `>= 0.55` backend confidence floor.
