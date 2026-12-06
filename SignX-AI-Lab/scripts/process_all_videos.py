
from pathlib import Path
import cv2
import easyocr
import pandas as pd
import re
from difflib import SequenceMatcher

PROJECT = Path(__file__).resolve().parent.parent
VIDEO_DIR = PROJECT / "dataset" / "raw_videos"
OUTPUT_DIR = PROJECT / "dataset" / "annotations"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

reader = easyocr.Reader(["en"], gpu=False)

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv"}


def normalize(text):
    text = re.sub(r"[^a-zA-Z0-9 ]", "", text.lower())
    return " ".join(text.split())


def process_video(video_path):

    print(f"\nProcessing: {video_path.name}")

    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        print("Could not open video. Skipping.")
        return

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)

    if fps <= 0 or total_frames <= 0:
        cap.release()
        print("Invalid video information. Skipping.")
        return

    duration = total_frames / fps

    observations = []

    # Sample one frame per second
    for second in range(int(duration) + 1):

        cap.set(cv2.CAP_PROP_POS_MSEC, second * 1000)

        success, frame = cap.read()

        if not success:
            continue

        height, width = frame.shape[:2]

        resized = cv2.resize(
            frame,
            (width * 2, height * 2),
            interpolation=cv2.INTER_LINEAR
        )

        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

        gray = cv2.convertScaleAbs(
            gray,
            alpha=1.4,
            beta=10
        )

        detections = reader.readtext(
            gray,
            detail=1,
            paragraph=False
        )

        texts = []

        for bbox, text, confidence in detections:

            if confidence >= 0.25 and text.strip():
                texts.append(text.strip())

        combined_text = " ".join(texts)

        observations.append({
            "Timestamp": float(second),
            "Detected Text": combined_text
        })

        print(f"{second}s: {combined_text}")

    cap.release()

    # Track similar captions
    events = []
    current = None

    for obs in observations:

        text = obs["Detected Text"]
        clean = normalize(text)

        if not clean:
            continue

        if current is None:

            current = {
                "start": obs["Timestamp"],
                "end": obs["Timestamp"],
                "text": text,
                "normalized": clean,
                "samples": 1
            }

            continue

        similarity = SequenceMatcher(
            None,
            current["normalized"],
            clean
        ).ratio()

        time_gap = obs["Timestamp"] - current["end"]

        if similarity >= 0.65 and time_gap <= 2:

            current["end"] = obs["Timestamp"]
            current["samples"] += 1

            if len(clean) > len(current["normalized"]):
                current["text"] = text
                current["normalized"] = clean

        else:

            events.append(current)

            current = {
                "start": obs["Timestamp"],
                "end": obs["Timestamp"],
                "text": text,
                "normalized": clean,
                "samples": 1
            }

    if current:
        events.append(current)

    result = pd.DataFrame([
        {
            "Video": video_path.name,
            "Start (sec)": event["start"],
            "End (sec)": event["end"],
            "Subtitle Candidate": event["text"],
            "Samples Detected": event["samples"]
        }
        for event in events
    ])

    output_file = OUTPUT_DIR / f"{video_path.stem}_tracked_subtitles.xlsx"

    result.to_excel(output_file, index=False)

    print(f"Completed: {video_path.name}")
    print(f"Candidate intervals: {len(result)}")
    print(f"Saved: {output_file.name}")


# Find all videos
video_files = sorted(
    path for path in VIDEO_DIR.iterdir()
    if path.suffix.lower() in VIDEO_EXTENSIONS
)

print(f"Found {len(video_files)} videos.")

for video_path in video_files:
    process_video(video_path)

print("\nALL VIDEO PROCESSING COMPLETED!")
