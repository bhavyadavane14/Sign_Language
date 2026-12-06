
from pathlib import Path
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
ANNOTATION_DIR = PROJECT_DIR / "dataset" / "annotations"

input_file = ANNOTATION_DIR / "V01_raw_observations.xlsx"
output_file = ANNOTATION_DIR / "V01_grouped_subtitles.xlsx"

df = pd.read_excel(input_file)

required_columns = [
    "Timestamp", "Detected Text",
    "Confidence", "Position", "Center X", "Center Y"
]

if not all(col in df.columns for col in required_columns):
    raise ValueError("Required columns are missing from the Excel file.")

grouped_results = []

# Process each sampled video frame separately
for timestamp, frame_data in df.groupby("Timestamp"):

    frame_data = frame_data.sort_values("Center Y")

    lines = []

    # Group detections that are on approximately the same line
    for _, row in frame_data.iterrows():

        text = str(row["Detected Text"]).strip()

        if not text or text.lower() == "nan":
            continue

        y = float(row["Center Y"])

        matching_line = None

        for line in lines:
            if abs(y - line["average_y"]) <= 60:
                matching_line = line
                break

        if matching_line is None:
            lines.append({
                "average_y": y,
                "items": [row]
            })
        else:
            matching_line["items"].append(row)
            matching_line["average_y"] = sum(
                item["Center Y"] for item in matching_line["items"]
            ) / len(matching_line["items"])

    # Join text fragments from left to right
    for line in lines:

        items = sorted(
            line["items"],
            key=lambda item: item["Center X"]
        )

        combined_text = " ".join(
            str(item["Detected Text"]).strip()
            for item in items
        )

        average_confidence = sum(
            float(item["Confidence"]) for item in items
        ) / len(items)

        grouped_results.append({
            "Video": "video_01.mp4",
            "Timestamp": timestamp,
            "Subtitle Candidate": combined_text,
            "Average OCR Confidence": round(average_confidence, 3),
            "Position": items[0]["Position"]
        })

result = pd.DataFrame(grouped_results)

result = result.sort_values("Timestamp")

result.to_excel(output_file, index=False)

print("Subtitle grouping completed!")
print(f"Total grouped observations: {len(result)}")
print(f"Saved to: {output_file}")


