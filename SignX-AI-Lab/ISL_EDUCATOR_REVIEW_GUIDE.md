# Sign X — ISL Educator Annotation Review Guide

Thank you for helping verify the Indian Sign Language (ISL) clips for the Sign X capstone project. You do **not** need programming experience to use this review tool.

---

## 1. How to Open the Visual Review Interface
1. On this computer, open PowerShell or Terminal in `SignX-AI-Lab` and run:
   ```powershell
   python scripts/annotation_review_app.py
   ```
2. Open your web browser and go to: **`http://127.0.0.1:8010`**
3. *(Offline printable option)* Open [signx_u_y_visual_review_v2.pdf](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/signx_u_y_visual_review_v2.pdf) alongside [human_annotation_review.xlsx](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/human_annotation_review.xlsx).

---

## 2. Important Rules Before Marking Any Sign

- **Ignore Subtitle / OCR Guesses:** Every video clip displays an amber **"UNVERIFIED MACHINE OCR REFERENCE ONLY"** banner (from automated video text detection). Automated subtitle readers frequently misread shirts, watermarks, or neighboring words (for example, reading `'S'` as `'5'` or `'Happy'` as `'2'`). **Judge strictly by the signer's hands in the video clip and frame sheet.**
- **Priority Queue First (`6` U/Y Candidates):** Start with the `Priority U / Y (6)` queue (`V05_T022`, `V05_T026`, `V09_T006`, `V09_T012`, `V05_T019`, `V11_T008`). Do not assume any of them actually mean `U` or `Y` until you see the hand posture clearly.
- **No Guessing:** If a gesture is blurry, too fast, mid-sentence, or ambiguous, click **`Mark Uncertain`** or **`Mark Rejected`**. Never guess or force an `Approved` label.

---

## 3. Step-by-Step Review Checklist for Each Clip

1. **Watch the Video Clip** (top left) and scan the **Temporal Contact Sheet** frames (top right).
2. **Check Boundaries (Start & End Time):**
   - Look at **Original Window** vs. **Proposed Boundary Window** (which trims away transitions where the hand is still moving from/to another sign).
   - Click **`Use Original Bounds`** or **`Use Proposed Bounds`**, or type exact start/end seconds yourself.
3. **Fill Required Verification Fields (`*`):**
   - **Gesture visually confirmed?**: Select `Yes` only if the isolated target sign is clearly visible inside your confirmed window (otherwise select `No` or `Uncertain`).
   - **Correct ISL meaning?**: Select `Yes` only if you confirm the genuine ISL sign meaning shown.
   - **Final verified label**: Type the true ISL sign meaning manually (e.g., `U`, `Y`).
   - **Signer ID**: Keep `@silentsigns111` for videos `V01`–`V17`, or enter the true signer ID (e.g. `Signer_02`) for new recordings.
   - **Approval status**: Choose `Approved` (only when all fields above are confirmed), `Uncertain`, or `Rejected`.
4. Click **`Save Decision to CSV`**.
   - Every save automatically writes a timestamped CSV backup (`dataset/processed/human_review_v2/backups/`) and records an audit entry (`review_audit_log.jsonl`).
   - Any attempt to save `Approved` with missing confirmation fields is blocked safely.
