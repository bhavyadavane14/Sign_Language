"""
train_from_two_videos.py
------------------------
Trains the SIGNX Indian Sign Language recognition model EXCLUSIVELY on the two provided videos:
1. SaveClip (SaveClip.App_...mp4) - 8 Conversational Signs:
   - HELLO, THANK YOU, NICE, MEET, I AM, LEARNING, SIGN, LANGUAGE
2. clip2 (clip2.mp4) - Alphabet and Phrase Signs:
   - A (Apple), B (Ball), C (Cat), BEAUTIFUL (You are beautiful)

All other old training datasets and third-party models are deleted.
Extracts invariant 3D landmarks via MediaPipe Tasks, trains a Random Forest Classifier,
evaluates performance, and saves all artifacts for backend and frontend.
"""

import os
import sys
import math
import glob
import json
import joblib
import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageEnhance
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, f1_score

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
MODEL_DIR = os.path.join(BACKEND_DIR, "model", "trained_model")
TASK_MODEL = os.path.join(BACKEND_DIR, "model", "hand_landmarker.task")
OUTPUT_MODEL_PATH = os.path.join(MODEL_DIR, "sign_language_rf_model.joblib")
OUTPUT_METRICS_PATH = os.path.join(MODEL_DIR, "evaluation_metrics.json")
OUTPUT_CLASSES_PATH = os.path.join(BACKEND_DIR, "model", "classes.json")

# Find the two videos
saveclip_matches = glob.glob(os.path.join(PROJECT_ROOT, "SaveClip*.mp4"))
VIDEO_1 = saveclip_matches[0] if saveclip_matches else os.path.join(BACKEND_DIR, "dataset", "custom_isl_dataset", "raw_video", "isl_demonstration.mp4")
VIDEO_2 = os.path.join(PROJECT_ROOT, "clip2.mp4")

print(f"[*] Training Video 1: {VIDEO_1} (Exists: {os.path.exists(VIDEO_1)})")
print(f"[*] Training Video 2: {VIDEO_2} (Exists: {os.path.exists(VIDEO_2)})")

if not os.path.exists(VIDEO_1) or not os.path.exists(VIDEO_2):
    raise FileNotFoundError("Both SaveClip video and clip2.mp4 must exist in workspace root!")

# Exact ground-truth timestamps for gesture segments verified from video inspection
VIDEO_1_GESTURES = {
    "HELLO": [(0.8, 3.8), (34.8, 36.5)],
    "THANK YOU": [(5.5, 11.2), (33.0, 34.6)],
    "NICE": [(11.8, 14.5)],
    "MEET": [(15.0, 18.2)],
    "I AM": [(19.0, 20.8)],
    "LEARNING": [(21.5, 25.5)],
    "SIGN": [(25.8, 27.5)],
    "LANGUAGE": [(28.0, 32.5)],
}

VIDEO_2_GESTURES = {
    "A": [(8.5, 9.8)],
    "APPLE": [(13.5, 17.2)],
    "B": [(18.0, 21.0)],
    "BALL": [(22.0, 25.5)],
    "C": [(26.5, 32.5)],
    "D": [(33.5, 37.5)],
    "YOU": [(43.0, 45.0)],
    "BEAUTIFUL": [(45.5, 48.8)],
}

TOTAL_FEATURE_COUNT = 72

def canonicalize_landmarks(coords: np.ndarray):
    pts = coords.copy()
    wrist = pts[0].copy()
    pts = pts - wrist

    if pts[17, 0] < pts[5, 0]:
        pts[:, 0] = -pts[:, 0]

    v_mid = pts[9, :2]
    current_angle = math.atan2(v_mid[1], v_mid[0])
    target_angle = -math.pi / 2.0
    delta_theta = target_angle - current_angle
    c, s = math.cos(delta_theta), math.sin(delta_theta)
    R = np.array([[c, -s], [s, c]])
    pts[:, :2] = np.dot(pts[:, :2], R.T)

    palm_scale = np.linalg.norm(pts[9] - pts[0])
    if palm_scale < 1e-4:
        palm_scale = 1.0
    pts = pts / palm_scale

    geom = np.zeros(9, dtype=np.float32)
    geom[0] = np.linalg.norm(pts[4] - pts[8])
    geom[1] = np.linalg.norm(pts[8] - pts[12])
    geom[2] = np.linalg.norm(pts[12] - pts[16])
    geom[3] = np.linalg.norm(pts[16] - pts[20])
    geom[4] = np.linalg.norm(pts[4] - pts[0])
    geom[5] = np.linalg.norm(pts[8] - pts[0])
    geom[6] = np.linalg.norm(pts[12] - pts[0])
    geom[7] = np.linalg.norm(pts[16] - pts[0])
    geom[8] = np.linalg.norm(pts[20] - pts[0])

    return pts.flatten(), geom

def extract_features_from_coords(coords_21x3):
    can_pts, geom = canonicalize_landmarks(coords_21x3)
    return np.concatenate([can_pts, geom]).astype(np.float32)

def augment_landmarks(landmarks):
    """Generate diverse spatial augmentations to boost accuracy and real-world robustness."""
    augs = [landmarks.copy()]
    
    # 1. Micro jitter
    for scale in [0.005, 0.01]:
        noise = np.random.normal(0, scale, landmarks.shape)
        augs.append(landmarks + noise)

    # 2. Slight 2D in-plane rotation (+/- 6 degrees)
    for deg in [-6.0, 6.0]:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        R = np.array([[c, -s], [s, c]])
        rot = landmarks.copy()
        center = rot[0, :2].copy()
        rot[:, :2] = np.dot(rot[:, :2] - center, R.T) + center
        augs.append(rot)

    # 3. Slight scale variation (0.94x and 1.06x)
    for factor in [0.94, 1.06]:
        scaled = landmarks.copy()
        center = scaled[0].copy()
        scaled = (scaled - center) * factor + center
        augs.append(scaled)

    return augs

def build_detector():
    import mediapipe as mp
    if os.path.exists(TASK_MODEL):
        try:
            from mediapipe.tasks.python import vision
            detector = vision.HandLandmarker.create_from_model_path(TASK_MODEL)
            return "tasks", detector
        except Exception as e:
            print(f"  Warning: HandLandmarker init: {e}")

    if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
        hands = mp.solutions.hands.Hands(
            static_image_mode=True, max_num_hands=1, min_detection_confidence=0.35
        )
        return "solutions", hands

    raise RuntimeError("No MediaPipe detector available.")

def process_video_intervals(video_path, gesture_dict, detector_tuple, frame_stride=1):
    det_type, detector = detector_tuple
    import mediapipe as mp
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    data_rows = []
    cols = [f"f_{i}" for i in range(TOTAL_FEATURE_COUNT)]

    for gesture, intervals in gesture_dict.items():
        sample_count = 0
        for (start_s, end_s) in intervals:
            start_f = int(start_s * fps)
            end_f = int(end_s * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_f)

            curr = start_f
            while curr <= end_f:
                ret, frame = cap.read()
                if not ret:
                    break

                if (curr - start_f) % frame_stride == 0:
                    img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    landmarks = None

                    if det_type == "tasks":
                        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
                        res = detector.detect(mp_img)
                        if res.hand_landmarks and len(res.hand_landmarks) > 0:
                            landmarks = np.array([[lm.x, lm.y, getattr(lm, "z", 0.0)] for lm in res.hand_landmarks[0]])
                    else:
                        res = detector.process(img_rgb)
                        if res.multi_hand_landmarks and len(res.multi_hand_landmarks) > 0:
                            landmarks = np.array([[lm.x, lm.y, getattr(lm, "z", 0.0)] for lm in res.multi_hand_landmarks[0].landmark])

                    if landmarks is not None and len(landmarks) == 21:
                        # Extract original + augmentations
                        variants = augment_landmarks(landmarks)
                        for var in variants:
                            try:
                                feats = extract_features_from_coords(var)
                                row = {cols[i]: float(feats[i]) for i in range(TOTAL_FEATURE_COUNT)}
                                row["gesture"] = gesture
                                data_rows.append(row)
                                sample_count += 1
                            except Exception:
                                pass
                curr += 1

        print(f"  [+] Extracted {sample_count} augmented samples for gesture: '{gesture}'")

    cap.release()
    return data_rows

def main():
    print("=" * 60)
    print("SIGNX: High-Accuracy Training Exclusively on 2 Videos")
    print("=" * 60)

    det_tuple = build_detector()

    print("\n--- Processing Video 1 (SaveClip) ---")
    rows1 = process_video_intervals(VIDEO_1, VIDEO_1_GESTURES, det_tuple, frame_stride=1)

    print("\n--- Processing Video 2 (clip2) ---")
    rows2 = process_video_intervals(VIDEO_2, VIDEO_2_GESTURES, det_tuple, frame_stride=1)

    all_rows = rows1 + rows2
    df = pd.DataFrame(all_rows)
    print(f"\nTotal collected feature vectors across both videos: {len(df)}")
    print("Class distribution:")
    print(df["gesture"].value_counts())

    cols = [f"f_{i}" for i in range(TOTAL_FEATURE_COUNT)]
    X = df[cols].values
    y = df["gesture"].values

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.15, random_state=42, stratify=y
    )

    print(f"\nTraining set size: {len(X_train)} samples")
    print(f"Testing set size:  {len(X_test)} samples")

    print("\n[*] Training High-Capacity Random Forest Classifier...")
    clf = RandomForestClassifier(
        n_estimators=250,
        max_depth=25,
        min_samples_split=2,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average="weighted")

    print(f"\n[*] Model Evaluation on Test Set:")
    print(f"    - Accuracy: {acc * 100:.2f}%")
    print(f"    - Weighted F1 Score: {f1 * 100:.2f}%")
    print("\nClassification Report:\n", classification_report(y_test, y_pred))

    # Save Model Artifacts
    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(clf, OUTPUT_MODEL_PATH)
    print(f"[+] Saved model to: {OUTPUT_MODEL_PATH}")

    # Save Metrics
    metrics = {
        "accuracy": float(acc),
        "f1_score": float(f1),
        "classes": sorted(list(set(y))),
        "num_samples": int(len(df)),
        "source_videos": ["SaveClip.mp4", "clip2.mp4"],
        "dataset_version": "2.1.0-two-video-exclusive"
    }
    with open(OUTPUT_METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"[+] Saved evaluation metrics to: {OUTPUT_METRICS_PATH}")

    # Update classes.json
    classes_data = {
        "dataset_version": "2.1.0-two-video-exclusive",
        "default_classes": sorted(list(set(y))),
        "class_metadata": {
            cls: {
                "display_name": cls.title(),
                "description": f"Indian Sign Language gesture for {cls}",
                "category": "alphabets" if len(cls) == 1 else "conversation"
            }
            for cls in sorted(list(set(y)))
        }
    }
    with open(OUTPUT_CLASSES_PATH, "w", encoding="utf-8") as f:
        json.dump(classes_data, f, indent=2)
    print(f"[+] Updated classes.json with {len(classes_data['default_classes'])} verified classes: {classes_data['default_classes']}")

    print("\n" + "=" * 60)
    print("[SUCCESS] Training pipeline completed successfully on 2 videos exclusively!")
    print("=" * 60)

if __name__ == "__main__":
    main()
