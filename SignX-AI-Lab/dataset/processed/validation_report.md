# Sign X — Dataset Audit & Step 2 Validation Report

## 1. Part A — Dataset Audit

### 1.1 Raw Videos (`dataset/raw_videos/`)
- **Total videos:** 17 (`V01`–`V17`), all readable (`25,831` total frames, `879.83s` / `14.66 min` total).
- **Resolutions:** `{'720x1280': 14, '636x1130': 1, '720x720': 1, '480x854': 1}`
- **Frame rates:** `{30.0: 15, 25.0: 2}`
- **Original videos modified:** None (strictly read-only).

### 1.2 Available OCR & Manual Annotations
- **Automated OCR annotations (`dataset/processed/subtitles_tracked/` & `summary/all_tracked_subtitles.csv`):** `720` tracked subtitle intervals across all 17 videos.
- **Legacy OCR files (`dataset/annotations/`):** 15 legacy `video_01..15_tracked_subtitles.xlsx` files (missing `video_16` & `video_17`), `video_inventory.xlsx`, and prototype V01 files (all preserved untouched).
- **Manually verified annotations (`dataset/annotations/V01_verified_annotations.xlsx`):** `12` rows for `V01` only (`Include in training?`: `{'Review': 7, 'Yes': 2, 'Missing': 2, 'No': 1}`). Note: rows 2–9 in `V01_verified_annotations.xlsx` exhibit a row offset between `Subtitle Candidate` and `Verified sign label` (flagged for human review, never overwritten).
- **Missing verified labels:** All `V02`–`V17` intervals lack manual verification (`718/720` rows marked `needs_review`).

### 1.3 MediaPipe Landmark Files & Schema (`dataset/processed/landmarks/`)
- **Landmark files present:** `17/17` Parquet files (`*_hand_landmarks.parquet`).
- **Feature dimensions:** `184` columns per frame (`8` metadata columns + `2` hands × `[4 hand-level flags/scores + 21 landmarks × 4 values (x, y, z, vis)]`).
- **Timestamp format:** Float seconds (`timestamp_sec = frame_index / fps`, monotonic non-negative), accompanied by integer `frame_index` and `video_id`.
- **Left/right hand representation:** Explicit `left_present` / `right_present` booleans, `left_confidence` / `right_confidence` (`handedness` score), `handedness_conflict` flag, and `left_lm00..20_*` / `right_lm00..20_*` normalized coordinates (`NaN` when hand is absent; note `vis` / `presence_mean` are `NaN` in MediaPipe 1.0.1 `HandLandmarker`).

---

## 2. Part B — Label Validation Summary (`validated_annotations.xlsx`)

- **Total validated intervals:** `720`
- **Timestamp integrity (`0 <= Start <= End <= Duration`):** `720/720` passed (`0` failures).
- **Empty candidate labels:** `0`
- **Zero-duration single-sample intervals (`Start == End`):** `344` (flagged `zero_duration_single_sample`).
- **Exact duplicate intervals:** `2`; **Repeated label text within same video:** `214` intervals.
- **Caption categories:** `{'uncertain': 320, 'individual_sign': 240, 'introductory_sentence': 70, 'explanatory_instruction': 37, 'multi_sign_phrase': 28, 'demonstration_note': 25}`
- **Review status:** `{'needs_review': 718, 'verified_no': 2}` (all unverified intervals remain `needs_review`).
- **Landmark availability across intervals:** `{'single_hand': 385, 'both_hands': 278, 'no_hands_detected': 57}`
- **Candidate sign/phrase intervals with `Frames With Hands > 0`:** `259/268` (`223` with `Samples Detected >= 2`).
- **Candidate multi-sample labels appearing in >= 2 source videos:** `12` (`{'0': 2, '2': 2, '5': 2, 'A': 3, 'A-R': 2, 'ARPITA': 2, 'How': 2, 'Is': 2, 'T': 2, 'Today': 2, 'U': 2, 'Y': 2}`).

---

## 3. Part C — Landmark Quality Summary (`landmark_quality_report.xlsx`)

- **Total extracted frame rows:** `25,831` across `17` videos (100% frame coverage).
- **Schema valid (`184` columns exact match):** `True` across all `17` videos.
- **Missing-hand encoding valid (`NaN` when `present=False`, zero fabricated coordinates):** `True`.
- **Frames with >= 1 hand detected:** `23,056` (`89.26%`); **Both hands:** `4,993`; **No hands:** `2,775`.
- **Invalid (`NaN`/`Inf`) coordinates in present hands:** `0` rows.
- **Out-of-frame coordinates (`x,y` outside `[-0.15, 1.15]`):** `2` rows (clipped/monitored in preprocessing, not fabricated).
- **Timestamp errors:** `0`; **Handedness conflict frames (two detections assigned same label):** `435`.

### Per-Video Landmark Quality Table

| Video | Frames | Any Hand (%) | Both Hands | No Hands | Left Conf | Right Conf | OOB Coords | Status |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| V01 | 1098 | 78.8% | 269 | 233 | 0.956 | 0.9367 | 0 | valid |
| V02 | 1498 | 93.7% | 884 | 94 | 0.9733 | 0.9603 | 0 | valid |
| V03 | 1473 | 93.0% | 121 | 103 | 0.9712 | 0.928 | 0 | valid |
| V04 | 2262 | 95.6% | 233 | 99 | 0.9614 | 0.9334 | 0 | valid |
| V05 | 1411 | 95.0% | 50 | 70 | 0.9833 | 0.896 | 0 | valid |
| V06 | 1712 | 89.7% | 202 | 177 | 0.9803 | 0.9591 | 0 | valid |
| V07 | 1324 | 82.0% | 460 | 239 | 0.9809 | 0.9644 | 0 | valid |
| V08 | 1596 | 88.7% | 203 | 181 | 0.9686 | 0.9236 | 0 | valid |
| V09 | 1606 | 81.8% | 105 | 293 | 0.9842 | 0.9642 | 0 | valid |
| V10 | 811 | 79.9% | 60 | 163 | 0.9799 | 0.9624 | 0 | valid |
| V11 | 1395 | 88.7% | 148 | 158 | 0.9794 | 0.9145 | 0 | valid |
| V12 | 1122 | 82.6% | 122 | 195 | 0.979 | 0.9551 | 0 | valid |
| V13 | 1138 | 78.7% | 247 | 243 | 0.9643 | 0.9669 | 1 | valid |
| V14 | 1828 | 92.2% | 210 | 142 | 0.9705 | 0.9513 | 0 | valid |
| V15 | 1763 | 91.4% | 348 | 152 | 0.9835 | 0.9218 | 0 | valid |
| V16 | 1411 | 91.6% | 1022 | 118 | 0.9721 | 0.9636 | 1 | valid |
| V17 | 2383 | 95.2% | 309 | 115 | 0.9827 | 0.9642 | 0 | valid |

---

## 4. Key Findings & Proposed Step 3 Preprocessing Plan

### Critical Dataset Findings Before Preprocessing
1. **Single-Creator Dataset:** All 17 videos come from `@silentsigns111` (single creator / no multi-signer diversity). Signer-independent generalization cannot be claimed.
2. **Extreme Class Sparsity Across Videos:** Almost all candidate sign labels occur in only **1 source video** (e.g., `MONDAY`–`SUNDAY` only in `V14`, `Thank you` only in `V01`, `Sad`/`Shocked` only in `V16`). Only a handful of tokens (`A`, `Today`, etc.) appear in 2+ videos.
3. **Unverified Labels:** Only `V01` has partial manual review (`V01_verified_annotations.xlsx`); `V02`–`V17` labels remain OCR candidates (`needs_review`).

### Proposed Step 3 Architecture
1. **Sequence Extraction & Filtering:** Select candidate intervals (`individual_sign` / `multi_sign_phrase`, `Samples Detected >= 2` or `Duration > 0`, `Frames With Hands >= 5`, excluding instructional/introductory text). Pad/resample overlapping frames to fixed `T = 30` frames (configurable) with explicit frame validity & hand-presence masks.
2. **Body/Frame-Preserving Normalization:** Normalize relative to torso/frame anchor or wrist-centered local scale **while keeping absolute normalized `(x, y)` wrist position and inter-hand displacement vectors** (`right_wrist - left_wrist`), so signs anchored near face/chest/chin retain spatial meaning and two-handed relationships are preserved.
3. **Missing-Hand Handling:** Never fabricate missing coordinates; represent absent hands as `0.0` in standardized tensor channels **paired with explicit binary hand-presence mask channels** (`left_present`, `right_present`, `frame_valid_mask`).
4. **Leakage-Free Splitting Strategy:**
   - **Primary Group Split (`video_id`):** Group by source video so sequences from the same interval/video never leak across train/val/test.
   - **Honest Feasibility Handling:** Because most classes exist in only 1 video, a strict 70/15/15 video-level split leaves many classes unseen in val/test (`insufficient_independent_examples`). We will evaluate & report both the **source-video grouped split** (reporting unseen-in-train/test class counts explicitly) AND document which multi-video vs single-video classes are eligible for supervised evaluation.
   - **Post-Split Augmentation Only:** Apply mild temporal speed jitter / small Gaussian landmark jitter (`sigma=0.005`) / small isotropic scale (`±5%`) ONLY on `X_train` after splitting — **never** horizontal flip (which changes left/right sign handedness!) and **never** touch `X_val` or `X_test`.
