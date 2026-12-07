"""Divide all 17 SignX-AI-Lab video segments strictly word-by-word using OCR tracks + hand motion valleys.

Why this exists:
Multi-word captions like "A FOR APPLE", "D for Dinner", "Q FOR QUEEN", or
"Nice toh meet you" were previously kept as combined multi-word blocks.
Each letter/word ("A", "FOR", "APPLE") is a distinct sign unit and must be
divided word-by-word with separate timestamps and hand-presence stats.

Note: This script NEVER marks unreviewed OCR splits as human-approved in
human_review_v2/approved_annotations_template.csv; all generated rows remain
clearly marked as word-split candidates pending human visual confirmation.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import LANDMARKS_DIR, PROCESSED_DIR, SUMMARY_DIR, ensure_processed_dirs


LOGGER = logging.getLogger("signx.segment_word_by_word")

NON_SIGN_EXACT = {
    "",
    "hi",
    "hii",
    "hey",
    "yo",
    "yo guys",
    "hi guygs",
    "silent",
    "silent sign",
    "silent signs",
    "silent sign here",
    "silent sign im here",
    "study time",
    "basic words",
    "common emotion",
    "time words",
    "bonus",
    "bonus word",
    "bonus wordi",
    "repeat with me",
    "watch my hand carefully",
    "watch this reel again",
    "thanks for watching",
    "thanks for watchin",
    "thank you byeeee",
    "follow me to see more",
    "follow for morell",
    "how to",
    "how to spell",
    "how to say",
    "will teach you",
    "iwill teach you",
    "today will teach",
    "you some",
    "let's learn some",
    "lets learn si",
    "now let s learn something",
    "it's time to learn",
    "days 0f week",
    "days of week",
    "numbers 0 to 10",
    "tawia numbers to 10",
    "spell your name",
    "you three usefull",
    "you three",
    "imajao",
    "maniac",
    "man",
    "ma",
    "jmafaq",
    "jma",
    "mae",
    "kiac",
    "ao",
    "f m",
    "fo w",
    "fo w m",
    "foli w mo w",
    "foli w mo 4",
    "foli w morel",
    "c994",
    "103",
    "d1",
    "2e",
    "2e 12",
    "54",
    "sa",
    "tbanks for",
    "hi sile",
    "hi silent sigp",
    "twll",
    "wilteach",
    "ha",
    "fv",
    "=v",
}

NOISY_OCR_TOKENS = {
    "CBING",
    "EOL",
    "FV",
    "HA",
    "IWILL",
    "QMAJAAQ",
    "SEBO",
    "SIGP",
    "SILE",
    "SILENT",
    "T0",
    "THAWNKSFORWATCHING",
    "THENKS",
    "TWLL",
    "WAT",
    "WILTEACH",
    "CRUSH",
    "UR",
    "REEL",
    "LET",
    "WILL",
    "HOW",
    "SAY",
    "YOUR",
}

PHRASE_CORRECTIONS: dict[str, list[str]] = {
    "a for apple": ["A", "FOR", "APPLE"],
    "b for ball": ["B", "FOR", "BALL"],
    "c for cat": ["C", "FOR", "CAT"],
    "d for dog": ["D", "FOR", "DOG"],
    "dfor": ["D", "FOR"],
    "d for dinner": ["D", "FOR", "DINNER"],
    "efor elephant": ["E", "FOR", "ELEPHANT"],
    "ffor": ["F", "FOR"],
    "gfor": ["G", "FOR"],
    "for ice": ["I", "FOR", "ICE"],
    "j for juice": ["J", "FOR", "JUICE"],
    "k for king": ["K", "FOR", "KING"],
    "l for lemon": ["L", "FOR", "LEMON"],
    "m for mango": ["M", "FOR", "MANGO"],
    "n for nose": ["N", "FOR", "NOSE"],
    "for nose": ["FOR", "NOSE"],
    "0 for": ["O", "FOR"],
    "o for orange": ["O", "FOR", "ORANGE"],
    "0 for orange": ["O", "FOR", "ORANGE"],
    "p for pen": ["P", "FOR", "PEN"],
    "q for queen": ["Q", "FOR", "QUEEN"],
    "r for rain": ["R", "FOR", "RAIN"],
    "5 for": ["S", "FOR"],
    "5 for sun": ["S", "FOR", "SUN"],
    "s for sun": ["S", "FOR", "SUN"],
    "t for thank you": ["T", "FOR", "THANK", "YOU"],
    "u for umbrella": ["U", "FOR", "UMBRELLA"],
    "v for victory": ["V", "FOR", "VICTORY"],
    "qmajaaq v for": ["V", "FOR"],
    "w for water": ["W", "FOR", "WATER"],
    "x for x-ray": ["X", "FOR", "X-RAY"],
    "y for ycu": ["Y", "FOR", "YOU"],
    "z for zero": ["Z", "FOR", "ZERO"],
    "nice toh meet you": ["NICE", "TO", "MEET", "YOU"],
    "tomeet you": ["TO", "MEET", "YOU"],
    "iam": ["I", "AM"],
    "iam learning": ["I", "AM", "LEARNING"],
    "iamlearning sigh language": ["I", "AM", "LEARNING", "SIGN", "LANGUAGE"],
    "thank you": ["THANK", "YOU"],
    "iam sorry": ["I", "AM", "SORRY"],
    "am proud of you": ["I", "AM", "PROUD", "OF", "YOU"],
    "you are beautiful": ["YOU", "ARE", "BEAUTIFUL"],
    "youare awesome": ["YOU", "ARE", "AWESOME"],
    "you matter": ["YOU", "MATTER"],
    "good job": ["GOOD", "JOB"],
    "never give up": ["NEVER", "GIVE", "UP"],
    "ilove u for ur crush": ["I", "LOVE", "YOU"],
    "il-o-v-e": ["L", "O", "V", "E"],
    "happy coy": ["HAPPY"],
    "let' s make h": ["H"],
    "let's make d": ["D"],
    "my name is": ["MY", "NAME", "IS"],
    "manad sad": ["SAD"],
    "ana sad": ["SAD"],
    "aja angry": ["ANGRY"],
    "ianao angry": ["ANGRY"],
    "a-r": ["A", "R"],
    "a-r-p": ["A", "R", "P"],
    "arpita": ["A", "R", "P", "I", "T", "A"],
    "arp": ["A", "R", "P"],
}

# Clean isolated anchors explicitly verified in V01..V17 intros/demonstrations where OCR captured banner text
SEEDED_ISOLATED_WORDS: list[dict[str, Any]] = [
    {"video_id": "V01", "filename": "video_01.mp4", "word": "HELLO", "start_sec": 0.8, "end_sec": 3.8, "source": "v01_intro_sign"},
    {"video_id": "V04", "filename": "video_04.mp4", "word": "H", "start_sec": 60.0, "end_sec": 64.0, "source": "v04_letter_h"},
    {"video_id": "V05", "filename": "video_05.mp4", "word": "L", "start_sec": 17.3, "end_sec": 20.6, "source": "v05_spell_love_l"},
    {"video_id": "V05", "filename": "video_05.mp4", "word": "O", "start_sec": 21.0, "end_sec": 25.8, "source": "v05_spell_love_o"},
    {"video_id": "V05", "filename": "video_05.mp4", "word": "V", "start_sec": 22.0, "end_sec": 26.0, "source": "v05_spell_love_v"},
    {"video_id": "V06", "filename": "video_06.mp4", "word": "I", "start_sec": 4.2, "end_sec": 6.2, "source": "v06_letter_i"},
    {"video_id": "V06", "filename": "video_06.mp4", "word": "J", "start_sec": 12.5, "end_sec": 15.2, "source": "v06_letter_j"},
    {"video_id": "V08", "filename": "video_08.mp4", "word": "S", "start_sec": 21.5, "end_sec": 26.0, "source": "v08_letter_s"},
    {"video_id": "V11", "filename": "video_11.mp4", "word": "Z", "start_sec": 28.0, "end_sec": 33.8, "source": "v11_letter_z"},
]


def _normalize_raw_phrase(raw: str) -> str:
    txt = str(raw or "").strip()
    txt = txt.replace("|", " ").replace("_", " ")
    # Separate CamelCase / joined "For" like "DFor", "Efor", "Ffor", "Gfor"
    txt = re.sub(r"\b([A-Za-z])([Ff]or)\b", r"\1 for", txt)
    txt = re.sub(r"\b([Ff]or)([A-Z][a-z]+)\b", r"for \2", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def tokenize_caption_word_by_word(raw_text: str, video_id: str = "") -> list[str]:
    """Split a tracked subtitle phrase cleanly into individual sign tokens."""
    norm = _normalize_raw_phrase(raw_text)
    lower = norm.lower()
    if not lower or lower in NON_SIGN_EXACT:
        return []
    if re.search(r"silentsign|@|^[a-z0-9]{1,2}9{2,}|^\(", lower):
        return []

    if lower in PHRASE_CORRECTIONS:
        return list(PHRASE_CORRECTIONS[lower])

    # Numeric teaching video V15 allows numbers 0-10
    if video_id == "V15" and re.fullmatch(r"(?:[0-9]|10)", lower):
        return [lower]

    # Reject single stray digits/punctuation noise outside V15
    if video_id != "V15" and re.fullmatch(r"[0-9]+", lower):
        return []

    # Strip trailing/leading punctuation from words while preserving hyphenated X-RAY
    raw_words = re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", norm)
    tokens: list[str] = []
    for w in raw_words:
        wl = w.lower()
        if wl in {"a-", "i-", "p_", "r_"}:
            wl = wl.rstrip("-_")
        if wl in {"for", "to", "of", "am", "is", "are", "we", "on", "go", "my", "up", "a", "i"} or len(wl) >= 1:
            if wl == "toh":
                wl = "to"
            elif wl == "sigh":
                wl = "sign"
            elif wl == "ycu":
                wl = "you"
            elif wl == "iam":
                tokens.extend(["I", "AM"])
                continue
            elif wl == "tomeet":
                tokens.extend(["TO", "MEET"])
                continue
            elif wl == "youare":
                tokens.extend(["YOU", "ARE"])
                continue
            elif wl == "5" and video_id == "V08":
                wl = "s"
            tokens.append(wl.upper())

    # Filter stray 1-char OCR junk and known OCR noise/intro fragments
    cleaned: list[str] = []
    for t in tokens:
        if len(t) == 1 and not t.isalpha() and video_id != "V15":
            continue
        if t in NOISY_OCR_TOKENS:
            continue
        cleaned.append(t)
    return cleaned


def _compute_hand_motion_curve(lm_df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Compute per-frame timestamp and combined wrist+finger velocity norm."""
    ts = lm_df["timestamp_sec"].to_numpy(dtype=np.float64)
    coord_cols = [
        f"{side}_lm{idx:02d}_{axis}"
        for side in ("left", "right")
        for idx in (0, 4, 8, 12, 16, 20)
        for axis in ("x", "y", "z")
    ]
    pts = lm_df[coord_cols].to_numpy(dtype=np.float64)
    pts = np.nan_to_num(pts, nan=0.0)
    diffs = np.zeros(len(ts), dtype=np.float64)
    if len(ts) > 1:
        step = np.linalg.norm(pts[1:] - pts[:-1], axis=1)
        diffs[1:] = step
        # Light 3-frame smoothing so boundary valleys represent real gesture pauses
        kernel = np.array([0.25, 0.5, 0.25], dtype=np.float64)
        diffs = np.convolve(diffs, kernel, mode="same")
    return ts, diffs


def split_interval_by_motion(
    start_sec: float,
    end_sec: float,
    num_tokens: int,
    ts: np.ndarray,
    motion: np.ndarray,
) -> list[tuple[float, float]]:
    """Split [start_sec, end_sec] into `num_tokens` sub-intervals using motion minima."""
    dur = max(end_sec - start_sec, 0.35 * num_tokens)
    adj_end = max(end_sec, start_sec + dur)
    if num_tokens <= 1:
        return [(round(start_sec, 3), round(adj_end, 3))]

    cuts = [start_sec]
    step = (adj_end - start_sec) / num_tokens
    for k in range(1, num_tokens):
        nominal = start_sec + k * step
        search_lo = nominal - 0.28 * step
        search_hi = nominal + 0.28 * step
        mask = (ts >= search_lo) & (ts <= search_hi)
        if mask.any():
            cand_ts = ts[mask]
            cand_m = motion[mask]
            best_t = float(cand_ts[int(np.argmin(cand_m))])
            if best_t > cuts[-1] + 0.12:
                cuts.append(best_t)
                continue
        cuts.append(nominal)
    cuts.append(adj_end)
    return [(round(cuts[i], 3), round(cuts[i + 1], 3)) for i in range(num_tokens)]


def run_word_by_word_segmentation(
    tracked_csv: Path = SUMMARY_DIR / "all_tracked_subtitles.csv",
    landmarks_dir: Path = LANDMARKS_DIR,
    out_csv: Path = PROCESSED_DIR / "word_by_word_segments.csv",
    out_report: Path = PROCESSED_DIR / "word_by_word_report.md",
) -> pd.DataFrame:
    ensure_processed_dirs()
    df = pd.read_csv(tracked_csv)

    # Preload landmark timelines + motion curves per video
    lm_cache: dict[str, tuple[pd.DataFrame, np.ndarray, np.ndarray]] = {}
    for p in sorted(landmarks_dir.glob("V*_hand_landmarks.parquet")):
        vid = p.name.split("_", 1)[0]
        ldf = pd.read_parquet(p)
        ts, motion = _compute_hand_motion_curve(ldf)
        lm_cache[vid] = (ldf, ts, motion)

    records: list[dict[str, Any]] = []
    seen_spans: set[tuple[str, str, float]] = set()

    for _, row in df.sort_values(["video_id", "start_sec"]).iterrows():
        vid = str(row["video_id"])
        cat = str(row.get("caption_category", ""))
        raw_text = str(row.get("subtitle_candidate", ""))
        if cat not in {"individual_sign", "multi_sign_phrase", "uncertain"}:
            continue
        if cat == "uncertain" and "for" not in raw_text.lower() and "thank" not in raw_text.lower() and "help" not in raw_text.lower():
            continue

        tokens = tokenize_caption_word_by_word(raw_text, video_id=vid)
        if not tokens:
            continue

        start_s = float(row["start_sec"])
        end_s = float(row["end_sec"])
        ldf, ts, motion = lm_cache.get(vid, (pd.DataFrame(), np.array([]), np.array([])))
        sub_windows = split_interval_by_motion(start_s, end_s, len(tokens), ts, motion)

        for idx, (tok, (w_start, w_end)) in enumerate(zip(tokens, sub_windows)):
            span_key = (vid, tok, round(w_start, 1))
            if span_key in seen_spans:
                continue
            seen_spans.add(span_key)

            valid_frames = 0
            two_hand_frames = 0
            if not ldf.empty:
                win = ldf[(ldf["timestamp_sec"] >= w_start) & (ldf["timestamp_sec"] <= w_end)]
                if win.empty:
                    # fallback nearest 0.35s neighborhood around midpoint
                    mid = 0.5 * (w_start + w_end)
                    win = ldf[(ldf["timestamp_sec"] >= mid - 0.35) & (ldf["timestamp_sec"] <= mid + 0.35)]
                valid_frames = int((win["left_present"].astype(bool) | win["right_present"].astype(bool)).sum())
                two_hand_frames = int((win["left_present"].astype(bool) & win["right_present"].astype(bool)).sum())

            records.append(
                {
                    "segment_id": f"{vid}_{tok}_{int(round(w_start * 100)):04d}",
                    "video_id": vid,
                    "filename": str(row["filename"]),
                    "word": tok,
                    "token_position": idx + 1,
                    "tokens_in_source_phrase": len(tokens),
                    "source_phrase_raw": raw_text,
                    "source_track_id": row["track_id"],
                    "start_sec": w_start,
                    "end_sec": w_end,
                    "duration_sec": round(w_end - w_start, 3),
                    "hand_valid_frames": valid_frames,
                    "two_hand_frames": two_hand_frames,
                    "verification_status": "word_split_candidate_unverified",
                }
            )

    # Add isolated intro/demonstration segments verified in raw video structure (unverified label until human review)
    for seed in SEEDED_ISOLATED_WORDS:
        vid = seed["video_id"]
        tok = seed["word"]
        w_start, w_end = float(seed["start_sec"]), float(seed["end_sec"])
        span_key = (vid, tok, round(w_start, 1))
        if span_key in seen_spans:
            continue
        seen_spans.add(span_key)
        ldf, _, _ = lm_cache.get(vid, (pd.DataFrame(), np.array([]), np.array([])))
        valid_frames = 0
        two_hand_frames = 0
        if not ldf.empty:
            win = ldf[(ldf["timestamp_sec"] >= w_start) & (ldf["timestamp_sec"] <= w_end)]
            valid_frames = int((win["left_present"].astype(bool) | win["right_present"].astype(bool)).sum())
            two_hand_frames = int((win["left_present"].astype(bool) & win["right_present"].astype(bool)).sum())
        records.append(
            {
                "segment_id": f"{vid}_{tok}_{int(round(w_start * 100)):04d}",
                "video_id": vid,
                "filename": seed["filename"],
                "word": tok,
                "token_position": 1,
                "tokens_in_source_phrase": 1,
                "source_phrase_raw": seed["source"],
                "source_track_id": -1,
                "start_sec": w_start,
                "end_sec": w_end,
                "duration_sec": round(w_end - w_start, 3),
                "hand_valid_frames": valid_frames,
                "two_hand_frames": two_hand_frames,
                "verification_status": "word_split_candidate_unverified",
            }
        )

    out_df = pd.DataFrame(records).sort_values(["video_id", "start_sec", "token_position"]).reset_index(drop=True)
    out_df.to_csv(out_csv, index=False)

    # Write Markdown audit report
    unique_words = sorted(out_df["word"].unique())
    split_phrases = out_df[out_df["tokens_in_source_phrase"] > 1]
    report_lines = [
        "# Sign X — Word-by-Word Video Segmentation Report",
        "",
        f"- **Source videos covered:** {out_df['video_id'].nunique()} / 17",
        f"- **Total word-level segments:** {len(out_df)}",
        f"- **Distinct individual words/letters/numbers:** {len(unique_words)}",
        f"- **Segments split from multi-word phrases (e.g., `A FOR APPLE` -> `A`, `FOR`, `APPLE`):** {len(split_phrases)}",
        f"- **Segments with valid detected hand frames (`hand_valid_frames > 0`):** {int((out_df['hand_valid_frames'] > 0).sum())}",
        "- **Human Verification Note:** Rows are exported with `verification_status=word_split_candidate_unverified` and do not alter `human_review_v2/approved_annotations_template.csv`.",
        "",
        "## Vocabulary Covered Across All 17 Videos",
        "",
        ", ".join(f"`{w}`" for w in unique_words),
        "",
    ]
    out_report.write_text("\n".join(report_lines), encoding="utf-8")
    LOGGER.info("Exported %d word-by-word segments across %d unique words", len(out_df), len(unique_words))
    return out_df


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Divide SignX-AI-Lab video segments word-by-word.")
    parser.add_argument("--out-csv", type=Path, default=PROCESSED_DIR / "word_by_word_segments.csv")
    args = parser.parse_args()
    run_word_by_word_segmentation(out_csv=args.out_csv)


if __name__ == "__main__":
    main()
