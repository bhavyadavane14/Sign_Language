# Sign X — Automated Annotation Review Package Report

**Status:** Consolidated human review package generated across all **`720`** intervals (`17` `@silentsigns111` videos). **`0` intervals auto-approved.**

---

## 1. Review Package Artifacts

| File | Purpose |
| :--- | :--- |
| [human_annotation_review.xlsx](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/human_annotation_review.xlsx) | `5`-sheet reviewer workbook (`Overview_Instructions`, `Priority_U_Y_Verification` [`6`], `Likely_Valid_Isolated_77` [`77`], `Usable_Needs_Review_271` [`271`], `Quarantined_Insufficient_372` [`372`]; `77 + 271 + 372 = 720` exact reconciliation) |
| [signx_u_y_visual_review_v2.pdf](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/signx_u_y_visual_review_v2.pdf) | Landscape visual review pack pairing peer videos and raw 25/30fps dense temporal contact sheets |
| [u_y_temporal_contact_sheets/](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/u_y_temporal_contact_sheets) | `6` dense 5×4 raw-frame sheets extracted from `video_05.mp4`, `video_09.mp4`, `video_11.mp4` |
| [proposed_u_y_boundary_corrections.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/proposed_u_y_boundary_corrections.csv) | `5` proposed boundary trims/rejections kept strictly separate from original timestamps |
| [candidate_class_summary.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/candidate_class_summary.csv) & [video_coverage_matrix.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/video_coverage_matrix.csv) | Per-candidate (`142` labels) sample counts, video spread (`V01`–`V17`), quality flags, and split feasibility |

---

## 2. Fields Requiring Explicit Human Confirmation Before Any Row Enters Training

In [human_annotation_review.xlsx](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/human_annotation_review.xlsx) (and mirrored into [approved_annotations_template.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/approved_annotations_template.csv)):
1. **`Use Proposed Boundaries?` (`Yes`/`No`)** OR **`Confirmed Start Time (sec)` & `Confirmed End Time (sec)`** — Required whenever `Proposed Boundary Action` is `Trim Needed` or `Rejected`.
2. **`Gesture visually confirmed?`** — Must be explicitly set to `Yes` (`No` or `Uncertain` excludes the sample).
3. **`Correct ISL meaning?`** — Currently `Pending human confirmation` on all intervals; must be set to `Yes`.
4. **`Final verified label`** — Blank everywhere today; human reviewer must type the verified ISL class label (OCR reference strings are **never** accepted as ground truth).
5. **`Approval status`** — Must be set to `Approved` (all `Trim Needed`, `Pending`, `Rejected`, and `Needs Review` rows remain strictly blocked).
6. **`Signer ID`** — Documented `@silentsigns111` for `V01`–`V17`; new recordings must record true signer identifier (e.g., `Signer_02`, `Signer_03`).

---

## 3. Separate Plan for Multi-Signer Collection (`Beyond @silentsigns111`)

1. Recruit **`>= 3–5` additional distinct ISL signers** (diverse hand proportions, lighting, plain non-graphic shirts without subtitle/illustration overlays).
2. Capture `2.0–3.0s` isolated clips at `30 fps` (`720p+`) with `>= 0.5s` neutral start/end buffers so each target word/letter spans **`>= 3–4` independent signers/videos** assigned disjointly across `Train` (`>= 2` signers), `Val` (`>= 1` unseen signer), and `Test` (`>= 1` unseen signer).
