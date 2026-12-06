# Sign X — Final Dataset Validation Report & Collection Plan

**Date:** 2026-12-06  
**Pipeline Checked:** `scripts/prepare_approved_dataset.py` (Dry-Run Mode + Gate Verification)  
**Primary Inputs Checked:**
- `dataset/processed/human_review_v2/approved_annotations_template.csv`
- `dataset/processed/human_review_v2/signx_u_y_review_summary_v2.xlsx`
- `dataset/processed/human_review_v2/proposed_u_y_boundary_corrections.csv`
- `dataset/processed/global_annotation_audit.xlsx` (`Likely_Valid_Isolated` sheet)

---

## 1. Strict Approval Gate & Dry-Run Results

Command executed:
```powershell
python scripts/prepare_approved_dataset.py --approved-file dataset/processed/human_review_v2/approved_annotations_template.csv --dry-run
```
Verified output:
- `status`: **`blocked_no_approved_samples`**
- `total_input_rows`: `6`
- `approved_count`: **`0`**
- `excluded_count`: **`6`**
- **Tensors written to `dataset/processed/colab_ready_approved/`:** **None** (gate refused tensor generation because zero rows satisfy all 5 approval criteria: `Approval status == Approved`, `Gesture visually confirmed? == Yes`, `Correct ISL meaning? == Yes`, non-empty `Final verified label`, and explicit boundary confirmation).

---

## 2. Status of All Six U/Y Candidates (Proposed Boundaries Preserved Separately)

| Sample ID | Candidate (Unverified) | Video ID | Original Window (Preserved) | Proposed Window | Proposed Boundary Action | Current Gate Decision | Exact Blocking Reasons |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- | :--- |
| `V05_T022` | `U` | `V05` | `39.36–44.00s` | `40.85–43.75s` | `Trim Needed` | **Excluded** | `Approval status=Trim Needed`, `Gesture visually confirmed?=Uncertain`, `Correct ISL meaning?=Pending human confirmation`, blank `Final verified label`, unconfirmed boundary choice |
| `V05_T026` | `U` | `V05` | `49.44–52.80s` | *(Reject)* | `Rejected` | **Excluded** | `Approval status=Rejected`, `Gesture visually confirmed?=No` (`Y->O->U` sequence), `Correct ISL meaning?=Pending human confirmation`, blank `Final verified label` |
| `V09_T006` | `U` | `V09` | `6.00–7.50s` | `6.00–7.50s` | `Keep Original` | **Excluded** | `Approval status=Pending`, `Gesture visually confirmed?=Pending human confirmation`, `Correct ISL meaning?=Pending human confirmation`, blank `Final verified label` |
| `V09_T012` | `U` | `V09` | `10.50–11.50s` | `10.70–11.40s` | `Trim Needed` | **Excluded** | `Approval status=Trim Needed`, `Gesture visually confirmed?=Pending human confirmation`, `Correct ISL meaning?=Pending human confirmation`, blank `Final verified label`, unconfirmed boundary choice |
| `V05_T019` | `Y` | `V05` | `32.00–35.00s` | `32.50–35.00s` | `Trim Needed` | **Excluded** | `Approval status=Trim Needed`, `Gesture visually confirmed?=Pending human confirmation`, `Correct ISL meaning?=Pending human confirmation`, blank `Final verified label`, unconfirmed boundary choice |
| `V11_T008` | `Y` | `V11` | `16.50–19.00s` | `17.15–18.85s` | `Trim Needed` | **Excluded** | `Approval status=Trim Needed`, `Gesture visually confirmed?=Pending human confirmation`, `Correct ISL meaning?=Pending human confirmation`, blank `Final verified label`, unconfirmed boundary choice |

---

## 3. Why the Current Dataset Cannot Support Valid Evaluation

1. **Zero Human Verification:** `0/720` total intervals (`0/77` `Likely_Valid_Isolated`, `0/6` `U`/`Y`) have human-confirmed ISL meanings or approved final labels.
2. **Video-Count Bottleneck Across All 63 Candidate Signs:**
   Audit of `dataset/processed/global_annotation_audit.xlsx` (`Likely_Valid_Isolated`, `77` intervals across `63` normalized candidate labels):
   - **`0` classes** appear in **`>= 3` distinct source videos** (required minimum for a leakage-free `Train / Val / Test` split per class).
   - **`2` classes (`U`, `Y`)** appear in **`2` distinct source videos** (`U`: `V05, V09` [4 raw intervals -> max 3 after rejecting `V05_T026`]; `Y`: `V05, V11` [2 raw intervals]).
   - **`61` classes** appear in **only `1` source video** (e.g., `0`, `1..10`, `A..X` excluding `U/Y`, `Can`, `Today`, `Shocked`, `Water`, `Wait`, etc.) — making cross-video validation impossible.
3. **Single-Signer Corpus:** All `17` existing videos (`V01`–`V17`) are performed by `@silentsigns111`. Models trained only on these videos cannot support signer-independent generalization claims.
4. **Consequence for Training:** Only synthetic unit/pipeline tests can run locally today; real model training MUST remain paused until human approval and multi-video/multi-signer recordings are added.

---

## 4. Exact Data Collection & Approval Plan

### 4.1 Priority 1 Target Signs (Immediate Expansion of Existing Multi-Video & High-Value Candidates)

| Sign Group | Current Source Videos (Unverified) | Clean Intervals After Audit | Minimum Additional Recordings Needed | Target Total Distinct Videos per Sign | Target Signers Needed |
| :--- | :---: | :---: | :--- | :---: | :--- |
| **`U` (Isolated)** | `2` (`V05`, `V09`) | `3` (after rejecting `V05_T026`) | **+2 to +4 new recordings** across `>= 2` new videos/signers (putting `U` into `>= 4` videos across `Train/Val/Test`) | `>= 4` (`>= 2` Train, `1` Val, `1` Test) | `@silentsigns111` + **at least 2 new signers** |
| **`Y` (Isolated)** | `2` (`V05`, `V11`) | `2` (`V05_T019`, `V11_T008` trimmed) | **+3 to +4 new recordings** across `>= 2` new videos/signers | `>= 4` (`>= 2` Train, `1` Val, `1` Test) | `@silentsigns111` + **at least 2 new signers** |
| **Single-Video Isolated Words** (`Today`, `Water`, `Wait`, `Happy`*, `Family`, `Hello`, `Thank You`, `Help`, etc.) | `1` each (`V13`, `V16`, etc.) | `1–2` each | **+3+ new videos per word** recorded cleanly with `>= 1.5s` held gesture and `0.5s` neutral start/end buffer | `>= 4` per class | **>= 3 distinct signers** (`Signer A`, `Signer B`, `Signer C`) |
| **Single-Video Digits/Letters** (`0–10`, `A–Z`) | `1` each (`V03, V04, V06, V07, V09, V15, V17`) | `1–2` each | **+3 new videos per digit/letter** recorded isolated without rapid `"X FOR WORD"` spillover or cartoon hand overlays (`V15` issue) | `>= 4` per class | **>= 3 distinct signers** |

*\*Note: Three `V16` clips (`V16_T020`, `V16_T025`, `V16_T026`) were mislabeled `"2"` by OCR but visually depict two-handed `"Happy"` — verify and recover during human review of `signx_human_verification_batch.xlsx`.*

### 4.2 Recording Protocol for Additional Signers
- **Signers Required:** Recruit **at least 3–5 distinct signers** (varying hand sizes, skin tones, left/right camera lighting, clothing without chest text/graphics, and clean plain backgrounds without overlay diagrams).
- **Split Allocation Rule:** Assign whole signers/videos exclusively to `Train` (`>= 2` signers), `Val` (`>= 1` held-out video/signer), and `Test` (`>= 1` completely unseen signer/video) so validation and test measure genuine cross-video / cross-signer generalization.
- **Per-Clip Capture Spec:** Record `2.0–3.0s` isolated clips at `>= 25–30 fps`, `720p+`, keeping both hands inside the frame (`1.0–2.0s` steady hold) with `0.5s` neutral rest before and after so transitions do not contaminate `[start, end]`.
