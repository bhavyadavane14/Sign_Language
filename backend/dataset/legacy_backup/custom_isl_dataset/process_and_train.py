"""
process_and_train.py
--------------------
Self-contained video slicing, Pillow augmentation, landmark extraction, and model training.
1. Slices source video into gesture clips.
2. Extracts frames per clip.
3. Augments frames using Python Pillow (PIL) for brightness, contrast, rotation, zoom.
4. Extracts 3D hand landmarks using MediaPipe and builds 72-feature invariant vectors.
5. Trains Random Forest classifier on all gestures.
6. Saves model artifact, metrics, and updated classes.json.
"""

import os
import sys
import math
import json
import joblib
import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageEnhance
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score, f1_score

# Ensure safe printing on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_DIR = os.path.dirname(SCRIPT_DIR)
BACKEND_DIR = os.path.dirname(DATASET_DIR)
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)

SOURCE_VIDEO = os.path.join(SCRIPT_DIR, "raw_video", "isl_demonstration.mp4")
SLICED_DIR = os.path.join(SCRIPT_DIR, "sliced_clips")
FRAMES_DIR = os.path.join(SCRIPT_DIR, "extracted_frames")
AUGMENTED_DIR = os.path.join(SCRIPT_DIR, "augmented_frames")
OUTPUT_CSV = os.path.join(SCRIPT_DIR, "combined_dataset.csv")
PRIMARY_CSV = os.path.join(BACKEND_DIR, "dataset", "prototype_dataset.csv")

MODEL_DIR = os.path.join(BACKEND_DIR, "model", "trained_model")
MODEL_PATH = os.path.join(MODEL_DIR, "sign_language_rf_model.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "evaluation_metrics.json")
CLASSES_JSON = os.path.join(BACKEND_DIR, "model", "classes.json")
TASK_MODEL = os.path.join(BACKEND_DIR, "model", "hand_landmarker.task")

# Exact timestamps and visual breakdown from the user's table:
# 00:00 - 00:04: "Hi / Hello" -> Open hand waving forward
# 00:05 - 00:10 & 00:33 - 00:36: "Thank you" -> Flat hand with fingertips near chin/lower mouth
# 00:11 - 00:13: "Nice" -> Dominant open hand slides across flat palm
# 00:14 - 00:18: "To meet you" / "Nice to meet you" -> Both index fingers pointing up, moving together
# 00:19 - 00:20: "I am" / "I" -> Index finger pointing directly inward toward center of chest
# 00:21 - 00:24: "Learning" -> Non-dominant hand flat book, dominant scooping to head/forehead
# 00:25 - 00:27: "Sign" -> Both hands with extended index fingers rotating in alternating circles
# 00:28 - 00:32: "Language" -> Both hands moving outward undulating smoothly
GESTURE_INTERVALS = {
    "HELLO": [(0.0, 4.0)],
    "THANK YOU": [(5.0, 10.0), (33.0, 35.8)],
    "NICE": [(10.8, 13.2)],
    "MEET": [(13.8, 18.2)],
    "I AM": [(18.8, 20.6)],
    "LEARNING": [(21.0, 24.5)],
    "SIGN": [(24.8, 27.5)],
    "LANGUAGE": [(27.8, 32.5)],
}

TOTAL_FEATURE_COUNT = 72


def canonicalize_landmarks(coords: np.ndarray):
    """
    Transforms 21x3 coordinates into canonical pose:
    1. Wrist relative (landmark 0 = [0, 0, 0])
    2. Handedness normalization
    3. Rotation alignment (wrist to middle MCP straight UP)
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


def extract_features_from_coords(coords_21x3):
    can_pts, geom = canonicalize_landmarks(coords_21x3)
    return np.concatenate([can_pts, geom]).astype(np.float32)


def slice_video():
    print("\n[STEP 1] Slicing video into gesture clips based on visual breakdown table...")
    os.makedirs(SLICED_DIR, exist_ok=True)
    cap = cv2.VideoCapture(SOURCE_VIDEO)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {SOURCE_VIDEO}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")

    for gesture, intervals in GESTURE_INTERVALS.items():
        safe_name = gesture.lower().replace(" ", "_")
        out_file = os.path.join(SLICED_DIR, f"{safe_name}.mp4")
        writer = cv2.VideoWriter(out_file, fourcc, fps, (width, height))
        total_count = 0

        for (start_s, end_s) in intervals:
            start_frame = int(start_s * fps)
            end_frame = int(end_s * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

            curr = start_frame
            while curr <= end_frame:
                ret, frame = cap.read()
                if not ret:
                    break
                writer.write(frame)
                total_count += 1
                curr += 1

        writer.release()
        int_str = ", ".join([f"{s:.1f}s-{e:.1f}s" for s, e in intervals])
        print(f"  [+] Sliced {gesture:12s} ({int_str}): {total_count} frames -> {out_file}")

    cap.release()


def extract_and_augment_frames():
    print("\n[STEP 2 & 3] Extracting and augmenting frames using Python Pillow...")
    os.makedirs(FRAMES_DIR, exist_ok=True)
    os.makedirs(AUGMENTED_DIR, exist_ok=True)

    extracted_records = []

    for gesture in GESTURE_INTERVALS.keys():
        safe_name = gesture.lower().replace(" ", "_")
        clip_path = os.path.join(SLICED_DIR, f"{safe_name}.mp4")
        gesture_raw_dir = os.path.join(FRAMES_DIR, safe_name)
        gesture_aug_dir = os.path.join(AUGMENTED_DIR, safe_name)
        os.makedirs(gesture_raw_dir, exist_ok=True)
        os.makedirs(gesture_aug_dir, exist_ok=True)

        cap = cv2.VideoCapture(clip_path)
        frame_idx = 0
        saved_count = 0

        while True:
            ret, cv_frame = cap.read()
            if not ret:
                break

            # Sample frames (every 2nd frame)
            if frame_idx % 2 == 0:
                raw_filename = f"{safe_name}_frame_{frame_idx:04d}.png"
                raw_path = os.path.join(gesture_raw_dir, raw_filename)
                cv2.imwrite(raw_path, cv_frame)
                extracted_records.append((raw_path, gesture))
                saved_count += 1

                # Pillow Augmentation
                pil_img = Image.fromarray(cv2.cvtColor(cv_frame, cv2.COLOR_BGR2RGB))
                w, h = pil_img.size

                # 1. Brightness
                p_b_high = os.path.join(gesture_aug_dir, f"{safe_name}_bright_high_{frame_idx:04d}.png")
                ImageEnhance.Brightness(pil_img).enhance(1.18).save(p_b_high)
                extracted_records.append((p_b_high, gesture))

                p_b_low = os.path.join(gesture_aug_dir, f"{safe_name}_bright_low_{frame_idx:04d}.png")
                ImageEnhance.Brightness(pil_img).enhance(0.85).save(p_b_low)
                extracted_records.append((p_b_low, gesture))

                # 2. Contrast
                p_c = os.path.join(gesture_aug_dir, f"{safe_name}_contrast_{frame_idx:04d}.png")
                ImageEnhance.Contrast(pil_img).enhance(1.20).save(p_c)
                extracted_records.append((p_c, gesture))

                # 3. Rotations (-6 and +6 degrees)
                p_rot_neg = os.path.join(gesture_aug_dir, f"{safe_name}_rot_neg_{frame_idx:04d}.png")
                pil_img.rotate(-6, resample=Image.BICUBIC).save(p_rot_neg)
                extracted_records.append((p_rot_neg, gesture))

                p_rot_pos = os.path.join(gesture_aug_dir, f"{safe_name}_rot_pos_{frame_idx:04d}.png")
                pil_img.rotate(6, resample=Image.BICUBIC).save(p_rot_pos)
                extracted_records.append((p_rot_pos, gesture))

                # 4. Zoom / Crop
                crop_box = (int(w * 0.03), int(h * 0.03), int(w * 0.97), int(h * 0.97))
                p_zoom = os.path.join(gesture_aug_dir, f"{safe_name}_zoom_{frame_idx:04d}.png")
                pil_img.crop(crop_box).resize((w, h), Image.BICUBIC).save(p_zoom)
                extracted_records.append((p_zoom, gesture))

            frame_idx += 1

        cap.release()
        print(f"  [+] {gesture:12s}: {saved_count} raw frames, {saved_count * 7} augmented images")

    return extracted_records


def build_detector():
    """Builds MediaPipe detector supporting either Tasks or Solutions."""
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
            static_image_mode=True, max_num_hands=1, min_detection_confidence=0.45
        )
        return "solutions", hands

    raise RuntimeError("No MediaPipe detector available.")


def extract_landmarks_from_records(extracted_records):
    print("\n[STEP 4] Extracting 3D hand landmarks and invariant biomechanical vectors...")
    import mediapipe as mp
    det_type, detector = build_detector()

    cols = [f"f_{i}" for i in range(TOTAL_FEATURE_COUNT)]
    dataset_rows = []
    success_counts = {}

    for idx, (img_path, gesture) in enumerate(extracted_records):
        if idx % 100 == 0:
            print(f"  Processed {idx}/{len(extracted_records)} images...")

        img_bgr = cv2.imread(img_path)
        if img_bgr is None:
            continue

        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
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
            try:
                features = extract_features_from_coords(landmarks)
                row_dict = {cols[i]: float(features[i]) for i in range(TOTAL_FEATURE_COUNT)}
                row_dict["gesture"] = gesture
                dataset_rows.append(row_dict)
                success_counts[gesture] = success_counts.get(gesture, 0) + 1
            except Exception:
                continue

    print("\n[SUMMARY] Successfully extracted landmark samples per gesture:")
    for g, cnt in success_counts.items():
        print(f"  - {g:12s}: {cnt} valid feature vectors")

    return pd.DataFrame(dataset_rows)


def train_and_save_model(new_df):
    print("\n[STEP 5] Training Random Forest classifier and saving artifacts...")
    cols = [f"f_{i}" for i in range(TOTAL_FEATURE_COUNT)]

    # Exclusively train on video gestures from the table
    combined_df = new_df.copy()

    # Save to primary and custom locations
    os.makedirs(os.path.dirname(OUTPUT_CSV), exist_ok=True)
    combined_df.to_csv(OUTPUT_CSV, index=False)
    os.makedirs(os.path.dirname(PRIMARY_CSV), exist_ok=True)
    combined_df.to_csv(PRIMARY_CSV, index=False)
    print(f"  [+] Saved combined dataset ({len(combined_df)} samples) to: {PRIMARY_CSV}")

    X = combined_df[cols].values
    y = combined_df["gesture"].values
    classes = sorted(list(np.unique(y)))

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    rf = RandomForestClassifier(
        n_estimators=120,
        max_depth=20,
        random_state=42,
        class_weight="balanced"
    )
    rf.fit(X_train, y_train)

    # Evaluate
    y_pred = rf.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average="weighted")
    cm = confusion_matrix(y_test, y_pred, labels=classes)
    cr = classification_report(y_test, y_pred, labels=classes, output_dict=True)

    print("\n" + "=" * 65)
    print("MODEL EVALUATION RESULTS ACROSS ALL TRAINED CLASSES")
    print("=" * 65)
    print(f"Overall Accuracy: {acc * 100:.2f}%")
    print(f"Weighted F1:     {f1 * 100:.2f}%")
    print(f"Total Classes:   {len(classes)} -> {classes}")
    print("-" * 65)
    print(classification_report(y_test, y_pred, labels=classes))
    print("=" * 65)

    # Save model
    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(rf, MODEL_PATH)
    print(f"  [+] Saved trained model: {MODEL_PATH}")

    # Save metrics
    metrics = {
        "model_name": "Random Forest Classifier (Video Trained + Invariant Biomechanical)",
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "total_samples": len(combined_df),
        "classes": classes,
        "metrics": {
            "accuracy": round(acc, 4),
            "precision": round(cr["weighted avg"]["precision"], 4),
            "recall": round(cr["weighted avg"]["recall"], 4),
            "f1_score": round(f1, 4)
        },
        "confusion_matrix": {
            "labels": classes,
            "matrix": cm.tolist()
        },
        "classification_report": cr
    }
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"  [+] Saved evaluation metrics: {METRICS_PATH}")

    # Save updated classes.json
    classes_payload = {
        "dataset_version": "2.0.0-isl-video-trained",
        "default_classes": classes,
        "class_metadata": {
            cls: {
                "display_name": cls.title(),
                "description": f"Sign language gesture for {cls}",
                "category": "conversation"
            }
            for cls in classes
        }
    }
    with open(CLASSES_JSON, "w", encoding="utf-8") as f:
        json.dump(classes_payload, f, indent=2)
    print(f"  [+] Updated classes.json with {len(classes)} classes: {CLASSES_JSON}")


def main():
    print("=" * 65)
    print("AI SIGN LANGUAGE TRANSLATOR - VIDEO PROCESSING & TRAINING")
    print("=" * 65)
    slice_video()
    records = extract_and_augment_frames()
    df = extract_landmarks_from_records(records)
    if len(df) == 0:
        print("[ERROR] No landmarks detected.")
        sys.exit(1)
    train_and_save_model(df)
    print("\n[+] ALL STEPS COMPLETE! Model successfully trained on the video.")


if __name__ == "__main__":
    main()
