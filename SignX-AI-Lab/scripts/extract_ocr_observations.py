"""Extract full-frame EasyOCR observations with adaptive boundary refinement and resume support."""

import argparse
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Optional

import cv2
import easyocr
import numpy as np
import pandas as pd
import torch
from tqdm import tqdm

from config import (
    OCR_RAW_DIR,
    RAW_VIDEOS_DIR,
    PipelineConfig,
    ensure_processed_dirs,
    get_video_files,
)


LOGGER = logging.getLogger("signx.extract_ocr")

RAW_COLUMNS = [
    "video_id",
    "filename",
    "timestamp_sec",
    "frame_index",
    "frame_width",
    "frame_height",
    "raw_text",
    "confidence",
    "x1",
    "y1",
    "x2",
    "y2",
    "bbox_width",
    "bbox_height",
    "center_x",
    "center_y",
    "norm_x1",
    "norm_y1",
    "norm_x2",
    "norm_y2",
    "norm_center_x",
    "norm_center_y",
    "norm_height",
    "vertical_zone",
    "ocr_source",
]


def create_ocr_reader(config: PipelineConfig) -> easyocr.Reader:
    """Initialize EasyOCR reader with configured CPU thread settings."""
    torch.set_num_threads(config.torch_num_threads)
    LOGGER.info(
        "Initializing EasyOCR (languages=%s, gpu=%s, quantize=%s, threads=%d)",
        config.ocr_languages,
        config.ocr_gpu,
        config.ocr_quantize,
        config.torch_num_threads,
    )
    return easyocr.Reader(
        list(config.ocr_languages),
        gpu=config.ocr_gpu,
        quantize=config.ocr_quantize,
        verbose=False,
    )


def _frame_thumb(frame: np.ndarray, target_width: int = 180) -> np.ndarray:
    h, w = frame.shape[:2]
    scale = target_width / max(w, 1)
    small = cv2.resize(frame, (target_width, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)


def _normalize_signature(detections: list[dict[str, Any]]) -> str:
    tokens = []
    for d in detections:
        cleaned = re.sub(r"[^a-z0-9]", "", d["raw_text"].lower())
        if cleaned:
            tokens.append(f"{cleaned}@{round(d['norm_center_y'], 1)}")
    return "|".join(sorted(tokens))


def _vertical_zone(norm_cy: float) -> str:
    if norm_cy < 1.0 / 3.0:
        return "Top"
    if norm_cy < 2.0 / 3.0:
        return "Middle"
    return "Bottom"


def _run_ocr_on_frame(
    reader: easyocr.Reader,
    frame: np.ndarray,
    video_id: str,
    filename: str,
    timestamp_sec: float,
    frame_index: int,
    ocr_source: str,
    config: PipelineConfig,
) -> list[dict[str, Any]]:
    height, width = frame.shape[:2]
    raw_results = reader.readtext(
        frame,
        detail=1,
        paragraph=False,
        canvas_size=config.ocr_canvas_size,
        min_size=config.ocr_min_size,
        low_text=config.ocr_low_text,
        text_threshold=config.ocr_text_threshold,
    )

    records: list[dict[str, Any]] = []
    for bbox, text, confidence in raw_results:
        conf = float(confidence)
        text_str = str(text).strip()
        if not text_str or conf < config.min_raw_confidence:
            continue

        xs = [float(pt[0]) for pt in bbox]
        ys = [float(pt[1]) for pt in bbox]
        x1, x2 = max(0.0, min(xs)), min(float(width), max(xs))
        y1, y2 = max(0.0, min(ys)), min(float(height), max(ys))
        bw = max(0.0, x2 - x1)
        bh = max(0.0, y2 - y1)
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        norm_cy = cy / max(height, 1)

        records.append(
            {
                "video_id": video_id,
                "filename": filename,
                "timestamp_sec": round(timestamp_sec, 3),
                "frame_index": int(frame_index),
                "frame_width": int(width),
                "frame_height": int(height),
                "raw_text": text_str,
                "confidence": round(conf, 4),
                "x1": round(x1, 1),
                "y1": round(y1, 1),
                "x2": round(x2, 1),
                "y2": round(y2, 1),
                "bbox_width": round(bw, 1),
                "bbox_height": round(bh, 1),
                "center_x": round(cx, 1),
                "center_y": round(cy, 1),
                "norm_x1": round(x1 / max(width, 1), 4),
                "norm_y1": round(y1 / max(height, 1), 4),
                "norm_x2": round(x2 / max(width, 1), 4),
                "norm_y2": round(y2 / max(height, 1), 4),
                "norm_center_x": round(cx / max(width, 1), 4),
                "norm_center_y": round(norm_cy, 4),
                "norm_height": round(bh / max(height, 1), 4),
                "vertical_zone": _vertical_zone(norm_cy),
                "ocr_source": ocr_source,
            }
        )
    return records


def _clone_detections(
    detections: list[dict[str, Any]],
    timestamp_sec: float,
    frame_index: int,
    ocr_source: str,
) -> list[dict[str, Any]]:
    cloned = []
    for d in detections:
        item = dict(d)
        item["timestamp_sec"] = round(timestamp_sec, 3)
        item["frame_index"] = int(frame_index)
        item["ocr_source"] = ocr_source
        cloned.append(item)
    return cloned


def _load_partial_checkpoint(
    partial_path: Path,
) -> tuple[list[dict[str, Any]], int, list[dict[str, Any]]]:
    """Load saved observations and last evaluated frame index from partial JSONL."""
    if not partial_path.exists():
        return [], -1, []

    observations: list[dict[str, Any]] = []
    last_frame_idx = -1
    last_frame_dets: list[dict[str, Any]] = []

    with partial_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                LOGGER.warning("Ignoring corrupt trailing checkpoint line in %s", partial_path)
                break
            fidx = int(entry["frame_index"])
            dets = entry.get("detections", [])
            observations.extend(dets)
            if fidx > last_frame_idx:
                last_frame_idx = fidx
                last_frame_dets = dets
    return observations, last_frame_idx, last_frame_dets


def extract_video_ocr(
    video_id: str,
    video_path: Path,
    reader: easyocr.Reader,
    config: PipelineConfig,
    output_dir: Path = OCR_RAW_DIR,
    force: bool = False,
) -> Path:
    """Extract raw OCR observations for a single video with checkpoint/resume."""
    ensure_processed_dirs()
    output_dir.mkdir(parents=True, exist_ok=True)

    stem = f"{video_id}_{video_path.stem}"
    csv_path = output_dir / f"{stem}_raw_ocr.csv"
    xlsx_path = output_dir / f"{stem}_raw_ocr.xlsx"
    partial_path = output_dir / f"{stem}_raw_ocr.partial.jsonl"

    if not force and csv_path.exists() and xlsx_path.exists() and not partial_path.exists():
        LOGGER.info("[%s] Skipping already completed raw OCR: %s", video_id, csv_path.name)
        return csv_path

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if fps <= 0 or total_frames <= 0:
            raise RuntimeError(f"Invalid video metadata (fps={fps}, frames={total_frames}): {video_path}")

        fine_step = max(1, round(fps * config.sample_interval_sec))
        coarse_step = (
            max(fine_step, round(fps * config.coarse_interval_sec))
            if config.sampling_mode == "adaptive"
            else fine_step
        )

        all_observations, resume_after_idx, prev_dets = _load_partial_checkpoint(partial_path)
        if resume_after_idx >= 0:
            LOGGER.info(
                "[%s] Resuming %s from frame %d (%d existing detections)",
                video_id,
                video_path.name,
                resume_after_idx,
                len(all_observations),
            )
        else:
            LOGGER.info(
                "[%s] Extracting OCR for %s (mode=%s, fps=%.2f, frames=%d, fine_step=%d, coarse_step=%d)",
                video_id,
                video_path.name,
                config.sampling_mode,
                fps,
                total_frames,
                fine_step,
                coarse_step,
            )

        prev_thumb: Optional[np.ndarray] = None
        prev_sig: Optional[str] = _normalize_signature(prev_dets) if resume_after_idx >= 0 else None
        mid_buffer: list[tuple[int, float, np.ndarray]] = []
        ocr_calls = 0
        static_skips = 0
        t_start = time.perf_counter()

        pbar = tqdm(
            total=total_frames,
            desc=f"{video_id} ({video_path.name})",
            unit="frame",
            leave=True,
        )

        with partial_path.open("a", encoding="utf-8") as ckpt_fh:
            frame_idx = 0
            while frame_idx < total_frames:
                grabbed = cap.grab()
                if not grabbed:
                    break

                is_coarse = (frame_idx % coarse_step == 0) or (frame_idx == total_frames - 1)
                is_fine = (frame_idx % fine_step == 0)

                if frame_idx > resume_after_idx and (is_coarse or is_fine):
                    ok, frame = cap.retrieve()
                    if ok:
                        timestamp_sec = frame_idx / fps

                        if config.sampling_mode == "adaptive" and not is_coarse and is_fine:
                            mid_buffer.append((frame_idx, timestamp_sec, frame))
                        else:
                            # Coarse (or dense) frame evaluation
                            thumb = _frame_thumb(frame)
                            if (
                                prev_thumb is not None
                                and prev_dets is not None
                                and float(np.mean(cv2.absdiff(thumb, prev_thumb)))
                                < config.static_frame_mad_threshold
                            ):
                                curr_dets = _clone_detections(
                                    prev_dets, timestamp_sec, frame_idx, "static_copy"
                                )
                                static_skips += 1
                            else:
                                curr_dets = _run_ocr_on_frame(
                                    reader,
                                    frame,
                                    video_id,
                                    video_path.name,
                                    timestamp_sec,
                                    frame_idx,
                                    "direct",
                                    config,
                                )
                                ocr_calls += 1

                            curr_sig = _normalize_signature(curr_dets)

                            # Refine intermediate frames if text state changed across coarse gap
                            if (
                                config.sampling_mode == "adaptive"
                                and mid_buffer
                                and prev_sig is not None
                                and curr_sig != prev_sig
                            ):
                                for mid_idx, mid_ts, mid_frame in mid_buffer:
                                    mid_dets = _run_ocr_on_frame(
                                        reader,
                                        mid_frame,
                                        video_id,
                                        video_path.name,
                                        mid_ts,
                                        mid_idx,
                                        "boundary_refine",
                                        config,
                                    )
                                    ocr_calls += 1
                                    all_observations.extend(mid_dets)
                                    ckpt_fh.write(
                                        json.dumps(
                                            {"frame_index": mid_idx, "detections": mid_dets},
                                            ensure_ascii=False,
                                        )
                                        + "\n"
                                    )

                            mid_buffer.clear()
                            all_observations.extend(curr_dets)
                            ckpt_fh.write(
                                json.dumps(
                                    {"frame_index": frame_idx, "detections": curr_dets},
                                    ensure_ascii=False,
                                )
                                + "\n"
                            )
                            ckpt_fh.flush()

                            prev_thumb = thumb
                            prev_dets = curr_dets
                            prev_sig = curr_sig

                frame_idx += 1
                pbar.update(1)

        pbar.close()

        df = pd.DataFrame(all_observations, columns=RAW_COLUMNS)
        if not df.empty:
            df = df.sort_values(["timestamp_sec", "norm_center_y", "norm_x1"]).reset_index(drop=True)

        tmp_csv = csv_path.with_suffix(".tmp.csv")
        tmp_xlsx = xlsx_path.with_suffix(".tmp.xlsx")
        df.to_csv(tmp_csv, index=False, encoding="utf-8")
        df.to_excel(tmp_xlsx, index=False)
        tmp_csv.replace(csv_path)
        tmp_xlsx.replace(xlsx_path)

        if partial_path.exists():
            partial_path.unlink()

        elapsed = time.perf_counter() - t_start
        LOGGER.info(
            "[%s] Completed %s in %.1fs | rows=%d | ocr_calls=%d | static_skips=%d",
            video_id,
            video_path.name,
            elapsed,
            len(df),
            ocr_calls,
            static_skips,
        )
        return csv_path
    finally:
        cap.release()


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract full-frame EasyOCR observations.")
    parser.add_argument("--videos-dir", type=Path, default=RAW_VIDEOS_DIR)
    parser.add_argument("--output-dir", type=Path, default=OCR_RAW_DIR)
    parser.add_argument("--video-id", type=str, default=None, help="Process single video ID (e.g., V01)")
    parser.add_argument("--mode", choices=["adaptive", "dense"], default="adaptive")
    parser.add_argument("--sample-interval", type=float, default=0.5)
    parser.add_argument("--coarse-interval", type=float, default=1.0)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--force", action="store_true", help="Re-run even if output exists")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = PipelineConfig(
        sampling_mode=args.mode,
        sample_interval_sec=args.sample_interval,
        coarse_interval_sec=args.coarse_interval,
        torch_num_threads=args.threads,
    )

    videos = get_video_files(args.videos_dir)
    if args.video_id:
        videos = [(vid, p) for vid, p in videos if vid.upper() == args.video_id.upper()]
        if not videos:
            raise ValueError(f"Video ID {args.video_id} not found in {args.videos_dir}")

    reader = create_ocr_reader(config)
    for vid, path in videos:
        extract_video_ocr(vid, path, reader, config, output_dir=args.output_dir, force=args.force)


if __name__ == "__main__":
    main()
