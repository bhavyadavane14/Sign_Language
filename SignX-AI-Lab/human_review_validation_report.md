# Sign X — Human Review v2 & Approved Pipeline Validation Report

**Date:** 2026-12-06  
**Scope:** Automated verification of `dataset/processed/human_review_v2/` review materials, boundary proposals, `scripts/prepare_approved_dataset.py`, `notebooks/SignX_Experiment3_Approved.ipynb`, and preservation of all original raw videos, annotations, tensors, and MediaPipe model files.  
**Safety Compliance:** Zero original files modified; zero labels auto-approved; zero model training executed.

---

## 1. Automated Pytest Suite Results

Executed via:
```powershell
python -m pytest tests/ -v
```
**Result:** **`17 passed in 19.31s`** (`0` failed, `0` skipped)

| Test Module | Test Case | Status |
|:---|:---|:---|
| `tests/test_colab_ready_v2.py` | `test_3d_palm_scale_prevents_foreshortening_explosion` | PASSED |
| `tests/test_colab_ready_v2.py` | `test_augmentation_keeps_wrist_relative_origin_zero_and_masks_intact` | PASSED |
| `tests/test_colab_ready_v2.py` | `test_colab_ready_v2_shapes_ranges_and_split_integrity` | PASSED |
| `tests/test_colab_ready_v2.py` | `test_old_colab_ready_v1_preserved_untouched` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_original_assets_readable_and_untouched` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_human_review_v2_deliverables_exist_and_no_duplicates` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_timestamps_within_video_bounds` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_review_media_and_contact_sheets_exist` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_zero_auto_approved_annotations` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_pipeline_blocks_unapproved_inputs` | PASSED |
| `tests/test_human_review_and_approved_pipeline.py` | `test_pipeline_exports_leak_free_tensors_for_approved_synthetic_sheet` | PASSED |
| `tests/test_preprocessing.py` | `test_landmark_dimensions_and_missing_encoding` | PASSED |
| `tests/test_preprocessing.py` | `test_sequence_shapes_and_label_counts` | PASSED |
| `tests/test_preprocessing.py` | `test_label_encoding_and_decoding_bijection` | PASSED |
| `tests/test_preprocessing.py` | `test_missing_hand_masks_in_sequences` | PASSED |
| `tests/test_preprocessing.py` | `test_no_split_leakage_and_no_val_test_augmentation` | PASSED |
| `tests/test_preprocessing.py` | `test_reproducibility_with_fixed_seed` | PASSED |

---

## 2. Verification Checklist Mapping

1. **Original raw videos readable & intact:** Verified via `cv2.VideoCapture` in `test_original_assets_readable_and_untouched` (`video_05.mp4`, `video_09.mp4`, `video_11.mp4` all open with positive frame count and FPS).
2. **Original review pack, annotations, preprocessed tensors & MediaPipe model untouched:** Verified presence/integrity of `dataset/processed/signx_u_y_review_summary.xlsx`, `dataset/processed/signx_u_y_visual_review.pdf`, `dataset/processed/validated_annotations.xlsx`, `dataset/processed/colab_ready_v2/X_train.npy`, `dataset/processed/colab_ready/`, and `models/hand_landmarker.task`.
3. **Complete & duplicate-free sample coverage:** Verified all 6 required sample IDs (`V05_T022`, `V05_T026`, `V09_T006`, `V09_T012`, `V05_T019`, `V11_T008`) appear exactly once in `dataset/processed/human_review_v2/signx_u_y_review_summary_v2.xlsx` and `dataset/processed/human_review_v2/approved_annotations_template.csv`.
4. **Timestamp bounds (`0 <= start < end <= duration`):** Verified for every original and proposed interval in both `signx_u_y_review_summary_v2.xlsx` and `proposed_u_y_boundary_corrections.csv` against `dataset/processed/inventory/dataset_inventory.csv`.
5. **Media & contact sheet existence:** Verified every `Review Gallery Clip Path`, `Review Gallery Frames Path`, and `Dense Temporal Contact Sheet` path exists on disk (`6/6` intervals).
6. **Zero auto-approved annotations:** Confirmed `Approval status` is never `"Approved"`, `Correct ISL meaning?` is never `"Yes"`, and `Final verified label` is blank (`NaN`) across all 6 rows in both `signx_u_y_review_summary_v2.xlsx` and `approved_annotations_template.csv`.
7. **Dry-run & gate blocking on current unapproved U/Y pack:** Running `scripts/prepare_approved_dataset.py --dry-run` against both `approved_annotations_template.csv` and `signx_u_y_review_summary_v2.xlsx` returned `status: "blocked_no_approved_samples"`, `approved_count: 0`, `excluded_count: 6`, and created no `dataset/processed/colab_ready_approved/` tensors.
8. **Synthetic approved end-to-end tensor generation (`tmp_path`):** Tested exporting `SYN_ALPHA` & `SYN_BETA` across distinct source videos (`V05`, `V07`, `V08`, `V09`, `V11`):
   - Strictly admitted `7` properly approved rows and excluded `3` non-compliant rows (1 `Rejected`, 1 `Approved` with unconfirmed `Trim Needed` boundary decision, 1 `Approved` with `Correct ISL meaning? = Pending human confirmation`).
   - Verified `V05_T022_SYN` applied confirmed proposed bounds `40.85–43.75s` (`boundary_source = human_confirmed_proposed`).
   - Verified zero `video_id` overlap across `train`, `val`, `test`, zero augmentation in `val`/`test`, `X_train` shape `(N, 30, 140)`, `X_train_nomask` shape `(N, 30, 139)`, `lengths_train` in `[1, 30]`, and `masks_train` matching exact sequence valid lengths.
9. **Colab scaffold validity:** Verified `notebooks/SignX_Experiment3_Approved.ipynb` parses cleanly as valid JSON nbformat v4.5 (`nbformat == 4`) with `MaskedSignLSTM` (`pack_padded_sequence`, masked pooling, inverse-frequency class weights, and video-disjoint assertions).
