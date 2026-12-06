# Sign X — Full Dataset Global Annotation Quality Audit Report

**Status:** Strictly read-only audit (no existing labels modified, no ISL meanings auto-approved, no tensors regenerated, no models trained).  
**Primary Audit Workbook:** `dataset/processed/global_annotation_audit.xlsx` (`8` sheets: `Summary`, `All_720_Intervals`, `Likely_Valid_Isolated`, `Incorrect_OCR`, `Boundary_Mismatch`, `Multi_Sign_Phrases`, `Insufficient_Landmarks`, `Needs_Human_Review`).  
**Scope Audited:** All `720` validated intervals across `17` source videos (`V01`–`V17`, `25,831` total video frames), landmark Parquet files, `review_gallery_index.xlsx` (`248` clips/frames), `priority1_ai_review/ai_review_summary.xlsx` (`62` intervals), `landmark_quality_report.xlsx`, `colab_ready_v2/`, and `sequences/`.

---

## 1. Executive Summary of Audit Counts

### A. Mutually Exclusive Primary Triage Partition (`Sum = 720`)

| Primary Audit Bucket | Intervals | % of 720 | Notes |
|:---|---:|---:|:---|
| `Insufficient_Landmarks` | `372` | `51.7%` | `344` zero-duration (`0.00s`, `1` exact parquet frame) + `28` sparse/no-hand (`dur > 0`, `< 5` hand frames) |
| `Instructional_or_Non_Sign` | `84` | `11.7%` | Usable-landmark (`>= 5f`) captions in `introductory_sentence`, `explanatory_instruction`, or `demonstration_note` (non-sign text) |
| `Likely_Valid_Isolated` | `77` | `10.7%` | Structurally & OCR-plausible isolated single-token candidates (`63` distinct labels, `16` videos); **all `77` still require human ISL verification** |
| `Multi_Sign_Phrases` | `74` | `10.3%` | Multi-sign phrases, `"X FOR WORD"` compound cards, and multi-letter fingerspelling sweeps (`>= 5` hand frames) |
| `Incorrect_OCR` | `70` | `9.7%` | Confirmed visual OCR mismatches, garbled/t-shirt/watermark OCR noise (`>= 5` hand frames, not already in `Insufficient_Landmarks`) |
| `Boundary_Mismatch` | `39` | `5.4%` | Short (`< 0.75s`) transitions, connector fragments, incomplete hyphens, or phrase spillover (`>= 5` hand frames) |
| `Needs_Human_Review` | `4` | `0.6%` | Remaining usable-landmark `uncertain` / ambiguous clips without automated flags (`Needs_Human_Review` sheet holds all `187` usable-landmark non-clean sign/uncertain intervals) |
| **Total** | **`720`** | **`100.0%`** | **Exact 720 reconciliation** |

### B. Non-Exclusive Problem & Sheet Totals (Intervals Can Carry Multiple Flags)

| Required Report Metric / Audit Sheet | Count | Details |
|:---|---:|:---|
| **Suitable Candidates (`Likely_Valid_Isolated`)** | **`77`** (`63` labels) | Single-token `individual_sign`, `dur >= 0.75s`, `>= 15` exact parquet hand frames, `OCR conf >= 0.70`, no confirmed OCR/spillover/transition issue. Only **`2`** labels (`U`, `Y`) span `>= 2` distinct videos! |
| **Needing Human Verification (`Needs_Human_Review` sheet + `Likely_Valid_Isolated`)** | **`187`** borderline + **`77`** likely valid (`264` total sign/uncertain w/ `>= 5` hands; **`718`** unverified overall) | In `validated_annotations.xlsx`, `Review Status` is `needs_review` for `718/720` (`verified_no` = `2`). `0` intervals have human-confirmed ISL meanings. |
| **Incorrect OCR Candidates (`Incorrect_OCR` sheet)** | **`364`** | Includes `6` directly confirmed visual/context OCR mismatches (`V16_T020/22/25/26` `'2'`->`'Happy'`, `V08_T010` `'5'`->`'S'`, `V05_T012` `'0'`->`'O'`), empty label (`1`), watermark/t-shirt/garbled strings, and AI-flagged unrelated OCR noise. |
| **Boundary Mismatches (`Boundary_Mismatch` sheet)** | **`500`** | Includes `344` zero-duration (`0.00s`) intervals, `120` short (`0 < dur < 0.75s`) transitions/incomplete clips, phrase spillover (`30`), and over-extended multi-letter spans (`V12_T018` `A-R`, `V12_T025` `ARP`). |
| **Phrase / Multi-Sign Intervals (`Multi_Sign_Phrases` sheet)** | **`93`** | `28` `multi_sign_phrase` + `23` `"X FOR WORD"` compound pairs + multi-word sign compounds + multi-letter fingerspelling sequences (`V12_T018`, `V12_T025`). (Additionally, `132` intervals are non-sign `introductory_sentence` (`70`), `explanatory_instruction` (`37`), and `demonstration_note` (`25`).) |
| **Insufficient Landmarks (`Insufficient_Landmarks` sheet)** | **`372`** | `57` with `0` hands even in validated Excel (`no_hands_detected`) + `344` zero-duration `0.00s` (`1` parquet frame) + `28` sparse `dur > 0` intervals with `< 5` exact parquet hand frames. |
| **Subtitle Transitions / Spillover / Incomplete / Duplicates / Handedness** | `376` / `30` / `451` / `222` / `135` | `376` subtitle transitions, `30` phrase spillovers, `451` incomplete signs, `222` repeated/duplicate labels within the same video, `135` handedness conflict/inconsistency intervals. |

---

## 2. Critical Pipeline & Validation Discrepancy Discovered

1. **Exact `[Start, End]` Slicing vs `validate_dataset.py` `±0.25s` Padding (`max abs diff = 14` frames):**
   - `scripts/validate_dataset.py` (lines 344–346) expands single-sample (`start_sec == end_sec`, `0.00s` duration) intervals by **`±0.25s`** when computing `Overlapping Landmark Frames` and `Frames With Hands` (reporting `11–15` hand frames for `0.00s` tracks, e.g., `V05_T004 'Here' [2.4–2.4s]`: Excel says `7`, exact parquet has `0`).
   - Meanwhile, `scripts/preprocess_dataset.py` (line 302) and `scripts/export_colab_dataset.py` (line 199) slice **strictly** `(timestamp_sec >= start_s) & (timestamp_sec <= end_s)`. Consequently, all **`344` zero-duration intervals (`47.8%` of the 720 dataset)** contain only **`1` frame** (`valid_tensor_f = 1`, `29` padded zeros).
2. **`individual_sign` (`240` rows) Is Heavily Contaminated:**
   - Only **`77 / 240` (`32.1%`)** pass automated isolation checks (`Likely_Valid_Isolated`).
   - `77 / 240` contain **`> 1` word** (e.g., `"A FOR APPLE"`, `"GOOD JOB"`, `"Common Emotion"`), `39 / 240` are `0.00s` single-sample rows, `105 / 240` are `< 0.75s`, and many are OCR noise (`D1`, `2e`, `Silent`, `@oMow`, `Twll`, `wilTeach`, `2` on `"Happy"`).
3. **Only `14 / 32` Base Sequences in `colab_ready_v2` Are `Likely_Valid_Isolated`:**
   - By split: **`9 / 17`** train, **`4 / 6`** val (note even `V05_T012 '0'` in `val` was discovered to be `'O'` in `"IL-O-V-E"`), and **`1 / 9`** test (`V08_T013 'T'`).
4. **MediaPipe Cartoon-Illustration False Second-Hand Detections:**
   - Visual inspection of `V15_T049` (`6`, `review_gallery/6__c1dfd9/V15_T049_frames.jpg`) shows the signer holding up one hand while an illustrated cartoon hand diagram is overlaid in the upper half of the frame; MediaPipe counts `76` right-hand frames (`Both hands overlapping`) from the cartoon overlay on `V15` number clips (`1, 5, 6, 7, 8, 9`).

---

## 3. Landmark Quality Summary (Across All 17 Videos & 720 Intervals)

From `dataset/processed/landmark_quality_report.xlsx` and exact Parquet inspection (`V01`–`V17`):
- **Schema & Completeness:** `17 / 17` Parquet files have `overall_status = "valid"` (`25,831` expected video frames = `25,831` actual rows, `100%` frame coverage, `0` timestamp errors, `0` duplicate frame rows, valid NaN encoding for absent hands).
- **Video-Level Hand Presence:** `23,056 / 25,831` frames have at least one hand (`mean = 88.14%`, range `78.65%–95.62%`): `17,068` left-only, `4,993` both hands, `995` right-only, `2,775` no hands.
- **Interval-Level Handedness (`720` intervals):** `332` left-only, `220` both-hands overlapping, `110` alternating L/R (`0` overlapping frames), `57` no hands detected (`validated_annotations.xlsx`), `1` right-only.
- **Handedness Conflicts:** `435` frames across all videos (`88 / 720` intervals have `handedness_conflict > 0`), and `135 / 720` intervals exhibit intra-interval conflicts, alternating L/R switching, or cross-video handedness mismatches.
- **30-Frame Tensor Padding Across All 720 Intervals:** If resampled/padded with `seq_len = 30`, `475 / 720` (`66.0%`) would be zero-padded (`< 30` valid frames: `344` with `1f`, `108` with `16f`, `23` with `2–26f`) and `245 / 720` (`34.0%`) fill all `30` frames.

---

## 4. Model Pipeline Investigation (Task 4: Padding, Masking & Class Imbalance)

*Note: The Google Colab training `.ipynb` notebook is executed manually by the user outside this repository. All structural findings below are verified from `colab_ready_v2/*.npy`, `split_manifest.csv`, `scripts/preprocess_dataset.py`, `scripts/export_colab_dataset.py`, `COLAB_TRAINING_GUIDE.md`, and exact parameter arithmetic (`31,116` params).*

### 4.1 Exact Architecture & Parameter Proof (`31,116` Parameters)
- A 2-layer PyTorch LSTM with `input_size = 140`, `hidden_size = 32`, and `Linear(32, 12)` has:
  - Layer 0: `4 * (140*32 + 32*32 + 32 + 32) = 22,272`
  - Layer 1: `4 * (32*32 + 32*32 + 32 + 32) = 8,448`
  - Classifier head: `32*12 + 12 = 396`
  - **Total = `31,116` parameters** (exact match; stripping `col 136` before the LSTM would yield `30,988` params).
- Therefore, **`col 136` (`frame_valid_mask`) is fed inside the 140-D input feature vector**, rather than removed prior to the recurrent layers.

### 4.2 How Padding Creates a Misleading Temporal Pattern in `colab_ready_v2`
- Because subtitle OCR samples at `0.5s` (`2 Hz`), `2`-hit subtitles (`0.50s` @ `30fps`) have `16` frames (`14` zero-padded rows at `t = 16..29`, verified `max_abs = 0.000000`), while `>= 1.0s` signs are resampled to `30` valid frames (`0` zero rows):
  - `colab_ready_v2` `X_train` (`85`): **`40 / 85` (`47.1%`) have `16` valid frames + `14` exact-zero rows**, and **`45 / 85` (`52.9%`) have `30` valid frames**.
  - `X_val` (`6`): `1 / 6` padded (`7` frames for `How`), `5 / 6` full (`30` frames).
  - `X_test` (`9`): **`5 / 9` (`55.6%`) padded** (`13f`, `16f`, `16f`, `18f`, `26f`), `4 / 9` full (`30f`).
- **11 of 12 training classes are 100% locked to a single padding regime:**
  - Pure `30f` (`0` padding): `0`, `2`, `Today`, `U`, `Y`
  - Pure `16f` (`14` zero rows): `A`, `A-R`, `ARPITA`, `How`, `Is`, `T`
  - Mixed (`[30, 16]`): `5` only
- `augment_training_sequence` warps only `valid_idx`, so all `5` augmented copies inherit the exact same `16f` or `30f` mask. Pairwise cosine similarity among base training sequences shows `within-16f = 0.551` and `within-30f = 0.575`, dropping to **`0.404` across `16f` vs `30f`**.
- **Why unmasked LSTMs fail:** Passing `[30, 140]` directly into an LSTM and reading the final timestep (`out[:, -1, :]` or `h_n[-1]`) forces the cell to execute **`14` consecutive all-zero updates (`t = 16..29`)** after the gesture ends, turning `col 136` (`1 -> 0` drop) plus hidden-state bias decay into a **duration detector** rather than a handshape recognizer. When Test `T` (`V08_T013`, `30f`) and Test `A-R` (`V12_T018`, `30f`) arrive at full length (`30f`), they fall on the wrong side of the `16f` vs `30f` boundary relative to their `16f` training examples (`V03_T008`, `V04_T004`).

### 4.3 Packed Sequences vs Masked Temporal Pooling
- **Recommended handling once boundaries are cleaned:**
  1. Compute exact valid lengths `lengths = (X[:, :, 136] > 0.5).sum(dim=1)` and **strip `col 136` (`139` input features)** so sequence length is not explicitly leaked as an input feature.
  2. Use **`pack_padded_sequence` + `pad_packed_sequence`** so the LSTM never advances its hidden state over zero-padded frames.
  3. Apply **masked mean/max/attention temporal pooling** over valid timesteps (`mask = X[:, :, 136] > 0.5`), or use the final *valid* hidden state `h_n` returned by packed execution rather than `out[:, -1, :]`.

### 4.4 Is Class Imbalance Still Significant After Grouping Augmented Samples by Source Clip?
- **Yes — imbalance and single-video degeneracy remain severe even after un-multiplying `5×` augmentation:**
  - In `colab_ready_v2` `X_train` (`85` samples = **`17` original source clips**):
    - **`7` classes have only `1` original source clip** (`2, A, A-R, How, Is, T, Y` -> `5` augmented copies of 1 recording).
    - **`5` classes have `2` original source clips** (`0, 5, ARPITA, Today, U` -> `10` augmented copies, creating a exact **`2:1` sample imbalance**).
    - Worse, **`11 / 12` training classes come from ONLY `1` distinct training video** (only `ARPITA` spans `2` training videos `V03, V04`; `0, 5, Today, U` simply take `2` clips from the *same single video*).
  - In `sequences/` (`v1`, `435` train samples = **`145` base source clips** across `118` training classes): **`94 / 118` classes (`79.7%`) have only `1` original source clip**, `22` have `2`, `1` has `3`, and `1` has `4`.

---

## 5. Recommended Next Dataset Preparation Steps (Before Experiment 3)

1. **Quarantine `Insufficient_Landmarks` (`372`), `Instructional_or_Non_Sign` (`84` >=5f / `132` total), and `Incorrect_OCR` / garbled noise:** Do not feed `0.00s` (`1`-frame) tracks, watermark `"Silent"` snippets, or OCR garbage (`2e`, `D1`, `QMAJAAQ`, `AJA Angry`) into sequence exports.
2. **Human Review of the `77` `Likely_Valid_Isolated` Candidates First:** Prioritize verifying these `77` intervals (`dataset/processed/global_annotation_audit.xlsx`, sheet `Likely_Valid_Isolated`) using existing `review_gallery` clips/frames.
3. **Human Recovery / Trimming on `Needs_Human_Review` (`187`) to Solve the `2`-Class Multi-Video Bottleneck:** Currently only **`2` clean isolated labels (`U`, `Y`)** span `>= 2` videos cleanly; the other `61` clean labels (`Angry`, `Sad`, `Happy`, `MONDAY..SUNDAY`, `0..10`, `B..X`, `Water`, `Wait`, `Family`, `Tomorrow`, `Yesterday`, etc.) exist in only `1` video. Manual verification/relabeling of `V16_T020/T025/T026` (if confirmed as `"Happy"`), `V08_T010` (`"S"`), `V05_T012` (`"O"`), and trimming `V15` rapid numbers or `V03`/`V04` alphabet demonstrations can expand multi-video clean classes — **or record/collect `>= 2–3` additional signer/video takes** per target word.
4. **Update Annotation Validation Window Logic:** Stop using `±0.25s` padding during annotation validation if preprocessing slices strictly `[Start Time, End Time]`, so `Frames With Hands` matches `Frames With Hands (Parquet Exact)`.
5. **Mask & Standardize Sequences in Training:** Strip `col 136` from inputs, pass `lengths` to `pack_padded_sequence` + masked temporal pooling, mask out upper-frame cartoon hand illustrations if re-extracting landmarks (`V15`), and evaluate with balanced class sampling (`1`–`N` clean source clips across `>= 2` distinct videos per split).
