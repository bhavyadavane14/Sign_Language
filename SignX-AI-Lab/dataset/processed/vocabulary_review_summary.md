# Sign X — Dataset Vocabulary Review & Experiment Sufficiency Summary

## 1. Vocabulary Counts
- **Unique original OCR candidate labels (`validated_annotations.xlsx`):** `494`
- **Unique normalized candidate labels:** `468`
- **Normalized classes in `class_mapping.json` (unchanged):** `163`
- **OCR variant review clusters (`>= 2` variants grouped for human check, not auto-merged):** `23` clusters (`81` labels)
- **Labels appearing in only 1 source video:** `451` / `494`
- **Labels with 0 usable landmark sequences:** `328` / `494`
- **Category breakdown (unique original labels):** `{'uncertain': 232, 'individual_sign': 163, 'introductory_sentence': 39, 'multi_sign_phrase': 27, 'explanatory_instruction': 17, 'demonstration_note': 16}`

## 2. Labels With >= 2 Independent Source Videos (Usable Landmark Sequences)

Out of `163` classes in `class_mapping.json`, only **`14`** normalized labels have usable landmark sequences across `>= 2` distinct source videos:

| Normalized Label | Category | Usable Videos | Usable Sequences | Source Videos | Assessment Note |
| :--- | :--- | ---: | ---: | :--- | :--- |
| `a` | individual_sign | 3 | 3 | V03, V07, V12, V16 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |
| `for` | individual_sign | 2 | 6 | V03, V06 | Verify: likely phrase fragment / connector or pronoun |
| `2` | individual_sign | 2 | 4 | V04, V08, V15, V16 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |
| `u` | individual_sign | 2 | 4 | V05, V09 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |
| `0` | uncertain | 2 | 3 | V04, V05, V07, V15 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |
| `5` | individual_sign | 2 | 3 | V08, V15, V17 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |
| `today` | individual_sign | 2 | 3 | V13, V15, V16 | Verify: multi-video sign candidate |
| `you` | individual_sign | 2 | 2 | V11, V12, V14, V17 | Verify: likely phrase fragment / connector or pronoun |
| `a-r` | individual_sign | 2 | 2 | V04, V12 | Verify: fingerspelling / proper name across 2 videos |
| `arpita` | individual_sign | 2 | 2 | V03, V04 | Verify: fingerspelling / proper name across 2 videos |
| `how` | individual_sign | 2 | 2 | V05, V10 | Verify: likely phrase fragment / connector or pronoun |
| `is` | individual_sign | 2 | 2 | V03, V12 | Verify: likely phrase fragment / connector or pronoun |
| `t` | individual_sign | 2 | 2 | V03, V08 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |
| `y` | individual_sign | 2 | 2 | V05, V11 | Verify: single digit/letter sign (check t-shirt noise vs real sign) |

## 3. Single-Video-Only Usable Classes & Experiment Readiness
- **Single-video-only usable classes (`1` source video):** `149` classes (including core tutorial topics like `monday`–`sunday`, `thank you`, `sad`, `shocked`, `q for| queen`).
- **Training & Evaluation Readiness Conclusion:**
  - Under strict source-video grouping (`video_id` split), **this dataset does NOT yet have enough independent video examples per class for reliable multi-class training/evaluation** (only `14` normalized labels appear in `>= 2` videos, and several are OCR fragments/connectors/numbers or single-creator recordings).
  - **Recommended next steps before model training:**
    1. Manually complete `Final manually verified label` in `dataset/processed/sign_vocabulary_review.xlsx` (especially the `OCR_Variant_Clusters` and `Instructional_and_Non_Sign` tabs).
    2. Filter out connector fragments (`for`, `is`), intro fragments (`silent`), and t-shirt noise (`d1`, `2e`).
    3. Collect additional independent recordings/signers per verified sign class so each target class spans multiple videos/signers across train, val, and test.
