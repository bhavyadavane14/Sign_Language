# Sign X — Compact Google Colab Experimental Dataset Report

## 1. Phase 1 Audit of Original Dataset (`dataset/processed/sequences/`)
- **Existing shapes:** `X_train=[435, 30, 140]`, `X_val=[37, 30, 140]`, `X_test=[36, 30, 140]` (`all_finite=True`, `video_leakage=False`).
- **Why the original split is unsuitable for multi-class training:** Out of `163` unverified OCR classes, `25/33` validation classes and `20/25` test classes are **unseen in training**, and only **`1`** class (`['a']`) spans all three splits.
- **Label verification status:** None of the 163 classes are human-verified ISL signs; labels are OCR candidates.

## 2. Phase 2 Compact Multi-Video Experimental Dataset (`colab_ready_v2/`)
- **Normalization:** Full 3D wrist-to-middle-MCP palm scale (`min_palm_scale=0.02`); wrist-relative origin indices `10:13` and `73:76` pinned to `0.0` (including after train augmentation).
- **Eligibility criteria:** `individual_sign` or `multi_sign_phrase`, `>= 5` frames with hands, `>= 2` detected samples, finite valid sequence, non-empty exact-case `Candidate Label`, and `>= 2` distinct source videos (`You` and `YOU` kept separate).
- **Selected classes:** **`12`** exact-case OCR candidate labels across **`12`** source videos.
- **Base sequences:** `32` (`Train=17`, `Val=6`, `Test=9`).
- **Exported tensors:** `X_train=[85, 30, 140]` (with 4x train-only augmentation), `X_val=[6, 30, 140]` (unaugmented), `X_test=[9, 30, 140]` (unaugmented).
- **Video-level splits (zero video leakage, 0 unseen val/test classes):**
  - `Train`: `['V03', 'V04', 'V09', 'V10', 'V11', 'V13', 'V15']`
  - `Val`: `['V05', 'V07']`
  - `Test`: `['V08', 'V12', 'V16']`

## 3. Class Distribution Per Split

| Idx | Candidate Label | Train (Base) | Train (w/ Aug) | Val | Test | Videos | Source Videos | AI Visual Review Flags |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 0 | `0` | 2 | 10 | 1 | 0 | 2 | V05, V15 |  |
| 1 | `2` | 1 | 5 | 0 | 3 | 2 | V15, V16 | Possible fingerspelling |
| 2 | `5` | 2 | 10 | 0 | 1 | 2 | V08, V15 | Possible fingerspelling |
| 3 | `A` | 1 | 5 | 1 | 1 | 3 | V03, V07, V12 | Possible fingerspelling |
| 4 | `A-R` | 1 | 5 | 0 | 1 | 2 | V04, V12 | Possible fingerspelling |
| 5 | `ARPITA` | 2 | 10 | 0 | 0 | 2 | V03, V04 | Possible isolated sign |
| 6 | `How` | 1 | 5 | 1 | 0 | 2 | V05, V10 | Possible unrelated subtitle/OCR error |
| 7 | `Is` | 1 | 5 | 0 | 1 | 2 | V03, V12 | Possible isolated sign, Possible unrelated subtitle/OCR error |
| 8 | `T` | 1 | 5 | 0 | 1 | 2 | V03, V08 | Possible fingerspelling |
| 9 | `Today` | 2 | 10 | 0 | 1 | 2 | V13, V16 | Possible isolated sign |
| 10 | `U` | 2 | 10 | 2 | 0 | 2 | V05, V09 | Possible fingerspelling |
| 11 | `Y` | 1 | 5 | 1 | 0 | 2 | V05, V11 | Possible fingerspelling |

## 4. Excluded Intervals & Reasons (From 720 Total Validated Intervals)

- `excluded_category:uncertain`: `320` intervals
- `single_video_only (1 < 2 distinct videos)`: `186` intervals
- `excluded_category:introductory_sentence`: `70` intervals
- `fewer_than_2_detected_samples`: `44` intervals
- `excluded_category:explanatory_instruction`: `37` intervals
- `excluded_category:demonstration_note`: `25` intervals
- `fewer_than_5_hand_frames`: `5` intervals
- `empty_candidate_label`: `1` intervals

## 5. Honest Assessment & Limitations
- **Proof-of-Concept Readiness Only:** This 12-class, 32-base-sample dataset is **ready only for a small experimental / pipeline-sanity training run** in Colab, **NOT** for a production or publishable multi-class ISL model.
- **Two-Video Ceiling:** 11 of the 12 classes appear in only `2` source videos (`A` appears in `3`), so under strict video-level splitting a 2-video class can appear in `Train + Val` OR `Train + Test`, never all three splits simultaneously.
- **Unverified OCR Labels & Noise:** Labels `How` and `Is` (and single clips of `A`, `2`, `5`) were flagged in `priority1_ai_review` as possible intro/connector fragments or t-shirt OCR noise.
- **Single-Creator Dataset:** All videos come from `@silentsigns111`; signer-independent generalization cannot be claimed.
