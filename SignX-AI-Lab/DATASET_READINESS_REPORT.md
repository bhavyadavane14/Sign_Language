# Sign X — Dataset Readiness Report

**Audit Date:** 2026-12-06  
**Source Corpus:** `17` videos (`V01`–`V17`, `879.83s`, `25,831` frames) by `@silentsigns111`  
**Verified Output Status:** **`NOT READY FOR REAL SUPERVISED TRAINING` (`0` approved records)**

---

## 1. Landmark Completeness & Quality (`V01`–`V17`)
- **Parquet Coverage:** **`17 / 17`** expected videos have complete Parquet files (`25,831` actual rows = `25,831` expected video frames; `0` missing videos, `0` timestamp gaps).
- **Hand Presence:** `23,056 / 25,831` frames (`89.26%`) detect at least one hand (`78.65%` in `V13` to `95.62%` in `V04`).
- **Missing Hand Frames:** `2,775` no-hand frames across transitions, intro slates, and pauses; explicitly tracked via `left_present`, `right_present`, `both_present`, and `frame_valid_mask`.
- **Recommendation on Re-Extraction:** No expensive raw MediaPipe re-extraction is needed across `V01`–`V17`; existing Parquets are schema-valid and reusable directly.

## 2. Annotation Partition Across All `720` Validated Intervals
- `372` (`51.7%`) — `Insufficient_Landmarks` (`344` zero-duration `0.00s` + `28` `<5` hand frames)
- `84` (`11.7%`) — `Instructional_or_Non_Sign`
- `77` (`10.7%`) — `Likely_Valid_Isolated` (`63` normalized candidate labels across `16` videos; zero human-verified!)
- `74` (`10.3%`) — `Multi_Sign_Phrases` (compound cards `"X FOR WORD"`, fingerspelling sweeps, phrases)
- `70` (`9.7%`) — `Incorrect_OCR` (watermark/shirt/digit OCR errors; `364` flagged non-exclusively)
- `39` (`5.4%`) — `Boundary_Mismatch` (`<0.75s` transition fragments & phrase spillover)
- `4` (`0.6%`) — `Needs_Human_Review` (`187` usable borderline clips overall)

## 3. Human Approval, Video-Disjoint Split & Signer Ceilings
- **Approved rows (`approved_annotations_template.csv`):** **`0 / 6`** (`Trim Needed`: 4, `Rejected`: 1, `Pending`: 1).
- **Classes spanning `>= 3` clean source videos:** **`0 / 142`** (`0 / 63` `Likely_Valid_Isolated`).
- **Classes spanning `2` clean source videos:** Only **`u` (`V05`, `V09`)** and **`y` (`V05`, `V11`)** — awaiting human verification & boundary trims (`V05_T026` provisionally rejected).
- **Distinct signers:** **`1` (`@silentsigns111`)** across all 17 videos. Multiple videos from `@silentsigns111` are single-signer takes, not independent signers.
- **Pipeline Dry-Run Check:** `prepare_approved_dataset(dry_run=True)` cleanly blocks tensor generation (`status: "blocked_no_approved_samples"`, `colab_ready_approved/` absent).
