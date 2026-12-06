"""Generate sign_review_priority.xlsx ranking candidate signs for manual verification."""

import argparse
import logging
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from config import PROCESSED_DIR


LOGGER = logging.getLogger("signx.build_review_priority")

EXCLUDED_CATEGORIES = {
    "introductory_sentence",
    "explanatory_instruction",
    "demonstration_note",
}

CATEGORY_PRIORITY = {
    "individual_sign": 1,
    "multi_sign_phrase": 2,
    "uncertain": 3,
}


def _style_priority_workbook(xlsx_path: Path) -> None:
    wb = openpyxl.load_workbook(xlsx_path)

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    red_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    green_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    yellow_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    gray_fill = PatternFill(start_color="EDEDED", end_color="EDEDED", fill_type="solid")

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
            for r in range(1, min(ws.max_row, 250) + 1):
                val = ws.cell(r, c).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[get_column_letter(c)].width = min(max_len + 3, 46)

        col_no_lm = headers.get("No Usable Landmarks Flag")
        col_tier = headers.get("Priority Tier")
        if col_no_lm:
            for r in range(2, ws.max_row + 1):
                no_lm = bool(ws.cell(r, col_no_lm).value)
                tier_val = str(ws.cell(r, col_tier).value or "") if col_tier else ""
                if no_lm:
                    fill = red_fill
                elif "Priority 1" in tier_val:
                    fill = green_fill
                elif "Priority 2" in tier_val:
                    fill = yellow_fill
                elif "Excluded" in tier_val:
                    fill = gray_fill
                else:
                    fill = None
                if fill is not None:
                    for c in range(1, ws.max_column + 1):
                        ws.cell(r, c).fill = fill

    wb.save(xlsx_path)


def build_priority_workbook(
    review_xlsx: Path = PROCESSED_DIR / "sign_vocabulary_review.xlsx",
    gallery_xlsx: Path = PROCESSED_DIR / "review_gallery" / "review_gallery_index.xlsx",
    validated_xlsx: Path = PROCESSED_DIR / "validated_annotations.xlsx",
    lm_quality_xlsx: Path = PROCESSED_DIR / "landmark_quality_report.xlsx",
    output_xlsx: Path = PROCESSED_DIR / "sign_review_priority.xlsx",
) -> dict[str, int]:
    """Build prioritized manual review workbook without modifying existing files."""
    vocab_df = pd.read_excel(review_xlsx, sheet_name="Vocabulary_Review_All", keep_default_na=False)
    gal_df = pd.read_excel(gallery_xlsx, keep_default_na=False)
    val_df = pd.read_excel(validated_xlsx, keep_default_na=False)
    lmq_df = pd.read_excel(lm_quality_xlsx, keep_default_na=False)

    # Map video landmark quality metrics
    lmq_map = lmq_df.set_index("video_id").to_dict(orient="index")

    # Map gallery info by (Video ID, Track ID)
    gal_map: dict[tuple[str, int], dict[str, Any]] = {}
    for _, grow in gal_df.iterrows():
        key = (str(grow["Video ID"]), int(grow["Track ID"]))
        gal_map[key] = grow.to_dict()

    # Map vocabulary review summary by Original OCR candidate label
    vocab_map = vocab_df.set_index("Original OCR candidate label").to_dict(orient="index")

    val_df["orig_label"] = val_df["Candidate Label"].astype(str).str.strip()
    val_df["norm_label"] = val_df["orig_label"].apply(lambda s: " ".join(s.lower().split()))
    val_df["frames_with_hands_int"] = val_df["Frames With Hands"].astype(int)
    val_df["samples_int"] = val_df["Samples Detected"].astype(int)
    val_df["ocr_conf_float"] = val_df["OCR Confidence"].astype(float)
    val_df["interval_has_usable_lm"] = (val_df["frames_with_hands_int"] >= 5) & (val_df["samples_int"] >= 2)

    excluded_df = val_df[val_df["Caption Category"].isin(EXCLUDED_CATEGORIES)].copy()
    queue_df = val_df[~val_df["Caption Category"].isin(EXCLUDED_CATEGORIES)].copy()

    # Compute label-level ranking stats across the priority queue
    label_agg = queue_df.groupby("orig_label", sort=False).agg(
        label_occurrences=("Track ID", "count"),
        label_distinct_videos=("Video ID", "nunique"),
        label_usable_lm_intervals=("interval_has_usable_lm", "sum"),
        label_mean_ocr_conf=("ocr_conf_float", "mean"),
        label_max_ocr_conf=("ocr_conf_float", "max"),
        label_primary_cat=("Caption Category", lambda s: s.value_counts().index[0]),
    ).reset_index()

    label_agg["cat_priority"] = label_agg["label_primary_cat"].map(lambda c: CATEGORY_PRIORITY.get(c, 9))
    label_agg["no_usable_lm_label"] = label_agg["label_usable_lm_intervals"] == 0

    def _assign_tier(row: pd.Series) -> str:
        cat = str(row["label_primary_cat"])
        n_vids = int(row["label_distinct_videos"])
        usable = int(row["label_usable_lm_intervals"])
        mean_conf = float(row["label_mean_ocr_conf"])

        if cat in {"individual_sign", "multi_sign_phrase"} and usable >= 1 and mean_conf >= 0.50:
            if n_vids >= 2:
                return "Priority 1: Multi-Video With Usable Landmarks"
            return "Priority 2: Single-Video With Usable Landmarks"
        return "Priority 3: Uncertain or Low-Quality"

    label_agg["priority_tier"] = label_agg.apply(_assign_tier, axis=1)

    # Sort strictly by: Tier -> Distinct Videos -> Usable Landmark Intervals -> Category Priority -> OCR Confidence
    tier_order = {
        "Priority 1: Multi-Video With Usable Landmarks": 1,
        "Priority 2: Single-Video With Usable Landmarks": 2,
        "Priority 3: Uncertain or Low-Quality": 3,
    }
    label_agg["tier_order"] = label_agg["priority_tier"].map(tier_order)
    label_agg = label_agg.sort_values(
        [
            "tier_order",
            "label_distinct_videos",
            "label_usable_lm_intervals",
            "cat_priority",
            "label_mean_ocr_conf",
            "orig_label",
        ],
        ascending=[True, False, False, True, False, True],
    ).reset_index(drop=True)
    label_agg["Label Priority Rank"] = range(1, len(label_agg) + 1)

    lbl_lookup = label_agg.set_index("orig_label").to_dict(orient="index")

    # Build interval-level review rows joined with gallery & video landmark quality
    queue_rows: list[dict[str, Any]] = []
    for _, row in queue_df.iterrows():
        orig = str(row["orig_label"])
        vid = str(row["Video ID"])
        tid = int(row["Track ID"])
        lstats = lbl_lookup[orig]
        vmeta = vocab_map.get(orig, {})
        ginfo = gal_map.get((vid, tid), {})
        vq = lmq_map.get(vid, {})

        gal_folder = str(ginfo.get("Gallery Folder", ""))
        clip_rel = str(ginfo.get("Video Clip Path", ""))
        frames_rel = str(ginfo.get("Representative Frames Path", ""))
        clip_filename = Path(clip_rel).name if clip_rel else ""
        frames_filename = Path(frames_rel).name if frames_rel else ""

        if not gal_folder:
            gal_folder = "Not in Individual_Signs gallery"
            clip_filename = "N/A (not in Individual_Signs gallery)"
            frames_filename = "N/A"

        no_lm_flag = bool(lstats["no_usable_lm_label"]) or int(row["frames_with_hands_int"]) == 0

        queue_rows.append(
            {
                "Label Priority Rank": int(lstats["Label Priority Rank"]),
                "Priority Tier": str(lstats["priority_tier"]),
                "Candidate Label": orig,
                "Normalized Label": str(row["norm_label"]),
                "Annotation Category": str(row["Caption Category"]),
                "Category Priority": int(lstats["cat_priority"]),
                "Distinct Source Videos (Label)": int(lstats["label_distinct_videos"]),
                "Usable Landmark Intervals (Label)": int(lstats["label_usable_lm_intervals"]),
                "Total Occurrences (Label)": int(lstats["label_occurrences"]),
                "Mean OCR Confidence (Label)": round(float(lstats["label_mean_ocr_conf"]), 4),
                "Video ID": vid,
                "Video Filename": str(row["Filename"]),
                "Track ID": tid,
                "Start Time (sec)": float(row["Start Time"]),
                "End Time (sec)": float(row["End Time"]),
                "Duration (sec)": float(row["Duration (sec)"]),
                "Interval OCR Confidence": float(row["ocr_conf_float"]),
                "Interval Samples Detected": int(row["samples_int"]),
                "Interval Landmark Availability": str(row["Landmark Availability"]),
                "Interval Frames With Hands": int(row["frames_with_hands_int"]),
                "Video Hand Presence (%)": float(vq.get("hand_presence_pct", 0.0)),
                "No Usable Landmarks Flag": no_lm_flag,
                "Variant Review Group": str(vmeta.get("Variant Review Group", "")),
                "Review Gallery Folder": gal_folder,
                "Clip Filename": clip_filename,
                "Frames Filename": frames_filename,
                "Current Verification Status": str(row["Review Status"]),
                "Gesture visually confirmed?": "",
                "Correct ISL meaning?": "",
                "Final verified label": "",
                "Reviewer notes": "",
                "Approval status": "",
            }
        )

    queue_full_df = pd.DataFrame(queue_rows).sort_values(
        ["Label Priority Rank", "Interval Frames With Hands", "Interval OCR Confidence", "Video ID", "Start Time (sec)"],
        ascending=[True, False, False, True, True],
    ).reset_index(drop=True)

    p1_df = queue_full_df[queue_full_df["Priority Tier"] == "Priority 1: Multi-Video With Usable Landmarks"].reset_index(drop=True)
    p2_df = queue_full_df[queue_full_df["Priority Tier"] == "Priority 2: Single-Video With Usable Landmarks"].reset_index(drop=True)
    p3_df = queue_full_df[queue_full_df["Priority Tier"] == "Priority 3: Uncertain or Low-Quality"].reset_index(drop=True)

    # Label-level ranked overview table
    label_summary_rows: list[dict[str, Any]] = []
    for _, lrow in label_agg.iterrows():
        orig = str(lrow["orig_label"])
        sub = queue_full_df[queue_full_df["Candidate Label"] == orig]
        folders = sorted(set(sub["Review Gallery Folder"]) - {"Not in Individual_Signs gallery"})
        clips = [c for c in sub["Clip Filename"] if not c.startswith("N/A")]
        label_summary_rows.append(
            {
                "Label Priority Rank": int(lrow["Label Priority Rank"]),
                "Priority Tier": str(lrow["priority_tier"]),
                "Candidate Label": orig,
                "Annotation Category": str(lrow["label_primary_cat"]),
                "Distinct Source Videos": int(lrow["label_distinct_videos"]),
                "Usable Landmark Intervals": int(lrow["label_usable_lm_intervals"]),
                "Total Occurrences": int(lrow["label_occurrences"]),
                "Mean OCR Confidence": round(float(lrow["label_mean_ocr_conf"]), 4),
                "No Usable Landmarks Flag": bool(lrow["no_usable_lm_label"]),
                "Source Videos": ", ".join(sorted(sub["Video ID"].unique().tolist())),
                "Review Gallery Folder": ", ".join(folders) if folders else "Not in Individual_Signs gallery",
                "Clip Filenames": ", ".join(clips) if clips else "N/A",
            }
        )
    label_summary_df = pd.DataFrame(label_summary_rows)

    # Excluded non-sign reference sheet (preserved separately, excluded from priority queue)
    excl_rows = excluded_df[
        [
            "Video ID",
            "Filename",
            "Track ID",
            "Start Time",
            "End Time",
            "Candidate Label",
            "Caption Category",
            "OCR Confidence",
            "Landmark Availability",
            "Frames With Hands",
            "Review Status",
            "Notes",
        ]
    ].copy()
    excl_rows.insert(0, "Priority Tier", "Excluded (Introductory / Instructional / Note)")

    # Top-level counts sheet
    overview_stats = pd.DataFrame(
        [
            {"Metric": "Total validated annotation intervals", "Count": len(val_df)},
            {"Metric": "Excluded non-sign intervals (intro/instruction/demo_note)", "Count": len(excluded_df)},
            {"Metric": "Priority queue total intervals", "Count": len(queue_full_df)},
            {"Metric": "Priority queue unique candidate labels", "Count": len(label_agg)},
            {"Metric": "Priority 1 (Multi-video + usable landmarks) — labels", "Count": int((label_agg["priority_tier"] == "Priority 1: Multi-Video With Usable Landmarks").sum())},
            {"Metric": "Priority 1 (Multi-video + usable landmarks) — intervals", "Count": len(p1_df)},
            {"Metric": "Priority 2 (Single-video + usable landmarks) — labels", "Count": int((label_agg["priority_tier"] == "Priority 2: Single-Video With Usable Landmarks").sum())},
            {"Metric": "Priority 2 (Single-video + usable landmarks) — intervals", "Count": len(p2_df)},
            {"Metric": "Priority 3 (Uncertain or low-quality) — labels", "Count": int((label_agg["priority_tier"] == "Priority 3: Uncertain or Low-Quality").sum())},
            {"Metric": "Priority 3 (Uncertain or low-quality) — intervals", "Count": len(p3_df)},
            {"Metric": "Priority queue intervals flagged No Usable Landmarks", "Count": int(queue_full_df["No Usable Landmarks Flag"].sum())},
        ]
    )

    with pd.ExcelWriter(output_xlsx, engine="openpyxl") as writer:
        overview_stats.to_excel(writer, sheet_name="Priority_Overview", index=False)
        label_summary_df.to_excel(writer, sheet_name="Label_Rank_Summary", index=False)
        p1_df.to_excel(writer, sheet_name="Priority_1_Multi_Video", index=False)
        p2_df.to_excel(writer, sheet_name="Priority_2_Single_Video", index=False)
        p3_df.to_excel(writer, sheet_name="Priority_3_Uncertain_LowQ", index=False)
        excl_rows.to_excel(writer, sheet_name="Excluded_Non_Sign", index=False)

    _style_priority_workbook(output_xlsx)

    counts = {
        "p1_labels": int((label_agg["priority_tier"] == "Priority 1: Multi-Video With Usable Landmarks").sum()),
        "p1_rows": len(p1_df),
        "p2_labels": int((label_agg["priority_tier"] == "Priority 2: Single-Video With Usable Landmarks").sum()),
        "p2_rows": len(p2_df),
        "p3_labels": int((label_agg["priority_tier"] == "Priority 3: Uncertain or Low-Quality").sum()),
        "p3_rows": len(p3_df),
        "excluded_rows": len(excl_rows),
    }
    LOGGER.info("Saved %s -> %s", output_xlsx, counts)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Build prioritized manual verification workbook.")
    parser.add_argument("--output-xlsx", type=Path, default=PROCESSED_DIR / "sign_review_priority.xlsx")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    build_priority_workbook(output_xlsx=args.output_xlsx)


if __name__ == "__main__":
    main()
