"""
SIGNX Inference Engine
=======================
Orchestrates the complete inference pipeline:
Frame / Landmarks / Sequence -> Preprocessing -> Temporal Buffer -> Model -> Confidence -> SentenceBuilder.

Returns standardized prediction schema:
  {success, detected, label, confidence, status, message, ...legacy fields}
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np

from app.ml.confidence import ConfidenceManager
from app.ml.model_adapter import ModelAdapter, get_model_adapter
from app.ml.postprocessing import apply_postprocessing
from app.ml.preprocessing import (
    extract_features_from_coords,
    extract_landmarks,
    extract_two_hands_from_image,
    is_valid_hand_landmarks,
)
from app.ml.sentence_builder import SentenceBuilder
from app.ml.temporal_adapter import (
    TemporalSessionBuffer,
    build_signx_frame_features_139,
    parse_hands_payload,
)

logger = logging.getLogger(__name__)


class InferenceEngine:
    """Main inference engine with session-scoped buffers and standardized prediction responses."""

    def __init__(
        self,
        confidence_threshold: float = 0.60,
        stability_threshold: int = 2,
        cooldown_seconds: float = 1.0,
        model_adapter: Optional[ModelAdapter] = None,
    ) -> None:
        self.model_adapter = model_adapter or get_model_adapter()
        if (
            self.model_adapter._framework == "signx_temporal"
            and self.model_adapter.temporal_adapter is not None
        ):
            confidence_threshold = self.model_adapter.temporal_adapter.default_confidence_threshold

        self.confidence_manager = ConfidenceManager(threshold=confidence_threshold)
        self.stability_threshold = stability_threshold
        self.cooldown_seconds = cooldown_seconds
        self._sessions: Dict[str, Dict[str, Any]] = {}
        default_state = self._get_session("default")
        self.sentence_builder: SentenceBuilder = default_state["sentence_builder"]
        self._frame_count: int = 0

    def _get_session(self, session_id: Optional[str]) -> Dict[str, Any]:
        sid = (session_id or "default").strip() or "default"
        if sid not in self._sessions:
            t_adapter = self.model_adapter.temporal_adapter
            max_len = t_adapter.max_seq_len if t_adapter is not None else 30
            self._sessions[sid] = {
                "sentence_builder": SentenceBuilder(
                    stability_threshold=self.stability_threshold,
                    confidence_threshold=self.confidence_manager.threshold,
                    cooldown_seconds=self.cooldown_seconds,
                ),
                "temporal_buffer": TemporalSessionBuffer(max_seq_len=max_len),
                "frames_processed": 0,
            }
        return self._sessions[sid]

    def _base_response(self, sid: str, sb: SentenceBuilder, hand_detected: bool) -> Dict[str, Any]:
        return {
            "success": False,
            "detected": hand_detected,
            "label": None,
            "confidence": 0.0,
            "status": "no_detection",
            "message": "",
            # Preserved legacy fields
            "sign": None,
            "predicted_label": None,
            "prediction_status": "no_detection",
            "confidence_threshold": self.confidence_manager.threshold,
            "sentence": sb.get_sentence(),
            "signs": sb.get_signs(),
            "accepted": False,
            "model_loaded": self.model_adapter.is_loaded,
            "model_framework": self.model_adapter._framework,
            "hand_detected": hand_detected,
            "valid_frames": 0,
            "frame_number": self._frame_count,
            "session_id": sid,
            "is_mock": bool(getattr(self.model_adapter, "is_mock", False)),
        }

    def _apply_status(self, result: Dict[str, Any], code: str, message: str) -> None:
        result["status"] = code
        result["prediction_status"] = code
        result["message"] = message

    def _finalize_predictions(
        self,
        raw_probs: Optional[np.ndarray],
        result: Dict[str, Any],
        sb: SentenceBuilder,
        threshold: float,
    ) -> Dict[str, Any]:
        if raw_probs is None:
            self._apply_status(result, "error", "Model prediction failed")
            return result

        processed = apply_postprocessing(raw_probs, self.model_adapter.get_classes())
        if processed is None:
            self._apply_status(result, "error", "Post-processing failed")
            return result

        top_sign = processed["top_class"]
        top_confidence = float(processed["top_confidence"])
        result["confidence"] = top_confidence
        if processed.get("top_n"):
            result["top_predictions"] = processed["top_n"][:5]

        if top_confidence < threshold:
            sb_result = sb.process_prediction(None, top_confidence)
            result["success"] = True
            result["detected"] = True
            result["label"] = None
            result["sign"] = None
            result["predicted_label"] = None
            result["sentence"] = sb_result["sentence"]
            result["signs"] = sb_result["signs"]
            result["accepted"] = False
            self._apply_status(
                result,
                "uncertain",
                f"Low confidence prediction ({top_confidence:.2f} < {threshold:.2f})",
            )
            return result

        prev_thresh = sb.confidence_threshold
        sb.confidence_threshold = threshold
        try:
            sb_result = sb.process_prediction(top_sign, top_confidence)
        finally:
            sb.confidence_threshold = prev_thresh

        result["success"] = True
        result["detected"] = True
        result["label"] = top_sign
        result["sign"] = top_sign
        result["predicted_label"] = top_sign
        result["sentence"] = sb_result["sentence"]
        result["signs"] = sb_result["signs"]
        result["accepted"] = bool(sb_result["accepted"])
        code = (
            "recognized"
            if sb_result["accepted"]
            else (
                "duplicate_suppressed"
                if "already recorded" in sb_result["status"]
                else "stabilizing"
            )
        )
        self._apply_status(result, code, sb_result["status"])
        return result

    def process_frame(
        self,
        frame_b64: str,
        session_id: Optional[str] = None,
        confidence_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Process a single camera frame (JPEG/PNG base64) through the full pipeline."""
        self._frame_count += 1
        sid = (session_id or "default").strip() or "default"
        sess = self._get_session(sid)
        sess["frames_processed"] += 1
        sb: SentenceBuilder = sess["sentence_builder"]
        tbuf: TemporalSessionBuffer = sess["temporal_buffer"]
        eff_thresh = float(confidence_threshold) if confidence_threshold is not None else self.confidence_manager.threshold

        result = self._base_response(sid, sb, hand_detected=False)
        result["confidence_threshold"] = eff_thresh

        if not self.model_adapter.is_loaded:
            self._apply_status(
                result,
                "model_not_loaded",
                "Model not loaded. See backend/model/signx_temporal/README.md or MODEL_STATUS.md.",
            )
            return result

        if self.model_adapter._framework == "signx_temporal":
            pair = extract_two_hands_from_image(frame_b64)
            if pair is None:
                valid_len = tbuf.push_frame(np.zeros(139, dtype=np.float32), hand_detected=False)
                sb_res = sb.process_prediction(None, 0.0)
                result["valid_frames"] = valid_len
                result["sentence"] = sb_res["sentence"]
                result["signs"] = sb_res["signs"]
                self._apply_status(result, "no_detection", "No hand detected in frame")
                return result
            left_pts, right_pts = pair
            return self._run_temporal_step(left_pts, right_pts, sess, result, eff_thresh)

        # Legacy RF / image path
        landmarks = extract_landmarks(frame_b64)
        if landmarks is None:
            sb_res = sb.process_prediction(None, 0.0)
            result["sentence"] = sb_res["sentence"]
            result["signs"] = sb_res["signs"]
            self._apply_status(result, "no_detection", "No hand detected in frame")
            return result

        result["hand_detected"] = True
        result["detected"] = True
        result["valid_frames"] = 1
        raw_probs = self.model_adapter.predict(landmarks)
        return self._finalize_predictions(raw_probs, result, sb, eff_thresh)

    def _run_temporal_step(
        self,
        left_pts: Optional[np.ndarray],
        right_pts: Optional[np.ndarray],
        sess: Dict[str, Any],
        result: Dict[str, Any],
        eff_thresh: float,
    ) -> Dict[str, Any]:
        sb: SentenceBuilder = sess["sentence_builder"]
        tbuf: TemporalSessionBuffer = sess["temporal_buffer"]
        min_scale = (
            self.model_adapter.temporal_adapter.min_palm_scale
            if self.model_adapter.temporal_adapter
            else 0.02
        )
        feat_139, hand_ok = build_signx_frame_features_139(
            left_pts, right_pts, min_palm_scale=min_scale
        )
        valid_len = tbuf.push_frame(feat_139, hand_detected=hand_ok)
        result["hand_detected"] = hand_ok
        result["detected"] = hand_ok
        result["valid_frames"] = valid_len

        if not hand_ok:
            sb_res = sb.process_prediction(None, 0.0)
            result["sentence"] = sb_res["sentence"]
            result["signs"] = sb_res["signs"]
            self._apply_status(result, "no_detection", "No hand detected in frame")
            return result

        min_req = (
            self.model_adapter.temporal_adapter.min_valid_frames
            if self.model_adapter.temporal_adapter
            else 5
        )
        if valid_len < min_req:
            result["success"] = True
            self._apply_status(
                result,
                "insufficient_frames",
                f"Buffering gesture frames ({valid_len}/{min_req})",
            )
            return result

        seq, seq_len, mask = tbuf.to_padded_tensors()
        raw_probs = self.model_adapter.predict_temporal(seq, seq_len, mask)
        return self._finalize_predictions(raw_probs, result, sb, eff_thresh)

    def process_landmarks(
        self,
        landmarks_input: Any = None,
        hands_input: Any = None,
        left_hand_input: Any = None,
        right_hand_input: Any = None,
        session_id: Optional[str] = None,
        confidence_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Process pre-extracted hand landmarks (single-hand or two-hand with handedness)."""
        self._frame_count += 1
        sid = (session_id or "default").strip() or "default"
        sess = self._get_session(sid)
        sess["frames_processed"] += 1
        sb: SentenceBuilder = sess["sentence_builder"]
        eff_thresh = float(confidence_threshold) if confidence_threshold is not None else self.confidence_manager.threshold

        result = self._base_response(sid, sb, hand_detected=False)
        result["confidence_threshold"] = eff_thresh

        if not self.model_adapter.is_loaded:
            self._apply_status(result, "model_not_loaded", "Model not loaded.")
            return result

        try:
            left_pts, right_pts = parse_hands_payload(
                landmarks_input=landmarks_input,
                hands_input=hands_input,
                left_hand_input=left_hand_input,
                right_hand_input=right_hand_input,
            )

            if self.model_adapter._framework == "signx_temporal":
                return self._run_temporal_step(left_pts, right_pts, sess, result, eff_thresh)

            primary = left_pts if left_pts is not None else right_pts
            if primary is None or not is_valid_hand_landmarks(primary):
                sb_res = sb.process_prediction(None, 0.0)
                result["sentence"] = sb_res["sentence"]
                result["signs"] = sb_res["signs"]
                self._apply_status(result, "no_detection", "No valid hand detected in landmarks payload")
                return result

            result["hand_detected"] = True
            result["detected"] = True
            result["valid_frames"] = 1
            features_72 = extract_features_from_coords(primary)
            raw_probs = self.model_adapter.predict(features_72)
            return self._finalize_predictions(raw_probs, result, sb, eff_thresh)

        except Exception as e:
            logger.error(f"process_landmarks error: {e}")
            self._apply_status(result, "error", str(e))
            return result

    def process_sequence(
        self,
        sequence_frames: List[Any],
        session_id: Optional[str] = None,
        confidence_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Process a full sequence of hand landmark frames via the temporal inference interface."""
        self._frame_count += 1
        sid = (session_id or "default").strip() or "default"
        sess = self._get_session(sid)
        sess["frames_processed"] += len(sequence_frames)
        sb: SentenceBuilder = sess["sentence_builder"]
        eff_thresh = float(confidence_threshold) if confidence_threshold is not None else self.confidence_manager.threshold

        result = self._base_response(sid, sb, hand_detected=False)
        result["confidence_threshold"] = eff_thresh

        if not self.model_adapter.is_loaded:
            self._apply_status(result, "model_not_loaded", "Model not loaded.")
            return result

        if self.model_adapter._framework != "signx_temporal" or self.model_adapter.temporal_adapter is None:
            self._apply_status(
                result,
                "unsupported_model",
                "Active fallback model is frame-based (.joblib); sequence endpoint requires validated signx_temporal bundle.",
            )
            return result

        seq_out = self.model_adapter.temporal_adapter.predict_landmark_sequence(
            sequence_frames, confidence_threshold=eff_thresh
        )
        result["success"] = bool(seq_out["success"])
        result["detected"] = bool(seq_out["detected"])
        result["hand_detected"] = bool(seq_out["detected"])
        result["valid_frames"] = int(seq_out["valid_length"])
        result["confidence"] = float(seq_out["confidence"])
        result["label"] = seq_out["label"]
        result["sign"] = seq_out["label"]
        result["predicted_label"] = seq_out["label"]
        if seq_out.get("top_predictions"):
            result["top_predictions"] = seq_out["top_predictions"]

        if seq_out["status"] == "recognized" and seq_out["label"]:
            sb_res = sb.process_prediction(seq_out["label"], seq_out["confidence"])
            result["sentence"] = sb_res["sentence"]
            result["signs"] = sb_res["signs"]
            result["accepted"] = bool(sb_res["accepted"])
        self._apply_status(result, seq_out["status"], seq_out["message"])
        return result

    def reset_session(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Reset the sentence builder and temporal frame buffer for a session."""
        sid = (session_id or "default").strip() or "default"
        sess = self._get_session(sid)
        sess["sentence_builder"].reset()
        sess["temporal_buffer"].reset()
        sess["frames_processed"] = 0
        if sid == "default":
            self._frame_count = 0
        return {
            "success": True,
            "session_id": sid,
            "sentence": "",
            "signs": [],
            "status": "reset",
            "message": "Session reset",
        }

    def get_status(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Get the current engine and session status."""
        sid = (session_id or "default").strip() or "default"
        sess = self._get_session(sid)
        return {
            "model_loaded": self.model_adapter.is_loaded,
            "model_info": self.model_adapter.get_model_info(),
            "sentence_state": sess["sentence_builder"].get_state(),
            "buffer_valid_frames": len(sess["temporal_buffer"].frames),
            "frames_processed": self._frame_count,
            "confidence_threshold": self.confidence_manager.threshold,
            "session_id": sid,
        }


# Singleton instance
_engine: Optional[InferenceEngine] = None


def get_inference_engine() -> InferenceEngine:
    global _engine
    if _engine is None:
        _engine = InferenceEngine()
    return _engine


def set_inference_engine(engine: Optional[InferenceEngine]) -> None:
    global _engine
    _engine = engine
