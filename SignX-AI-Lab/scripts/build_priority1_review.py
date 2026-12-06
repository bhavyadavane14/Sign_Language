"""Create focused Priority 1 human-review workbook and verify all linked gallery files."""

import argparse
import logging
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from config import PROCESSED_DIR


LOGGER = logging.getLogger("signx.build_priority1_review")

BLANK_REVIEW_COLUMNS = [
    "Gesture visually confirmed?",
    "Correct ISL meaning?",
    "Final verified label",
    "Reviewer notes",
    "Approval status",
]


def _style_workbook(xlsx_path: Path) -> None:
    wb = openpyxl.load_workbook(xlsx_path)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    red_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    green_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")

    for name in wb.sheetnames:
        ws = wb[name]
        ws.freeze_panes = "A2"
        if ws.max_row >= 1 and ws.max_column >= 1:
            ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"

        headers = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
        for c in range(1, ws.max_column + 1):
            ws.cell(1, c).fill = header_fill
            ws.cell(1, c).font = header_font
            max_len = 10
            for r in range(1, min(ws.max_row, 200) + 1):
                val = ws.cell(r, c).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[get_column_letter(c)].width = min(max_len + 3, 46)

        col_clip_ok = headers.get("Clip File Exists?")
        col_frame_ok = headers.get("Frames File Exists?")
        if col_clip_ok and col_frame_ok:
            for r in range(2, ws.max_row + 1):
                both_ok = bool(ws.cell(r, col_clip_ok).value) and bool(ws.cell(r, col_frame_ok).value)
                fill = green_fill if both_ok else red_fill
                for c in range(1, ws.max_column + 1):
                    ws.cell(r, c).fill = fill

    wb.save(xlsx_path)


def build_priority1_package(
    priority_xlsx: Path = PROCESSED_DIR / "sign_review_priority.xlsx",
    gallery_dir: Path = PROCESSED_DIR / "review_gallery",
    output_xlsx: Path = PROCESSED_DIR / "priority_1_human_review.xlsx",
    output_report_md: Path = PROCESSED_DIR / "priority_1_file_check_report.md",
) -> dict[str, Any]:
    """Read Priority_1_Multi_Video and emit priority_1_human_review.xlsx + file check report."""
    p1_raw = pd.read_excel(priority_xlsx, sheet_name="Priority_1_Multi_Video", keep_default_na=False)

    review_rows: list[dict[str, Any]] = []
    missing_rows: list[dict[str, Any]] = []

    for _, r in p1_raw.iterrows():
        folder = str(r["Review Gallery Folder"]).strip()
        clip_name = str(r["Clip Filename"]).strip()
        frames_name = str(r["Frames Filename"]).strip()

        clip_path = gallery_dir / folder / clip_name if folder and clip_name else None
        frames_path = gallery_dir / folder / frames_name if folder and frames_name else None

        clip_exists = bool(clip_path and clip_path.is_file() and clip_path.stat().st_size > 0)
        frames_exists = bool(frames_path and frames_path.is_file() and frames_path.stat().st_size > 0)

        if not clip_exists:
            missing_rows.append(
                {
                    "Candidate Label": str(r["Candidate Label"]),
                    "Video ID": str(r["Video ID"]),
                    "Track ID": int(r["Track ID"]),
                    "File Type": "clip",
                    "Expected Path": str(clip_path) if clip_path else "EMPTY_PATH",
                }
            )
        if not frames_exists:
            missing_rows.append(
                {
                    "Candidate Label": str(r["Candidate Label"]),
                    "Video ID": str(r["Video ID"]),
                    "Track ID": int(r["Track ID"]),
                    "File Type": "frames",
                    "Expected Path": str(frames_path) if frames_path else "EMPTY_PATH",
                }
            )

        review_rows.append(
            {
                "Label Priority Rank": int(r["Label Priority Rank"]),
                "Candidate Label": str(r["Candidate Label"]),
                "Video ID": str(r["Video ID"]),
                "Track ID": int(r["Track ID"]),
                "Start Time (sec)": float(r["Start Time (sec)"]),
                "End Time (sec)": float(r["End Time (sec)"]),
                "Duration (sec)": float(r["Duration (sec)"]),
                "Frames With Hands": int(r["Interval Frames With Hands"]),
                "Samples Detected": int(r["Interval Samples Detected"]),
                "OCR Confidence": float(r["Interval OCR Confidence"]),
                "Landmark Availability": str(r["Interval Landmark Availability"]),
                "No Usable Landmarks Flag": bool(r["No Usable Landmarks Flag"]),
                "Review Gallery Folder": folder,
                "Clip Filename": clip_name,
                "Frames Filename": frames_name,
                "Clip File Exists?": clip_exists,
                "Frames File Exists?": frames_exists,
                "Gesture visually confirmed?": "",
                "Correct ISL meaning?": "",
                "Final verified label": "",
                "Reviewer notes": "",
                "Approval status": "",
            }
        )

    intervals_df = pd.DataFrame(review_rows)

    summary_rows: list[dict[str, Any]] = []
    for (rank, lbl), grp in intervals_df.groupby(["Label Priority Rank", "Candidate Label"], sort=True):
        vids = sorted(grp["Video ID"].astype(str).unique().tolist())
        usable_cnt = int(((grp["Frames With Hands"] >= 5) & (grp["Samples Detected"] >= 2)).sum())
        summary_rows.append(
            {
                "Label Priority Rank": int(rank),
                "Candidate Label": str(lbl),
                "Number of Intervals": int(len(grp)),
                "Number of Source Videos": int(len(vids)),
                "Usable Landmark Intervals": usable_cnt,
                "Source Videos": ", ".join(vids),
                "Mean OCR Confidence": round(float(grp["OCR Confidence"].mean()), 4),
                "Review Gallery Folder": str(grp["Review Gallery Folder"].iloc[0]),
                "All Clips Present?": bool(grp["Clip File Exists?"].all()),
                "All Frames Present?": bool(grp["Frames File Exists?"].all()),
            }
        )
    summary_df = pd.DataFrame(summary_rows).sort_values("Label Priority Rank").reset_index(drop=True)

    file_check_df = (
        pd.DataFrame(missing_rows)
        if missing_rows
        else pd.DataFrame(
            [
                {
                    "Status": "ALL_PRESENT",
                    "Priority 1 Intervals Checked": len(intervals_df),
                    "Clips Verified": int(intervals_df["Clip File Exists?"].sum()),
                    "Frames Verified": int(intervals_df["Frames File Exists?"].sum()),
                    "Missing Files Count": 0,
                }
            ]
        )
    )

    with pd.ExcelWriter(output_xlsx, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Priority_1_Label_Summary", index=False)
        intervals_df.to_excel(writer, sheet_name="Priority_1_Intervals", index=False)
        file_check_df.to_excel(writer, sheet_name="File_Verification_Check", index=False)

    _style_workbook(output_xlsx)

    report_lines = [
        "# Priority 1 Human Review — Gallery File Verification Report",
        "",
        f"- **Priority 1 Labels:** `{len(summary_df)}`",
        f"- **Priority 1 Intervals:** `{len(intervals_df)}`",
        f"- **Clips Verified Present & Non-Empty:** `{int(intervals_df['Clip File Exists?'].sum())}/{len(intervals_df)}`",
        f"- **Frames Previews Verified Present & Non-Empty:** `{int(intervals_df['Frames File Exists?'].sum())}/{len(intervals_df)}`",
        f"- **Missing Files:** `{len(missing_rows)}`",
        "",
    ]
    if missing_rows:
        report_lines.append("## Missing Files")
        report_lines.append("")
        for m in missing_rows:
            report_lines.append(
                f"- `{m['Candidate Label']}` ({m['Video ID']} T{m['Track ID']:03d}) [{m['File Type']}]: `{m['Expected Path']}`"
            )
    else:
        report_lines.append("All 62 clip files and 62 representative frames files exist and are non-empty.")

    output_report_md.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    stats = {
        "labels": len(summary_df),
        "intervals": len(intervals_df),
        "clips_present": int(intervals_df["Clip File Exists?"].sum()),
        "frames_present": int(intervals_df["Frames File Exists?"].sum()),
        "missing_count": len(missing_rows),
    }
    LOGGER.info("Saved %s & %s -> %s", output_xlsx, output_report_md, stats)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Priority 1 focused human review package.")
    parser.add_argument("--priority-xlsx", type=Path, default=PROCESSED_DIR / "sign_review_priority.xlsx")
    parser.add_argument("--gallery-dir", type=Path, default=PROCESSED_DIR / "review_gallery")
    parser.add_argument("--output-xlsx", type=Path, default=PROCESSED_DIR / "priority_1_human_review.xlsx")
    parser.add_argument(
        "--output-report", type=Path, default=PROCESSED_DIR / "priority_1_file_check_report.md"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    build_priority1_package(
        priority_xlsx=args.priority_xlsx,
        gallery_dir=args.gallery_dir,
        output_xlsx=args.output_xlsx,
        output_report_md=args.output_report,
    )


if __name__ == "__main__":
    main()
