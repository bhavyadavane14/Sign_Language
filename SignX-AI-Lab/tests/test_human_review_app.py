"""Tests for scripts/annotation_review_app.py safety gates, backups, audit logs, and CSV preservation."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

SIGNX_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SIGNX_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from annotation_review_app import DEFAULT_APPROVED_CSV, create_review_app
from prepare_approved_dataset import filter_approved_rows


@pytest.fixture()
def isolated_review_client(tmp_path: Path):
    """Create a FastAPI TestClient bound to an isolated copy of approved_annotations_template.csv."""
    csv_copy = tmp_path / "approved_annotations_template.csv"
    shutil.copy2(DEFAULT_APPROVED_CSV, csv_copy)
    log_path = tmp_path / "review_audit_log.jsonl"
    bak_dir = tmp_path / "backups"
    app = create_review_app(
        approved_csv=csv_copy,
        audit_log_path=log_path,
        backup_dir=bak_dir,
    )
    client = TestClient(app)
    return client, csv_copy, log_path, bak_dir


def test_priority_u_y_first_unverified_ocr_and_zero_auto_approvals(isolated_review_client) -> None:
    """UI home loads, prioritizes 6 U/Y rows first, separates unverified OCR, and has 0 Approved."""
    client, _, _, _ = isolated_review_client
    home = client.get("/")
    assert home.status_code == 200
    assert "UNVERIFIED MACHINE OCR REFERENCE ONLY" in home.text

    r = client.get("/api/review/candidates")
    assert r.status_code == 200
    body = r.json()
    assert body["approved_count"] == 0
    cands = body["candidates"]
    assert len(cands) >= 6
    assert [c["sample_id"] for c in cands[:6]] == [
        "V05_T022",
        "V05_T026",
        "V09_T006",
        "V09_T012",
        "V05_T019",
        "V11_T008",
    ]
    for c in cands[:6]:
        assert c["priority_tier"] == "priority_u_y"
        assert c["final_verified_label"] == ""
        assert c["approval_status"].lower() != "approved"
        assert c["clip_exists"] is True
        assert c["contact_sheet_exists"] is True


def test_media_endpoint_serves_processed_assets_and_blocks_traversal(isolated_review_client) -> None:
    """Media endpoint serves gallery/contact sheet files and rejects parent directory traversal."""
    client, _, _, _ = isolated_review_client
    ok_res = client.get(
        "/api/media",
        params={"path": "dataset/processed/human_review_v2/u_y_temporal_contact_sheets/V09_T006_u_dense_temporal_sheet.jpg"},
    )
    assert ok_res.status_code == 200

    blocked = client.get("/api/media", params={"path": "../../scripts/annotation_review_app.py"})
    assert blocked.status_code == 403


@pytest.mark.parametrize(
    "bad_override,expected_fragment",
    [
        ({"final_verified_label": ""}, "Final verified label"),
        ({"final_verified_label": "TBD"}, "Final verified label"),
        ({"gesture_visually_confirmed": "Uncertain"}, "Gesture visually confirmed"),
        ({"gesture_visually_confirmed": "No"}, "Gesture visually confirmed"),
        ({"correct_isl_meaning": "Pending human confirmation"}, "Correct ISL meaning"),
        ({"correct_isl_meaning": "No"}, "Correct ISL meaning"),
        ({"signer_id": ""}, "Signer ID"),
        ({"signer_id": "unknown"}, "Signer ID"),
        ({"confirmed_start_time": None, "confirmed_end_time": None}, "Confirmed start time"),
        ({"confirmed_start_time": 10.0, "confirmed_end_time": 10.0}, "Invalid confirmed bounds"),
        ({"confirmed_start_time": 5.0, "confirmed_end_time": 999.0}, "exceeds video duration"),
    ],
)
def test_cannot_approve_incomplete_or_invalid_annotations(
    isolated_review_client, bad_override, expected_fragment
) -> None:
    """Any attempt to save Approval status == Approved without full confirmation returns HTTP 422."""
    client, csv_copy, log_path, _ = isolated_review_client
    before_bytes = csv_copy.read_bytes()

    payload = {
        "sample_id": "V09_T006",
        "gesture_visually_confirmed": "Yes",
        "correct_isl_meaning": "Yes",
        "final_verified_label": "U",
        "signer_id": "@silentsigns111",
        "confirmed_start_time": 6.0,
        "confirmed_end_time": 7.5,
        "use_proposed_boundaries": "No",
        "approval_status": "Approved",
        "reviewer_notes": "Should fail on incomplete override",
    }
    payload.update(bad_override)

    resp = client.post("/api/review/decision", json=payload)
    assert resp.status_code == 422
    assert expected_fragment in resp.json()["detail"]
    # Failed attempt must NEVER mutate CSV or write audit entries
    assert csv_copy.read_bytes() == before_bytes
    assert not log_path.exists()


def test_save_preserves_rejected_uncertain_unrelated_rows_backups_and_logs(isolated_review_client) -> None:
    """Valid saves preserve Rejected/Uncertain/unrelated rows, create backups/logs, and pass pipeline filter."""
    client, csv_copy, log_path, bak_dir = isolated_review_client
    orig_df = pd.read_csv(csv_copy, keep_default_na=False)
    orig_bytes = csv_copy.read_bytes()

    # 1. Save Rejected for V05_T026 (empty label, preserves Rejected)
    r_rej = client.post(
        "/api/review/decision",
        json={
            "sample_id": "V05_T026",
            "gesture_visually_confirmed": "No",
            "correct_isl_meaning": "No",
            "final_verified_label": "",
            "signer_id": "@silentsigns111",
            "confirmed_start_time": None,
            "confirmed_end_time": None,
            "use_proposed_boundaries": "",
            "approval_status": "Rejected",
            "reviewer_notes": "Confirmed rapid Y-O-U transition; reject.",
        },
    )
    assert r_rej.status_code == 200

    # 2. Save fully verified Approved decision on V09_T006
    r_app = client.post(
        "/api/review/decision",
        json={
            "sample_id": "V09_T006",
            "gesture_visually_confirmed": "Yes",
            "correct_isl_meaning": "Yes",
            "final_verified_label": "U",
            "signer_id": "@silentsigns111",
            "confirmed_start_time": 6.0,
            "confirmed_end_time": 7.5,
            "use_proposed_boundaries": "No",
            "approval_status": "Approved",
            "reviewer_notes": "ISL educator confirmed isolated U.",
        },
    )
    assert r_app.status_code == 200

    updated_df = pd.read_csv(csv_copy, keep_default_na=False)
    # Unrelated rows (V05_T022, V09_T012, V05_T019, V11_T008) retain every original field intact
    unrelated_ids = ["V05_T022", "V09_T012", "V05_T019", "V11_T008"]
    orig_cols = [c for c in orig_df.columns if c != "Sample ID"]
    assert updated_df.set_index("Sample ID").loc[unrelated_ids, orig_cols].equals(
        orig_df.set_index("Sample ID").loc[unrelated_ids, orig_cols]
    )

    # Check V05_T026 preserved as Rejected and V09_T006 passes prepare_approved_dataset filter
    approved_df, excluded_df = filter_approved_rows(updated_df)
    assert approved_df["sample_id"].tolist() == ["V09_T006"]
    assert len(excluded_df) == 5

    # Backups and audit log created properly (first backup equals original bytes)
    backups = sorted(bak_dir.glob("approved_annotations_backup_*.csv"))
    assert len(backups) == 2
    assert backups[0].read_bytes() == orig_bytes
    log_lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(log_lines) == 2
    assert log_lines[0]["sample_id"] == "V05_T026"
    assert log_lines[1]["sample_id"] == "V09_T006"
    assert log_lines[1]["approval_status"] == "Approved"

    # Real workspace CSV untouched (0 approved)
    real_df = pd.read_csv(DEFAULT_APPROVED_CSV, keep_default_na=False)
    assert not real_df["Approval status"].str.lower().eq("approved").any()
