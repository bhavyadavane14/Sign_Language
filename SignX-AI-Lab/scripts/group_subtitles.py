"""Group raw EasyOCR detections into spatially coherent lines and subtitle blocks."""

import argparse
import logging
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import pandas as pd

from config import (
    OCR_GROUPED_DIR,
    OCR_RAW_DIR,
    PipelineConfig,
    ensure_processed_dirs,
)


LOGGER = logging.getLogger("signx.group_subtitles")

GROUPED_COLUMNS = [
    "video_id",
    "filename",
    "timestamp_sec",
    "frame_index",
    "block_id",
    "grouped_text",
    "line_count",
    "box_count",
    "avg_confidence",
    "min_confidence",
    "x1",
    "y1",
    "x2",
    "y2",
    "norm_x1",
    "norm_y1",
    "norm_x2",
    "norm_y2",
    "norm_center_x",
    "norm_center_y",
    "max_line_height_norm",
    "vertical_zone",
    "is_prominent",
    "kept_for_tracking",
    "filter_reason",
]

INSTRUCTION_BANNER_PATTERNS = (
    re.compile(r"^repeat\s+with\s+me$", re.IGNORECASE),
    re.compile(r"^watch\s+my\s+hand", re.IGNORECASE),
)


def _fuzzy_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _clean_fragment(text: str) -> str:
    cleaned = " ".join(str(text).split()).strip()
    return cleaned


def _classify_artifact(row: dict[str, Any], config: PipelineConfig) -> tuple[bool, str]:
    """Identify clear non-caption artifacts while preserving uncertain detections."""
    text = _clean_fragment(row.get("raw_text", ""))
    conf = float(row.get("confidence", 0.0))
    norm_cx = float(row.get("norm_center_x", 0.5))
    norm_cy = float(row.get("norm_center_y", 0.5))
    norm_h = float(row.get("norm_height", 0.0))

    alnum = re.sub(r"[^a-zA-Z0-9]", "", text)
    if not alnum:
        return True, "no_alphanumeric"

    if conf < config.min_keep_confidence:
        return True, "low_confidence"

    # @silentsigns111 handle / watermark (require @ prefix or digits so "Silent Sign" intro is kept)
    lower_no_space = re.sub(r"\s+", "", text.lower())
    if lower_no_space.startswith("@") and _fuzzy_ratio(lower_no_space, "@silentsigns111") >= 0.55:
        return True, "channel_watermark"
    if (
        "silentsigns111" in lower_no_space
        or (any(ch.isdigit() for ch in lower_no_space) and _fuzzy_ratio(lower_no_space, "silentsigns111") >= 0.72)
    ):
        return True, "channel_watermark"

    # Corner LEFT HAND / RIGHT HAND badges in upper half near left/right margins
    norm_words = re.sub(r"[^a-z ]", "", text.lower()).strip()
    is_corner = norm_cy < 0.48 and (norm_cx < 0.24 or norm_cx > 0.76)
    if is_corner and any(
        _fuzzy_ratio(norm_words, target) >= 0.72
        for target in ("left", "right", "hand", "left hand", "right hand")
    ):
        return True, "handedness_badge"

    # Tiny low-confidence artifacts
    if norm_h < config.tiny_noise_height_norm and conf < config.tiny_noise_conf_threshold:
        return True, "tiny_low_conf_noise"

    # Mirrored t-shirt / background alphanumeric gibberish in mid-torso
    in_mid_torso = 0.22 <= norm_cx <= 0.78 and 0.30 <= norm_cy <= 0.72
    if in_mid_torso and conf < 0.52 and norm_h < 0.032:
        has_mixed_digits = bool(re.search(r"[a-zA-Z]", alnum) and re.search(r"[0-9]", alnum))
        if has_mixed_digits or len(alnum) >= 4 and not re.fullmatch(r"[A-Za-z]+", text):
            return True, "mid_torso_low_conf_noise"

    return False, ""


def _is_separate_banner(text: str) -> bool:
    return any(pat.search(text.strip()) for pat in INSTRUCTION_BANNER_PATTERNS)


def _vertical_zone(norm_cy: float) -> str:
    if norm_cy < 1.0 / 3.0:
        return "Top"
    if norm_cy < 2.0 / 3.0:
        return "Middle"
    return "Bottom"


def _group_frame_boxes(
    frame_rows: list[dict[str, Any]],
    config: PipelineConfig,
) -> list[dict[str, Any]]:
    """Group non-artifact OCR boxes in one frame into lines and multi-line blocks."""
    kept: list[dict[str, Any]] = []
    filtered: list[dict[str, Any]] = []

    for row in frame_rows:
        is_art, reason = _classify_artifact(row, config)
        row_copy = dict(row)
        row_copy["raw_text"] = _clean_fragment(row_copy["raw_text"])
        if is_art:
            row_copy["filter_reason"] = reason
            filtered.append(row_copy)
        else:
            kept.append(row_copy)

    results: list[dict[str, Any]] = []
    block_counter = 0

    if kept:
        # Stage 1: Group boxes into horizontal lines
        kept.sort(key=lambda r: (float(r["norm_center_y"]), float(r["norm_x1"])))
        lines: list[list[dict[str, Any]]] = []

        for box in kept:
            cy = float(box["norm_center_y"])
            bh = float(box["norm_height"])
            x1 = float(box["norm_x1"])
            x2 = float(box["norm_x2"])

            best_line = None
            best_dy = 1e9
            for line in lines:
                line_cy = sum(float(b["norm_center_y"]) for b in line) / len(line)
                line_max_h = max(float(b["norm_height"]) for b in line)
                dy = abs(cy - line_cy)
                if dy <= config.line_y_tolerance_ratio * max(bh, line_max_h, 0.01):
                    line_x1 = min(float(b["norm_x1"]) for b in line)
                    line_x2 = max(float(b["norm_x2"]) for b in line)
                    gap_x = max(0.0, max(x1 - line_x2, line_x1 - x2))
                    if gap_x <= config.line_x_gap_max_norm and dy < best_dy:
                        best_dy = dy
                        best_line = line

            if best_line is None:
                lines.append([box])
            else:
                best_line.append(box)

        # Build line objects sorted top-to-bottom
        line_objs: list[dict[str, Any]] = []
        for line in lines:
            line.sort(key=lambda b: float(b["norm_x1"]))
            text = " ".join(b["raw_text"] for b in line)
            line_objs.append(
                {
                    "boxes": line,
                    "text": text,
                    "norm_x1": min(float(b["norm_x1"]) for b in line),
                    "norm_y1": min(float(b["norm_y1"]) for b in line),
                    "norm_x2": max(float(b["norm_x2"]) for b in line),
                    "norm_y2": max(float(b["norm_y2"]) for b in line),
                    "height": max(float(b["norm_height"]) for b in line),
                    "cx": (
                        min(float(b["norm_x1"]) for b in line)
                        + max(float(b["norm_x2"]) for b in line)
                    )
                    / 2.0,
                }
            )
        line_objs.sort(key=lambda l: (l["norm_y1"], l["norm_x1"]))

        # Stage 2: Merge coherent multi-line blocks
        blocks: list[list[dict[str, Any]]] = []
        for lobj in line_objs:
            placed = False
            for blk in blocks:
                last_line = blk[-1]
                blk_x1 = min(l["norm_x1"] for l in blk)
                blk_x2 = max(l["norm_x2"] for l in blk)
                blk_cx = (blk_x1 + blk_x2) / 2.0
                blk_h = sum(l["height"] for l in blk) / len(blk)

                gap_y = lobj["norm_y1"] - last_line["norm_y2"]
                max_h = max(blk_h, lobj["height"], 0.01)
                h_ratio = min(blk_h, lobj["height"]) / max_h
                horiz_overlap = min(blk_x2, lobj["norm_x2"]) - max(blk_x1, lobj["norm_x1"])

                same_style_compat = (
                    -0.45 * max_h <= gap_y <= config.block_y_gap_ratio * max_h
                    and (horiz_overlap > 0 or abs(blk_cx - lobj["cx"]) <= config.block_cx_tolerance_norm)
                    and config.block_height_ratio_min <= h_ratio <= config.block_height_ratio_max
                    and not _is_separate_banner(lobj["text"])
                    and not _is_separate_banner(last_line["text"])
                )
                if same_style_compat:
                    blk.append(lobj)
                    placed = True
                    break

            if not placed:
                blocks.append([lobj])

        max_block_h = max(
            max(l["height"] for l in blk) for blk in blocks
        )

        for blk in blocks:
            block_counter += 1
            all_boxes = [b for l in blk for b in l["boxes"]]
            grouped_text = " ".join(l["text"] for l in blk)
            confs = [float(b["confidence"]) for b in all_boxes]
            nx1 = min(float(b["norm_x1"]) for b in all_boxes)
            ny1 = min(float(b["norm_y1"]) for b in all_boxes)
            nx2 = max(float(b["norm_x2"]) for b in all_boxes)
            ny2 = max(float(b["norm_y2"]) for b in all_boxes)
            ncx = (nx1 + nx2) / 2.0
            ncy = (ny1 + ny2) / 2.0
            line_max_h = max(l["height"] for l in blk)

            is_prominent = bool(
                line_max_h >= max(0.025, 0.55 * max_block_h)
                and (sum(confs) / len(confs)) >= 0.45
            )

            sample = all_boxes[0]
            results.append(
                {
                    "video_id": sample["video_id"],
                    "filename": sample["filename"],
                    "timestamp_sec": float(sample["timestamp_sec"]),
                    "frame_index": int(sample["frame_index"]),
                    "block_id": block_counter,
                    "grouped_text": grouped_text,
                    "line_count": len(blk),
                    "box_count": len(all_boxes),
                    "avg_confidence": round(sum(confs) / len(confs), 4),
                    "min_confidence": round(min(confs), 4),
                    "x1": round(min(float(b["x1"]) for b in all_boxes), 1),
                    "y1": round(min(float(b["y1"]) for b in all_boxes), 1),
                    "x2": round(max(float(b["x2"]) for b in all_boxes), 1),
                    "y2": round(max(float(b["y2"]) for b in all_boxes), 1),
                    "norm_x1": round(nx1, 4),
                    "norm_y1": round(ny1, 4),
                    "norm_x2": round(nx2, 4),
                    "norm_y2": round(ny2, 4),
                    "norm_center_x": round(ncx, 4),
                    "norm_center_y": round(ncy, 4),
                    "max_line_height_norm": round(line_max_h, 4),
                    "vertical_zone": _vertical_zone(ncy),
                    "is_prominent": is_prominent,
                    "kept_for_tracking": True,
                    "filter_reason": "",
                }
            )

    # Also record filtered observations with kept_for_tracking=False for full auditability
    for fbox in filtered:
        block_counter += 1
        results.append(
            {
                "video_id": fbox["video_id"],
                "filename": fbox["filename"],
                "timestamp_sec": float(fbox["timestamp_sec"]),
                "frame_index": int(fbox["frame_index"]),
                "block_id": block_counter,
                "grouped_text": fbox["raw_text"],
                "line_count": 1,
                "box_count": 1,
                "avg_confidence": float(fbox["confidence"]),
                "min_confidence": float(fbox["confidence"]),
                "x1": float(fbox["x1"]),
                "y1": float(fbox["y1"]),
                "x2": float(fbox["x2"]),
                "y2": float(fbox["y2"]),
                "norm_x1": float(fbox["norm_x1"]),
                "norm_y1": float(fbox["norm_y1"]),
                "norm_x2": float(fbox["norm_x2"]),
                "norm_y2": float(fbox["norm_y2"]),
                "norm_center_x": float(fbox["norm_center_x"]),
                "norm_center_y": float(fbox["norm_center_y"]),
                "max_line_height_norm": float(fbox["norm_height"]),
                "vertical_zone": fbox["vertical_zone"],
                "is_prominent": False,
                "kept_for_tracking": False,
                "filter_reason": fbox["filter_reason"],
            }
        )

    return results


def group_raw_ocr_file(
    raw_csv_path: Path,
    config: PipelineConfig,
    output_dir: Path = OCR_GROUPED_DIR,
    force: bool = False,
) -> Path:
    """Group raw OCR observations for one video into coherent subtitle blocks."""
    ensure_processed_dirs()
    output_dir.mkdir(parents=True, exist_ok=True)

    base_name = raw_csv_path.stem.replace("_raw_ocr", "")
    csv_path = output_dir / f"{base_name}_grouped_subtitles.csv"
    xlsx_path = output_dir / f"{base_name}_grouped_subtitles.xlsx"

    if not force and csv_path.exists() and xlsx_path.exists():
        LOGGER.info("Skipping already grouped subtitles: %s", csv_path.name)
        return csv_path

    raw_df = pd.read_csv(raw_csv_path)
    grouped_rows: list[dict[str, Any]] = []

    if not raw_df.empty:
        for _, frame_df in raw_df.groupby("frame_index", sort=True):
            rows = frame_df.to_dict(orient="records")
            grouped_rows.extend(_group_frame_boxes(rows, config))

    out_df = pd.DataFrame(grouped_rows, columns=GROUPED_COLUMNS)
    if not out_df.empty:
        out_df = out_df.sort_values(
            ["timestamp_sec", "kept_for_tracking", "norm_center_y", "norm_x1"],
            ascending=[True, False, True, True],
        ).reset_index(drop=True)

    out_df.to_csv(csv_path, index=False, encoding="utf-8")
    out_df.to_excel(xlsx_path, index=False)
    kept_count = int(out_df["kept_for_tracking"].sum()) if not out_df.empty else 0
    LOGGER.info(
        "Grouped %s -> total_blocks=%d, kept=%d, filtered=%d",
        raw_csv_path.name,
        len(out_df),
        kept_count,
        len(out_df) - kept_count,
    )
    return csv_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Group raw OCR observations into coherent blocks.")
    parser.add_argument("--raw-dir", type=Path, default=OCR_RAW_DIR)
    parser.add_argument("--output-dir", type=Path, default=OCR_GROUPED_DIR)
    parser.add_argument("--video-id", type=str, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = PipelineConfig()
    raw_files = sorted(args.raw_dir.glob("*_raw_ocr.csv"))
    if args.video_id:
        raw_files = [p for p in raw_files if p.name.upper().startswith(args.video_id.upper() + "_")]

    for raw_file in raw_files:
        group_raw_ocr_file(raw_file, config, output_dir=args.output_dir, force=args.force)


if __name__ == "__main__":
    main()
