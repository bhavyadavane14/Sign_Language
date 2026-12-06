# Sign X — Recommended Single-Signer Experiment Scope (`@silentsigns111`)

**Basis:** Strict audit of the 17 existing videos (`V01`–`V17`, single signer `@silentsigns111`), [candidate_class_summary.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/candidate_class_summary.csv), [video_coverage_matrix.csv](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/video_coverage_matrix.csv), and `human_review_v2`.

---

## 1. Clear Separation: Candidate Labels vs. Human-Verified Signs
- **Human-Verified ISL Signs Available Today:** **`0`** (zero rows in `validated_annotations.xlsx` or `approved_annotations_template.csv` have human ISL verification or approved final labels).
- **Machine-Detected Candidates with Clean Multi-Video Evidence:** **`2` labels (`u`, `y`)** across `3` videos (`V05`, `V09`, `V11`). No other candidate class cleanly spans even `2` distinct source videos without OCR errors or `0.5s` transition fragments.

---

## 2. Recommended Experiment Scope (Strictly Bounded by Existing Evidence)

### Option A — Immediate Single-Signer Proof-of-Concept Scope (`u` vs `y` Binary Pilot, ONLY AFTER Human Review)
Because **only `u` and `y`** have isolated, raw-frame-verified candidate gestures across `>= 2` videos:
- **Candidate Vocabulary (`2` classes max, pending human confirmation):**
  1. **`U`** (`V05_T022` trimmed `40.85–43.75s`; `V09_T006` `6.00–7.50s`; `V09_T012` trimmed `10.70–11.40s`; `V05_T026` kept `Rejected`)
  2. **`Y`** (`V05_T019` trimmed `32.50–35.00s`; `V11_T008` trimmed `17.15–18.85s`)
- **Video-Disjoint Split Constraint (`2` videos per class):**
  - Cannot form an independent 3-way `Train / Val / Test` split per class (`V05` would be required in every split, or else `Val`/`Test` would lack one of the two classes).
  - Supports **only a 2-way `Train` vs `Validation` pipeline-verification experiment** (e.g., `Train = [V09 (U), V11 (Y)]`, `Val = [V05 (U, Y)]` or reverse pairing) — **no independent held-out Test benchmark and no generalization claim beyond `@silentsigns111`**.

### Option B — Valid 3-Way `Train / Val / Test` Scope (Requires Targeted Human Recovery OR New Clips)
To expand beyond a 2-class binary pilot into a scientifically valid `Train / Val / Test` benchmark (`>= 3` videos per class):
1. **Within `@silentsigns111` (`17` videos):** Manually inspect and recover clean sub-segments from multi-sign / mislabeled intervals where visual evidence is promising (e.g., check if `V16_T020/25/26` + `V16_T024` [`Happy`], `V08_T010` [`S`], `V05_T012` [`O`], or `"X FOR WORD"` segments in `V03, V04, V06, V08, V09, V11, V17` provide second/third clean takes of shared letters like `A, T, O, S, U, Y`).
2. **Beyond `@silentsigns111` (Required for True Sign X Generalization):** Collect at least **`1–2` additional videos per target class from `>= 2–4` new signers** so every class reaches `>= 3–4` distinct videos across multiple signers before evaluating held-out Test accuracy for deployment.

---

## 3. Do NOT Include in Initial Single-Signer Experiments
- Do **not** include any `0.00s` (`1`-frame) tracks (`344` intervals), `< 0.75s` transition snippets (`V03_T008`, `V03_T012`, `V12_T014`, `V12_T017`), instructional captions (`84`), unsplit multi-letter sweeps (`V05_T026`, `V12_T018`), or known OCR noise (`2` on `V16`, `5` on `V08`, `0` on `V05`, `ARPITA`).
- Do **not** claim signer-independent accuracy, production readiness, or ISL linguistic validity from any single-signer experiment on `@silentsigns111`.
