"""Validation tests for SignX_Final_Experiments_3_4.ipynb (structure, gate-stop, & training smoke run)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

SIGNX_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SIGNX_ROOT / "scripts"
NOTEBOOK_FINAL = SIGNX_ROOT / "notebooks" / "SignX_Final_Experiments_3_4.ipynb"
NOTEBOOK_FINAL_V2 = SIGNX_ROOT / "notebooks" / "SignX_Final_Experiments_3_4_v2.ipynb"


def test_final_notebook_structure_syntax_and_unexecuted() -> None:
    """Verify SignX_Final_Experiments_3_4.ipynb parses cleanly and has zero accidental execution state."""
    assert NOTEBOOK_FINAL.exists(), f"Missing {NOTEBOOK_FINAL}"
    nb = json.loads(NOTEBOOK_FINAL.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4

    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) >= 6
    all_src = []
    for c in code_cells:
        src = "".join(c["source"])
        all_src.append(src)
        ast.parse(src)
        assert c["execution_count"] is None

    combined = "\n".join(all_src)
    assert "colab_ready_approved" in combined
    assert "X_train_nomask.npy" in combined
    assert "pack_padded_sequence" in combined
    assert "train_experiment('lstm')" in combined
    assert "train_experiment('gru')" in combined
    assert "signx_temporal_model.pt" in combined
    assert "SINGLE-SIGNER WARNING" in combined


def test_final_notebook_stops_when_approved_dataset_missing(tmp_path: Path) -> None:
    """Running the notebook dataset gate cell without colab_ready_approved/ raises explicit RuntimeError."""
    nb = json.loads(NOTEBOOK_FINAL.read_text(encoding="utf-8"))
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    # Cell 1 loads/checks REQUIRED_FILES inside DATA_DIR
    gate_src = "".join(code_cells[1]["source"])

    ns = {
        "__builtins__": __builtins__,
        "DATA_DIR": tmp_path / "missing_approved_dir",
        "json": json,
        "np": np,
        "Path": Path,
    }
    import pandas as pd

    ns["pd"] = pd
    with pytest.raises(RuntimeError, match="Approved training dataset not ready"):
        exec(gate_src, ns)


def test_final_notebook_lstm_and_gru_smoke_execution(tmp_path: Path) -> None:
    """Execute the notebook's LSTM, GRU, validation selection, test, and bundle export on synthetic data."""
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))

    import pandas as pd
    import torch
    from config import INVENTORY_DIR, LANDMARKS_DIR
    from prepare_approved_dataset import prepare_approved_dataset

    # Generate isolated synthetic approved tensors in tmp_path
    rows = [
        ("V05_T022_N", "V05", 22, 40.85, 43.75, "ALPHA"),
        ("V09_T006_N", "V09", 6, 6.0, 7.5, "ALPHA"),
        ("V07_T042_N", "V07", 42, 29.5, 32.0, "ALPHA"),
        ("V05_T019_N", "V05", 19, 32.5, 35.0, "BETA"),
        ("V11_T008_N", "V11", 8, 17.15, 18.85, "BETA"),
        ("V08_T010_N", "V08", 10, 21.5, 26.0, "BETA"),
    ]
    syn_csv = tmp_path / "approved_syn.csv"
    pd.DataFrame(
        [
            {
                "Sample ID": sid,
                "Video ID": vid,
                "Track ID": tid,
                "Candidate Label (Unverified)": "",
                "Start Time (sec)": s,
                "End Time (sec)": e,
                "Proposed Start Time (sec)": "",
                "Proposed End Time (sec)": "",
                "Proposed Boundary Action": "",
                "Use Proposed Boundaries?": "",
                "Confirmed Start Time (sec)": s,
                "Confirmed End Time (sec)": e,
                "Gesture visually confirmed?": "Yes",
                "Correct ISL meaning?": "Yes",
                "Final verified label": lbl,
                "Approval status": "Approved",
            }
            for sid, vid, tid, s, e, lbl in rows
        ]
    ).to_csv(syn_csv, index=False)

    data_dir = tmp_path / "colab_ready_approved"
    res = prepare_approved_dataset(
        approved_file=syn_csv,
        landmarks_dir=LANDMARKS_DIR,
        inventory_csv=INVENTORY_DIR / "dataset_inventory.csv",
        out_dir=data_dir,
        train_aug_copies=2,
        seed=42,
    )
    assert res["status"] == "ready"

    nb = json.loads(NOTEBOOK_FINAL.read_text(encoding="utf-8"))
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    # Run cells 1..6 sequentially in a clean namespace overriding DATA_DIR/EXPORT_DIR and short epochs
    export_dir = tmp_path / "export_bundle"
    export_dir.mkdir(parents=True, exist_ok=True)
    # Prepare imports matching cell 0 without mounting Colab Drive
    import random
    import torch.nn as nn
    from sklearn.metrics import (
        accuracy_score,
        classification_report,
        confusion_matrix,
        precision_recall_fscore_support,
    )
    from torch.utils.data import DataLoader, Dataset

    ns = {
        "__builtins__": __builtins__,
        "json": json,
        "random": random,
        "np": np,
        "pd": pd,
        "torch": torch,
        "nn": nn,
        "Path": Path,
        "DataLoader": DataLoader,
        "Dataset": Dataset,
        "accuracy_score": accuracy_score,
        "classification_report": classification_report,
        "confusion_matrix": confusion_matrix,
        "precision_recall_fscore_support": precision_recall_fscore_support,
        "SEED": 42,
        "device": torch.device("cpu"),
        "DATA_DIR": data_dir,
        "EXPORT_DIR": export_dir,
        "display": lambda *a, **kw: None,
    }
    for cell_idx in (1, 2, 3):
        exec("".join(code_cells[cell_idx]["source"]), ns)

    # Run fast 2-epoch versions of Experiments 3 & 4 + test/export/sanity cells
    ns["lstm_model"], ns["lstm_val"], ns["lstm_epoch"], ns["lstm_params"], ns["lstm_ckpt"] = ns["train_experiment"]("lstm", hidden_dim=8, max_epochs=2, patience=2)
    ns["gru_model"], ns["gru_val"], ns["gru_epoch"], ns["gru_params"], ns["gru_ckpt"] = ns["train_experiment"]("gru", hidden_dim=8, max_epochs=2, patience=2)
    exec("".join(code_cells[5]["source"]).replace("train_experiment('gru')", "gru_model, gru_val, gru_epoch, gru_params, gru_ckpt"), ns)
    exec("".join(code_cells[6]["source"]), ns)
    exec("".join(code_cells[7]["source"]), ns)

    assert (export_dir / "signx_temporal_model.pt").exists()
    assert (export_dir / "class_mapping.json").exists()
    assert (export_dir / "inference_config.json").exists()
    assert (export_dir / "experiment_metrics.json").exists()
    assert ns["sample_out"]["status"] in {"recognized", "uncertain", "insufficient_frames"}


def test_v2_notebook_blocks_stale_tensors_when_zero_current_approvals(tmp_path: Path) -> None:
    """Even when stale colab_ready_approved tensors exist, v2 stops if live CSV has 0 Approved rows."""
    import hashlib
    import pandas as pd

    assert NOTEBOOK_FINAL_V2.exists(), f"Missing {NOTEBOOK_FINAL_V2}"
    nb = json.loads(NOTEBOOK_FINAL_V2.read_text(encoding="utf-8"))
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    for c in code_cells:
        ast.parse("".join(c["source"]))
        assert c["execution_count"] is None

    # Create a populated (stale) tensor folder on disk
    stale_dir = tmp_path / "colab_ready_approved"
    stale_dir.mkdir(parents=True, exist_ok=True)
    for name in ("X_train_nomask.npy", "X_val_nomask.npy", "X_test_nomask.npy"):
        np.save(stale_dir / name, np.zeros((2, 30, 139), dtype=np.float32))
    for name in ("y_train.npy", "y_val.npy", "y_test.npy", "lengths_train.npy", "lengths_val.npy", "lengths_test.npy"):
        np.save(stale_dir / name, np.array([10, 10], dtype=np.int64))
    for name in ("masks_train.npy", "masks_val.npy", "masks_test.npy"):
        np.save(stale_dir / name, np.ones((2, 30), dtype=bool))
    (stale_dir / "class_mapping.json").write_text(
        json.dumps({"num_classes": 2, "index_to_label": {"0": "A", "1": "B"}, "class_weights_ordered": [1.0, 1.0]}),
        encoding="utf-8",
    )
    (stale_dir / "preprocessing_config.json").write_text(
        json.dumps({"single_signer": True, "warnings": []}),
        encoding="utf-8",
    )
    pd.DataFrame(
        [
            {"sample_id": "S1", "video_id": "V05", "final_verified_label": "A", "start_sec": 1.0, "end_sec": 2.0, "split": "train", "is_augmented": False},
            {"sample_id": "S2", "video_id": "V09", "final_verified_label": "B", "start_sec": 1.0, "end_sec": 2.0, "split": "val", "is_augmented": False},
        ]
    ).to_csv(stale_dir / "split_manifest.csv", index=False)

    # Point APPROVED_CSV to the REAL unapproved template (0 Approved rows)
    real_template_csv = SIGNX_ROOT / "dataset" / "processed" / "human_review_v2" / "approved_annotations_template.csv"
    assert real_template_csv.exists()

    ns = {
        "__builtins__": __builtins__,
        "hashlib": hashlib,
        "json": json,
        "np": np,
        "pd": pd,
        "Path": Path,
        "APPROVED_CSV": real_template_csv,
        "DATA_DIR": stale_dir,
    }
    with pytest.raises(RuntimeError, match="approved_count == 0"):
        exec("".join(code_cells[1]["source"]), ns)


def test_v2_notebook_detects_modified_csv_and_passes_matching_dataset(tmp_path: Path, capsys) -> None:
    """v2 rejects modified CSV annotations against stale manifest and accepts freshly prepared tensors."""
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))

    import hashlib
    import pandas as pd
    from config import INVENTORY_DIR, LANDMARKS_DIR
    from prepare_approved_dataset import prepare_approved_dataset

    rows = [
        ("V05_T022_V2", "V05", 22, 40.85, 43.75, "U_TEST", "Signer_1"),
        ("V09_T006_V2", "V09", 6, 6.0, 7.5, "U_TEST", "Signer_2"),
        ("V07_T042_V2", "V07", 42, 29.5, 32.0, "U_TEST", "Signer_1"),
        ("V05_T019_V2", "V05", 19, 32.5, 35.0, "Y_TEST", "Signer_1"),
        ("V11_T008_V2", "V11", 8, 17.15, 18.85, "Y_TEST", "Signer_2"),
        ("V08_T010_V2", "V08", 10, 21.5, 26.0, "Y_TEST", "Signer_3"),
    ]
    syn_csv = tmp_path / "approved_v2.csv"
    df_syn = pd.DataFrame(
        [
            {
                "Sample ID": sid,
                "Video ID": vid,
                "Track ID": tid,
                "Signer ID": signer,
                "Candidate Label (Unverified)": "",
                "Start Time (sec)": s,
                "End Time (sec)": e,
                "Proposed Start Time (sec)": "",
                "Proposed End Time (sec)": "",
                "Proposed Boundary Action": "",
                "Use Proposed Boundaries?": "",
                "Confirmed Start Time (sec)": s,
                "Confirmed End Time (sec)": e,
                "Gesture visually confirmed?": "Yes",
                "Correct ISL meaning?": "Yes",
                "Final verified label": lbl,
                "Approval status": "Approved",
            }
            for sid, vid, tid, s, e, lbl, signer in rows
        ]
    )
    df_syn.to_csv(syn_csv, index=False)

    data_dir = tmp_path / "colab_ready_approved"
    res = prepare_approved_dataset(
        approved_file=syn_csv,
        landmarks_dir=LANDMARKS_DIR,
        inventory_csv=INVENTORY_DIR / "dataset_inventory.csv",
        out_dir=data_dir,
        train_aug_copies=1,
        seed=42,
    )
    assert res["status"] == "ready"

    nb = json.loads(NOTEBOOK_FINAL_V2.read_text(encoding="utf-8"))
    gate_src = "".join([c for c in nb["cells"] if c["cell_type"] == "code"][1]["source"])

    # 1. Matching CSV passes cleanly and emits class/video/signer report
    ns_ok = {
        "__builtins__": __builtins__,
        "hashlib": hashlib,
        "json": json,
        "np": np,
        "pd": pd,
        "Path": Path,
        "APPROVED_CSV": syn_csv,
        "DATA_DIR": data_dir,
    }
    exec(gate_src, ns_ok)
    captured = capsys.readouterr().out
    assert "Approved Samples Per Class" in captured
    assert "Approved Samples Per Source Video" in captured
    assert "Approved Samples Per Signer" in captured
    assert "Signer_1" in captured and "Signer_2" in captured

    # 2. Mutating a label in CSV after tensor export triggers staleness block
    df_mut = df_syn.copy()
    df_mut.loc[0, "Final verified label"] = "CHANGED_LABEL"
    df_mut.to_csv(syn_csv, index=False)
    ns_stale = dict(ns_ok)
    with pytest.raises(RuntimeError, match="Stale dataset detected"):
        exec(gate_src, ns_stale)
