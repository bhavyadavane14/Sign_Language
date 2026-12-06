# Sign X — FastAPI Integration & API Documentation (`SIGNX_API_DOCUMENTATION.md`)

**Base URL (Local):** `http://localhost:8000`  
**Router Modules:** `backend/app/main.py`, `backend/app/api/translator.py`, `backend/app/api/learning.py`  
**Schemas:** `backend/app/schemas/translation.py`

---

## 1. Health & Model Metadata Endpoints

### `GET /health`
Returns liveness, model load status, temporal model readiness, and deployment mode.
```json
{
  "status": "healthy",
  "model_status": "loaded",
  "temporal_model_ready": false,
  "deployment_mode": "development_legacy_fallback",
  "version": "1.0.0"
}
```
- `temporal_model_ready` is `true` **only** when a genuine non-synthetic `signx_temporal_model.pt` bundle is loaded from `backend/model/signx_temporal/`.

### `GET /api/model/info`
Returns active model details directly from disk/bundle metadata (never fabricated).
- **Current Legacy Fallback Response (`200 OK`)**:
  - `model_type`: `"Random Forest Classifier (Legacy Fallback)"`
  - `framework`: `"scikit-learn"`
  - `num_classes`: `40`
  - `temporal_model_ready`: `false`
  - `deployment_mode`: `"development_legacy_fallback"`
  - `accuracy`: `"94.65% (Legacy video split metrics on disk)"`
- **Validated Temporal Bundle Response (`200 OK`, once deployed)**:
  - `model_type`: `"Masked Bidirectional LSTM/GRU (Approved Temporal Model)"`
  - `framework`: `"signx_temporal"`
  - `input_type`: `"Two-hand 3D palm-normalized sequence (max 30 frames x 139 features)"`
  - `temporal_model_ready`: `true`
  - `deployment_mode`: `"production_validated_temporal"`
  - `single_signer_warning`: `true | false`

---

## 2. Sign Translation & Sequence Endpoints

### `POST /api/translate/predict` (alias: `POST /api/translate/frame`)
Accepts a base64 frame, single-hand `landmarks`, two-hand `hands` / `left_hand` / `right_hand`, or batch `sequence`.

**Request (`FrameRequest`)**:
```json
{
  "frame": null,
  "image": null,
  "landmarks": [{"x": 0.5, "y": 0.7, "z": 0.0}],
  "hands": [
    {"landmarks": [{"x": 0.5, "y": 0.7, "z": 0.0}], "handedness": "Left"}
  ],
  "left_hand": null,
  "right_hand": null,
  "sequence": null,
  "session_id": "web_1700000000",
  "confidence_threshold": 0.65
}
```

### `POST /api/translate/sequence`
Runs stateless batch sequence inference over an ordered list of landmark frames (`sequence` required, non-empty).

**Standardized Response (`TranslationPredictionResponse`)**:
```json
{
  "success": true,
  "detected": true,
  "label": "U",
  "confidence": 0.91,
  "status": "recognized",
  "message": "Recognized: U",
  "sign": "U",
  "predicted_label": "U",
  "prediction_status": "recognized",
  "hand_detected": true,
  "accepted": true,
  "sentence": "U",
  "signs": ["U"],
  "valid_frames": 10,
  "confidence_threshold": 0.65,
  "model_loaded": true,
  "model_framework": "signx_temporal",
  "frame_number": 12,
  "session_id": "web_1700000000",
  "top_predictions": [{"class": "U", "confidence": 0.91, "index": 0}],
  "is_mock": false
}
```

**Status Codes & Validation**:
- `recognized` | `stabilizing` | `duplicate_suppressed` | `uncertain` | `insufficient_frames` | `no_detection` | `model_not_loaded` | `unsupported_model` | `error`
- **HTTP `422`**: `confidence_threshold` outside `[0.0, 1.0]`, empty `sequence: []`, or non-empty landmark list with `len != 21`.
- **HTTP `400`**: Request omits all of `frame`, `image`, `landmarks`, `hands`, `left_hand`, `right_hand`, `sequence`.

### `GET /api/translate/status?session_id=...`
Returns engine state, `buffer_valid_frames`, `sentence_state`, and `model_info` for `session_id`.

### `POST /api/translate/session/reset`
Resets the `SentenceBuilder` and `TemporalSessionBuffer` for `session_id`.

---

## 3. Learning Video Endpoints (`backend/app/api/learning.py`)

### `GET /api/learning/videos`
Lists all 17 `@silentsigns111` dataset videos (`V01`–`V17`) with duration, FPS, resolution, `ocr_labels_verified: false`, `has_verified_descriptions`, and `stream_url`.

### `GET /api/learning/videos/{video_id}/stream`
Streams `SignX-AI-Lab/dataset/raw_videos/video_XX.mp4` as `video/mp4`.
- Supports `Range: bytes=start-end` (`206 Partial Content`, `Accept-Ranges: bytes`, `Content-Range`) for HTML5 `<video>` seeking, plus full `200 OK` without `Range`, `416` on invalid ranges, and `404` for unknown video IDs.
