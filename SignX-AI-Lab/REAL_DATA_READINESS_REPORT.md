Improve the Sign X human annotation workflow for a non-technical reviewer.

Inspect the existing:
- human_annotation_review.xlsx
- signx_u_y_visual_review_v2.pdf
- approved_annotations_template.csv

Create an easy-to-use human annotation review interface or workflow.

Requirements:
1. Display the actual candidate video clip or temporal contact sheet.
2. Show the candidate label and OCR text separately, clearly marked as unverified.
3. Display original and proposed timestamps.
4. Provide fields for:
   - Gesture visually confirmed?
   - Correct ISL meaning?
   - Final verified label
   - Signer ID
   - Confirmed start time
   - Confirmed end time
   - Approval status
5. Preserve rejected and uncertain samples.
6. Never auto-approve a sample.
7. Never infer an ISL meaning from OCR alone.
8. Save human decisions into the existing approved_annotations_template.csv without changing unrelated rows.
9. Maintain backups and audit logs.
10. Provide clear instructions for obtaining ISL educator confirmation.

Prioritize the six U/Y review candidates first, but do not assume their labels are correct.

Run tests to confirm that the interface cannot approve incomplete or unverified annotations.# Sign X — Final Real-Data Readiness Audit Before Google Colab Training

**Audit Status:** **`BLOCKED`** (`0` approved training samples; Google Colab training MUST NOT start)  
**Audit Date:** 2026-12-06  
**Audited File:** `dataset/processed/human_review_v2/approved_annotations_template.csv`  
**Audit Mode:** Strictly real data only (zero synthetic inputs, zero fallback to `colab_ready/` or `colab_ready_v2/`, zero training executed)

---

## 1. Executive Audit Summary

| Audit Check | Verified Result | Pass / Block |
| :--- | :--- | :--- |
| **1. `approved_annotations_template.csv` located** | Present (`6` candidate rows across `V05`, `V09`, `V11`) | Located |
| **2. Rows with `Approval status == Approved`** | **`0 / 6`** (`Trim Needed`: 4, `Rejected`: 1, `Pending`: 1) | **BLOCKED** |
| **3. `Gesture visually confirmed? == Yes`** | **`0 / 6`** (`Uncertain`: 1, `No`: 1, `Pending human confirmation`: 4) | **BLOCKED** |
| **4. `Correct ISL meaning? == Yes`** | **`0 / 6`** (`Pending human confirmation`: 6) | **BLOCKED** |
| **5. Non-empty `Final verified label`** | **`0 / 6`** (all `6` blank) | **BLOCKED** |
| **6. Human-confirmed boundaries on flagged trims/rejections** | **`0 / 5`** (`Use Proposed Boundaries?`, `Confirmed Start/End Time` all blank) | **BLOCKED** |
| **7. Distinct signers represented** | **`1` creator/signer only (`@silentsigns111`)** across all `17` videos (`V01`–`V17`, including `V05`, `V09`, `V11`) | **Insufficient Diversity** |
| **8. Real-data `prepare_approved_dataset(dry_run=True)`** | `status = "blocked_no_approved_samples"`, `approved_count = 0`, `excluded_count = 6`; `dataset/processed/colab_ready_approved/` does not exist | **BLOCKED** |

---

## 2. Approved Samples Per Class & Per Source Video

- **Approved Classes:** **`0`**
- **Approved Samples by Class:** None (`0`)
- **Approved Samples by Source Video:** `V05`: `0`, `V09`: `0`, `V11`: `0` (`0` total)

*(Even looking at the raw **unverified** candidates prior to human approval: once `V05_T026` is rejected as a rapid `Y->O->U` fingerspelling sequence, unverified `U` spans only `2` source videos [`V05` x1, `V09` x2] and unverified `Y` spans only `2` source videos [`V05` x1, `V11` x1].)*

---

## 3. Video-Level Split Feasibility (`Train` / `Val` / `Test`) & Signer Count

1. **Can every class appear in `train`, `val`, and `test` with strict `video_id` separation?**
   - **No.** Currently `0` approved classes exist. Even if every valid candidate were approved tomorrow, **zero classes in the dataset span `>= 3` distinct source videos** (`U` has at most `2` videos; `Y` has at most `2` videos; all `61` other `Likely_Valid_Isolated` candidates appear in only `1` video).
2. **Distinct Signers Represented:**
   - **`1` distinct signer (`@silentsigns111`)** across `V01`–`V17`. Multiple videos (`video_05.mp4`, `video_09.mp4`, `video_11.mp4`) are clips from the **same single creator** and do **not** count as distinct signers. Multi-signer generalization cannot be tested or claimed from the current videos.

---

## 4. Exact Real-Data `prepare_approved_dataset()` Dry-Run Output

Executed directly on `dataset/processed/human_review_v2/approved_annotations_template.csv` with `dry_run=True`:
- `status`: **`blocked_no_approved_samples`**
- `total_input_rows`: `6`
- `approved_count`: **`0`**
- `excluded_count`: **`6`**
- `out_dir` (`dataset/processed/colab_ready_approved/`): **Not created** (`exists = False`)

---

## 5. Exact Annotations Requiring Human Confirmation (`6 / 6` Blocked Rows)

| Sample ID | Video | Candidate (Unverified) | Original Window | Proposed Window / Action | Missing / Blocking Fields Requiring Human Action |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **`V05_T022`** | `V05` | `U` | `39.36–44.00s` | `40.85–43.75s` (`Trim Needed`) | Set `Use Proposed Boundaries?` (`Yes`/`No` or custom `Confirmed Start/End`), `Gesture visually confirmed? = Yes`, `Correct ISL meaning? = Yes`, `Final verified label`, `Approval status = Approved`. |
| **`V05_T026`** | `V05` | `U` | `49.44–52.80s` | *(Reject)* (`Rejected`) | Provisionally `Rejected` (`Y->O->U` fingerspelling under `'I [heart] U'`). Confirm keeping `Rejected` (do not train as isolated `U`). |
| **`V09_T006`** | `V09` | `U` | `6.00–7.50s` | `6.00–7.50s` (`Keep Original`) | Verify visually in `video_09.mp4`: set `Gesture visually confirmed? = Yes`, `Correct ISL meaning? = Yes`, `Final verified label`, `Approval status = Approved`. |
| **`V09_T012`** | `V09` | `U` | `10.50–11.50s` | `10.70–11.40s` (`Trim Needed`) | Set `Use Proposed Boundaries?` (`Yes`/`No` or custom bounds), `Gesture visually confirmed? = Yes`, `Correct ISL meaning? = Yes`, `Final verified label`, `Approval status = Approved`. |
| **`V05_T019`** | `V05` | `Y` | `32.00–35.00s` | `32.50–35.00s` (`Trim Needed`) | Set `Use Proposed Boundaries?` (`Yes`/`No` or custom bounds), `Gesture visually confirmed? = Yes`, `Correct ISL meaning? = Yes`, `Final verified label`, `Approval status = Approved`. |
| **`V11_T008`** | `V11` | `Y` | `16.50–19.00s` | `17.15–18.85s` (`Trim Needed`) | Set `Use Proposed Boundaries?` (`Yes`/`No` or custom bounds), `Gesture visually confirmed? = Yes`, `Correct ISL meaning? = Yes`, `Final verified label`, `Approval status = Approved`. |

---

## 6. Unblock Conditions Before Google Colab Training

1. Complete human review and explicit confirmation of the valid `U` / `Y` clips in `dataset/processed/human_review_v2/approved_annotations_template.csv` (keeping `V05_T026` rejected).
2. Add at least **`1–2` additional source videos per target class from `>= 2` additional distinct signers**, extract landmarks, and approve those clips so every trained class spans `>= 3–4` distinct source videos (`Train` / `Val` / `Test` video-disjoint) across multiple signers.
3. Re-run `python scripts/prepare_approved_dataset.py` until it outputs `status: "ready"` before uploading `colab_ready_approved/` to Google Drive.
