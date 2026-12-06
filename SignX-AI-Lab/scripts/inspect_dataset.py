"""Inspect all raw videos and produce a validated dataset inventory."""

import argparse
import logging
from pathlib import Path
from typing import Any

import cv2
import pandas as pd

from config import INVENTORY_DIR, RAW_VIDEOS_DIR, ensure_processed_dirs, get_video_files


LOGGER = logging.getLogger("signx.inspect_dataset")


def _decode_fourcc(fourcc_int: int) -> str:
    chars = [chr((fourcc_int >> (8 * i)) & 0xFF) for i in range(4)]
    cleaned = "".join(c if 32 <= ord(c) < 127 else "?" for c in chars)
    return cleaned.strip() or "unknown"


def inspect_single_video(video_id: str, video_path: Path) -> dict[str, Any]:
    """Read technical metadata and verify frame readability for one video."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {
            "video_id": video_id,
            "filename": video_path.name,
            "file_size_mb": round(video_path.stat().st_size / 1e6, 3),
            "readable": False,
            "duration_sec": 0.0,
            "fps": 0.0,
            "total_frames": 0,
            "width": 0,
            "height": 0,
            "aspect_ratio": "",
            "codec": "",
            "error": "Could not open video file",
        }

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fourcc = _decode_fourcc(int(cap.get(cv2.CAP_PROP_FOURCC) or 0))
        duration = (total_frames / fps) if fps > 0 else 0.0

        # Verify first frame and midpoint frame decode cleanly
        ok_first, _ = cap.read()
        ok_mid = False
        if total_frames > 2:
            cap.set(cv2.CAP_PROP_POS_FRAMES, total_frames // 2)
            ok_mid, _ = cap.read()
        else:
            ok_mid = ok_first

        readable = bool(ok_first and ok_mid and fps > 0 and total_frames > 0)
        error = "" if readable else "Invalid metadata or frame decode failure"

        return {
            "video_id": video_id,
            "filename": video_path.name,
            "file_size_mb": round(video_path.stat().st_size / 1e6, 3),
            "readable": readable,
            "duration_sec": round(duration, 2),
            "fps": round(fps, 2),
            "total_frames": total_frames,
            "width": width,
            "height": height,
            "aspect_ratio": f"{width}:{height}" if width and height else "",
            "codec": fourcc,
            "error": error,
        }
    finally:
        cap.release()


def run_inspection(
    videos_dir: Path = RAW_VIDEOS_DIR,
    output_dir: Path = INVENTORY_DIR,
) -> pd.DataFrame:
    """Inspect all videos in videos_dir and save Excel + CSV inventory."""
    ensure_processed_dirs()
    output_dir.mkdir(parents=True, exist_ok=True)

    video_items = get_video_files(videos_dir)
    if not video_items:
        raise FileNotFoundError(f"No video files found in {videos_dir}")

    LOGGER.info("Inspecting %d videos in %s", len(video_items), videos_dir)
    rows = []
    for video_id, path in video_items:
        info = inspect_single_video(video_id, path)
        rows.append(info)
        status = "OK" if info["readable"] else f"ERROR: {info['error']}"
        LOGGER.info(
            "%s | %s | %sx%s | %.2ffps | %d frames | %.2fs | %s",
            video_id,
            info["filename"],
            info["width"],
            info["height"],
            info["fps"],
            info["total_frames"],
            info["duration_sec"],
            status,
        )

    df = pd.DataFrame(rows)
    xlsx_path = output_dir / "dataset_inventory.xlsx"
    csv_path = output_dir / "dataset_inventory.csv"
    df.to_excel(xlsx_path, index=False)
    df.to_csv(csv_path, index=False, encoding="utf-8")
    LOGGER.info("Saved dataset inventory to %s and %s", xlsx_path, csv_path)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect raw Sign X dataset videos.")
    parser.add_argument("--videos-dir", type=Path, default=RAW_VIDEOS_DIR)
    parser.add_argument("--output-dir", type=Path, default=INVENTORY_DIR)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    run_inspection(args.videos_dir, args.output_dir)


if __name__ == "__main__":
    main()
