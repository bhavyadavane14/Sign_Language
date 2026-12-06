"""Validation tests for SignX_Colab_Ready_v3.ipynb (diagnostics, preprocessing, smoke test, & real gate)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SIGNX_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_V2 = SIGNX_ROOT / "notebooks" / "SignX_Final_Experiments_3_4_v2.ipynb"
NOTEBOOK_V3 = SIGNX_ROOT / "notebooks" / "SignX_Colab_Ready_v3.ipynb"


def test_v3_notebook_syntax_unexecuted_and_v2_preserved() -> None:
    """SignX_Colab_Ready_v3.ipynb is valid unexecuted nbformat and v2 remains intact."""
    assert NOTEBOOK_V2.exists()
    assert NOTEBOOK_V3.exists()

    nb = json.loads(NOTEBOOK_V3.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(code_cells) == 7
    for c in code_cells:
        ast.parse("".join(c["source"]))
        assert c["execution_count"] is None


def test_v3_diagnostics_preprocessing_smoke_export_and_strict_gate(tmp_path: Path) -> None:
    """Execute cells 0..5 against real unapproved CSV + isolated smoke test + stale tensor gate check."""
    import hashlib
    import importlib
    import platform
    import random
    import shutil
    import subprocess
    import sys
    import tempfile
    import time
    import torch
    import torch.nn as nn
    from sklearn.metrics import (
        accuracy_score,
        classification_report,
        confusion_matrix,
        precision_recall_fscore_support,
    )
    from torch.utils.data import DataLoader, Dataset

    nb = json.loads(NOTEBOOK_V3.read_text(encoding="utf-8"))
    code_cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]

    real_csv = SIGNX_ROOT / "dataset" / "processed" / "human_review_v2" / "approved_annotations_template.csv"
    stale_dir = tmp_path / "colab_ready_approved"
    stale_dir.mkdir(parents=True, exist_ok=True)
    np.save(stale_dir / "X_train_nomask.npy", np.zeros((2, 30, 139), dtype=np.float32))

    smoke_dir = tmp_path / "smoke_tmp"
    export_dir = tmp_path / "real_export_never_written"

    ns = {
        "__builtins__": __builtins__,
        "hashlib": hashlib,
        "importlib": importlib,
        "json": json,
        "platform": platform,
        "random": random,
        "shutil": shutil,
        "subprocess": subprocess,
        "sys": sys,
        "tempfile": tempfile,
        "time": time,
        "Path": Path,
        "np": np,
        "pd": pd,
        "torch": torch,
        "nn": nn,
        "DataLoader": DataLoader,
        "Dataset": Dataset,
        "accuracy_score": accuracy_score,
        "classification_report": classification_report,
        "confusion_matrix": confusion_matrix,
        "precision_recall_fscore_support": precision_recall_fscore_support,
        "display": lambda *a, **kw: None,
    }

    # Cell 0: env setup (override paths to tmp_path after executing cell 0)
    exec(code_cells[0], ns)
    ns["APPROVED_CSV"] = real_csv
    ns["DATA_DIR"] = stale_dir
    ns["SMOKE_DIR"] = smoke_dir
    ns["EXPORT_DIR"] = export_dir

    # Cell 1: diagnostics (real unapproved CSV -> REAL_DATA_READY must be False)
    exec(code_cells[1], ns)
    assert ns["REAL_DATA_READY"] is False
    assert ns["DIAGNOSTIC_REPORT"]["approved_count"] == 0
    assert "approved_count == 0" in ns["DIAGNOSTIC_REPORT"]["blocking_reason"]

    # Cell 2: preprocessing invariants pass cleanly
    exec(code_cells[2], ns)

    # Cell 3: model definitions + trainers
    exec(code_cells[3], ns)

    # Cell 4: isolated synthetic smoke test + export bundle + backend compatibility checks
    exec(code_cells[4], ns)
    bundle_dir = ns["SMOKE_BUNDLE_DIR"]
    assert (bundle_dir / "signx_temporal_model.pt").exists()
    assert (bundle_dir / "class_mapping.json").exists()
    assert (bundle_dir / "preprocessing_config.json").exists()
    assert (bundle_dir / "inference_config.json").exists()
    assert (bundle_dir / "experiment_metrics.json").exists()
    metrics = json.loads((bundle_dir / "experiment_metrics.json").read_text(encoding="utf-8"))
    assert metrics["is_synthetic_smoke_test"] is True
    assert not export_dir.exists()

    # Cell 5: real-data approval gate MUST stop cleanly before touching real training/tensors
    with pytest.raises(RuntimeError, match="STOP BEFORE REAL TRAINING"):
        exec(code_cells[5], ns)
