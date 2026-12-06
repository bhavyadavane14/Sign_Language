"""Central configuration and path definitions for the Sign X dataset pipeline."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Tuple


PROJECT_DIR: Path = Path(__file__).resolve().parent.parent
RAW_VIDEOS_DIR: Path = PROJECT_DIR / "dataset" / "raw_videos"
LEGACY_ANNOTATIONS_DIR: Path = PROJECT_DIR / "dataset" / "annotations"
PROCESSED_DIR: Path = PROJECT_DIR / "dataset" / "processed"
MODELS_DIR: Path = PROJECT_DIR / "models"

INVENTORY_DIR: Path = PROCESSED_DIR / "inventory"
OCR_RAW_DIR: Path = PROCESSED_DIR / "ocr_raw"
OCR_GROUPED_DIR: Path = PROCESSED_DIR / "ocr_grouped"
SUBTITLES_TRACKED_DIR: Path = PROCESSED_DIR / "subtitles_tracked"
LANDMARKS_DIR: Path = PROCESSED_DIR / "landmarks"
SUMMARY_DIR: Path = PROCESSED_DIR / "summary"
LOGS_DIR: Path = PROCESSED_DIR / "logs"

VIDEO_EXTENSIONS: Tuple[str, ...] = (".mp4", ".mov", ".avi", ".mkv")


@dataclass
class PipelineConfig:
    """Configurable parameters for OCR extraction, grouping, tracking, and landmarks."""

    # Sampling & CPU performance
    sample_interval_sec: float = 0.5
    coarse_interval_sec: float = 1.0
    sampling_mode: str = "adaptive"  # "adaptive" (1.0s + 0.5s boundary refine) or "dense"
    static_frame_mad_threshold: float = 1.2
    torch_num_threads: int = 8
    max_workers: int = 1

    # EasyOCR parameters (full-frame, native resolution up to canvas_size)
    ocr_languages: Tuple[str, ...] = ("en",)
    ocr_gpu: bool = False
    ocr_quantize: bool = False
    ocr_canvas_size: int = 1280
    ocr_min_size: int = 5
    ocr_low_text: float = 0.4
    ocr_text_threshold: float = 0.7
    min_raw_confidence: float = 0.25

    # Spatial grouping & artifact filtering (resolution-normalized [0, 1])
    line_y_tolerance_ratio: float = 0.55
    line_x_gap_max_norm: float = 0.30
    block_y_gap_ratio: float = 1.35
    block_cx_tolerance_norm: float = 0.25
    block_height_ratio_min: float = 0.50
    block_height_ratio_max: float = 2.00
    min_keep_confidence: float = 0.30
    tiny_noise_height_norm: float = 0.018
    tiny_noise_conf_threshold: float = 0.65

    # Temporal tracking
    track_max_gap_sec: float = 1.1
    track_similarity_threshold: float = 0.78
    track_center_dist_max: float = 0.20
    uncertain_confidence_threshold: float = 0.65

    # Landmarks (MediaPipe HandLandmarker)
    hand_landmarker_model: Path = field(
        default_factory=lambda: MODELS_DIR / "hand_landmarker.task"
    )
    landmark_sample_fps: float = 0.0  # 0 = all frames; >0 = uniform target FPS
    num_hands: int = 2
    min_hand_detection_confidence: float = 0.4
    min_hand_presence_confidence: float = 0.4
    min_tracking_confidence: float = 0.4


def ensure_processed_dirs() -> None:
    """Create all output directories under dataset/processed/."""
    for directory in (
        PROCESSED_DIR,
        INVENTORY_DIR,
        OCR_RAW_DIR,
        OCR_GROUPED_DIR,
        SUBTITLES_TRACKED_DIR,
        LANDMARKS_DIR,
        SUMMARY_DIR,
        LOGS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def get_video_files(videos_dir: Path = RAW_VIDEOS_DIR) -> list[tuple[str, Path]]:
    """Return sorted (video_id, path) pairs while preserving original filenames."""
    files = sorted(
        p for p in videos_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    )
    return [(f"V{idx:02d}", path) for idx, path in enumerate(files, start=1)]
