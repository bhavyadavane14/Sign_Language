"""End-to-end resumable orchestrator for the Sign X OCR and subtitle pipeline."""

import argparse
import json
import logging
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import pandas as pd

from config import (
    INVENTORY_DIR,
    LOGS_DIR,
    OCR_GROUPED_DIR,
    OCR_RAW_DIR,
    RAW_VIDEOS_DIR,
    SUBTITLES_TRACKED_DIR,
    SUMMARY_DIR,
    PipelineConfig,
    ensure_processed_dirs,
    get_video_files,
)
from extract_ocr_observations import create_ocr_reader, extract_video_ocr
from group_subtitles import group_raw_ocr_file
from inspect_dataset import run_inspection
from track_subtitles import track_grouped_file


LOGGER = logging.getLogger("signx.process_dataset")

_WORKER_READER = None
_WORKER_CONFIG: PipelineConfig | None = None


def _init_worker(config: PipelineConfig) -> None:
    global _WORKER_READER, _WORKER_CONFIG
    _WORKER_CONFIG = config
    _WORKER_READER = create_ocr_reader(config)


def _process_one_video_worker(args: tuple[str, str, bool]) -> dict[str, Any]:
    vid, path_str, force = args
    assert _WORKER_READER is not None and _WORKER_CONFIG is not None
    return _process_one_video(vid, Path(path_str), _WORKER_READER, _WORKER_CONFIG, force=force)


def _process_one_video(
    vid: str,
    video_path: Path,
    reader: Any,
    config: PipelineConfig,
    force: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        raw_csv = extract_video_ocr(
            vid, video_path, reader, config, output_dir=OCR_RAW_DIR, force=force
        )
        grouped_csv = group_raw_ocr_file(
            raw_csv, config, output_dir=OCR_GROUPED_DIR, force=force
        )
        tracked_csv = track_grouped_file(
            grouped_csv, config, output_dir=SUBTITLES_TRACKED_DIR, force=force
        )

        tracked_df = pd.read_csv(tracked_csv)
        raw_df = pd.read_csv(raw_csv)
        grouped_df = pd.read_csv(grouped_csv)

        cat_counts = (
            tracked_df["caption_category"].value_counts().to_dict()
            if not tracked_df.empty
            else {}
        )
        rev_counts = (
            tracked_df["review_status"].value_counts().to_dict()
            if not tracked_df.empty
            else {}
        )
        kept_blocks = (
            int(grouped_df["kept_for_tracking"].sum()) if not grouped_df.empty else 0
        )

        return {
            "video_id": vid,
            "filename": video_path.name,
            "status": "success",
            "error": "",
            "elapsed_sec": round(time.perf_counter() - t0, 2),
            "raw_ocr_count": len(raw_df),
            "grouped_kept_count": kept_blocks,
            "grouped_filtered_count": len(grouped_df) - kept_blocks,
            "tracked_intervals": len(tracked_df),
            "individual_sign_count": int(cat_counts.get("individual_sign", 0)),
            "multi_sign_phrase_count": int(cat_counts.get("multi_sign_phrase", 0)),
            "introductory_count": int(cat_counts.get("introductory_sentence", 0)),
            "instruction_count": int(cat_counts.get("explanatory_instruction", 0)),
            "demo_note_count": int(cat_counts.get("demonstration_note", 0)),
            "uncertain_count": int(cat_counts.get("uncertain", 0)),
            "needs_review_count": int(rev_counts.get("needs_review", 0)),
            "candidate_sign_count": int(rev_counts.get("candidate_sign", 0)),
            "likely_non_sign_count": int(rev_counts.get("likely_non_sign", 0)),
        }
    except Exception as exc:
        LOGGER.exception("[%s] Failed processing %s: %s", vid, video_path.name, exc)
        return {
            "video_id": vid,
            "filename": video_path.name,
            "status": "failed",
            "error": str(exc),
            "elapsed_sec": round(time.perf_counter() - t0, 2),
            "raw_ocr_count": 0,
            "grouped_kept_count": 0,
            "grouped_filtered_count": 0,
            "tracked_intervals": 0,
            "individual_sign_count": 0,
            "multi_sign_phrase_count": 0,
            "introductory_count": 0,
            "instruction_count": 0,
            "demo_note_count": 0,
            "uncertain_count": 0,
            "needs_review_count": 0,
            "candidate_sign_count": 0,
            "likely_non_sign_count": 0,
        }


def build_summary(
    per_video_results: list[dict[str, Any]],
    inventory_df: pd.DataFrame,
    summary_dir: Path = SUMMARY_DIR,
) -> dict[str, Any]:
    """Generate consolidated dataset summary and combined tracked subtitle workbook."""
    summary_dir.mkdir(parents=True, exist_ok=True)
    res_df = pd.DataFrame(per_video_results).sort_values("video_id").reset_index(drop=True)

    merged_df = inventory_df.merge(res_df, on=["video_id", "filename"], how="left")
    merged_df.to_excel(summary_dir / "dataset_summary.xlsx", index=False)
    merged_df.to_csv(summary_dir / "dataset_summary.csv", index=False, encoding="utf-8")

    # Combine all tracked subtitle CSVs
    tracked_frames = []
    for csv_file in sorted(SUBTITLES_TRACKED_DIR.glob("*_tracked_subtitles.csv")):
        df_part = pd.read_csv(csv_file)
        if not df_part.empty:
            tracked_frames.append(df_part)
    all_tracked = (
        pd.concat(tracked_frames, ignore_index=True)
        if tracked_frames
        else pd.DataFrame()
    )
    all_tracked.to_excel(summary_dir / "all_tracked_subtitles.xlsx", index=False)
    all_tracked.to_csv(summary_dir / "all_tracked_subtitles.csv", index=False, encoding="utf-8")

    failures = res_df[res_df["status"] != "success"][["video_id", "filename", "error"]].to_dict(
        orient="records"
    )
    aggregate = {
        "total_videos": int(len(merged_df)),
        "succeeded_videos": int((res_df["status"] == "success").sum()),
        "failed_videos": int((res_df["status"] != "success").sum()),
        "total_raw_ocr_detections": int(res_df["raw_ocr_count"].sum()),
        "total_tracked_intervals": int(res_df["tracked_intervals"].sum()),
        "individual_sign_intervals": int(res_df["individual_sign_count"].sum()),
        "multi_sign_phrase_intervals": int(res_df["multi_sign_phrase_count"].sum()),
        "introductory_intervals": int(res_df["introductory_count"].sum()),
        "instruction_intervals": int(res_df["instruction_count"].sum()),
        "demonstration_note_intervals": int(res_df["demo_note_count"].sum()),
        "uncertain_intervals": int(res_df["uncertain_count"].sum()),
        "needs_review_intervals": int(res_df["needs_review_count"].sum()),
        "candidate_sign_intervals": int(res_df["candidate_sign_count"].sum()),
        "likely_non_sign_intervals": int(res_df["likely_non_sign_count"].sum()),
        "failures": failures,
    }
    with (summary_dir / "dataset_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(aggregate, fh, indent=2)

    return aggregate


def run_pipeline(
    videos_dir: Path = RAW_VIDEOS_DIR,
    video_ids: list[str] | None = None,
    mode: str = "adaptive",
    sample_interval: float = 0.5,
    coarse_interval: float = 1.0,
    threads: int = 8,
    workers: int = 1,
    force: bool = False,
) -> dict[str, Any]:
    ensure_processed_dirs()
    inventory_df = run_inspection(videos_dir=videos_dir, output_dir=INVENTORY_DIR)

    videos = get_video_files(videos_dir)
    if video_ids:
        wanted = {v.upper() for v in video_ids}
        videos = [(vid, p) for vid, p in videos if vid.upper() in wanted]
        if not videos:
            raise ValueError(f"No matching videos for IDs: {sorted(wanted)}")

    config = PipelineConfig(
        sampling_mode=mode,
        sample_interval_sec=sample_interval,
        coarse_interval_sec=coarse_interval,
        torch_num_threads=threads,
        max_workers=workers,
    )

    t_all = time.perf_counter()
    results: list[dict[str, Any]] = []
    total = len(videos)

    if workers <= 1:
        reader = create_ocr_reader(config)
        for idx, (vid, path) in enumerate(videos, start=1):
            LOGGER.info("=== Video %d/%d: %s (%s) ===", idx, total, vid, path.name)
            res = _process_one_video(vid, path, reader, config, force=force)
            results.append(res)
            elapsed = time.perf_counter() - t_all
            avg_per_vid = elapsed / idx
            eta = avg_per_vid * (total - idx)
            LOGGER.info(
                "Progress: %d/%d done | status=%s | intervals=%d | ETA=%.1fs",
                idx,
                total,
                res["status"],
                res["tracked_intervals"],
                eta,
            )
    else:
        worker_threads = max(1, threads)
        worker_cfg = PipelineConfig(
            sampling_mode=mode,
            sample_interval_sec=sample_interval,
            coarse_interval_sec=coarse_interval,
            torch_num_threads=worker_threads,
            max_workers=workers,
        )
        LOGGER.info(
            "Starting %d parallel worker processes (%d torch threads each)",
            workers,
            worker_threads,
        )
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_init_worker,
            initargs=(worker_cfg,),
        ) as pool:
            futures = {
                pool.submit(_process_one_video_worker, (vid, str(path), force)): vid
                for vid, path in videos
            }
            done_count = 0
            for fut in as_completed(futures):
                done_count += 1
                res = fut.result()
                results.append(res)
                elapsed = time.perf_counter() - t_all
                eta = (elapsed / done_count) * (total - done_count)
                LOGGER.info(
                    "Progress: %d/%d done | %s status=%s | intervals=%d | ETA=%.1fs",
                    done_count,
                    total,
                    res["video_id"],
                    res["status"],
                    res["tracked_intervals"],
                    eta,
                )

    summary = build_summary(results, inventory_df, summary_dir=SUMMARY_DIR)
    LOGGER.info("Pipeline complete in %.1fs. Summary: %s", time.perf_counter() - t_all, summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full Sign X OCR and subtitle pipeline.")
    parser.add_argument("--videos-dir", type=Path, default=RAW_VIDEOS_DIR)
    parser.add_argument("--video-ids", nargs="*", default=None, help="Optional list like V01 V04")
    parser.add_argument("--mode", choices=["adaptive", "dense"], default="adaptive")
    parser.add_argument("--sample-interval", type=float, default=0.5)
    parser.add_argument("--coarse-interval", type=float, default=1.0)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    ensure_processed_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(LOGS_DIR / "pipeline.log", encoding="utf-8"),
        ],
    )

    run_pipeline(
        videos_dir=args.videos_dir,
        video_ids=args.video_ids,
        mode=args.mode,
        sample_interval=args.sample_interval,
        coarse_interval=args.coarse_interval,
        threads=args.threads,
        workers=args.workers,
        force=args.force,
    )


if __name__ == "__main__":
    main()
