# Sign X — Single-Signer Experimental Dataset Readiness Report (`@silentsigns111`)

**Scope:** Read-only comprehensive audit of all **17 existing raw videos** (`V01`–`V17`, `@silentsigns111`), extracted hand landmark Parquets, validated annotations, audit workbooks, and `human_review_v2` boundary proposals.  
**Verification Status:** **`0 / 720` intervals are human-verified.** All candidate labels below are **machine-detected OCR candidates (unverified)** — zero ISL meanings have been inferred from OCR subtitles, zero rows were auto-approved, and zero existing files were altered.

---

## 1. Corpus Summary (Single Creator Only: `@silentsigns111`)

| Metric | Verified Measurement |
| :--- | :--- |
| **Source Videos / Signers** | **`17` videos** (`video_01.mp4`–`video_17.mp4`) from **`1` single creator (`@silentsigns111`)** |
| **Total Duration / Frames** | `879.83s` (`~14.7 min`), **`25,831` video frames** == **`25,831` Parquet rows (`100%` coverage)** |
| **Overall Hand Detection** | **`23,056 / 25,831` frames (`89.26%`)** (`17,068` left-only, `4,993` both hands, `995` right-only, `2,775` no hands) |
| **Handedness Conflict Frames** | `435` frames across all 17 videos (highest: `V13` = `62`, `V16` = `61`, `V02` = `56`, `V01`/`V04` = `35`) |
| **Resolutions / FPS** | `720x1280` (14 videos), `636x1130` (`V02`), `720x720` (`V05`), `480x854` (`V12`); `30.0 fps` (15), `25.0 fps` (`V05`, `V16`) |
| **Human-Approved Samples** | **`0`** (`validated_annotations.xlsx`: `718` `needs_review`, `2` `verified_no`; `approved_annotations_template.csv`: `0/6` approved) |

### Per-Video Landmark Audit (`V01`–`V17`)
- Highest hand coverage: `V04` (`95.62%`), `V17` (`95.17%`), `V05` (`95.04%`), `V02` (`93.72%`), `V03` (`93.01%`).
- Lowest hand coverage: `V13` (`78.65%`), `V01` (`78.78%`), `V10` (`79.90%`), `V09` (`81.76%`), `V07` (`81.95%`).
- Note on illustration noise: Videos with overlaid hand-shape diagrams (e.g., `V09`, `V15`) can induce phantom second-hand detections from static overlays (`76` right-hand detections in `V15` single-hand number demonstrations).

---

## 2. Annotation, Duplicate, Transition, Instructional & Multi-Sign Triage (`720` Intervals)

From `dataset/processed/global_annotation_audit.xlsx` (`All_720_Intervals`) and `dataset/processed/human_review_v2/`:

| Primary Audit Partition | Count | % of 720 | Findings |
| :--- | ---: | ---: | :--- |
| `Insufficient_Landmarks` | `372` | `51.7%` | `344` zero-duration (`0.00s`, 1 exact Parquet frame) + `28` sparse (`< 5` hand frames) |
| `Instructional_or_Non_Sign` | `84` | `11.7%` | Intro sentences, teaching instructions, and demo notes (`132` non-sign captions overall) |
| `Likely_Valid_Isolated` | `77` | `10.7%` | Cleanest OCR-isolated sign intervals (`63` unique labels, `16` videos; `V10` has `0`) |
| `Multi_Sign_Phrases` | `74` | `10.3%` | Phrases, `"X FOR WORD"` compound pairs, and multi-letter sweeps (`93` with multi-sign flag) |
| `Incorrect_OCR` | `70` | `9.7%` | T-shirt prints, watermarks (`@silentsigns111`), garbled text, and wrong OCR digits (`364` flagged non-exclusively) |
| `Boundary_Mismatch` | `39` | `5.4%` | Short (`< 0.75s`) transitions and phrase spillover (`500` flagged non-exclusively including `0.00s` rows) |
| `Needs_Human_Review` | `4` | `0.6%` | Remaining borderline ambiguous clips (`187` usable borderline intervals overall) |
| **Total** | **`720`** | **`100.0%`** | **`348 / 720` have `>= 5` exact Parquet hand frames; `142` candidate labels in summary CSV** |

*(Additional non-exclusive flags across all 720 intervals: `222` intra-video duplicate labels, `376` subtitle transitions, `451` incomplete sign windows, `30` phrase spillovers, `135` handedness inconsistencies.)*

---

## 3. Top Candidate Classes & Video-Disjoint Split Readiness

Full breakdowns appear in [candidate_class_summary.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/candidate_class_summary.csv) and [video_coverage_matrix.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/video_coverage_matrix.csv).

### Key Result on Train / Validation / Test Eligibility (`>= 3` Distinct Clean Videos)
- **Clean 3-Way (`Train` / `Val` / `Test`) Video-Disjoint Candidates:** **`0 / 142`** (`0 / 63` `Likely_Valid_Isolated` classes span `>= 3` videos).
- **Clean 2-Video Candidates (`Likely_Valid_Isolated`, Pending Human Confirmation):** **Only `2` labels — `u` (`V05`, `V09`) and `y` (`V05`, `V11`)**:
  - **`u` (Machine Candidate):** `4` initial `Likely_Valid_Isolated` rows (`V05_T022`, `V05_T026`, `V09_T006`, `V09_T012`). Raw-video review in `human_review_v2` found `V05_T026` is a multi-letter `Y->O->U` sweep (provisionally **`Rejected`**), `V05_T022` requires trim to `40.85–43.75s`, `V09_T012` requires trim to `10.70–11.40s`, and `V09_T006` (`6.00–7.50s`) is clean. Leaves at most **`2` videos (`V05`, `V09`)**.
  - **`y` (Machine Candidate):** `2` `Likely_Valid_Isolated` rows (`V05_T019` trimmed `32.50–35.00s`, `V11_T008` trimmed `17.15–18.85s`). Leaves **`2` videos (`V05`, `V11`)**.
- **False Multi-Video Appearance Before Filtering:**
  - `a` spans `3` usable videos (`V03, V07, V12`), **but** `V03_T012` (`0.5s`) and `V12_T017` (`0.5s`) are mid-phrase transitions — only `V07_T042` (`2.5s`) is isolated.
  - `0` (`V05`=`O` vs `V15`=`0`), `5` (`V08`=`S` vs `V15`=`5`), `2` (`V16`=`Happy` vs `V15`=`2`), `today` (`V16` intro phrase vs `V13` clean), `happy` (`V04` incomplete/uncertain vs `V16` clean), and `t` (`V03` `0.5s` transition vs `V08` `4.0s`) fail multi-video parity upon inspection.
  - All other **`51`** single-video clean isolated labels (`today` [`V13`], `m`/`n`/`p` [`V17`], `k`/`l` [`V06`], `0..10` [`V15`], `monday..sunday` [`V14`], `family`/`friend`/`help`/`water`/`wait` [`V02`], `angry`/`happy`/`sad`/`scared`/`shocked` [`V16`], etc.) appear in **only `1` source video** each.

---

## 4. Conclusions
1. **Not Ready for Valid Multi-Split Real Training Today:** `0` human-verified signs exist, `0` classes support a clean 3-way video-disjoint `Train/Val/Test` split, and all 17 videos represent a **single signer (`@silentsigns111`)**.
2. **Maximum Evidenced Single-Signer Scope Today (ONLY After Human Confirmation):** At most a tiny **`2`-class (`u` vs `y`) 2-video train/validation sanity pilot** across `V05`, `V09`, and `V11` — see [recommended_experiment_scope.md](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/recommended_experiment_scope.md).
