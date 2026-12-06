
from pathlib import Path
import cv2
import pandas as pd

# Project folders
PROJECT_DIR = Path(__file__).resolve().parent.parent
VIDEO_DIR = PROJECT_DIR / "dataset" / "raw_videos"
OUTPUT_DIR = PROJECT_DIR / "dataset" / "annotations"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Supported video formats
video_extensions = {".mp4", ".mov", ".avi", ".mkv"}

video_files = sorted(
    file for file in VIDEO_DIR.iterdir()
    if file.suffix.lower() in video_extensions
)

results = []

print(f"\nFound {len(video_files)} videos.\n")

for index, video_path in enumerate(video_files, start=1):

    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        print(f"Could not open: {video_path.name}")
        continue

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    duration = total_frames / fps if fps > 0 else 0

    results.append({
        "Video ID": f"V{index:02d}",
        "Filename": video_path.name,
        "Duration (seconds)": round(duration, 2),
        "FPS": round(fps, 2),
        "Total Frames": total_frames,
        "Width": width,
        "Height": height
    })

    print(f"{index}. {video_path.name} - {duration:.2f} seconds")

    cap.release()

# Save inventory
df = pd.DataFrame(results)

output_file = OUTPUT_DIR / "video_inventory.xlsx"
df.to_excel(output_file, index=False)

print("\nInspection completed!")
print(f"Total videos inspected: {len(results)}")
print(f"Inventory saved at: {output_file}")
