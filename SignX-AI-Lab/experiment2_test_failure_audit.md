# Sign X — Experiment 2 Test Failure Audit (`colab_ready_v2`)

**Status:** Read-only diagnostic audit (no labels, splits, tensors, or models modified; no labels auto-approved).  
**Evaluated Dataset:** `dataset/processed/colab_ready_v2/` (`12` exact-case OCR candidate classes, `12` videos, `32` base intervals: `17` train base / `85` train with 4× train-only augmentation, `6` val, `9` test).  
**Observed Experiment 2 Context:** 2-layer LSTM (`32` hidden units, `31,116` params), best epoch `37`: Train ~96%, Val `5/6` (`83.3%`), Test `0/9` (`0%`).

---

## Executive Summary

The `0/9` test failure is **not** caused by preprocessing leakage, split leakage, or an unfixed scaling bug (`X_train` min/max `-2.62 / 2.47`, `X_val` `-2.03 / 1.00`, `X_test` `-3.32 / 2.44`; video splits are strictly disjoint). Instead, visual inspection of the `priority1_ai_review` contact sheets and feature-level nearest-neighbor diagnostics establish four compounding data causes:

1. **4 of 9 test samples have outright wrong OCR labels:** All three test `"2"` sequences (`V16_T020`, `V16_T025`, `V16_T026`) visually show the two-handed chest sign **`"Happy"`** (with `"Repeat With Me"`), not `"2"`; and `V08_T010` labelled `"5"` visually shows fingerspelling **`"S"` / `"S FOR"`** (OCR misread `"S"` as `"5"`).
2. **Severe boundary, duration, and handedness mismatches on the remaining 5/9 test samples:** Short `0.5s` (`16`-frame) test intervals (`V12_T014` `Is`, `V12_T017` `A`) catch subtitle transitions and share little temporal/spatial alignment with their same-label training clips (`cos = 0.503` and `0.333`), while `V12_T018` (`A-R`, `3.0s`) spans `"A-R-P-I-T-"` (`5` letters) vs `V04_T004` (`0.5s`, `16` valid frames), and `V16_T008` (`Today`, `1.0s`) is an introductory sentence fragment (`"Here Today I Will Teach"`, `both_present = 0` valid frames) vs two-handed isolated `"Today"` in training (`both_present = 46/60` valid frames).
3. **2:1 class imbalance creating three structural attractors (`"Today"`, `"U"`, `"ARPITA"`):** Five classes (`0`, `5`, `ARPITA`, `Today`, `U`) have `2` base (`10` augmented) samples each (`58.8%` of `X_train`), whereas the other seven (`2`, `A`, `A-R`, `How`, `Is`, `T`, `Y`) have only `1` base recording repeated `5` times. `"Today"`, `"U"`, and `"ARPITA"` are the `10`-sample majority attractors for the three dominant tensor regimes: two-handed `30`-frame clips (`"Today"`), single-hand `30`-frame clips (`"U"`), and single-hand `16`-frame padded clips (`"ARPITA"`).
4. **Why Val scored `5/6` while Test scored `0/9`:** `5/6` validation samples (`How`, `0`, `Y`, `U`, `U`) match their own training class as Top-1 nearest neighbor (`cos = 0.523–0.973`), whereas **`0/9` test samples** have their assigned label as Top-1 nearest training neighbor.

---

## 1 & 2. All Nine Test Sequences (`dataset_metadata.csv`, `split_manifest.csv`, `review_gallery_index.xlsx`)

| Test Idx | Sample ID | Candidate Label | Video (Res / FPS) | Track | Start–End (Dur) | Original Category | OCR Conf | Frames w/ Hands | Samples Detected | Review Clip & Frames Exist |
|---:|:---|:---|:---|---:|---:|:---|---:|---:|---:|:---|
| `0` | `V08_T010` | `5` | `V08` (`720x1280`, `30.0fps`) | `10` | `21.5–26.0s` (`4.5s`) | `individual_sign` | `0.858` | `136` | `6` | Yes (`5__ac3478/V08_T010_clip.mp4`, `V08_T010_frames.jpg`) |
| `1` | `V08_T013` | `T` | `V08` (`720x1280`, `30.0fps`) | `13` | `33.0–37.0s` (`4.0s`) | `individual_sign` | `0.903` | `121` | `5` | Yes (`t__c2c53d/V08_T013_clip.mp4`, `V08_T013_frames.jpg`) |
| `2` | `V12_T014` | `Is` | `V12` (`480x854`, `30.0fps`) | `14` | `10.5–11.0s` (`0.5s`) | `individual_sign` | `0.999` | `16` | `2` | Yes (`is__079bc3/V12_T014_clip.mp4`, `V12_T014_frames.jpg`) |
| `3` | `V12_T017` | `A` | `V12` (`480x854`, `30.0fps`) | `17` | `16.5–17.0s` (`0.5s`) | `individual_sign` | `1.000` | `16` | `2` | Yes (`a__6dcd4c/V12_T017_clip.mp4`, `V12_T017_frames.jpg`) |
| `4` | `V12_T018` | `A-R` | `V12` (`480x854`, `30.0fps`) | `18` | `17.5–20.5s` (`3.0s`) | `individual_sign` | `0.842` | `91` | `7` | Yes (`a-r__4c36eb/V12_T018_clip.mp4`, `V12_T018_frames.jpg`) |
| `5` | `V16_T008` | `Today` | `V16` (`720x1280`, `25.0fps`) | `8` | `3.0–4.0s` (`1.0s`) | `individual_sign` | `1.000` | `23` | `3` | Yes (`today__24345a/V16_T008_clip.mp4`, `V16_T008_frames.jpg`) |
| `6` | `V16_T020` | `2` | `V16` (`720x1280`, `25.0fps`) | `20` | `12.96–13.44s` (`0.48s`) | `individual_sign` | `0.783` | `13` | `3` | Yes (`2__da4b92/V16_T020_clip.mp4`, `V16_T020_frames.jpg`) |
| `7` | `V16_T025` | `2` | `V16` (`720x1280`, `25.0fps`) | `25` | `16.32–17.0s` (`0.68s`) | `individual_sign` | `0.825` | `18` | `3` | Yes (`2__da4b92/V16_T025_clip.mp4`, `V16_T025_frames.jpg`) |
| `8` | `V16_T026` | `2` | `V16` (`720x1280`, `25.0fps`) | `26` | `18.24–20.16s` (`1.92s`) | `individual_sign` | `0.826` | `49` | `4` | Yes (`2__da4b92/V16_T026_clip.mp4`, `V16_T026_frames.jpg`) |

---

## 3. Gesture Boundary Reliability of Test Intervals

None of the nine test intervals form clean, isolated, reliably bounded single-sign examples:

- **Ultra-short transition windows (`0.48–0.68s`, `13–18` frames):** `V12_T014` (`Is`), `V12_T017` (`A`), `V16_T020` (`2`), and `V16_T025` (`2`) contain only `13–18` valid frames (padded with `12–17` zero rows in `X_test`) and capture rapid mid-phrase transitions (`"Name -> Is -> My Name Is"`, `"My Name Is -> A- -> A-R-"`).
- **Multi-letter over-extension:** `V12_T018` (`A-R`, `3.0s`) extends across five sequential letters (`"A-" -> "A-R-" -> "A-R-P-" -> "A-R-P-I-" -> "A-R-P-I-T-"`), rather than a single `"A-R"` segment.
- **Phrase-fragment spillover:** `V16_T008` (`Today`, `1.0s`) spans `"Here" -> "Today" -> "Today I" -> "Today I Will Teach"`, capturing mostly the one-handed self-point (`"I"`) rather than a held two-handed `"Today"` stroke.
- **Word-illustration spillover / OCR noise:** `V08_T010` (`5`, `4.5s`) and `V08_T013` (`T`, `4.0s`) span `"S FOR"` / `"T FOR"` word transitions; `V16_T020`, `V16_T025`, and `V16_T026` (`2`) sit inside `"Happy"` / `"Repeat With Me"` demonstrations caused by OCR noise.

---

## 4. Feature & Label Comparison Across Splits (`Train`, `Val`, `Test`)

### 4.1 Global Tensor & Feature-Group Distributions

| Split / Group | Shape | Min | Max | Mean | Std | Valid Ratio | Left Ratio | Right Ratio | Both Ratio |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `train_all` | `(85, 30, 140)` | `-2.623` | `2.471` | `-0.1814` | `0.4972` | `0.780` | `0.755` | `0.174` | `0.149` |
| `train_base` | `(17, 30, 140)` | `-2.546` | `2.349` | `-0.1804` | `0.4949` | `0.780` | `0.755` | `0.173` | `0.147` |
| `train_aug` | `(68, 30, 140)` | `-2.623` | `2.471` | `-0.1816` | `0.4977` | `0.780` | `0.755` | `0.174` | `0.149` |
| `val` | `(6, 30, 140)` | `-2.026` | `1.000` | `-0.1673` | `0.4003` | `0.872` | `0.872` | `0.033` | `0.033` |
| `test` | `(9, 30, 140)` | `-3.324` | `2.438` | `-0.1131` | `0.5277` | `0.774` | `0.748` | `0.241` | `0.226` |

Feature-group ranges across `TrainBase`, `Val`, and `Test` are finite and well-scaled after the 3D palm-scale fix:
- `wrist (0:6)`: `TrainBase [-0.00, 0.84]` (`std=0.298`), `Val [-0.00, 0.86]` (`std=0.311`), `Test [-0.00, 0.94]` (`std=0.309`).
- `interhand (6:10)`: `TrainBase [-0.60, 0.60]` (`std=0.116`), `Val [-0.35, 0.35]` (`std=0.031`), `Test [-0.51, 0.51]` (`std=0.145`).
- `L_palm (10:73)`: `TrainBase [-2.14, 2.35]` (`std=0.543`), `Val [-2.03, 0.82]` (`std=0.448`), `Test [-2.48, 2.04]` (`std=0.523`).
- `R_palm (73:136)`: `TrainBase [-2.55, 2.29]` (`std=0.344`), `Val [-1.51, 0.47]` (`std=0.102`), `Test [-3.32, 2.44]` (`std=0.435`).
- Note the structural shift: `Val` is `96.7%` left-hand-only (`right_ratio = 0.033`, `both_ratio = 0.033`), whereas `Test` has nearly `7×` more two-handed frames (`right_ratio = 0.241`, `both_ratio = 0.226`), mostly from the three mislabelled `V16` `"2"` (`Happy`) clips.

### 4.2 Test Sequences vs Same-Label Training Sequences & Nearest Base-Train Neighbors

| Test Sequence (Label) | Valid / L / R / Both Frames | Mean `lw_xy` / `rw_xy` | Same-Label Train Sequence(s) (`valid/L/R/B`, `lw_xy`, `L2`, `Cos`) | Top-1 Nearest Base Train Neighbor (`Cos`, `L2`) |
|:---|:---|:---|:---|:---|
| `V08_T010` (`5`) | `30 / 30 / 0 / 0` | `[0.843, 0.512]` / `nan` | `V15_T045` (`30/30/1/1`, `[0.702,0.630]`, `L2=23.98`, `cos=0.836`); `V15_T098` (`16/16/14/14`, `[0.703,0.603]`, `L2=35.40`, `cos=0.504`) | **`U`** (`V09_T006`, `cos=0.908`, `L2=14.47`) |
| `V08_T013` (`T`) | `30 / 30 / 0 / 0` | `[0.835, 0.541]` / `nan` | `V03_T008` (`16/16/0/0`, `[0.733,0.558]`, `L2=28.40`, `cos=0.454`) | **`U`** (`V09_T006`, `cos=0.900`, `L2=14.97`) |
| `V12_T014` (`Is`) | `16 / 16 / 0 / 0` | `[0.823, 0.527]` / `nan` | `V03_T003` (`16/16/0/0`, `[0.606,0.478]`, `L2=22.82`, `cos=0.503`) | **`A-R`** (`V04_T004`, `cos=0.905`, `L2=12.06`); **`ARPITA`** (`cos=0.857`) |
| `V12_T017` (`A`) | `16 / 16 / 0 / 0` | `[0.764, 0.518]` / `nan` | `V03_T012` (`16/16/0/0`, `[0.827,0.503]`, `L2=25.76`, `cos=0.333`) | **`ARPITA`** (`V04_T008`, `cos=0.983`, `L2=5.86`; `V03_T009`, `cos=0.972`) |
| `V12_T018` (`A-R`) | `30 / 30 / 0 / 0` | `[0.844, 0.533]` / `nan` | `V04_T004` (`16/16/0/0`, `[0.799,0.579]`, `L2=30.41`, `cos=0.532`) | **`0`** (`V15_T018`, `cos=0.740`, `L2=25.26`); **`U`** (`cos=0.713`) |
| `V16_T008` (`Today`) | `26 / 19 / 4 / 0` | `[0.788, 0.575]` / `[0.548, 0.650]` | `V13_T010` (`30/30/30/30`, `L2=50.13`, `cos=0.275`); `V13_T012` (`30/17/29/16`, `L2=55.60`, `cos=0.203`) | **`0`** (`V15_T018`, `cos=0.559`, `L2=32.07`); **`U`** (`cos=0.374`) |
| `V16_T020` (`2`) | `13 / 13 / 13 / 13` | `[0.784, 0.555]` / `[0.340, 0.658]` | `V15_T030` (`30/30/0/0`, `[0.704,0.645]`, `L2=49.40`, `cos=0.042`) | **`5`** (`V15_T098`, `cos=0.509`, `L2=38.07`); **`Today`** (`cos=0.246`) |
| `V16_T025` (`2`) | `18 / 18 / 18 / 18` | `[0.750, 0.550]` / `[0.329, 0.640]` | `V15_T030` (`30/30/0/0`, `[0.704,0.645]`, `L2=52.82`, `cos=0.048`) | **`5`** (`V15_T098`, `cos=0.504`, `L2=40.66`); **`Today`** (`cos=0.260`) |
| `V16_T026` (`2`) | `30 / 30 / 30 / 30` | `[0.748, 0.544]` / `[0.338, 0.640]` | `V15_T030` (`30/30/0/0`, `[0.704,0.645]`, `L2=62.22`, `cos=0.092`) | **`0`** (`V15_T084`, `cos=0.580`, `L2=45.08`); **`Today`** (`V13_T010`, `cos=0.420`) |

By contrast, in **Validation**:
- `VAL[0] V05_T007 (How)` -> Top-1 `How` (`cos=0.523`, `L2=22.58`)
- `VAL[1] V05_T012 (0)` -> Top-1 `0` (`cos=0.973`, `L2=9.01`)
- `VAL[2] V05_T019 (Y)` -> Top-1 `Y` (`cos=0.938`, `L2=11.30`)
- `VAL[3] V05_T022 (U)` -> Top-1 `U` (`cos=0.957`, `L2=10.08`)
- `VAL[4] V05_T026 (U)` -> Top-1 `U` (`cos=0.934`, `L2=12.43`)
- `VAL[5] V07_T042 (A)` -> Top-1 `Y` (`cos=0.942`, `L2=11.13`, because `V07_T042` is `30f` while Train `A` `V03_T012` is `16f`)

That explains `Val = 5/6 (83.3%)` vs `Test = 0/9 (0.0%)`: validation classes (`0`, `U`, `Y`, `How`) share clean, duration-matched recordings with training, whereas **every** test clip has either a wrong label, a wrong hand-count, or a duration/padding mismatch.

---

## 5. Why All Three Test `"2"` Sequences Are Misclassified as `"Today"`

1. **Wrong Ground-Truth Label (OCR Noise in `V16`):** Contact sheets for `V16_T020`, `V16_T025`, and `V16_T026` show the signer performing the **two-handed `"Happy"`** sign (both hands on chest, plus `"Repeat With Me"` in `V16_T025`), NOT the number `"2"`. Meanwhile, Train `"2"` (`V15_T030`) shows the actual **single-hand `"2"`** (`1 -> 2 -> 2 -> 3`, `l_f=30, r_f=0, b_f=0`).
2. **Orthogonal Feature Vectors (`cos = 0.042–0.092`):** Because Train `"2"` (`V15_T030`) has `right_present = 0`, `both_present = 0`, `interhand(6:10) = 0`, and `R_palm(73:136) = 0` on every frame, while Test `"2"` has `both_present = 1` on `100%` of valid frames (`13/13`, `18/18`, `30/30`), their feature similarity is near zero (`L2 = 49.40–62.22`).
3. **`"Today"` Is the Dominant Two-Handed Attractor in `X_train`:** Out of `17` base training clips across `12` classes, only `4` clips have substantial right-hand / two-handed activity:
   - `Today` (`V13_T010`: `30f`, `b_f=30`; `V13_T012`: `30f`, `r_f=29, b_f=16`) — **`10` training samples** (`2` base × `5`), **`46/60` valid frames two-handed**, both chest-level two-handed signs.
   - `5` (`V15_T098`: `16f`, `b_f=14`, whereas `V15_T045`: `30f`, `b_f=1`) — inconsistent (`1` of `2` clips).
   - `How` (`V10_T007`: `16f`, `b_f=14`) — minority tier (`5` training samples).
   Consequently, the LSTM learns a strong shortcut mapping active two-handed landmarks (`73:136 != 0`, `6:10 != 0`, `mask[138:140] = 1`) to `"Today"`, causing all three mislabelled `"2"` (`"Happy"`) clips to collapse onto `"Today"`.

---

## 6. Root Causes of Repeated Predictions (`"Today"`, `"U"`, `"ARPITA"`)

| Candidate Factor | Assessment | Evidence |
|:---|:---|:---|
| **1. Annotation Quality (Primary)** | **Critical** | `4/9` test labels are factually wrong (`2`×3 = `"Happy"`, `5` = `"S"`); `5/9` (`T`, `Is`, `A`, `A-R`, `Today`) suffer boundary/phrase/multi-letter mismatches vs training clips. |
| **2. Class Imbalance (Primary)** | **Critical** | `5` classes (`0`, `5`, `ARPITA`, `Today`, `U`) have `10` samples each (`50/85 = 58.8%` of `X_train`); `7` classes (`2`, `A`, `A-R`, `How`, `Is`, `T`, `Y`) have only `5` samples from **1 single clip** memorized `5×`. `"Today"`, `"U"`, and `"ARPITA"` represent the three `10`-sample regime winners: two-handed `30f` (`"Today"`), single-hand `30f` (`"U"`), and single-hand `16f`-padded (`"ARPITA"`). |
| **3. Signer Movement & Padding Length (High)** | **Strong** | Unmasked zero-padding after frame `16` creates two separated manifolds (`16f` vs `30f`). Thus `V12_T017` (`A`, `16f`) sits at `cos=0.983` to `ARPITA` (`16f`) vs `cos=0.333` to `A` (`16f`, different transition) and `V12_T014` (`Is`, `16f`, wrist `[0.823, 0.527]`) sits at `cos=0.857` to `ARPITA` (`16f`) vs `cos=0.503` to Train `Is` (`[0.606, 0.478]`). Meanwhile `30f` single-hand clips (`V08_T010` `5`, `V08_T013` `T`, `V12_T018` `A-R`) match `U` (`cos=0.713–0.908`). |
| **4. Camera Orientation / Resolution / FPS (Secondary)** | **Minor / Consistent Orientation** | All `12` videos come from `@silentsigns111` with consistent front-facing handedness (`horizontal_flip_applied=false`, signer left hand at `lw_x ≈ 0.61–0.84`), so there is no left/right camera flip bug. Resolution (`720x1280`, `480x854`, `720x720`) and FPS (`25` vs `30fps` in `V16` / `V05`) slightly shift valid frame counts (`23f` -> `26` padded vs `30` at `30fps`) but are minor compared to label and duration errors. |

---

## 7. Split Separation & Preprocessing Leakage Check

- **Video-Level Separation:** Strictly disjoint (`0` overlap):
  - `Train`: `V03, V04, V09, V10, V11, V13, V15`
  - `Val`: `V05, V07`
  - `Test`: `V08, V12, V16`
- **No Preprocessing Leakage:** `preprocessing_config.json` confirms per-sequence, per-frame 3D wrist-to-middle-MCP normalization (`palm_scale_mode="3d"`, `min_palm_scale=0.02`, `wrist_relative_origin_pinned_zero=true`) with no cross-split fit scaler and `4×` augmentation restricted to `train_only` (`horizontal_flip_applied=false`).

---

## 8. Visual Verification Summary (Contact Sheets & Gallery Clips)

*(Visual check only; no candidate labels were auto-approved.)*

| Sample ID (Split) | Dataset Label | Visually Observed Content in `priority1_ai_review/contact_sheets/` | Matches Label? |
|:---|:---|:---|:---|
| `V08_T010` (Test) | `5` | Signer demonstrates letter **`"S"` / `"S FOR"`** (closed fist) — OCR misread `"S"` as `"5"`. | **No (Wrong OCR label)** |
| `V15_T045`, `V15_T098` (Train) | `5` | Signer counts `4 -> 5 -> 6` (open five-finger palm `'5'`). | Partial (`4->5->6` window) |
| `V08_T013` (Test) | `T` | Held fingerspelling **`"T"` / `"T FOR"`** (`4.0s`, right after `"S FOR SUN"`). | **Yes (with context spillover)** |
| `V03_T008` (Train) | `T` | Mid-word fingerspelling transition `"I-" -> "T-" -> "ARPITA"` (`0.5s`). | Partial (`0.5s` snippet) |
| `V12_T014` (Test) | `Is` | Rapid transition `"Name" -> "Is" -> "My Name Is"` (`0.5s`). | Partial (`0.5s` transition) |
| `V03_T003` (Train) | `Is` | `"My" -> "Name" -> "is" -> "A-"` (`0.5s`, chin/mouth sign). | Partial (`0.5s` snippet) |
| `V12_T017` (Test) | `A` | Transition `"My Name Is" -> "A-" -> "A-R-"` (`0.5s`). | Partial (`0.5s` transition) |
| `V03_T012` (Train), `V07_T042` (Val) | `A` | `V03_T012`: `"Now let's learn something" -> "A" -> "FOR"`; `V07_T042`: held `"A"` (`2.5s`) -> `"Date"`. | Partial / Yes (`V07_T042`) |
| `V12_T018` (Test) | `A-R` | Full 5-letter fingerspelling `"A-" -> "A-R-" -> "A-R-P-" -> "A-R-P-I-" -> "A-R-P-I-T-"` (`3.0s`). | **No (5-letter sequence, not `"A-R"`)** |
| `V04_T004` (Train) | `A-R` | Fingerspelling snippet `"A-" -> "A-R-" -> "A-R-P-"` (`0.5s`). | Partial (`0.5s` snippet) |
| `V16_T008` (Test) | `Today` | Intro phrase `"Here" -> "Today" -> "Today I" -> "Today I Will Teach"` (`1.0s`). | **No (phrase spillover, mostly `"I"`)** |
| `V13_T010`, `V13_T012` (Train) | `Today` | Isolated two-handed Y-handshape `"Today"` (`3.0–3.5s`, before `"Repeat With Me"` / `"Tomorrow"`). | **Yes** |
| `V16_T020`, `V16_T025`, `V16_T026` (Test) | `2` | Signer performs two-handed **`"Happy"`** (and `"Repeat With Me"` in `V16_T025`) with cat sticker / shirt text overlay. | **No (OCR noise `"2"` on `"Happy"`)** |
| `V15_T030` (Train) | `2` | Single-hand number counting `1 -> 2 -> 2 -> 3` (`1.5s`). | Partial (`1->2->3` window) |
| `V09_T006` (Train) | `U` | Single-hand held fingerspelling `"U"` -> `"U For"` (`1.5s`). | **Yes** |
| `V03_T009`, `V04_T008` (Train) | `ARPITA` | Final `"T-" -> "ARPITA" -> intro caption` (`0.5s`). | Partial (`0.5s` end of name) |

---

## 9. Recommended Next Actions (Before Experiment 3)

1. **Complete manual label/boundary triage in `priority_1_human_review.xlsx`:** Reject or relabel `V16_T020 / T025 / T026` (do not train/test them as `"2"`), reject/relabel `V08_T010` (`"S"`, not `"5"`), trim or exclude `0.5s` transition snippets (`V12_T014`, `V12_T017`, `V16_T008`, `V12_T018`), and exclude OCR-name artifacts like `ARPITA` and `A-R`.
2. **Use masking / fixed-rate temporal resampling only after fixing boundaries:** Avoid mixing `16`-frame padded sequences with `30`-frame held signs unless the sequence model masks zero-padded timesteps (`Masking(mask_value=0.0)` / `pack_padded_sequence`).
3. **Collect or curate balanced multi-video isolated classes:** Ensure every class in a benchmark split has clean, human-verified gesture boundaries and `>= 2` distinct videos per split (avoid `1`-base-sample memorized classes vs `2`-base-sample majority classes).
