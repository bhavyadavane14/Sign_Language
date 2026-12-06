"""Extract 21-point dual-hand landmarks per sampled video frame using MediaPipe HandLandmarker."""

import argparse
import json
import logging
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
import numpy as np
import pandas as pd
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core import base_options
from tqdm import tqdm

from config import (
    LANDMARKS_DIR,
    MODELS_DIR,
    RAW_VIDEOS_DIR,
    PipelineConfig,
    ensure_processed_dirs,
    get_video_files,
)


LOGGER = logging.getLogger("signx.extract_landmarks")

DEFAULT_HAND_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)

NUM_HAND_LANDMARKS = 21


def ensure_hand_landmarker_model(
    model_path: Path,
    download_if_missing: bool = False,
) -> Path:
    """Verify MediaPipe hand_landmarker.task exists (optionally downloading it)."""
    if model_path.exists() and model_path.stat().st_size > 0:
        return model_path

    if not download_if_missing:
        raise FileNotFoundError(
            f"MediaPipe model not found at {model_path}. "
            f"Pass --download-model or place hand_landmarker.task in {MODELS_DIR}."
        )

    model_path.parent.mkdir(parents=True, exist_ok=True)
    LOGGER.info("Downloading MediaPipe HandLandmarker model to %s ...", model_path)
    tmp_path = model_path.with_suffix(".tmp")
    urllib.request.urlretrieve(DEFAULT_HAND_LANDMARKER_URL, tmp_path)
    tmp_path.replace(model_path)
    LOGGER.info("Downloaded %s (%.2f MB)", model_path.name, model_path.stat().st_size / 1e6)
    return model_path


def _landmark_column_names() -> list[str]:
    cols = [
        "video_id",
        "filename",
        "frame_index",
        "timestamp_sec",
        "frame_width",
        "frame_height",
        "num_hands_detected",
        "handedness_conflict",
    ]
    for side in ("left", "right"):
        cols.extend(
            [
                f"{side}_present",
                f"{side}_confidence",
                f"{side}_visibility_mean",
                f"{side}_presence_mean",
            ]
        )
        for idx in range(NUM_HAND_LANDMARKS):
            cols.extend(
                [
                    f"{side}_lm{idx:02d}_x",
                    f"{side}_lm{idx:02d}_y",
                    f"{side}_lm{idx:02d}_z",
                    f"{side}_lm{idx:02d}_vis",
                ]
            )
    return cols


LANDMARK_COLUMNS = _landmark_column_names()


def _empty_hand_payload(side: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        f"{side}_present": False,
        f"{side}_confidence": np.nan,
        f"{side}_visibility_mean": np.nan,
        f"{side}_presence_mean": np.nan,
    }
    for idx in range(NUM_HAND_LANDMARKS):
        payload[f"{side}_lm{idx:02d}_x"] = np.nan
        payload[f"{side}_lm{idx:02d}_y"] = np.nan
        payload[f"{side}_lm{idx:02d}_z"] = np.nan
        payload[f"{side}_lm{idx:02d}_vis"] = np.nan
    return payload


def _fill_hand_payload(
    side: str,
    score: float,
    landmarks: list[Any],
) -> dict[str, Any]:
    vis_vals = [
        float(lm.visibility) if getattr(lm, "visibility", None) is not None else np.nan
        for lm in landmarks
    ]
    pres_vals = [
        float(lm.presence) if getattr(lm, "presence", None) is not None else np.nan
        for lm in landmarks
    ]
    valid_vis = [v for v in vis_vals if not np.isnan(v)]
    valid_pres = [v for v in pres_vals if not np.isnan(v)]

    payload: dict[str, Any] = {
        f"{side}_present": True,
        f"{side}_confidence": round(float(score), 5),
        f"{side}_visibility_mean": round(float(np.mean(valid_vis)), 5) if valid_vis else np.nan,
        f"{side}_presence_mean": round(float(np.mean(valid_pres)), 5) if valid_pres else np.nan,
    }
    for idx, lm in enumerate(landmarks[:NUM_HAND_LANDMARKS]):
        payload[f"{side}_lm{idx:02d}_x"] = round(float(lm.x), 6)
        payload[f"{side}_lm{idx:02d}_y"] = round(float(lm.y), 6)
        payload[f"{side}_lm{idx:02d}_z"] = round(float(lm.z), 6)
        payload[f"{side}_lm{idx:02d}_vis"] = (
            round(float(lm.visibility), 5)
            if getattr(lm, "visibility", None) is not None
            else np.nan
        )
    return payload


def extract_video_landmarks(
    video_id: str,
    video_path: Path,
    config: PipelineConfig,
    output_dir: Path = LANDMARKS_DIR,
    output_format: str = "parquet",
    force: bool = False,
    download_model: bool = False,
) -> Path:
    """Extract dual-hand 21-landmark sequences for a single video."""
    ensure_processed_dirs()
    output_dir.mkdir(parents=True, exist_ok=True)
    model_path = ensure_hand_landmarker_model(
        config.hand_landmarker_model,
        download_if_missing=download_model,
    )

    stem = f"{video_id}_{video_path.stem}"
    ext = {"parquet": ".parquet", "csv": ".csv", "json": ".json"}[output_format]
    out_path = output_dir / f"{stem}_hand_landmarks{ext}"

    if not force and out_path.exists():
        LOGGER.info("[%s] Skipping existing landmarks: %s", video_id, out_path.name)
        return out_path

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    options = vision.HandLandmarkerOptions(
        base_options=base_options.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=config.num_hands,
        min_hand_detection_confidence=config.min_hand_detection_confidence,
        min_hand_presence_confidence=config.min_hand_presence_confidence,
        min_tracking_confidence=config.min_tracking_confidence,
    )

    rows: list[dict[str, Any]] = []
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        if fps <= 0 or total_frames <= 0:
            raise RuntimeError(f"Invalid video metadata for {video_path}")

        if config.landmark_sample_fps > 0 and config.landmark_sample_fps < fps:
            frame_step = max(1, round(fps / config.landmark_sample_fps))
        else:
            frame_step = 1

        with vision.HandLandmarker.create_from_options(options) as landmarker:
            pbar = tqdm(total=total_frames, desc=f"Landmarks {video_id}", unit="frame")
            frame_idx = 0
            last_ts_ms = -1

            while frame_idx < total_frames:
                grabbed = cap.grab()
                if not grabbed:
                    break

                if frame_idx % frame_step == 0:
                    ok, frame_bgr = cap.retrieve()
                    if ok:
                        ts_sec = frame_idx / fps
                        ts_ms = max(last_ts_ms + 1, int(round(ts_sec * 1000.0)))
                        last_ts_ms = ts_ms

                        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                        mp_image = mp.Image(
                            image_format=mp.ImageFormat.SRGB,
                            data=frame_rgb,
                        )
                        result = landmarker.detect_for_video(mp_image, ts_ms)

                        left_best: tuple[float, list[Any]] | None = None
                        right_best: tuple[float, list[Any]] | None = None
                        conflict = False

                        n_hands = len(result.hand_landmarks)
                        for h_idx in range(n_hands):
                            lms = result.hand_landmarks[h_idx]
                            cats = result.handedness[h_idx] if h_idx < len(result.handedness) else []
                            label = cats[0].category_name.lower() if cats else "unknown"
                            score = float(cats[0].score) if cats else 0.0

                            if label == "left":
                                if left_best is None:
                                    left_best = (score, lms)
                                else:
                                    conflict = True
                                    if score > left_best[0]:
                                        left_best = (score, lms)
                            elif label == "right":
                                if right_best is None:
                                    right_best = (score, lms)
                                else:
                                    conflict = True
                                    if score > right_best[0]:
                                        right_best = (score, lms)

                        row: dict[str, Any] = {
                            "video_id": video_id,
                            "filename": video_path.name,
                            "frame_index": int(frame_idx),
                            "timestamp_sec": round(ts_sec, 4),
                            "frame_width": width,
                            "frame_height": height,
                            "num_hands_detected": n_hands,
                            "handedness_conflict": conflict,
                        }
                        row.update(
                            _fill_hand_payload("left", left_best[0], left_best[1])
                            if left_best is not None
                            else _empty_hand_payload("left")
                        )
                        row.update(
                            _fill_hand_payload("right", right_best[0], right_best[1])
                            if right_best is not None
                            else _empty_hand_payload("right")
                        )
                        rows.append(row)

                frame_idx += 1
                pbar.update(1)

            pbar.close()

        df = pd.DataFrame(rows, columns=LANDMARK_COLUMNS)
        tmp_path = out_path.with_suffix(f".tmp{ext}")
        if output_format == "parquet":
            df.to_parquet(tmp_path, index=False)
        elif output_format == "csv":
            df.to_csv(tmp_path, index=False, encoding="utf-8")
        else:
            records = df.where(pd.notnull(df), None).to_dict(orient="records")
            with tmp_path.open("w", encoding="utf-8") as fh:
                json.dump(records, fh)
        tmp_path.replace(out_path)

        left_frames = int(df["left_present"].sum()) if not df.empty else 0
        right_frames = int(df["right_present"].sum()) if not df.empty else 0
        LOGGER.info(
            "[%s] Saved %d landmark frames to %s (left=%d, right=%d)",
            video_id,
            len(df),
            out_path.name,
            left_frames,
            right_frames,
        )
        return out_path
    finally:
        cap.release()


def _extract_worker(args: tuple[str, str, PipelineConfig, str, str, bool, bool]) -> str:
    vid, path_str, config, out_dir_str, fmt, force, dl = args
    out = extract_video_landmarks(
        vid,
        Path(path_str),
        config,
        output_dir=Path(out_dir_str),
        output_format=fmt,
        force=force,
        download_model=dl,
    )
    return f"{vid}: {out.name}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract MediaPipe hand landmarks from videos.")
    parser.add_argument("--videos-dir", type=Path, default=RAW_VIDEOS_DIR)
    parser.add_argument("--output-dir", type=Path, default=LANDMARKS_DIR)
    parser.add_argument("--video-id", type=str, default=None, help="Process single video ID (e.g., V01)")
    parser.add_argument("--sample-fps", type=float, default=0.0, help="0 = process every frame")
    parser.add_argument("--format", choices=["parquet", "csv", "json"], default="parquet")
    parser.add_argument("--model-path", type=Path, default=MODELS_DIR / "hand_landmarker.task")
    parser.add_argument("--download-model", action="store_true", help="Download MediaPipe model if missing")
    parser.add_argument("--workers", type=int, default=1, help="Parallel worker processes")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = PipelineConfig(
        hand_landmarker_model=args.model_path,
        landmark_sample_fps=args.sample_fps,
    )
    ensure_hand_landmarker_model(config.hand_landmarker_model, download_if_missing=args.download_model)

    videos = get_video_files(args.videos_dir)
    if args.video_id:
        videos = [(vid, p) for vid, p in videos if vid.upper() == args.video_id.upper()]
        if not videos:
            raise ValueError(f"Video ID {args.video_id} not found in {args.videos_dir}")

    if args.workers <= 1:
        for vid, path in videos:
            extract_video_landmarks(
                vid,
                path,
                config,
                output_dir=args.output_dir,
                output_format=args.format,
                force=args.force,
                download_model=False,
            )
    else:
        tasks = [
            (vid, str(path), config, str(args.output_dir), args.format, args.force, False)
            for vid, path in videos
        ]
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(_extract_worker, t) for t in tasks]
            for fut in as_completed(futs):
                LOGGER.info("Completed landmark task -> %s", fut.result())


if __name__ == "__main__":
    main()
