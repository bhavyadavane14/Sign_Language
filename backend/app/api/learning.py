"""
SIGNX API - Learning Content Routes
=====================================
Exposes all 17 @silentsigns111 source videos for the Learning section
with HTTP Range streaming support and verified metadata only.
"""

from __future__ import annotations

import csv
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Learning"])

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SIGNX_LAB_DIR = PROJECT_ROOT / "SignX-AI-Lab"
RAW_VIDEOS_DIR = SIGNX_LAB_DIR / "dataset" / "raw_videos"
INVENTORY_CSV = SIGNX_LAB_DIR / "dataset" / "processed" / "inventory" / "dataset_inventory.csv"

# Existing curated titles preserved from LearnFromHere.tsx for matching source videos.
# Remaining videos (V05..V16) use clean filename-based titles without inventing ISL meanings.
EXISTING_VIDEO_METADATA: Dict[str, Dict[str, Any]] = {
    "V01": {
        "title": "Conversational Indian Sign Language",
        "badge": "Guide 1 • Conversational",
        "subtitle": "Core everyday greeting, introduction, and conversational gestures.",
        "has_verified_descriptions": True,
        "legacy_public_src": "/videos/conversational_isl_guide.mp4",
    },
    "V02": {
        "title": "Essential Words & Daily Actions",
        "badge": "Guide 2 • Essential Actions",
        "subtitle": "Daily action and essential vocabulary signs.",
        "has_verified_descriptions": True,
        "legacy_public_src": "/videos/basic_words_guide.mp4",
    },
    "V03": {
        "title": "Alphabets A to D & Core Words",
        "badge": "Guide 3 • Alphabets & Words",
        "subtitle": "Foundation alphabet letters and core word gestures.",
        "has_verified_descriptions": True,
        "legacy_public_src": "/videos/alphabets_vocabulary_guide.mp4",
    },
    "V04": {
        "title": "Alphabets D to H & Animals / Feelings",
        "badge": "Guide 4 • Alphabets D to H",
        "subtitle": "Hand shapes and vocabulary demonstrations (D to H).",
        "has_verified_descriptions": True,
        "legacy_public_src": "/videos/letters_d_to_h_guide.mp4",
    },
    "V17": {
        "title": "Alphabets M to P & Life Signs",
        "badge": "Guide 17 • Alphabets M to P",
        "subtitle": "Hand shapes and vocabulary demonstrations (M to P).",
        "has_verified_descriptions": True,
        "legacy_public_src": "/videos/letters_m_to_p_guide.mp4",
    },
}


def _load_inventory_map() -> Dict[str, Dict[str, Any]]:
    inv_map: Dict[str, Dict[str, Any]] = {}
    if not INVENTORY_CSV.exists():
        return inv_map
    with INVENTORY_CSV.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            vid = str(row.get("video_id", "")).strip()
            if vid:
                inv_map[vid] = row
    return inv_map


def _format_duration_label(duration_sec: Optional[float]) -> str:
    if duration_sec is None or duration_sec <= 0:
        return "--"
    total_s = int(round(duration_sec))
    if total_s < 60:
        return f"{total_s}s"
    mins, secs = divmod(total_s, 60)
    return f"{mins}m {secs:02d}s"


def _discover_learning_videos() -> List[Dict[str, Any]]:
    if not RAW_VIDEOS_DIR.exists():
        return []

    inv_map = _load_inventory_map()
    mp4s = sorted(RAW_VIDEOS_DIR.glob("*.mp4"))
    videos: List[Dict[str, Any]] = []

    for idx, path in enumerate(mp4s, start=1):
        vid = f"V{idx:02d}"
        inv = inv_map.get(vid, {})
        duration_sec: Optional[float] = None
        fps: Optional[float] = None
        width: Optional[int] = None
        height: Optional[int] = None
        total_frames: Optional[int] = None

        try:
            if inv.get("duration_sec"):
                duration_sec = float(inv["duration_sec"])
            if inv.get("fps"):
                fps = float(inv["fps"])
            if inv.get("width"):
                width = int(float(inv["width"]))
            if inv.get("height"):
                height = int(float(inv["height"]))
            if inv.get("total_frames"):
                total_frames = int(float(inv["total_frames"]))
        except (TypeError, ValueError):
            pass

        existing = EXISTING_VIDEO_METADATA.get(vid)
        title = existing["title"] if existing else f"ISL Video {idx:02d} ({path.name})"
        badge = existing["badge"] if existing else f"Guide {idx} • {path.stem.replace('_', ' ').title()}"
        subtitle = (
            existing["subtitle"]
            if existing
            else f"Source video {path.name} by @silentsigns111 (sign annotations pending human verification)."
        )

        videos.append(
            {
                "id": vid,
                "number": idx,
                "filename": path.name,
                "title": title,
                "badge": badge,
                "subtitle": subtitle,
                "duration": _format_duration_label(duration_sec),
                "duration_sec": duration_sec,
                "fps": fps,
                "width": width,
                "height": height,
                "total_frames": total_frames,
                "size_bytes": path.stat().st_size,
                "creator": "@silentsigns111",
                "single_signer_corpus": True,
                "has_verified_descriptions": bool(existing and existing.get("has_verified_descriptions")),
                "ocr_labels_verified": False,
                "stream_url": f"/api/learning/videos/{vid}/stream",
                "legacy_public_src": existing.get("legacy_public_src") if existing else None,
            }
        )

    return videos


def _resolve_video_path(video_id: str) -> Optional[Path]:
    clean_id = video_id.strip().upper()
    if not clean_id.startswith("V") or not clean_id[1:].isdigit():
        return None
    idx = int(clean_id[1:])
    if not RAW_VIDEOS_DIR.exists():
        return None
    mp4s = sorted(RAW_VIDEOS_DIR.glob("*.mp4"))
    if 1 <= idx <= len(mp4s):
        return mp4s[idx - 1]
    return None


@router.get("/learning/videos")
async def list_learning_videos():
    """Return metadata and stream URLs for all 17 @silentsigns111 learning videos."""
    videos = _discover_learning_videos()
    return {
        "success": True,
        "total_videos": len(videos),
        "creator": "@silentsigns111",
        "single_signer": True,
        "videos": videos,
    }


@router.get("/learning/videos/{video_id}/stream")
async def stream_learning_video(video_id: str, request: Request):
    """Stream a learning MP4 video with HTTP Range (206 Partial Content) support."""
    video_path = _resolve_video_path(video_id)
    if video_path is None or not video_path.is_file():
        raise HTTPException(status_code=404, detail=f"Learning video '{video_id}' not found")

    file_size = video_path.stat().st_size
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path=str(video_path),
            media_type="video/mp4",
            headers={"Accept-Ranges": "bytes"},
        )

    try:
        units, _, range_spec = range_header.strip().partition("=")
        if units.lower() != "bytes" or "-" not in range_spec:
            raise ValueError("Invalid range header")
        start_str, end_str = range_spec.split("-", 1)
        if start_str == "":
            suffix_len = int(end_str)
            start = max(0, file_size - suffix_len)
            end = file_size - 1
        else:
            start = int(start_str)
            if end_str:
                end = min(int(end_str), file_size - 1)
            else:
                # Cap open-ended Range (bytes=0-) to 1 MB per 206 response so browser
                # media pipelines release sockets promptly and seek cleanly across all 17 videos.
                end = min(file_size - 1, start + (1024 * 1024) - 1)
        if start < 0 or end >= file_size or start > end:
            return Response(
                status_code=416,
                headers={"Content-Range": f"bytes */{file_size}"},
            )
    except ValueError:
        raise HTTPException(status_code=416, detail="Invalid Range header")

    content_length = end - start + 1
    with video_path.open("rb") as f:
        f.seek(start)
        payload = f.read(content_length)

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(len(payload)),
        "Cache-Control": "public, max-age=3600",
    }
    return Response(
        content=payload,
        status_code=206,
        media_type="video/mp4",
        headers=headers,
    )
