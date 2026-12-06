"""Validation tests for SignX_Production_Training.ipynb and human_annotation_review.xlsx."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SIGNX_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SIGNX_ROOT / "scripts"
NB_PROD = SIGNX_ROOT / "notebooks" / "SignX_Production_Training.ipynb"
REVIEW_XLSX = SIGNX_ROOT / "human_annotation_review.xlsx"


def test_human_annotation_review_workbook_integrity() -> None:
    """Consolidated human_annotation_review.xlsx reconciles all 720 intervals with 0 auto-approvals."""
    assert REVIEW_XLSX.exists()
    xl = pd.ExcelFile(REVIEW_XLSX)
    assert set(["Overview_Instructions", "Priority_U_Y_Verification", "Likely_Valid_Isolated_77", "Usable_Needs_Review_271", "Quarantined_Insufficient_372"]).issubset(xl.sheet_names)

    df_p = pd.read_excel(REVIEW_XLSX, sheet_name="Priority_U_Y_Verification")
    df_l = pd.read_excel(REVIEW_XLSX, sheet_name="Likely_Valid_Isolated_77")
    df_u = pd.read_excel(REVIEW_XLSX, sheet_name="Usable_Needs_Review_271")
    df_q = pd.read_excel(REVIEW_XLSX, sheet_name="Quarantined_Insufficient_372")
    assert len(df_p) == 6
    assert len(df_l) + len(df_u) + len(df_q) == 720
    assert not df_p["Approval status (Human: Approved/Rejected/Pending)"].astype(str).str.lower().eq("approved").any()
    assert df_p["Final verified label (Human MUST Enter)"].isna().all()
    assert not df_l["Approval status (Human: Approved/Rejected/Pending)"].astype(str).str.lower().eq("approved").any()


def test_production_notebook_structure_drive_resolution_and_gate(tmp_path: Path) -> None:
    """Verify SignX_Production_Training.ipynb handles SignX-AI-Lab (1), blocks 0 approvals, and executes cleanly."""
    assert NB_PROD.exists()
    nb = json.loads(NB_PROD.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) == 15
    for c in code_cells:
        ast.parse("".join(c["source"]))
        assert c["execution_count"] is None

    import hashlib, importlib, platform, random, shutil, subprocess, time, torch, torch.nn as nn
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support
    from torch.utils.data import DataLoader, Dataset

    ns = {
        "__builtins__": __builtins__,
        "hashlib": hashlib, "importlib": importlib, "json": json, "platform": platform,
        "random": random, "shutil": shutil, "subprocess": subprocess, "sys": sys, "time": time,
        "Path": Path, "np": np, "pd": pd, "torch": torch, "nn": nn,
        "DataLoader": DataLoader, "Dataset": Dataset,
        "accuracy_score": accuracy_score, "classification_report": classification_report,
        "confusion_matrix": confusion_matrix, "precision_recall_fscore_support": precision_recall_fscore_support,
        "display": lambda *a, **kw: None,
    }
    exec("".join(code_cells[0]["source"]), ns)
    exec("".join(code_cells[1]["source"]), ns)
    # Test Drive path resolver with simulated 'SignX-AI-Lab (1)' folder
    fake_drive = tmp_path / "MyDrive"
    lab1 = fake_drive / "SignX-AI-Lab (1)"
    (lab1 / "colab_ready_approved").mkdir(parents=True)
    (lab1 / "approved_annotations_template.csv").write_text("Sample ID,Approval status\n", encoding="utf-8")
    ns["IN_COLAB"] = True
    exec("".join(code_cells[2]["source"]), ns)
    pdir, acsv, ddir, edir = ns["resolve_signx_paths"](fake_drive)
    assert pdir == lab1
    assert acsv == lab1 / "approved_annotations_template.csv"
    assert ddir == lab1 / "colab_ready_approved"

    # Real unapproved CSV stops cleanly in Cell 4 (Section 5)
    real_csv = SIGNX_ROOT / "dataset" / "processed" / "human_review_v2" / "approved_annotations_template.csv"
    ns["APPROVED_CSV"] = real_csv
    with pytest.raises(RuntimeError, match="approved_count == 0"):
        exec("".join(code_cells[4]["source"]), ns)

    # Run complete 15-section flow on isolated synthetic dataset in tmp_path
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    from config import INVENTORY_DIR, LANDMARKS_DIR
    from prepare_approved_dataset import prepare_approved_dataset

    rows = [
        ("V05_T022_P", "V05", 22, 40.85, 43.75, "PROD_A"),
        ("V09_T006_P", "V09", 6, 6.0, 7.5, "PROD_A"),
        ("V07_T042_P", "V07", 42, 29.5, 32.0, "PROD_A"),
        ("V05_T019_P", "V05", 19, 32.5, 35.0, "PROD_B"),
        ("V11_T008_P", "V11", 8, 17.15, 18.85, "PROD_B"),
        ("V08_T010_P", "V08", 10, 21.5, 26.0, "PROD_B"),
    ]
    syn_csv = tmp_path / "prod_syn.csv"
    pd.DataFrame([
        {
            "Sample ID": sid, "Video ID": vid, "Track ID": tid, "Signer ID": "@silentsigns111",
            "Start Time (sec)": s, "End Time (sec)": e,
            "Confirmed Start Time (sec)": s, "Confirmed End Time (sec)": e,
            "Gesture visually confirmed?": "Yes", "Correct ISL meaning?": "Yes",
            "Final verified label": lbl, "Approval status": "Approved",
        }
        for sid, vid, tid, s, e, lbl in rows
    ]).to_csv(syn_csv, index=False)

    data_dir = tmp_path / "colab_ready_approved"
    prepare_approved_dataset(
        approved_file=syn_csv, landmarks_dir=LANDMARKS_DIR,
        inventory_csv=INVENTORY_DIR / "dataset_inventory.csv",
        out_dir=data_dir, train_aug_copies=1, seed=42,
    )
    export_dir = tmp_path / "prod_export"
    ns["IN_COLAB"] = False
    ns["APPROVED_CSV"] = syn_csv
    ns["DATA_DIR"] = data_dir
    ns["EXPORT_DIR"] = export_dir

    for idx in (3, 4, 5, 6, 7):
        exec("".join(code_cells[idx]["source"]), ns)
    ns["lstm_model"], ns["lstm_val"], ns["lstm_ckpt"] = ns["train_experiment"]("lstm", hidden_dim=8, max_epochs=2, patience=2)
    ns["gru_model"], ns["gru_val"], ns["gru_ckpt"] = ns["train_experiment"]("gru", hidden_dim=8, max_epochs=2, patience=2)
    for idx in (10, 11, 12, 13, 14):
        exec("".join(code_cells[idx]["source"]), ns)

    assert (export_dir / "signx_temporal_model.pt").exists()
    assert (export_dir / "COLAB_TRAINING_EXECUTION_REPORT.md").exists()
    em = json.loads((export_dir / "experiment_metrics.json").read_text(encoding="utf-8"))
    assert em["model_version"] == "signx_temporal_v1"
    assert em["is_synthetic_smoke_test"] is False
    assert "Duration (s)" in em["validation_comparison"][0]
    assert "Params" in em["validation_comparison"][0]
