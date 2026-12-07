"""Tests for word-by-word 17-video segmentation and human avatar motion library."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

AI_LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = AI_LAB_ROOT.parent
SCRIPTS_DIR = AI_LAB_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from segment_word_by_word import tokenize_caption_word_by_word


def test_multi_word_phrases_split_strictly_word_by_word() -> None:
    assert tokenize_caption_word_by_word("A FOR APPLE", "V03") == ["A", "FOR", "APPLE"]
    assert tokenize_caption_word_by_word("D for Dinner", "V04") == ["D", "FOR", "DINNER"]
    assert tokenize_caption_word_by_word("Efor Elephant", "V04") == ["E", "FOR", "ELEPHANT"]
    assert tokenize_caption_word_by_word("Q FOR| QUEEN", "V08") == ["Q", "FOR", "QUEEN"]
    assert tokenize_caption_word_by_word("5 FOR SUN", "V08") == ["S", "FOR", "SUN"]
    assert tokenize_caption_word_by_word("U For UMBRELLA", "V09") == ["U", "FOR", "UMBRELLA"]
    assert tokenize_caption_word_by_word("X FOR X-RAY", "V11") == ["X", "FOR", "X-RAY"]
    assert tokenize_caption_word_by_word("Nice toh meet you", "V01") == ["NICE", "TO", "MEET", "YOU"]


def test_word_by_word_segments_cover_all_17_videos_without_auto_approving() -> None:
    seg_csv = AI_LAB_ROOT / "dataset" / "processed" / "word_by_word_segments.csv"
    assert seg_csv.exists(), "Run SignX-AI-Lab/scripts/segment_word_by_word.py first"
    df = pd.read_csv(seg_csv)
    assert df["video_id"].nunique() == 17
    assert (df["verification_status"] == "word_split_candidate_unverified").all()

    words = set(df["word"].astype(str))
    for required in ["HELLO", "A", "FOR", "APPLE", "B", "BALL", "WATER", "HELP", "MONDAY", "SORRY"]:
        assert required in words, f"Missing word-level segment for {required}"
    assert "A FOR APPLE" not in words


def test_avatar_motion_library_studied_17_videos_with_upright_pose() -> None:
    lib_path = REPO_ROOT / "frontend" / "src" / "data" / "avatarSignLibrary.json"
    assert lib_path.exists(), "Run SignX-AI-Lab/scripts/build_avatar_motion_library.py first"
    bundle = json.loads(lib_path.read_text(encoding="utf-8"))
    words = bundle["words"]
    assert len(words) >= 100
    for token in ["HELLO", "A", "FOR", "APPLE", "HELP", "WATER", "MONDAY", "Z", "ZERO"]:
        assert token in words, f"Avatar library missing {token}"
        entry = words[token]
        assert len(entry["frames"]) == 10
        for kf in entry["frames"]:
            p = kf["p"]
            assert p["ls"][0] > p["rs"][0], f"Shoulders flipped in {token}"
            assert p["head"][1] < 0, f"Head below shoulders in {token}"
            assert kf["lh"] is not None or kf["rh"] is not None, f"Missing hand landmarks in {token}"
