
from pathlib import Path
import cv2
import easyocr
import pandas as pd

# Project paths
PROJECT_DIR = Path(__file__).resolve().parent.parent
VIDEO_DIR = PROJECT_DIR / "dataset" / "raw_videos"
OUTPUT_DIR = PROJECT_DIR / "dataset" / "annotations"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Initialize OCR
reader = easyocr.Reader(["en"], gpu=False)

# Process V01 only
video_path = VIDEO_DIR / "video_01.mp4"

cap = cv2.VideoCapture(str(video_path))

if not cap.isOpened():
    raise RuntimeError("Could not open video.")

fps = cap.get(cv2.CAP_PROP_FPS)
sample_interval = 0.5
frame_step = max(1, round(fps * sample_interval))

observations = []
frame_number = 0

print(f"Analyzing {video_path.name}...")

while True:
    success, frame = cap.read()

    if not success:
        break

    if frame_number % frame_step == 0:

        timestamp = frame_number / fps if fps > 0 else 0

        # Resize for OCR
        height, width = frame.shape[:2]

        resized = cv2.resize(
            frame,
            (width * 2, height * 2),
            interpolation=cv2.INTER_CUBIC
        )

        # Detect text with confidence and position
        detections = reader.readtext(
            resized,
            detail=1,
            paragraph=False
        )

        for bbox, text, confidence in detections:

            # Ignore very low-confidence detections
            if confidence < 0.30:
                continue

            # Calculate subtitle position
            center_x = sum(point[0] for point in bbox) / 4
            center_y = sum(point[1] for point in bbox) / 4

            if center_y < resized.shape[0] / 3:
                position = "Top"
            elif center_y < resized.shape[0] * 2 / 3:
                position = "Middle"
            else:
                position = "Bottom"

            observations.append({
                "Video": video_path.name,
                "Timestamp": round(timestamp, 2),
                "Detected Text": text,
                "Confidence": round(float(confidence), 3),
                "Position": position,
                "Center X": round(center_x, 1),
                "Center Y": round(center_y, 1)
            })

    frame_number += 1

cap.release()

# Save raw observations
df = pd.DataFrame(observations)

output_file = OUTPUT_DIR / "V01_raw_observations.xlsx"
df.to_excel(output_file, index=False)

print("\nExtraction completed!")
print(f"Total observations: {len(df)}")
print(f"Saved to: {output_file}")
