# Sign X — Dataset Automation & OCR Pipeline Audit Report

**Project Root:** `SignX-AI-Lab`  
**Environment Audited:** Windows 11, Python 3.14.4 (`C:\Users\Bhavya Davane\AppData\Local\Python\pythoncore-3.14-64\python.exe`), EasyOCR `1.7.2`, OpenCV `5.1.0`, PyTorch `2.15.0+cpu` (`CUDA: False`), MediaPipe `1.0.1`, Pandas `2.3.3`, OpenPyXL `3.1.5`.  
*(Note: `.venv` exists in the project root with only `pip` installed; all CV/ML packages are installed in the Python 3.14.4 base environment above.)*

---

## 1. Inventory & Existing Assets Summary

### 1.1 Raw Videos (`dataset/raw_videos/`)
All **17 MP4 videos** are readable via OpenCV. Video specifications verified directly from files match `dataset/annotations/video_inventory.xlsx`:

| Metric | Observed Values Across 17 Videos |
| :--- | :--- |
| Total videos | 17 (`video_01.mp4` – `video_17.mp4`, total ~880s / ~14.7 min, 26,331 frames) |
| Resolutions | `720x1280` (14 videos), `636x1130` (`video_02`), `720x720` (`video_05`), `480x854` (`video_12`) |
| Frame rates | `30.00 fps` (15 videos), `25.00 fps` (`video_05`, `video_16`) |
| Durations | `27.03s` (`video_10`) to `79.43s` (`video_17`) |

### 1.2 Existing Scripts (`scripts/`)
1. `inspect_videos.py` — Functional. Generates `video_inventory.xlsx`.
2. `extract_subtitles.py` — Early V01-only prototype (`subtitle_test_v2.xlsx`). Samples every 0.5s, upscales 2x (`INTER_CUBIC`), applies `convertScaleAbs(alpha=1.4, beta=10)`, threshold `>= 0.45`, joins all text boxes in frame without spatial grouping.
3. `extract_subtitle_observations.py` — V01-only raw detector (`V01_raw_observations.xlsx`). Samples every 0.5s, upscales 2x **without** contrast stretch, threshold `>= 0.30`, records `Center X/Y` and coarse `Position` (`Top`/`Middle`/`Bottom`), discards full bounding boxes (`bbox` height/width).
4. `clean_subtitle_frames.py` — V01-only line grouper (`V01_grouped_subtitles.xlsx`). Hardcodes `"Video": "video_01.mp4"`, groups only by `abs(y - average_y) <= 60` in upscaled pixel coordinates (not resolution-normalized, splits multi-line captions into separate rows).
5. `track_subtitles.py` — V01-only standalone script (`V01_tracked_subtitles.xlsx`). **Completely ignores** `extract_subtitle_observations.py` and `clean_subtitle_frames.py`, re-runs EasyOCR from scratch at 1.0s via `cap.set(CAP_PROP_POS_MSEC)`, threshold `>= 0.25`, joins all detections across the entire frame, merges via `SequenceMatcher >= 0.65` and `time_gap <= 2`.
6. `process_all_videos.py` — Copy-paste duplicate of `track_subtitles.py` looped over all videos (uses `INTER_LINEAR` instead of `INTER_CUBIC`, outputs `{stem}_tracked_subtitles.xlsx`).

### 1.3 Existing Annotations (`dataset/annotations/`)
- `video_inventory.xlsx`: Complete (17 rows).
- `V01_verified_annotations.xlsx`: Manually curated reference for V01 (12 rows, 6 null cells in `Verified sign label`/`Include in training?`/`Notes` on the last 2 rows). **Must never be overwritten.**
- `video_01_tracked_subtitles.xlsx` – `video_15_tracked_subtitles.xlsx`: Present (10–43 rows each), **but `video_16` and `video_17` are completely missing** due to `KeyboardInterrupt` during the long CPU run.
- `video_04_tracked_subtitles.xlsx` contains 1 null value; multiple files contain corrupted/merged/garbage text.

---

## 2. Root Causes of Observed Problems

### 2.1 Why EasyOCR Reads Instructional Notes, Random Numbers & Letters
Visual inspection of frames across all 17 videos reveals 5 distinct non-caption text sources in the `@silentsigns111` Reels:
1. **Handedness Badges (`LEFT HAND` / `RIGHT HAND`)**: White pill boxes in the top-left and top-right corners during intros (e.g., `video_03`, `04`, `06`, `07`, `08`, `09`, `12`, `13`, `15`, `16`, `17`). Because `track_subtitles.py` / `process_all_videos.py` dump all detections into `" ".join(texts)`, `"LEFT RIGHT HAND HAND"` gets fused directly onto `"Silent Sign"` or `"Yo guys"`.
2. **T-Shirt Prints & Background Clutter**: The signer wears printed t-shirts (mirrored `"Keep going!"`, `"OAKLAND"`, `"The Archies"`, `"IT'S NEVER..."`). Combined with `2x` upscaling, `convertScaleAbs(alpha=1.4, beta=10)` highlight blow-up, and low confidence (`>= 0.25`), EasyOCR hallucinates `"39"`, `"499"`, `"4997"`, `"66S C199^"`, `"429"`, `"Gu1"`, `"QMAISIA"`.
3. **Top-Bar Diagrams & Notes**: Many videos place black letterbox bars above and below the central signer panel. The top bar often contains instructional notes (`"WATCH MY HAND CAREFULLY"`, `"Note:Make T letter & then make circle in air"`), hand-shape illustrations (`"= i"`, `"= V"`), or decorative clipart/stickers (`"HELP"` cat bubble, `"YOU"` hearts, `"Repeat With Me"`).
4. **Channel Watermarks**: `@SILENTSIGNS111` at the lower edge of the signer crop (`video_13`, `17`) is misread as `@silentsigu5`, `@silentsign5t11`, etc.
5. **No Spatial/Role Separation**: Existing tracking scripts discard bounding-box coordinates (`bbox`), text height, and confidence scores, treating a tiny watermark or shirt print identically to a large prominent caption.

### 2.2 Why Captions Are Wrongly Split or Merged
1. **Line-only grouping (`clean_subtitle_frames.py`)**: Uses a rigid `<= 60px` Y-distance in 2x-upscaled coordinates without checking horizontal gaps or multi-line paragraph proximity. Thus, a 4-line caption in `video_01` at `4.0s` (`Let's learn sigh language with / me today we'll learn / Thank you and / nice to meet you`) is split into 4 separate rows, while unrelated boxes on the same Y-band (`LEFT HAND` + `RIGHT HAND`) are merged.
2. **Global frame concatenation (`track_subtitles.py` / `process_all_videos.py`)**: Concatenates all boxes in arbitrary detector order across the entire frame, fusing top instructions, middle shirt noise, and bottom captions into one string (e.g., `"Thank you 39"`, `"8 Loadi X FOR X-RAY"`).
3. **Naive `SequenceMatcher >= 0.65` tracking**:
   - Progressive reveal captions (`"I am"` -> `"Learning"` -> `"I am learning"`) or short labels (`"Q"` -> `"Q FOR QUEEN"`) fall below `0.65` and fragment into multiple intervals, or conversely get merged when noisy suffix tokens dominate.
   - `time_gap <= 2` at `1.0s` sampling allows a 1-second gap to bridge unrelated captions if they share common words.
   - `time_gap` uses `Start (sec)` / `End (sec)` rounded to integer seconds, losing sub-second precision.

### 2.3 Processing Bottlenecks on CPU
1. **Unnecessary 4x Pixel Area (`2x` width × `2x` height)**: Upscaling `720x1280` to `1440x2560` forces CRAFT + CRNN on CPU to process ~3.69M pixels per frame (~3–4x slower) while magnifying t-shirt fabric noise into false detections. Native `720px` width already renders captions at ~25–55px height.
2. **Slow Random Seeking (`cap.set(CAP_PROP_POS_MSEC, ...)`)**: Forces OpenCV/FFmpeg to re-seek and decode from keyframes for every sampled timestamp instead of sequential `cap.grab()` + selective `cap.retrieve()`.
3. **Redundant OCR on Static Captions**: Sign captions often remain visually static for 2–8s while only the signer's hands move. Running full EasyOCR on every sampled frame without frame/region caching wastes CPU.
4. **No Checkpointing, Incremental Save, or Resume**: `process_all_videos.py` keeps everything in memory until a video finishes and re-processes all videos from `video_01` on restart, explaining why `KeyboardInterrupt` left `video_16` and `video_17` missing.

---

## 3. Proposed Architecture & Corrections

1. **Preserve Legacy Files**: Archive copies of the original 6 scripts in `scripts/legacy/` (without deleting or modifying original annotations or `V01_verified_annotations.xlsx`). Write all new outputs into `dataset/processed/`.
2. **Modular Pipeline (`scripts/`)**:
   - `config.py` — Central configuration (sampling interval, confidence thresholds, OCR parameters, heuristic classification patterns, directory paths).
   - `inspect_dataset.py` — Validates all videos (FPS, resolution, duration, frame count, readability) and saves `dataset/processed/dataset_inventory.xlsx` + `.csv`.
   - `extract_ocr_observations.py` — Sequential `cap.grab()` sampling, native-resolution (capped max width, no blind 2x upscale or harsh contrast stretch), full-frame EasyOCR with bounding-box coordinates (`x1, y1, x2, y2`, width, height, normalized coords, text height ratio), confidence, and incremental per-video caching + resume support.
   - `group_subtitles.py` — Resolution-adaptive spatial grouping (same-line horizontal merge + multi-line paragraph block merge), filtering/flagging of known non-caption artifacts (`LEFT HAND`/`RIGHT HAND`, `@silentsigns111` watermark, tiny inside-body shirt noise), preserving uncertain detections instead of silently inventing/dropping real captions.
   - `track_subtitles.py` — Position-aware + text-similarity temporal tracking across sampled frames, progressive-reveal handling, sub-second start/end timestamps, caption-role heuristic classification (`individual_sign`, `multi_sign_phrase`, `introductory_sentence`, `explanatory_instruction`, `demonstration_note`, `uncertain`), and `review_status` (`needs_review` / `auto_candidate` / `likely_non_sign`).
   - `extract_landmarks.py` — MediaPipe `HandLandmarker` (`mediapipe.tasks.python.vision`) module extracting 21 3D landmarks per hand for up to 2 hands, handedness, confidence/visibility, timestamp, and video ID into Parquet/CSV/JSON.
   - `process_dataset.py` — End-to-end resumable orchestrator with progress tracking, error isolation, and dataset summary report generation (`dataset_summary.xlsx` / `.json`).
