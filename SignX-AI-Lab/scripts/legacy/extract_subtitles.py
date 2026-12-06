
from pathlib import Path
import cv2
import easyocr
import pandas as pd
import re

PROJECT_DIR = Path(__file__).resolve().parent.parent
VIDEO_DIR = PROJECT_DIR / "dataset" / "raw_videos"
OUTPUT_DIR = PROJECT_DIR / "dataset" / "annotations"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

reader = easyocr.Reader(["en"], gpu=False)

video_path = VIDEO_DIR / "video_01.mp4"

cap = cv2.VideoCapture(str(video_path))

if not cap.isOpened():
    raise RuntimeError("Could not open video.")

fps = cap.get(cv2.CAP_PROP_FPS)
interval = max(1, round(fps * 0.5))

results = []
last_text = ""

def clean_text(text):
    text = re.sub(r"[^a-zA-Z0-9 ,.!?'’-]", "", text)
    return " ".join(text.split()).strip()

print(f"Processing {video_path.name}")

frame_number = 0

while True:
    success, frame = cap.read()

    if not success:
        break

    if frame_number % interval == 0:

        timestamp = frame_number / fps if fps > 0 else 0

        # Resize frame
        height, width = frame.shape[:2]
        frame = cv2.resize(
            frame,
            (width * 2, height * 2),
            interpolation=cv2.INTER_CUBIC
        )

        # Improve contrast
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.convertScaleAbs(gray, alpha=1.4, beta=10)

        detected = reader.readtext(
            gray,
            detail=1,
            paragraph=False
        )

        # Keep reasonably confident text
        texts = [
            clean_text(item[1])
            for item in detected
            if item[2] >= 0.45
        ]

        text = " ".join(t for t in texts if t).strip()

        if text and text != last_text:
            results.append({
                "Video": video_path.name,
                "Timestamp (seconds)": round(timestamp, 2),
                "Subtitle": text
            })

            print(f"{timestamp:.2f}s: {text}")
            last_text = text

    frame_number += 1

cap.release()

output_file = OUTPUT_DIR / "subtitle_test_v2.xlsx"

pd.DataFrame(results).to_excel(output_file, index=False)

print("\nImproved OCR test completed!")
print(f"Entries detected: {len(results)}")
print(f"Saved to: {output_file}")
