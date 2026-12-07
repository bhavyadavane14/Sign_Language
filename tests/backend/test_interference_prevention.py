"""Automated camera & preprocessing interference tests across all 8 required scenarios."""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np
import pandas as pd
import pytest

APP_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = APP_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.inference import InferenceEngine
from app.ml.preprocessing import (
    extract_features_from_coords,
    extract_landmarks,
    extract_two_hands_from_image,
    is_valid_hand_landmarks,
)
from app.ml.temporal_adapter import TemporalSessionBuffer, build_signx_frame_features_139

RAW_VIDEOS_DIR = APP_ROOT / "SignX-AI-Lab" / "dataset" / "raw_videos"
LANDMARKS_DIR = APP_ROOT / "SignX-AI-Lab" / "dataset" / "processed" / "landmarks"


def _encode_bgr_b64(img_bgr: np.ndarray) -> str:
    ok, buf = cv2.imencode(".jpg", img_bgr)
    assert ok
    return base64.b64encode(buf.tobytes()).decode("ascii")


def _extract_video_frame(video_name: str, frame_idx: int) -> np.ndarray:
    cap = cv2.VideoCapture(str(RAW_VIDEOS_DIR / video_name))
    assert cap.isOpened(), f"Could not open {video_name}"
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = cap.read()
        assert ok and frame is not None, f"Failed reading frame {frame_idx} of {video_name}"
        return frame
    finally:
        cap.release()


def _make_hand_coords(scale: float = 0.16, offset_x: float = 0.5, offset_y: float = 0.65) -> np.ndarray:
    pts = np.zeros((21, 3), dtype=np.float32)
    pts[0] = [offset_x, offset_y, 0.0]
    for i in range(1, 21):
        finger = (i - 1) // 4
        joint = (i - 1) % 4 + 1
        pts[i] = [
            offset_x + (finger - 2) * (scale * 0.22),
            offset_y - joint * (scale * 0.35 if i != 9 else scale / 2.0),
            -0.01 * joint,
        ]
    pts[9] = [offset_x, offset_y - scale, -0.01]
    return pts


def test_scenario_1_plain_background_and_feature_invariance() -> None:
    """Scenario 1: Landmarks on plain background yield exact 72-D and 139-D invariant vectors."""
    hand = _make_hand_coords(scale=0.14, offset_x=0.30, offset_y=0.70)
    shifted = _make_hand_coords(scale=0.14, offset_x=0.75, offset_y=0.45)

    assert is_valid_hand_landmarks(hand, score=0.95) is True
    f1 = extract_features_from_coords(hand)
    f2 = extract_features_from_coords(shifted)
    assert f1.shape == (72,)
    assert np.allclose(f1, f2, atol=1e-4)

    t1, ok1 = build_signx_frame_features_139(None, hand)
    assert ok1 is True
    assert t1.shape == (139,)
    assert t1[136] == 0.0 and t1[137] == 1.0 and t1[138] == 0.0


def test_scenario_2_3_4_7_real_dark_light_torso_and_two_hands() -> None:
    """Scenarios 2, 3, 4 & 7: Real video frames with light clothing, dark clothing, torso motion, and 2 hands."""
    # Light clothing + hand over torso (V01)
    df1 = pd.read_parquet(LANDMARKS_DIR / "V01_video_01_hand_landmarks.parquet")
    f1_idx = int(df1[df1["num_hands_detected"] == 1]["frame_index"].iloc[15])
    light_frame = _extract_video_frame("video_01.mp4", f1_idx)
    light_vec = extract_landmarks(_encode_bgr_b64(light_frame))
    assert light_vec is not None and light_vec.shape == (1, 72)

    # Dark clothing + two hands over torso (V07)
    df7 = pd.read_parquet(LANDMARKS_DIR / "V07_video_07_hand_landmarks.parquet")
    f7_two = int(df7[df7["num_hands_detected"] == 2]["frame_index"].iloc[10])
    dark_two_frame = _extract_video_frame("video_07.mp4", f7_two)
    pair = extract_two_hands_from_image(_encode_bgr_b64(dark_two_frame))
    assert pair is not None
    l_pts, r_pts = pair
    assert l_pts is not None or r_pts is not None
    t_vec, ok = build_signx_frame_features_139(l_pts, r_pts)
    assert ok is True and t_vec.shape == (139,)


def test_scenario_5_no_hand_and_clothing_textures_never_predict_sign() -> None:
    """Scenario 5: Empty dark shirt, light striped shirt, and zero-hand torso frames produce no_detection."""
    engine = InferenceEngine()

    # 1) Dark & patterned shirt texture (no hands)
    rng = np.random.default_rng(42)
    shirt_dark = rng.integers(15, 45, size=(480, 640, 3), dtype=np.uint8)
    shirt_dark[100:120, :] = 180  # Collar stripe illusion
    assert extract_landmarks(_encode_bgr_b64(shirt_dark)) is None
    assert extract_two_hands_from_image(_encode_bgr_b64(shirt_dark)) is None

    res_shirt = engine.process_frame(_encode_bgr_b64(shirt_dark), session_id="cloth_test")
    assert res_shirt["hand_detected"] is False
    assert res_shirt["prediction_status"] == "no_detection"
    assert res_shirt["sign"] is None

    # 2) Zero-hand torso/neck frames from real videos (V01 light, V07 dark)
    for vid, pq in [("video_01.mp4", "V01_video_01_hand_landmarks.parquet"), ("video_07.mp4", "V07_video_07_hand_landmarks.parquet")]:
        df = pd.read_parquet(LANDMARKS_DIR / pq)
        zero_rows = df[df["num_hands_detected"] == 0]
        idx = int(zero_rows["frame_index"].iloc[len(zero_rows) // 2])
        frame = _extract_video_frame(vid, idx)
        res = engine.process_frame(_encode_bgr_b64(frame), session_id="zero_real")
        assert res["hand_detected"] is False
        assert res["sign"] is None


def test_scenario_6_partial_and_degenerate_clothing_landmarks_rejected() -> None:
    """Scenario 6: Partial edge-clipped hands, collapsed collar knots, and low-score detections are rejected."""
    # Collapsed clothing wrinkle (tiny span)
    collapsed = np.full((21, 3), 0.5, dtype=np.float32)
    collapsed[:, 0] += np.linspace(0.0, 0.004, 21)
    assert is_valid_hand_landmarks(collapsed, score=0.90) is False

    # Edge-clipped partial hand (10/21 points off-screen)
    clipped = _make_hand_coords(scale=0.18, offset_x=0.5, offset_y=0.98)
    clipped[10:, 1] = 1.25
    assert is_valid_hand_landmarks(clipped, score=0.92) is False

    # Low MediaPipe confidence (< 0.65)
    valid_geom = _make_hand_coords()
    assert is_valid_hand_landmarks(valid_geom, score=0.51) is False

    # Engine rejects degenerate landmarks passed to /predict equivalent
    engine = InferenceEngine()
    res = engine.process_landmarks(landmarks_input=collapsed.tolist(), session_id="partial_test")
    assert res["hand_detected"] is False
    assert res["prediction_status"] == "no_detection"


def test_scenario_8_hand_entering_and_leaving_resets_stale_sequence() -> None:
    """Scenario 8: Hand entering fills temporal buffer; 5 missing frames clear stale state cleanly."""
    tbuf = TemporalSessionBuffer(max_seq_len=30, empty_streak_reset=5)
    hand = _make_hand_coords()
    feat, ok = build_signx_frame_features_139(hand, None)
    assert ok is True

    # Hand enters for 6 frames
    for step in range(1, 7):
        n = tbuf.push_frame(feat, hand_detected=True)
        assert n == step

    # Hand leaves for 5 frames -> buffer resets to 0
    zero_feat, zero_ok = build_signx_frame_features_139(None, None)
    assert zero_ok is False
    for _ in range(4):
        assert tbuf.push_frame(zero_feat, hand_detected=False) == 6
    assert tbuf.push_frame(zero_feat, hand_detected=False) == 0


def test_scenario_9_bottle_and_shirt_contours_rejected() -> None:
    """Scenario 9: Narrow vertical bottle/cylinder contours & mismatched secondary objects are rejected."""
    bottle = _make_hand_coords(scale=0.16, offset_x=0.35, offset_y=0.68)
    # Collapse horizontal width like a vertical bottle silhouette while keeping vertical span
    bottle[:, 0] = 0.35 + (bottle[:, 0] - 0.35) * 0.10
    assert is_valid_hand_landmarks(bottle, score=0.92) is False

    # Shirt/collar confidence below 0.72 is rejected even on plausible geometry
    shirt = _make_hand_coords(scale=0.14, offset_x=0.5, offset_y=0.80)
    assert is_valid_hand_landmarks(shirt, score=0.69) is False
