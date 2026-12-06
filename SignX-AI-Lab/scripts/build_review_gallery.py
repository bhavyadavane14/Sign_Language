"""Build a resumable visual review gallery (representative frames + video clips) for Individual_Signs."""

import argparse
import hashlib
import logging
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from config import PROCESSED_DIR, RAW_VIDEOS_DIR


LOGGER = logging.getLogger("signx.build_review_gallery")

DEFAULT_GALLERY_DIR = PROCESSED_DIR / "review_gallery"
DEFAULT_REVIEW_XLSX = PROCESSED_DIR / "sign_vocabulary_review.xlsx"
DEFAULT_VALIDATED_XLSX = PROCESSED_DIR / "validated_annotations.xlsx"
DEFAULT_INVENTORY_CSV = PROCESSED_DIR / "inventory" / "dataset_inventory.csv"


def _safe_label_dir_name(label: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", label.strip()).strip("_").lower()
    if not slug:
        slug = "blank_label"
    slug = slug[:42].rstrip("_")
    digest = hashlib.sha1(label.encode("utf-8")).hexdigest()[:6]
    return f"{slug}__{digest}"


def _add_header_canvas(
    frame: np.ndarray,
    line1: str,
    line2: str,
    banner_height: int = 72,
) -> np.ndarray:
    """Prepend a solid black banner ABOVE the full frame so hands/body are never occluded or cropped."""
    h, w = frame.shape[:2]
    canvas = np.zeros((h + banner_height, w, 3), dtype=np.uint8)
    canvas[banner_height:, :, :] = frame
    font_scale = max(0.45, min(0.70, w / 1100.0))
    cv2.putText(
        canvas,
        line1[:78],
        (12, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        line2[:88],
        (12, 54),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale * 0.88,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    return canvas


def _build_contact_sheet(
    frames: list[tuple[float, np.ndarray]],
    header_line1: str,
    header_line2: str,
    tile_width: int = 320,
) -> np.ndarray:
    """Create a horizontal contact sheet of up to 4 full-frame snapshots with timestamp tags."""
    if not frames:
        raise ValueError("Cannot build contact sheet from 0 frames")

    n = len(frames)
    pick_indices = (
        sorted(set(int(round(x)) for x in np.linspace(0, n - 1, min(4, n))))
        if n > 1
        else [0]
    )

    tiles: list[np.ndarray] = []
    for idx in pick_indices:
        ts, img = frames[idx]
        h, w = img.shape[:2]
        scale = tile_width / max(w, 1)
        tile_h = max(1, int(round(h * scale)))
        resized = cv2.resize(img, (tile_width, tile_h), interpolation=cv2.INTER_AREA)
        # Put timestamp in small pill at top-left corner of tile
        cv2.rectangle(resized, (4, 4), (105, 28), (0, 0, 0), -1)
        cv2.putText(
            resized,
            f"{ts:.2f}s",
            (10, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            1,
            cv2.LINE_AA,
        )
        tiles.append(resized)

    strip = cv2.hconcat(tiles) if len(tiles) > 1 else tiles[0]
    return _add_header_canvas(strip, header_line1, header_line2, banner_height=76)


def _write_clip_mp4(
    frames: list[tuple[float, np.ndarray]],
    out_path: Path,
    fps: float,
    header_line1: str,
    header_line2: str,
) -> None:
    if not frames:
        raise ValueError("Cannot write video clip from 0 frames")

    sample_canvas = _add_header_canvas(frames[0][1], header_line1, header_line2)
    ch, cw = sample_canvas.shape[:2]
    tmp_path = out_path.with_name(out_path.stem + ".tmp.mp4")

    writer = cv2.VideoWriter(
        str(tmp_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        max(10.0, float(fps)),
        (cw, ch),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Failed to open VideoWriter for {tmp_path}")

    try:
        for _, frame in frames:
            canvas = _add_header_canvas(frame, header_line1, header_line2)
            writer.write(canvas)
    finally:
        writer.release()

    tmp_path.replace(out_path)


def _style_index_excel(xlsx_path: Path) -> None:
    wb = openpyxl.load_workbook(xlsx_path)
    ws = wb.active
    ws.freeze_panes = "A2"
    if ws.max_row >= 1 and ws.max_column >= 1:
        ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    red_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    green_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")

    headers = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
    for c in range(1, ws.max_column + 1):
        ws.cell(1, c).fill = header_fill
        ws.cell(1, c).font = header_font
        max_len = 10
        for r in range(1, min(ws.max_row, 250) + 1):
            val = ws.cell(r, c).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[get_column_letter(c)].width = min(max_len + 3, 48)

    col_flag = headers.get("No Usable Landmarks Flag")
    if col_flag:
        for r in range(2, ws.max_row + 1):
            no_lm = bool(ws.cell(r, col_flag).value)
            fill = red_fill if no_lm else green_fill
            for c in range(1, ws.max_column + 1):
                ws.cell(r, c).fill = fill
    wb.save(xlsx_path)


def build_gallery(
    review_xlsx: Path = DEFAULT_REVIEW_XLSX,
    validated_xlsx: Path = DEFAULT_VALIDATED_XLSX,
    inventory_csv: Path = DEFAULT_INVENTORY_CSV,
    videos_dir: Path = RAW_VIDEOS_DIR,
    gallery_dir: Path = DEFAULT_GALLERY_DIR,
    video_ids: list[str] | None = None,
    batch_limit: int | None = None,
    context_pad_sec: float = 0.5,
    zero_dur_pad_sec: float = 0.75,
    force: bool = False,
) -> pd.DataFrame:
    """Generate representative frames, clips, and review_gallery_index.xlsx."""
    gallery_dir.mkdir(parents=True, exist_ok=True)

    ind_df = pd.read_excel(review_xlsx, sheet_name="Individual_Signs")
    val_df = pd.read_excel(validated_xlsx)
    inv_df = pd.read_csv(inventory_csv).set_index("video_id")

    ind_df["orig_key"] = ind_df["Original OCR candidate label"].astype(str).str.strip()
    ind_meta = ind_df.set_index("orig_key").to_dict(orient="index")
    val_df["orig_key"] = val_df["Candidate Label"].astype(str).str.strip()

    # Match all intervals belonging to the 163 Individual_Signs labels
    targets = val_df[val_df["orig_key"].isin(ind_meta.keys())].copy()
    if video_ids:
        wanted = {v.upper() for v in video_ids}
        targets = targets[targets["Video ID"].astype(str).str.upper().isin(wanted)].copy()

    targets = targets.sort_values(["Video ID", "Start Time", "Track ID"]).reset_index(drop=True)
    if batch_limit is not None and batch_limit > 0:
        targets = targets.head(batch_limit).copy()

    LOGGER.info(
        "Preparing review gallery for %d candidate intervals across %d videos",
        len(targets),
        targets["Video ID"].nunique(),
    )

    index_rows: list[dict[str, Any]] = []

    for vid, vid_df in targets.groupby("Video ID", sort=True):
        vid_str = str(vid)
        fname = str(vid_df["Filename"].iloc[0])
        video_path = videos_dir / fname
        dur_sec = float(inv_df.loc[vid_str, "duration_sec"]) if vid_str in inv_df.index else 0.0
        fps = float(inv_df.loc[vid_str, "fps"]) if vid_str in inv_df.index else 30.0

        # Check which intervals in this video actually need decoding
        pending_items = []
        for _, row in vid_df.iterrows():
            orig_lbl = str(row["orig_key"])
            meta = ind_meta[orig_lbl]
            folder_name = _safe_label_dir_name(orig_lbl)
            label_dir = gallery_dir / folder_name
            label_dir.mkdir(parents=True, exist_ok=True)

            track_id = int(row["Track ID"])
            img_name = f"{vid_str}_T{track_id:03d}_frames.jpg"
            clip_name = f"{vid_str}_T{track_id:03d}_clip.mp4"
            img_path = label_dir / img_name
            clip_path = label_dir / clip_name

            start_s = float(row["Start Time"])
            end_s = float(row["End Time"])
            pad = zero_dur_pad_sec if start_s == end_s else context_pad_sec
            clip_start = max(0.0, start_s - pad)
            clip_end = min(dur_sec if dur_sec > 0 else end_s + pad, end_s + pad)
            if clip_end <= clip_start:
                clip_end = clip_start + 0.5

            already_done = (
                not force
                and img_path.exists()
                and img_path.stat().st_size > 0
                and clip_path.exists()
                and clip_path.stat().st_size > 0
            )
            pending_items.append(
                {
                    "row": row,
                    "orig_lbl": orig_lbl,
                    "meta": meta,
                    "folder_name": folder_name,
                    "img_path": img_path,
                    "clip_path": clip_path,
                    "clip_start": clip_start,
                    "clip_end": clip_end,
                    "already_done": already_done,
                }
            )

        need_decode = [item for item in pending_items if not item["already_done"]]
        if need_decode:
            if not video_path.exists():
                for item in need_decode:
                    item["status"] = f"missing_video: {video_path}"
            else:
                cap = cv2.VideoCapture(str(video_path))
                if not cap.isOpened():
                    for item in need_decode:
                        item["status"] = f"failed_open_video: {video_path}"
                else:
                    try:
                        actual_fps = float(cap.get(cv2.CAP_PROP_FPS) or fps or 30.0)
                        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                        # Compute frame ranges per pending item and decode sequentially once
                        item_ranges: list[tuple[int, int, dict[str, Any], list[tuple[float, np.ndarray]]]] = []
                        min_f = total_frames
                        max_f = 0
                        for item in need_decode:
                            sf = max(0, int(np.floor(item["clip_start"] * actual_fps)))
                            ef = min(max(0, total_frames - 1), int(np.ceil(item["clip_end"] * actual_fps)))
                            if ef < sf:
                                ef = sf
                            min_f = min(min_f, sf)
                            max_f = max(max_f, ef)
                            item_ranges.append((sf, ef, item, []))

                        cap.set(cv2.CAP_PROP_POS_FRAMES, min_f)
                        f_idx = min_f
                        while f_idx <= max_f:
                            ok, frame = cap.read()
                            if not ok:
                                break
                            ts = f_idx / actual_fps
                            for sf, ef, _, buf in item_ranges:
                                if sf <= f_idx <= ef:
                                    buf.append((ts, frame))
                            f_idx += 1

                        for sf, ef, item, buf in item_ranges:
                            row = item["row"]
                            orig_lbl = item["orig_lbl"]
                            meta = item["meta"]
                            no_lm_flag = bool(meta["No Usable Landmarks"]) or int(row["Frames With Hands"]) == 0
                            lm_tag = "NO USABLE LANDMARKS" if no_lm_flag else f"Hands:{int(row['Frames With Hands'])}f"
                            line1 = f"Label: {orig_lbl}  |  {vid_str} ({fname})"
                            line2 = (
                                f"Interval: {float(row['Start Time']):.2f}s-{float(row['End Time']):.2f}s "
                                f"(Clip {item['clip_start']:.2f}-{item['clip_end']:.2f}s) | "
                                f"OCR Conf: {float(row['OCR Confidence']):.2f} | {lm_tag}"
                            )
                            if not buf:
                                item["status"] = "failed_empty_frames"
                                continue
                            sheet = _build_contact_sheet(buf, line1, line2)
                            cv2.imwrite(str(item["img_path"]), sheet)
                            _write_clip_mp4(buf, item["clip_path"], actual_fps, line1, line2)
                            item["status"] = "ok"
                    finally:
                        cap.release()
            LOGGER.info("[%s] Processed %d gallery items", vid_str, len(need_decode))
        else:
            LOGGER.info("[%s] Skipped %d already-generated gallery items", vid_str, len(pending_items))

        for item in pending_items:
            row = item["row"]
            orig_lbl = item["orig_lbl"]
            meta = item["meta"]
            status = item.get("status", "ok_cached")
            no_lm_label = bool(meta["No Usable Landmarks"])
            no_lm_interval = int(row["Frames With Hands"]) == 0
            no_lm_flag = no_lm_label or no_lm_interval

            index_rows.append(
                {
                    "Original OCR candidate label": orig_lbl,
                    "Normalized candidate label": str(meta["Normalized candidate label"]),
                    "Gallery Folder": item["folder_name"],
                    "Video ID": vid_str,
                    "Video Filename": fname,
                    "Track ID": int(row["Track ID"]),
                    "Start Time (sec)": float(row["Start Time"]),
                    "End Time (sec)": float(row["End Time"]),
                    "Duration (sec)": float(row["Duration (sec)"]),
                    "Clip Start (sec)": round(item["clip_start"], 2),
                    "Clip End (sec)": round(item["clip_end"], 2),
                    "Annotation Category": str(row["Caption Category"]),
                    "Original OCR Confidence": float(row["OCR Confidence"]),
                    "Current Verification Status": str(row["Review Status"]),
                    "No Usable Landmarks Flag": no_lm_flag,
                    "Interval Landmark Availability": str(row["Landmark Availability"]),
                    "Interval Frames With Hands": int(row["Frames With Hands"]),
                    "Total Usable Landmark Sequences (Label)": int(meta["Total usable landmark sequences"]),
                    "Representative Frames Path": f"{item['folder_name']}/{item['img_path'].name}",
                    "Video Clip Path": f"{item['folder_name']}/{item['clip_path'].name}",
                    "Generation Status": status,
                    "Final manually verified label": "",
                    "Reviewer Notes": str(meta["Suggested review action"]),
                }
            )

    index_df = pd.DataFrame(index_rows).sort_values(
        ["No Usable Landmarks Flag", "Normalized candidate label", "Video ID", "Start Time (sec)"],
        ascending=[True, True, True, True],
    ).reset_index(drop=True)

    xlsx_out = gallery_dir / "review_gallery_index.xlsx"
    csv_out = gallery_dir / "review_gallery_index.csv"
    index_df.to_excel(xlsx_out, index=False)
    index_df.to_csv(csv_out, index=False, encoding="utf-8")
    _style_index_excel(xlsx_out)
    LOGGER.info("Saved %s (%d entries)", xlsx_out, len(index_df))
    return index_df


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Sign X visual review gallery.")
    parser.add_argument("--review-xlsx", type=Path, default=DEFAULT_REVIEW_XLSX)
    parser.add_argument("--validated-xlsx", type=Path, default=DEFAULT_VALIDATED_XLSX)
    parser.add_argument("--inventory-csv", type=Path, default=DEFAULT_INVENTORY_CSV)
    parser.add_argument("--videos-dir", type=Path, default=RAW_VIDEOS_DIR)
    parser.add_argument("--gallery-dir", type=Path, default=DEFAULT_GALLERY_DIR)
    parser.add_argument("--video-ids", nargs="*", default=None)
    parser.add_argument("--batch-limit", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    build_gallery(
        review_xlsx=args.review_xlsx,
        validated_xlsx=args.validated_xlsx,
        inventory_csv=args.inventory_csv,
        videos_dir=args.videos_dir,
        gallery_dir=args.gallery_dir,
        video_ids=args.video_ids,
        batch_limit=args.batch_limit,
        force=args.force,
    )


if __name__ == "__main__":
    main()
