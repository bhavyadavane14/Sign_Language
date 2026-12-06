"""
SIGNX - Translation Schemas
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TranslationCreate(BaseModel):
    recognized_sign: Optional[str] = None
    translated_text: Optional[str] = None
    source_language: str = "isl"
    target_language: str = "en"
    confidence: Optional[float] = None


class TranslationResponse(BaseModel):
    id: int
    user_id: int
    recognized_sign: Optional[str] = None
    translated_text: Optional[str] = None
    source_language: str = "isl"
    target_language: str = "en"
    confidence: Optional[float] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class FrameRequest(BaseModel):
    frame: Optional[str] = None
    image: Optional[str] = None
    landmarks: Optional[Any] = None
    hands: Optional[Any] = None
    left_hand: Optional[Any] = None
    right_hand: Optional[Any] = None
    sequence: Optional[List[Any]] = None
    session_id: Optional[str] = None
    confidence_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class TranslationPredictionResponse(BaseModel):
    success: bool
    detected: bool
    label: Optional[str] = None
    confidence: float = 0.0
    status: str
    message: str
    # Backwards-compatible fields preserved for existing UI & test callers
    sign: Optional[str] = None
    predicted_label: Optional[str] = None
    prediction_status: str
    hand_detected: bool = False
    accepted: bool = False
    sentence: str = ""
    signs: List[str] = Field(default_factory=list)
    valid_frames: int = 0
    confidence_threshold: float = 0.6
    model_loaded: bool = False
    model_framework: str = "unknown"
    frame_number: int = 0
    session_id: str = "default"
    top_predictions: Optional[List[Dict[str, Any]]] = None
    is_mock: bool = False
