# Sign X — Translation API Contract (`FastAPI`)

**Router Module:** `Sign_Language-main\Sign_Language-main\backend\app\api\translator.py`  
**Schemas Module:** `Sign_Language-main\Sign_Language-main\backend\app\schemas\translation.py`

---

## 1. Endpoints

| Method & Path | Purpose | Request Schema | Response Schema |
| :--- | :--- | :--- | :--- |
| `POST /api/translate/predict` (alias `POST /api/translate/frame`) | Single camera frame, hand landmark packet, or landmark sequence inference | `FrameRequest` | `TranslationPredictionResponse` |
| `POST /api/translate/sequence` | Batch inference over a full landmark frame sequence `[frame_1, ..., frame_N]` | `FrameRequest` (`sequence` non-empty) | `TranslationPredictionResponse` |
| `GET /api/translate/status` | Inspect model status, buffer frame count, and sentence state | Query `session_id?: str` | Engine status JSON |
| `POST /api/translate/session/reset` | Clear `SentenceBuilder` & `TemporalSessionBuffer` | `SessionResetRequest` | `{success, session_id, sentence, signs, status, message}` |
| `GET /api/model/info` | Inspect active loaded model (`signx_temporal` or `.joblib` RF fallback) | None | `{success, model_type, framework, num_classes, supported_classes, model_status, accuracy, ...}` |
| `GET /health` | Liveness & model load status | None | `{status, model_status, version}` |

---

## 2. `FrameRequest` Schema
```json
{
  "frame": "data:image/jpeg;base64,...",
  "image": null,
  "landmarks": [{"x": 0.5, "y": 0.7, "z": 0.0}],
  "hands": [
    {"landmarks": [{"x": 0.5, "y": 0.7, "z": 0.0}], "handedness": "Left"},
    {"landmarks": [{"x": 0.3, "y": 0.7, "z": 0.0}], "handedness": "Right"}
  ],
  "left_hand": null,
  "right_hand": null,
  "sequence": null,
  "session_id": "web_1700000000",
  "confidence_threshold": 0.65
}
```
**Validation Rules (`400` / `422`):**
- `confidence_threshold` outside `[0.0, 1.0]` -> **HTTP `422`**.
- Empty `sequence: []` on `/api/translate/sequence` or `/api/translate/predict` -> **HTTP `422`**.
- Non-empty malformed landmark array (`len(landmarks) != 21`) -> **HTTP `422`**.
- Request missing all of `frame`, `image`, `landmarks`, `hands`, `left_hand`, `right_hand`, `sequence` -> **HTTP `400`**.

---

## 3. `TranslationPredictionResponse` Schema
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

### Standard `status` Codes
- `recognized` — Valid hand(s), meets `min_valid_frames`, `confidence >= threshold`, accepted by stability gate.
- `stabilizing` — Confident frame received; awaiting `stability_threshold` consecutive frames before committing.
- `duplicate_suppressed` — Sign matches recently committed token inside `cooldown_seconds`.
- `uncertain` — Hand(s) detected, but `confidence < threshold` (`label: null`, stability streak reset).
- `insufficient_frames` — Hand detected, but buffered sequence shorter than `min_valid_frames` (`5` default).
- `no_detection` — No hands present (`detected: false`, `label: null`, `5`-frame streak resets buffer).
- `model_not_loaded` / `error` — Model absent or processing error (`success: false`).
