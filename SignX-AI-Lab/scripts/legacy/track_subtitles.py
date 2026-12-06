
from pathlib import Path
import cv2
import easyocr
import pandas as pd
import re
from difflib import SequenceMatcher

# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

PROJECT = Path(__file__).resolve().parent.parent

VIDEO = PROJECT / "dataset" / "raw_videos" / "video_01.mp4"
OUTPUT = PROJECT / "dataset" / "annotations"

OUTPUT.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT / "V01_tracked_subtitles.xlsx"

# --------------------------------------------------
# 2. INITIALIZE OCR
# --------------------------------------------------

print("Initializing EasyOCR...")

reader = easyocr.Reader(["en"], gpu=False)

# --------------------------------------------------
# 3. OPEN VIDEO
# --------------------------------------------------

cap = cv2.VideoCapture(str(VIDEO))

if not cap.isOpened():
    raise RuntimeError(f"Cannot open video: {VIDEO}")

fps = cap.get(cv2.CAP_PROP_FPS)
total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)

if fps <= 0 or total_frames <= 0:
    cap.release()
    raise RuntimeError("Invalid video FPS or frame count.")

duration = total_frames / fps

print(f"\nProcessing: {VIDEO.name}")
print(f"Duration: {duration:.2f} seconds")

# --------------------------------------------------
# 4. TEXT NORMALIZATION
# --------------------------------------------------

def normalize(text):
    text = re.sub(r"[^a-zA-Z0-9 ]", "", text.lower())
    return " ".join(text.split())


# --------------------------------------------------
# 5. EXTRACT TEXT FROM VIDEO
# --------------------------------------------------

observations = []

sample_interval = 1.0
frame_step = max(1, round(fps * sample_interval))

for second in range(0, int(duration) + 1):

    timestamp = float(second)

    cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)

    success, frame = cap.read()

    if not success:
        continue

    # Enlarge frame for better OCR
    height, width = frame.shape[:2]

    resized = cv2.resize(
        frame,
        (width * 2, height * 2),
        interpolation=cv2.INTER_CUBIC
    )

    # Improve image contrast
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

    gray = cv2.convertScaleAbs(
        gray,
        alpha=1.4,
        beta=10
    )

    # Detect text
    detected = reader.readtext(
        gray,
        detail=1,
        paragraph=False
    )

    frame_texts = []

    for item in detected:

        bbox, text, confidence = item

        if confidence >= 0.25 and text.strip():

            frame_texts.append(text.strip())

    combined_text = " ".join(frame_texts)

    observations.append({
        "Timestamp": timestamp,
        "Detected Text": combined_text
    })

    print(f"{timestamp:.1f}s: {combined_text}")

cap.release()

# --------------------------------------------------
# 6. TRACK SIMILAR TEXT
# --------------------------------------------------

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
            "observations": 1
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
        current["observations"] += 1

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
            "observations": 1
        }

if current:
    events.append(current)

# --------------------------------------------------
# 7. SAVE RESULTS
# --------------------------------------------------

result = pd.DataFrame([
    {
        "Video": VIDEO.name,
        "Start (sec)": event["start"],
        "End (sec)": event["end"],
        "Subtitle Candidate": event["text"],
        "Samples Detected": event["observations"]
    }
    for event in events
])

result.to_excel(OUTPUT_FILE, index=False)

print("\n--------------------------------")
print("SUBTITLE TRACKING COMPLETED")
print("--------------------------------")

print(f"Total observations: {len(observations)}")
print(f"Candidate intervals: {len(result)}")
print(f"Output file: {OUTPUT_FILE}")
