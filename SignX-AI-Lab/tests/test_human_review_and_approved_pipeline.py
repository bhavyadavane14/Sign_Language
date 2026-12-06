"""Validation tests for Sign X human_review_v2 artifacts and approved dataset pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from config import INVENTORY_DIR, LANDMARKS_DIR, MODELS_DIR, PROCESSED_DIR, RAW_VIDEOS_DIR
from prepare_approved_dataset import (
    DEFAULT_APPROVED_FILE,
    prepare_approved_dataset,
)

HUMAN_REVIEW_V2_DIR = PROCESSED_DIR / "human_review_v2"
SUMMARY_V2_XLSX = HUMAN_REVIEW_V2_DIR / "signx_u_y_review_summary_v2.xlsx"
PDF_V2_PATH = HUMAN_REVIEW_V2_DIR / "signx_u_y_visual_review_v2.pdf"
CORRECTIONS_CSV = HUMAN_REVIEW_V2_DIR / "proposed_u_y_boundary_corrections.csv"
REPORT_MD = HUMAN_REVIEW_V2_DIR / "human_review_report.md"
NOTEBOOK_PATH = PROJECT_ROOT / "notebooks" / "SignX_Experiment3_Approved.ipynb"

EXPECTED_SAMPLE_IDS = [
    "V05_T022",
    "V05_T026",
    "V09_T006",
    "V09_T012",
    "V05_T019",
    "V11_T008",
]


def test_original_assets_readable_and_untouched() -> None:
    """Raw videos, original review pack, colab_ready_v2, and mediapipe model stay intact."""
    for vid_name in ("video_05.mp4", "video_09.mp4", "video_11.mp4"):
        p = RAW_VIDEOS_DIR / vid_name
        assert p.exists(), f"Missing raw video: {p}"
        cap = cv2.VideoCapture(str(p))
        assert cap.isOpened(), f"Cannot open raw video: {p}"
        assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) > 0
        assert float(cap.get(cv2.CAP_PROP_FPS)) > 0
        cap.release()

    assert (PROCESSED_DIR / "signx_u_y_review_summary.xlsx").exists()
    assert (PROCESSED_DIR / "signx_u_y_visual_review.pdf").exists()
    assert (PROCESSED_DIR / "validated_annotations.xlsx").exists()
    assert (PROCESSED_DIR / "colab_ready_v2" / "X_train.npy").exists()
    assert (MODELS_DIR / "hand_landmarker.task").exists()


def test_human_review_v2_deliverables_exist_and_no_duplicates() -> None:
    """Verify all human_review_v2 files exist and all 6 sample IDs appear uniquely."""
    for req_file in (
        SUMMARY_V2_XLSX,
        PDF_V2_PATH,
        CORRECTIONS_CSV,
        REPORT_MD,
        DEFAULT_APPROVED_FILE,
        NOTEBOOK_PATH,
    ):
        assert req_file.exists(), f"Missing deliverable: {req_file}"
        assert req_file.stat().st_size > 0, f"Empty deliverable: {req_file}"

    df_v2 = pd.read_excel(SUMMARY_V2_XLSX, sheet_name="U_and_Y_Intervals")
    ids_v2 = df_v2["Sample ID"].astype(str).tolist()
    assert len(ids_v2) == 6
    assert len(set(ids_v2)) == 6
    assert set(ids_v2) == set(EXPECTED_SAMPLE_IDS)

    df_tpl = pd.read_csv(DEFAULT_APPROVED_FILE)
    ids_tpl = df_tpl["Sample ID"].astype(str).tolist()
    assert len(ids_tpl) == 6
    assert len(set(ids_tpl)) == 6
    assert set(ids_tpl) == set(EXPECTED_SAMPLE_IDS)

    # Notebook must parse cleanly as JSON
    nb = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 4


def test_timestamps_within_video_bounds() -> None:
    """Every original and proposed interval must satisfy 0 <= start < end <= duration."""
    inv = pd.read_csv(INVENTORY_DIR / "dataset_inventory.csv")
    durations = dict(zip(inv["video_id"].astype(str), inv["duration_sec"].astype(float)))

    df_v2 = pd.read_excel(SUMMARY_V2_XLSX, sheet_name="U_and_Y_Intervals")
    for _, row in df_v2.iterrows():
        vid = str(row["Video ID"])
        dur = durations[vid]
        s_orig = float(row["Start Time (sec)"])
        e_orig = float(row["End Time (sec)"])
        assert 0.0 <= s_orig < e_orig <= dur + 1e-6

        if pd.notna(row["Proposed Start Time (sec)"]) and pd.notna(row["Proposed End Time (sec)"]):
            s_prop = float(row["Proposed Start Time (sec)"])
            e_prop = float(row["Proposed End Time (sec)"])
            assert 0.0 <= s_prop < e_prop <= dur + 1e-6

    df_corr = pd.read_csv(CORRECTIONS_CSV)
    for _, row in df_corr.iterrows():
        vid = str(row["Video ID"])
        dur = durations[vid]
        assert 0.0 <= float(row["Original start time"]) < float(row["Original end time"]) <= dur + 1e-6
        if pd.notna(row["Proposed start time"]) and pd.notna(row["Proposed end time"]):
            assert 0.0 <= float(row["Proposed start time"]) < float(row["Proposed end time"]) <= dur + 1e-6


def test_review_media_and_contact_sheets_exist() -> None:
    """All gallery clips, gallery frames, and dense temporal contact sheets exist on disk."""
    df_v2 = pd.read_excel(SUMMARY_V2_XLSX, sheet_name="U_and_Y_Intervals")
    for _, row in df_v2.iterrows():
        clip_path = PROJECT_ROOT / str(row["Review Gallery Clip Path"])
        frames_path = PROJECT_ROOT / str(row["Review Gallery Frames Path"])
        sheet_path = PROJECT_ROOT / str(row["Dense Temporal Contact Sheet"])
        assert clip_path.exists(), f"Missing clip: {clip_path}"
        assert frames_path.exists(), f"Missing frames: {frames_path}"
        assert sheet_path.exists(), f"Missing dense temporal sheet: {sheet_path}"


def test_zero_auto_approved_annotations() -> None:
    """Confirm 0 intervals were auto-approved or had Final verified label pre-filled."""
    df_v2 = pd.read_excel(SUMMARY_V2_XLSX, sheet_name="U_and_Y_Intervals")
    assert not df_v2["Approval status"].astype(str).str.strip().str.lower().eq("approved").any()
    assert df_v2["Final verified label"].isna().all()
    assert not df_v2["Correct ISL meaning?"].astype(str).str.strip().str.lower().eq("yes").any()

    df_tpl = pd.read_csv(DEFAULT_APPROVED_FILE)
    assert not df_tpl["Approval status"].astype(str).str.strip().str.lower().eq("approved").any()
    assert df_tpl["Final verified label"].isna().all()


def test_pipeline_blocks_unapproved_inputs(tmp_path: Path) -> None:
    """prepare_approved_dataset refuses to emit tensors when 0 rows are approved."""
    res_tpl = prepare_approved_dataset(
        approved_file=DEFAULT_APPROVED_FILE,
        out_dir=tmp_path / "out_tpl",
        dry_run=False,
    )
    assert res_tpl["approved_count"] == 0
    assert res_tpl["status"] == "blocked_no_approved_samples"
    assert not (tmp_path / "out_tpl").exists()

    res_xlsx = prepare_approved_dataset(
        approved_file=SUMMARY_V2_XLSX,
        out_dir=tmp_path / "out_xlsx",
        dry_run=False,
    )
    assert res_xlsx["approved_count"] == 0
    assert res_xlsx["status"] == "blocked_no_approved_samples"
    assert not (tmp_path / "out_xlsx").exists()


def test_pipeline_exports_leak_free_tensors_for_approved_synthetic_sheet(tmp_path: Path) -> None:
    """Verify filtering, explicit-trim gating, video-disjoint splits, lengths, masks, and aug isolation."""
    # Construct a controlled synthetic approval CSV referencing real landmark parquets
    # Spread across 6 distinct videos so Train/Val/Test can be video-disjoint with 2 classes.
    rows = [
        # Approved Class_Alpha across V05, V09, V07
        {
            "Sample ID": "V05_T022_SYN",
            "Video ID": "V05",
            "Track ID": 22,
            "Candidate Label (Unverified)": "U",
            "Start Time (sec)": 39.36,
            "End Time (sec)": 44.0,
            "Proposed Start Time (sec)": 40.85,
            "Proposed End Time (sec)": 43.75,
            "Proposed Boundary Action": "Trim Needed",
            "Use Proposed Boundaries?": "Yes",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_ALPHA",
            "Approval status": "Approved",
        },
        {
            "Sample ID": "V09_T006_SYN",
            "Video ID": "V09",
            "Track ID": 6,
            "Candidate Label (Unverified)": "U",
            "Start Time (sec)": 6.0,
            "End Time (sec)": 7.5,
            "Proposed Start Time (sec)": 6.0,
            "Proposed End Time (sec)": 7.5,
            "Proposed Boundary Action": "Keep Original (Pending Human Confirmation)",
            "Use Proposed Boundaries?": "",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_ALPHA",
            "Approval status": "Approved",
        },
        {
            "Sample ID": "V09_T012_SYN",
            "Video ID": "V09",
            "Track ID": 12,
            "Candidate Label (Unverified)": "U",
            "Start Time (sec)": 10.5,
            "End Time (sec)": 11.5,
            "Proposed Start Time (sec)": 10.7,
            "Proposed End Time (sec)": 11.4,
            "Proposed Boundary Action": "Trim Needed",
            "Use Proposed Boundaries?": "Yes",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_ALPHA",
            "Approval status": "Approved",
        },
        {
            "Sample ID": "V07_T042_SYN",
            "Video ID": "V07",
            "Track ID": 42,
            "Candidate Label (Unverified)": "A",
            "Start Time (sec)": 29.5,
            "End Time (sec)": 32.0,
            "Proposed Start Time (sec)": "",
            "Proposed End Time (sec)": "",
            "Proposed Boundary Action": "",
            "Use Proposed Boundaries?": "",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_ALPHA",
            "Approval status": "Approved",
        },
        # Approved Class_Beta across V05, V11, V08
        {
            "Sample ID": "V05_T019_SYN",
            "Video ID": "V05",
            "Track ID": 19,
            "Candidate Label (Unverified)": "Y",
            "Start Time (sec)": 32.0,
            "End Time (sec)": 35.0,
            "Proposed Start Time (sec)": 32.5,
            "Proposed End Time (sec)": 35.0,
            "Proposed Boundary Action": "Trim Needed",
            "Use Proposed Boundaries?": "Yes",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_BETA",
            "Approval status": "Approved",
        },
        {
            "Sample ID": "V11_T008_SYN",
            "Video ID": "V11",
            "Track ID": 8,
            "Candidate Label (Unverified)": "Y",
            "Start Time (sec)": 16.5,
            "End Time (sec)": 19.0,
            "Proposed Start Time (sec)": 17.15,
            "Proposed End Time (sec)": 18.85,
            "Proposed Boundary Action": "Trim Needed",
            "Use Proposed Boundaries?": "Yes",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_BETA",
            "Approval status": "Approved",
        },
        {
            "Sample ID": "V08_T010_SYN",
            "Video ID": "V08",
            "Track ID": 10,
            "Candidate Label (Unverified)": "5",
            "Start Time (sec)": 21.5,
            "End Time (sec)": 26.0,
            "Proposed Start Time (sec)": "",
            "Proposed End Time (sec)": "",
            "Proposed Boundary Action": "",
            "Use Proposed Boundaries?": "",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_BETA",
            "Approval status": "Approved",
        },
        # EXCLUDED 1: Rejected multi-letter clip
        {
            "Sample ID": "V05_T026_REJ",
            "Video ID": "V05",
            "Track ID": 26,
            "Candidate Label (Unverified)": "U",
            "Start Time (sec)": 49.44,
            "End Time (sec)": 52.8,
            "Proposed Start Time (sec)": "",
            "Proposed End Time (sec)": "",
            "Proposed Boundary Action": "Rejected",
            "Use Proposed Boundaries?": "",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "No",
            "Correct ISL meaning?": "No",
            "Final verified label": "SYN_ALPHA",
            "Approval status": "Rejected",
        },
        # EXCLUDED 2: Marked Approved but Trim Needed lacks explicit Use Proposed Boundaries?
        {
            "Sample ID": "V05_T012_UNCONF_TRIM",
            "Video ID": "V05",
            "Track ID": 12,
            "Candidate Label (Unverified)": "0",
            "Start Time (sec)": 17.28,
            "End Time (sec)": 20.64,
            "Proposed Start Time (sec)": 17.5,
            "Proposed End Time (sec)": 20.0,
            "Proposed Boundary Action": "Trim Needed",
            "Use Proposed Boundaries?": "",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Yes",
            "Final verified label": "SYN_ALPHA",
            "Approval status": "Approved",
        },
        # EXCLUDED 3: Approved status but missing ISL confirmation
        {
            "Sample ID": "V08_T013_NO_ISL",
            "Video ID": "V08",
            "Track ID": 13,
            "Candidate Label (Unverified)": "T",
            "Start Time (sec)": 33.0,
            "End Time (sec)": 37.0,
            "Proposed Start Time (sec)": "",
            "Proposed End Time (sec)": "",
            "Proposed Boundary Action": "",
            "Use Proposed Boundaries?": "",
            "Confirmed Start Time (sec)": "",
            "Confirmed End Time (sec)": "",
            "Gesture visually confirmed?": "Yes",
            "Correct ISL meaning?": "Pending human confirmation",
            "Final verified label": "SYN_BETA",
            "Approval status": "Approved",
        },
    ]
    syn_csv = tmp_path / "synthetic_approved.csv"
    pd.DataFrame(rows).to_csv(syn_csv, index=False)

    out_dir = tmp_path / "colab_ready_approved"
    res = prepare_approved_dataset(
        approved_file=syn_csv,
        landmarks_dir=LANDMARKS_DIR,
        inventory_csv=INVENTORY_DIR / "dataset_inventory.csv",
        out_dir=out_dir,
        seq_len=30,
        train_aug_copies=2,
        min_hand_frames=5,
        seed=42,
        dry_run=False,
    )

    assert res["status"] == "ready"
    assert res["approved_count"] == 7
    assert res["excluded_count"] == 3
    excluded_ids = {r["sample_id"] for r in res["excluded_samples"]}
    assert excluded_ids == {"V05_T026_REJ", "V05_T012_UNCONF_TRIM", "V08_T013_NO_ISL"}

    manifest = pd.read_csv(out_dir / "split_manifest.csv")
    base_manifest = manifest[~manifest["is_augmented"]]
    assert len(base_manifest) == 7

    # Confirmed proposed trims were applied precisely
    v05_t22 = base_manifest.loc[base_manifest["sample_id"] == "V05_T022_SYN"].iloc[0]
    assert float(v05_t22["start_sec"]) == pytest.approx(40.85, abs=1e-3)
    assert float(v05_t22["end_sec"]) == pytest.approx(43.75, abs=1e-3)
    assert v05_t22["boundary_source"] == "human_confirmed_proposed"

    # Strict video-disjoint splits & val/test unaugmented
    tr_vids = set(base_manifest.loc[base_manifest["split"] == "train", "video_id"])
    va_vids = set(base_manifest.loc[base_manifest["split"] == "val", "video_id"])
    te_vids = set(base_manifest.loc[base_manifest["split"] == "test", "video_id"])
    assert not (tr_vids & va_vids)
    assert not (tr_vids & te_vids)
    assert not (va_vids & te_vids)
    assert not manifest.loc[manifest["split"].isin(["val", "test"]), "is_augmented"].any()

    # Tensors, nomask arrays, lengths, and masks align properly
    X_tr = np.load(out_dir / "X_train.npy")
    X_tr_nm = np.load(out_dir / "X_train_nomask.npy")
    len_tr = np.load(out_dir / "lengths_train.npy")
    mask_tr = np.load(out_dir / "masks_train.npy")

    n_base_tr = int((base_manifest["split"] == "train").sum())
    assert X_tr.shape == (n_base_tr * 3, 30, 140)
    assert X_tr_nm.shape == (n_base_tr * 3, 30, 139)
    assert len_tr.shape == (n_base_tr * 3,)
    assert mask_tr.shape == (n_base_tr * 3, 30)
    assert np.all((len_tr >= 1) & (len_tr <= 30))
    for i, L in enumerate(len_tr):
        assert bool(mask_tr[i, :L].all())
        if L < 30:
            assert not bool(mask_tr[i, L:].any())
