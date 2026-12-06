"""
SIGNX API - Translator Routes
===============================
Endpoints for sign language translation, sequence inference, and model information.
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException

from app.ml.inference import get_inference_engine
from app.schemas.translation import FrameRequest, TranslationPredictionResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(tags=["translator"])


class SessionResetRequest(BaseModel):
    """Request body for session reset."""

    session_id: Optional[str] = None


def _validate_non_empty_landmark_shape(landmarks: object) -> None:
    """Reject clearly malformed non-empty landmark arrays with HTTP 422."""
    if not isinstance(landmarks, list) or len(landmarks) == 0:
        return
    # Nested hands list: [[21 pts], ...]
    if isinstance(landmarks[0], list) and (len(landmarks[0]) > 0 and isinstance(landmarks[0][0], (dict, list))):
        for h in landmarks:
            if not isinstance(h, list) or len(h) != 21:
                raise HTTPException(
                    status_code=422,
                    detail=f"Expected 21 landmarks per hand, got {len(h) if isinstance(h, list) else type(h).__name__}",
                )
        return
    if len(landmarks) != 21:
        raise HTTPException(
            status_code=422,
            detail=f"Expected 21 landmarks per hand, got {len(landmarks)}",
        )


@router.post("/translate/frame", response_model=TranslationPredictionResponse)
@router.post("/translate/predict", response_model=TranslationPredictionResponse)
async def translate_frame(request: FrameRequest):
    """Translate a camera frame, landmark payload, or full landmark sequence."""
    try:
        engine = get_inference_engine()

        if request.sequence is not None:
            if len(request.sequence) == 0:
                raise HTTPException(status_code=422, detail="Sequence must not be empty")
            return engine.process_sequence(
                request.sequence,
                session_id=request.session_id,
                confidence_threshold=request.confidence_threshold,
            )

        if request.landmarks is not None:
            _validate_non_empty_landmark_shape(request.landmarks)
        if request.left_hand is not None and isinstance(request.left_hand, list) and len(request.left_hand) > 0:
            _validate_non_empty_landmark_shape(request.left_hand)
        if request.right_hand is not None and isinstance(request.right_hand, list) and len(request.right_hand) > 0:
            _validate_non_empty_landmark_shape(request.right_hand)

        has_landmarks_payload = (
            request.hands is not None
            or request.left_hand is not None
            or request.right_hand is not None
            or (request.landmarks is not None and isinstance(request.landmarks, list))
        )
        if has_landmarks_payload:
            return engine.process_landmarks(
                landmarks_input=request.landmarks,
                hands_input=request.hands,
                left_hand_input=request.left_hand,
                right_hand_input=request.right_hand,
                session_id=request.session_id,
                confidence_threshold=request.confidence_threshold,
            )

        raw_image = request.frame or request.image
        if not raw_image:
            raise HTTPException(
                status_code=400,
                detail="No frame, image, landmarks, or sequence provided",
            )

        return engine.process_frame(
            raw_image,
            session_id=request.session_id,
            confidence_threshold=request.confidence_threshold,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Translation error: {e}")
        raise HTTPException(status_code=500, detail="Translation processing failed")


@router.post("/translate/sequence", response_model=TranslationPredictionResponse)
async def translate_sequence(request: FrameRequest):
    """Run batch temporal sequence inference on an ordered list of hand landmark frames."""
    try:
        if request.sequence is None or len(request.sequence) == 0:
            raise HTTPException(
                status_code=422, detail="Field 'sequence' must be a non-empty list of landmark frames"
            )
        engine = get_inference_engine()
        return engine.process_sequence(
            request.sequence,
            session_id=request.session_id,
            confidence_threshold=request.confidence_threshold,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Sequence translation error: {e}")
        raise HTTPException(status_code=500, detail="Sequence translation processing failed")


@router.post("/translate/session/reset")
async def reset_session(request: SessionResetRequest):
    """Reset the translation session (clear sentence builder & temporal buffer)."""
    try:
        engine = get_inference_engine()
        return engine.reset_session(session_id=request.session_id)
    except Exception as e:
        logger.error(f"Session reset error: {e}")
        raise HTTPException(status_code=500, detail="Session reset failed")


@router.get("/translate/status")
async def get_translation_status(session_id: Optional[str] = None):
    """Get the current translation engine status."""
    try:
        engine = get_inference_engine()
        return engine.get_status(session_id=session_id)
    except Exception as e:
        logger.error(f"Status error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get status")


@router.get("/model/info")
async def get_model_info():
    """Return actual loaded model details without inventing accuracy claims."""
    try:
        engine = get_inference_engine()
        model_info = engine.model_adapter.get_model_info()
        return {"success": True, **model_info}
    except Exception as e:
        logger.error(f"Model info error: {e}")
        return {
            "success": False,
            "model_status": "unavailable",
            "error": "Could not retrieve model information",
        }


@router.get("/isl/resources")
async def get_isl_resources():
    """Get official ISL learning resources (ISLRTC)."""
    return {
        "resources": [
            {
                "name": "Indian Sign Language Research and Training Centre (ISLRTC)",
                "url": "https://islrtc.nic.in/",
                "type": "official",
                "description": "Government of India's official ISL resource center",
            },
            {
                "name": "ISL Dictionary",
                "url": "https://islrtc.nic.in/indian-sign-language-dictionary",
                "type": "dictionary",
                "description": "Official ISL dictionary by ISLRTC",
            },
            {
                "name": "ISLRTC Learning Materials",
                "url": "https://islrtc.nic.in/learning-material",
                "type": "learning",
                "description": "Educational materials for learning ISL",
            },
        ],
        "model_vocabulary": {
            "description": "Signs currently supported by the SIGNX AI model",
            "note": "The AI model vocabulary reflects the loaded model bundle. Full natural ISL is larger.",
            "supported_classes": 36,
            "categories": {
                "alphabet": "A-Z (26 signs)",
                "digits": "0-9 (10 signs)",
            },
        },
    }
