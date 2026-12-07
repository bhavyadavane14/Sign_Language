"""
SIGNX Preprocessing
====================
Extracts hand landmarks from camera frames using MediaPipe.
Computes 72-dimensional rotation-, translation-, and scale-invariant biomechanical features.

Pipeline:
1. Decode base64 image -> OpenCV BGR image
2. Convert BGR -> RGB
3. Run MediaPipe Hands detection (Tasks or Solutions)
4. Extract 21 hand landmarks x 3 coordinates
5. Apply invariant normalization & biomechanical metrics -> 72 features
"""

import os
import math
import logging
from typing import Optional, Tuple
import cv2
import numpy as np
import base64

logger = logging.getLogger(__name__)

# Detector singletons
_detector_type = None
_detector_instance = None
_two_hand_detector_type = None
_two_hand_detector_instance = None

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(SCRIPT_DIR)
BACKEND_DIR = os.path.dirname(APP_DIR)
TASK_MODEL_PATH = os.path.join(BACKEND_DIR, "model", "hand_landmarker.task")


def _get_detector():
    """Lazy-initialize MediaPipe detector with fallback."""
    global _detector_type, _detector_instance
    if _detector_instance is not None:
        return _detector_type, _detector_instance

    import mediapipe as mp

    if os.path.exists(TASK_MODEL_PATH):
        try:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            options = vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=TASK_MODEL_PATH),
                running_mode=vision.RunningMode.IMAGE,
                num_hands=1,
                min_hand_detection_confidence=0.72,
                min_hand_presence_confidence=0.72,
            )
            detector = vision.HandLandmarker.create_from_options(options)
            _detector_type = "tasks"
            _detector_instance = detector
            logger.info("Initialized MediaPipe Tasks HandLandmarker from .task model")
            return _detector_type, _detector_instance
        except Exception as e:
            logger.warning(f"Could not init MediaPipe Tasks: {e}")

    if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
        try:
            hands = mp.solutions.hands.Hands(
                static_image_mode=True,
                max_num_hands=1,
                min_detection_confidence=0.72,
            )
            _detector_type = "solutions"
            _detector_instance = hands
            logger.info("Initialized MediaPipe Solutions Hands")
            return _detector_type, _detector_instance
        except Exception as e:
            logger.error(f"Could not init MediaPipe Solutions: {e}")

    raise RuntimeError("No MediaPipe detector available.")


def _get_two_hand_detector():
    """Lazy-initialize 2-hand MediaPipe detector for temporal 139-D image extraction."""
    global _two_hand_detector_type, _two_hand_detector_instance
    if _two_hand_detector_instance is not None:
        return _two_hand_detector_type, _two_hand_detector_instance

    import mediapipe as mp

    if os.path.exists(TASK_MODEL_PATH):
        try:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            options = vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=TASK_MODEL_PATH),
                running_mode=vision.RunningMode.IMAGE,
                num_hands=2,
                min_hand_detection_confidence=0.72,
                min_hand_presence_confidence=0.72,
            )
            detector = vision.HandLandmarker.create_from_options(options)
            _two_hand_detector_type = "tasks"
            _two_hand_detector_instance = detector
            logger.info("Initialized 2-hand MediaPipe Tasks HandLandmarker")
            return _two_hand_detector_type, _two_hand_detector_instance
        except Exception as e:
            logger.warning(f"Could not init 2-hand MediaPipe Tasks: {e}")

    if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
        try:
            hands = mp.solutions.hands.Hands(
                static_image_mode=True,
                max_num_hands=2,
                min_detection_confidence=0.72,
            )
            _two_hand_detector_type = "solutions"
            _two_hand_detector_instance = hands
            logger.info("Initialized 2-hand MediaPipe Solutions Hands")
            return _two_hand_detector_type, _two_hand_detector_instance
        except Exception as e:
            logger.error(f"Could not init 2-hand MediaPipe Solutions: {e}")

    return _get_detector()


def decode_base64_image(image_b64: str) -> Optional[np.ndarray]:
    """Decode a base64-encoded image string to an OpenCV BGR image."""
    try:
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]

        img_data = base64.b64decode(image_b64)
        nparr = np.frombuffer(img_data, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if img is None:
            logger.warning("Failed to decode image from base64 data")
            return None

        return img
    except Exception as e:
        logger.error(f"Base64 decode error: {e}")
        return None


def is_valid_hand_landmarks(
    coords_21x3: np.ndarray,
    score: Optional[float] = None,
    min_score: float = 0.72,
) -> bool:
    """
    Validate extracted 21x3 hand landmarks against empirical anatomy & frame bounds
    so clothing folds, shirts, bottles, neck/collar shadows, and background edges are rejected.
    """
    if score is not None and (not math.isfinite(score) or score < min_score):
        return False

    pts = np.asarray(coords_21x3, dtype=np.float32)
    if pts.shape != (21, 3) or not np.all(np.isfinite(pts)):
        return False

    if float(np.max(np.abs(pts[:, 2]))) > 0.90:
        return False

    xs = pts[:, 0]
    ys = pts[:, 1]
    in_frame = int(np.sum((xs >= -0.05) & (xs <= 1.05) & (ys >= -0.05) & (ys <= 1.05)))
    if in_frame < 16:
        return False

    bbox_w = float(xs.max() - xs.min())
    bbox_h = float(ys.max() - ys.min())
    bbox_min = min(bbox_w, bbox_h)
    bbox_max = max(bbox_w, bbox_h)
    if bbox_max < 0.04 or bbox_max > 0.78 or bbox_min < 0.020:
        return False
    if bbox_max / max(bbox_min, 1e-5) > 5.8:
        return False

    palm_3d = float(np.linalg.norm(pts[9] - pts[0]))
    if not math.isfinite(palm_3d) or palm_3d < 0.024 or palm_3d > 0.50:
        return False

    # Reject collapsed vertical bottle/cup edges or stretched shirt creases
    palm_width = float(np.linalg.norm(pts[5] - pts[17]))
    knuckle_ridge = float(
        np.linalg.norm(pts[5] - pts[9])
        + np.linalg.norm(pts[9] - pts[13])
        + np.linalg.norm(pts[13] - pts[17])
    )
    if palm_width < palm_3d * 0.30 or palm_width > palm_3d * 1.55:
        return False
    if knuckle_ridge < palm_3d * 0.38 or knuckle_ridge > palm_3d * 1.80:
        return False

    chains = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))
    total_chain = 0.0
    valid_chains = 0
    for a, b, c, d in chains:
        clen = float(
            np.linalg.norm(pts[b] - pts[a])
            + np.linalg.norm(pts[c] - pts[b])
            + np.linalg.norm(pts[d] - pts[c])
        )
        total_chain += clen
        if palm_3d * 0.40 <= clen <= palm_3d * 2.65:
            valid_chains += 1
    if (total_chain / 5.0) < palm_3d * 0.40 or valid_chains < 3:
        return False

    return True


def canonicalize_landmarks(coords: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    Transforms 21x3 coordinates into canonical invariant pose:
    1. Wrist relative (landmark 0 = [0, 0, 0])
    2. Handedness mirroring
    3. 2D rotation alignment (wrist to middle MCP straight UP)
    4. Palm length scale normalization
    5. 9 Invariant biomechanical features
    """
    pts = coords.copy()

    # 1. Wrist-relative
    wrist = pts[0].copy()
    pts = pts - wrist

    # 2. Handedness mirroring
    if pts[17, 0] < pts[5, 0]:
        pts[:, 0] = -pts[:, 0]

    # 3. 2D rotation alignment
    v_mid = pts[9, :2]
    current_angle = math.atan2(v_mid[1], v_mid[0])
    target_angle = -math.pi / 2.0
    delta_theta = target_angle - current_angle
    c, s = math.cos(delta_theta), math.sin(delta_theta)
    R = np.array([[c, -s], [s, c]])
    pts[:, :2] = pts[:, :2] @ R.T

    # 4. Scale normalization
    palm_len = float(np.linalg.norm(pts[9]))
    if palm_len < 1e-4:
        dists = np.linalg.norm(pts, axis=1)
        palm_len = float(np.max(dists)) if np.max(dists) > 1e-4 else 1.0
    pts = pts / palm_len

    # 5. Biomechanical features
    is_thumb_ext = 1.0 if (pts[4, 0] < pts[2, 0] - 0.15 or pts[4, 1] < pts[2, 1]) else 0.0
    is_index_ext = 1.0 if pts[8, 1] < pts[6, 1] - 0.10 else 0.0
    is_middle_ext = 1.0 if pts[12, 1] < pts[10, 1] - 0.10 else 0.0
    is_ring_ext = 1.0 if pts[16, 1] < pts[14, 1] - 0.10 else 0.0
    is_pinky_ext = 1.0 if pts[20, 1] < pts[18, 1] - 0.10 else 0.0
    ext_count = is_thumb_ext + is_index_ext + is_middle_ext + is_ring_ext + is_pinky_ext

    pinch_dist = float(np.linalg.norm(pts[4] - pts[8]))
    spread_dist = float(np.linalg.norm(pts[8] - pts[20]))
    d_8_12 = float(np.linalg.norm(pts[8] - pts[12]))
    d_12_16 = float(np.linalg.norm(pts[12] - pts[16]))
    d_16_20 = float(np.linalg.norm(pts[16] - pts[20]))
    tightness = (d_8_12 + d_12_16 + d_16_20) / 3.0

    geom = np.array([
        is_thumb_ext, is_index_ext, is_middle_ext, is_ring_ext, is_pinky_ext,
        ext_count, pinch_dist, spread_dist, tightness
    ], dtype=np.float32)

    return pts.flatten(), geom


def extract_features_from_coords(coords_21x3: np.ndarray) -> np.ndarray:
    """Combines canonical 63 coordinates and 9 biomechanical features into 72-vector."""
    can_pts, geom = canonicalize_landmarks(coords_21x3)
    return np.concatenate([can_pts, geom]).astype(np.float32)


def extract_landmarks(image_b64: str) -> Optional[np.ndarray]:
    """
    Extract 72-feature invariant biomechanical hand vector from a base64-encoded image.
    
    Returns:
        NumPy array of shape (1, 72) with invariant features, or None if no hand detected.
    """
    try:
        img_bgr = decode_base64_image(image_b64)
        if img_bgr is None:
            return None

        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        det_type, detector = _get_detector()
        landmarks_raw = None

        if det_type == "tasks":
            import mediapipe as mp
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
            res = detector.detect(mp_img)
            handed_list = getattr(res, "handedness", None) or []
            if res.hand_landmarks and len(res.hand_landmarks) > 0:
                cand = np.array([[lm.x, lm.y, getattr(lm, "z", 0.0)] for lm in res.hand_landmarks[0]], dtype=np.float32)
                score = float(handed_list[0][0].score) if (len(handed_list) > 0 and handed_list[0] and hasattr(handed_list[0][0], "score")) else None
                if is_valid_hand_landmarks(cand, score=score):
                    landmarks_raw = cand
        else:
            res = detector.process(img_rgb)
            handed_list = getattr(res, "multi_handedness", None) or []
            if res.multi_hand_landmarks and len(res.multi_hand_landmarks) > 0:
                cand = np.array([[lm.x, lm.y, getattr(lm, "z", 0.0)] for lm in res.multi_hand_landmarks[0].landmark], dtype=np.float32)
                score = float(handed_list[0].classification[0].score) if (len(handed_list) > 0 and handed_list[0].classification) else None
                if is_valid_hand_landmarks(cand, score=score):
                    landmarks_raw = cand

        if landmarks_raw is None or len(landmarks_raw) != 21:
            return None

        # Compute 72 invariant features
        features_72 = extract_features_from_coords(landmarks_raw)
        return features_72.reshape(1, -1)

    except Exception as e:
        logger.error(f"Landmark extraction error: {e}")
        return None


def extract_two_hands_from_image(
    image_b64: str,
) -> Optional[Tuple[Optional[np.ndarray], Optional[np.ndarray]]]:
    """Extract up to 2 hands (21x3 each) + handedness from base64 image for temporal 139-D features."""
    try:
        img_bgr = decode_base64_image(image_b64)
        if img_bgr is None:
            return None

        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        det_type, detector = _get_two_hand_detector()
        left_pts: Optional[np.ndarray] = None
        right_pts: Optional[np.ndarray] = None

        if det_type == "tasks":
            import mediapipe as mp
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
            res = detector.detect(mp_img)
            handed_list = getattr(res, "handedness", None) or []
            for idx, lms in enumerate(res.hand_landmarks or []):
                if len(lms) != 21:
                    continue
                arr = np.array([[lm.x, lm.y, getattr(lm, "z", 0.0)] for lm in lms], dtype=np.float32)
                side = ""
                score = None
                if idx < len(handed_list) and handed_list[idx]:
                    side = str(getattr(handed_list[idx][0], "category_name", "")).strip().lower()
                    if hasattr(handed_list[idx][0], "score"):
                        score = float(handed_list[idx][0].score)
                if not is_valid_hand_landmarks(arr, score=score):
                    continue
                if side == "right" and right_pts is None:
                    right_pts = arr
                elif side == "left" and left_pts is None:
                    left_pts = arr
                elif left_pts is None:
                    left_pts = arr
                elif right_pts is None:
                    right_pts = arr
        else:
            res = detector.process(img_rgb)
            handed_list = getattr(res, "multi_handedness", None) or []
            for idx, hand_lms in enumerate(res.multi_hand_landmarks or []):
                if len(hand_lms.landmark) != 21:
                    continue
                arr = np.array(
                    [[lm.x, lm.y, getattr(lm, "z", 0.0)] for lm in hand_lms.landmark],
                    dtype=np.float32,
                )
                side = ""
                score = None
                if idx < len(handed_list) and handed_list[idx].classification:
                    side = str(handed_list[idx].classification[0].label).strip().lower()
                    if hasattr(handed_list[idx].classification[0], "score"):
                        score = float(handed_list[idx].classification[0].score)
                if not is_valid_hand_landmarks(arr, score=score):
                    continue
                if side == "right" and right_pts is None:
                    right_pts = arr
                elif side == "left" and left_pts is None:
                    left_pts = arr
                elif left_pts is None:
                    left_pts = arr
                elif right_pts is None:
                    right_pts = arr

        if left_pts is None and right_pts is None:
            return None

        # Prevent simultaneous phantom co-detection (e.g., shirt/bottle beside real hand)
        if left_pts is not None and right_pts is not None:
            l_palm = max(float(np.linalg.norm(left_pts[9] - left_pts[0])), 1e-4)
            r_palm = max(float(np.linalg.norm(right_pts[9] - right_pts[0])), 1e-4)
            ratio = l_palm / r_palm
            center_dist = float(np.linalg.norm(left_pts[9] - right_pts[9]))
            if ratio < 0.50 or ratio > 2.0 or center_dist < min(l_palm, r_palm) * 0.42:
                # Keep the larger/more coherent foreground hand only
                if l_palm >= r_palm:
                    right_pts = None
                else:
                    left_pts = None

        return left_pts, right_pts
    except Exception as e:
        logger.error(f"Two-hand landmark extraction error: {e}")
        return None


def get_preprocessing_info() -> dict:
    """Return information about the preprocessing pipeline."""
    return {
        "method": "MediaPipe Hands + Invariant Biomechanical Normalization",
        "features": 72,
        "landmarks": 21,
        "coordinates_per_landmark": 3,
        "biomechanical_features": 9,
        "invariance": ["wrist-relative", "rotation-aligned", "palm-scaled", "handedness-mirrored"],
        "max_hands": 1,
        "min_detection_confidence": 0.45,
        "input_format": "Base64-encoded image (JPEG/PNG)",
        "output_format": "NumPy array of shape (1, 72)",
    }
