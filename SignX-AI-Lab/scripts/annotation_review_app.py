"""Local visual human-annotation review app for non-technical Sign X / ISL reviewers.

Serves:
- Prioritized U/Y candidates first + Likely_Valid_Isolated_77 shortlist
- Candidate MP4 clips and dense 25/30fps temporal contact sheets safely
- Unverified OCR text clearly isolated from Verified ISL Sign inputs
- Strict server-side confirmation checks before allowing Approval status='Approved'
- Automatic timestamped CSV backups and append-only JSONL audit logs
- Preserves unrelated rows in approved_annotations_template.csv untouched

Run locally:
    python scripts/annotation_review_app.py
Then open: http://127.0.0.1:8010
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from config import INVENTORY_DIR, PROCESSED_DIR

LOGGER = logging.getLogger("signx.annotation_review_app")

DEFAULT_APPROVED_CSV = PROCESSED_DIR / "human_review_v2" / "approved_annotations_template.csv"
DEFAULT_REVIEW_XLSX = PROJECT_ROOT / "human_annotation_review.xlsx"
DEFAULT_VALIDATED_XLSX = PROCESSED_DIR / "validated_annotations.xlsx"
DEFAULT_AUDIT_LOG = PROCESSED_DIR / "human_review_v2" / "review_audit_log.jsonl"
DEFAULT_BACKUP_DIR = PROCESSED_DIR / "human_review_v2" / "backups"

PLACEHOLDER_VALUES = {
    "",
    "nan",
    "none",
    "null",
    "tbd",
    "pending",
    "pending human confirmation",
    "uncertain",
    "n/a",
    "na",
    "unknown",
}

TEMPLATE_COLUMNS = [
    "Sample ID",
    "Video ID",
    "Track ID",
    "Candidate Label (Unverified)",
    "Start Time (sec)",
    "End Time (sec)",
    "Proposed Start Time (sec)",
    "Proposed End Time (sec)",
    "Proposed Boundary Action",
    "Use Proposed Boundaries?",
    "Confirmed Start Time (sec)",
    "Confirmed End Time (sec)",
    "Gesture visually confirmed?",
    "Correct ISL meaning?",
    "Final verified label",
    "Approval status",
    "Reviewer notes",
    "Signer ID",
]


def _clean_str(value: Any) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    s = str(value).strip()
    return "" if s.lower() == "nan" else s


def _parse_float(value: Any) -> Optional[float]:
    s = _clean_str(value)
    if not s:
        return None
    try:
        v = float(s)
        return None if np.isnan(v) else float(v)
    except ValueError:
        return None


class ReviewDecisionRequest(BaseModel):
    sample_id: str
    gesture_visually_confirmed: str
    correct_isl_meaning: str
    final_verified_label: str = ""
    signer_id: str = ""
    confirmed_start_time: Optional[float] = None
    confirmed_end_time: Optional[float] = None
    use_proposed_boundaries: str = ""
    approval_status: str
    reviewer_notes: str = ""


def _load_video_durations(inventory_csv: Path) -> Dict[str, float]:
    if not inventory_csv.exists():
        return {}
    inv = pd.read_csv(inventory_csv)
    return {
        str(r["video_id"]).strip(): float(r["duration_sec"])
        for _, r in inv.iterrows()
        if pd.notna(r["video_id"]) and pd.notna(r["duration_sec"])
    }


def _load_candidates_catalog(
    approved_csv: Path,
    review_xlsx: Path,
    validated_xlsx: Path,
) -> List[Dict[str, Any]]:
    """Combine Priority_U_Y_Verification first, then remaining Likely_Valid_Isolated_77, synced with CSV."""
    csv_df = pd.read_csv(approved_csv, keep_default_na=False)
    csv_map = {str(r["Sample ID"]).strip(): r.to_dict() for _, r in csv_df.iterrows()}

    # Optional tracked OCR subtitle context (unverified reference only)
    ocr_context_map: Dict[str, str] = {}
    if validated_xlsx.exists():
        try:
            vdf = pd.read_excel(validated_xlsx)
            if "Sample ID" in vdf.columns:
                for _, vr in vdf.iterrows():
                    sid = _clean_str(vr.get("Sample ID"))
                    if sid:
                        raw_ocr = _clean_str(vr.get("Raw OCR Text", vr.get("Candidate Label")))
                        ocr_context_map[sid] = raw_ocr
        except Exception:
            pass

    items: List[Dict[str, Any]] = []
    seen_ids = set()

    def _build_entry(row: Dict[str, Any], tier: str) -> Dict[str, Any]:
        sid = _clean_str(row.get("Sample ID"))
        csv_row = csv_map.get(sid, {})
        vid = _clean_str(csv_row.get("Video ID") or row.get("Video ID"))
        orig_s = _parse_float(csv_row.get("Start Time (sec)", row.get("Original Start Time (sec)")))
        orig_e = _parse_float(csv_row.get("End Time (sec)", row.get("Original End Time (sec)")))
        prop_s = _parse_float(csv_row.get("Proposed Start Time (sec)", row.get("Proposed Start Time (sec)")))
        prop_e = _parse_float(csv_row.get("Proposed End Time (sec)", row.get("Proposed End Time (sec)")))
        conf_s = _parse_float(csv_row.get("Confirmed Start Time (sec)", row.get("Confirmed Start Time (sec) (Human)")))
        conf_e = _parse_float(csv_row.get("Confirmed End Time (sec)", row.get("Confirmed End Time (sec) (Human)")))

        clip_rel = _clean_str(row.get("Review Gallery Clip Path")).replace("\\", "/")
        frames_rel = _clean_str(row.get("Review Gallery Frames Path")).replace("\\", "/")
        dense_rel = _clean_str(row.get("Dense Temporal Contact Sheet") or row.get("AI Contact Sheet Path")).replace("\\", "/")

        cand_label = _clean_str(csv_row.get("Candidate Label (Unverified)") or row.get("Unverified OCR Reference"))
        ocr_text = ocr_context_map.get(sid) or cand_label

        # Strictly preserve existing human values; NEVER copy OCR into final_verified_label!
        return {
            "sample_id": sid,
            "priority_tier": tier,
            "video_id": vid,
            "track_id": row.get("Track ID") or csv_row.get("Track ID"),
            "unverified_candidate_label": cand_label,
            "unverified_ocr_text": ocr_text,
            "ocr_confidence": _parse_float(row.get("OCR Confidence")),
            "original_start_sec": orig_s,
            "original_end_sec": orig_e,
            "proposed_start_sec": prop_s,
            "proposed_end_sec": prop_e,
            "proposed_boundary_action": _clean_str(
                csv_row.get("Proposed Boundary Action") or row.get("Proposed Boundary Action")
            ),
            "frames_with_hands": int(_parse_float(row.get("Frames With Hands (Parquet)")) or 0),
            "handedness_pattern": _clean_str(row.get("Handedness Pattern")),
            "ai_provisional_note": _clean_str(row.get("AI Provisional Finding (NOT APPROVED)")),
            "clip_path": clip_rel,
            "clip_exists": bool(clip_rel and (PROJECT_ROOT / clip_rel).exists()),
            "frames_path": frames_rel,
            "frames_exists": bool(frames_rel and (PROJECT_ROOT / frames_rel).exists()),
            "contact_sheet_path": dense_rel,
            "contact_sheet_exists": bool(dense_rel and (PROJECT_ROOT / dense_rel).exists()),
            # Human confirmation fields (sourced strictly from CSV if present)
            "signer_id": _clean_str(csv_row.get("Signer ID") or row.get("Signer ID")) or ("@silentsigns111" if vid.startswith("V") else ""),
            "use_proposed_boundaries": _clean_str(csv_row.get("Use Proposed Boundaries?")),
            "confirmed_start_time": conf_s,
            "confirmed_end_time": conf_e,
            "gesture_visually_confirmed": _clean_str(csv_row.get("Gesture visually confirmed?")) or "Pending human confirmation",
            "correct_isl_meaning": _clean_str(csv_row.get("Correct ISL meaning?")) or "Pending human confirmation",
            "final_verified_label": _clean_str(csv_row.get("Final verified label")),
            "approval_status": _clean_str(csv_row.get("Approval status")) or ("Needs Review" if tier != "priority_u_y" else "Pending"),
            "reviewer_notes": _clean_str(csv_row.get("Reviewer notes")),
        }

    if review_xlsx.exists():
        xl = pd.ExcelFile(review_xlsx)
        if "Priority_U_Y_Verification" in xl.sheet_names:
            df_p = pd.read_excel(review_xlsx, sheet_name="Priority_U_Y_Verification")
            for _, r in df_p.iterrows():
                sid = _clean_str(r.get("Sample ID"))
                if sid and sid not in seen_ids:
                    seen_ids.add(sid)
                    items.append(_build_entry(r.to_dict(), "priority_u_y"))
        if "Likely_Valid_Isolated_77" in xl.sheet_names:
            df_l = pd.read_excel(review_xlsx, sheet_name="Likely_Valid_Isolated_77")
            for _, r in df_l.iterrows():
                sid = _clean_str(r.get("Sample ID"))
                if sid and sid not in seen_ids:
                    seen_ids.add(sid)
                    items.append(_build_entry(r.to_dict(), "likely_isolated"))

    # Also include any CSV-only rows cleanly
    for _, r in csv_df.iterrows():
        sid = _clean_str(r.get("Sample ID"))
        if sid and sid not in seen_ids:
            seen_ids.add(sid)
            items.append(_build_entry(r.to_dict(), "csv_only"))

    return items


def validate_review_decision(
    req: ReviewDecisionRequest,
    video_duration: Optional[float],
) -> List[str]:
    """Enforce strict human-verification rules when Approval status == 'Approved'."""
    errors: List[str] = []
    status_norm = _clean_str(req.approval_status).lower()
    allowed_statuses = {"approved", "rejected", "uncertain", "pending", "trim needed", "needs review"}
    if status_norm not in allowed_statuses:
        errors.append(f"Unsupported Approval status '{req.approval_status}'.")
        return errors

    if status_norm == "approved":
        if _clean_str(req.gesture_visually_confirmed).lower() != "yes":
            errors.append("Cannot mark Approved unless 'Gesture visually confirmed?' is 'Yes'.")
        if _clean_str(req.correct_isl_meaning).lower() != "yes":
            errors.append("Cannot mark Approved unless 'Correct ISL meaning?' is 'Yes'.")
        if _clean_str(req.final_verified_label).lower() in PLACEHOLDER_VALUES:
            errors.append("Cannot mark Approved without a non-empty human-entered 'Final verified label'.")
        if _clean_str(req.signer_id).lower() in PLACEHOLDER_VALUES:
            errors.append("Cannot mark Approved without a documented 'Signer ID'.")
        if req.confirmed_start_time is None or req.confirmed_end_time is None:
            errors.append("Cannot mark Approved without explicit Confirmed start time and Confirmed end time.")
        elif not (0.0 <= req.confirmed_start_time < req.confirmed_end_time):
            errors.append(
                f"Invalid confirmed bounds ({req.confirmed_start_time} .. {req.confirmed_end_time}): must satisfy 0 <= start < end."
            )
        elif video_duration is not None and req.confirmed_end_time > video_duration + 1e-6:
            errors.append(
                f"Confirmed end time ({req.confirmed_end_time}s) exceeds video duration ({video_duration:.2f}s)."
            )
    else:
        # Even when saving Pending/Rejected/Uncertain, validate optional partial bounds
        if (req.confirmed_start_time is None) != (req.confirmed_end_time is None):
            errors.append("Provide both Confirmed start time and Confirmed end time together, or leave both blank.")
        elif (
            req.confirmed_start_time is not None
            and req.confirmed_end_time is not None
            and not (0.0 <= req.confirmed_start_time < req.confirmed_end_time)
        ):
            errors.append("Confirmed start time must be less than Confirmed end time.")

    return errors


def _render_ui_html() -> str:
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Sign X — ISL Human Annotation Review</title>
<style>
  :root {
    --cream: #FAF7F2; --card: #FFFFFF; --border: #E5DDD0;
    --forest: #1B3D2B; --coral: #E45735; --ink: #1F2933; --muted: #5F6C7B;
    --warn-bg: #FFF7E0; --warn-bd: #F3C669;
    --ok-bg: #E6F4EC; --ok-bd: #57A773;
    --err-bg: #FEECEC; --err-bd: #DC4C4C;
  }
  * { box-sizing: border-box; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }
  body { margin: 0; background: var(--cream); color: var(--ink); }
  header { background: var(--forest); color: #fff; padding: 14px 22px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
  header h1 { margin: 0; font-size: 18px; }
  .pill { background: rgba(255,255,255,0.14); padding: 4px 10px; border-radius: 999px; font-size: 12px; }
  .layout { display: grid; grid-template-columns: 310px 1fr; gap: 16px; max-width: 1400px; margin: 16px auto; padding: 0 16px; }
  @media (max-width: 960px) { .layout { grid-template-columns: 1fr; } }
  .panel { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px; }
  .sample-list { max-height: 78vh; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
  .item { border: 1px solid var(--border); border-radius: 10px; padding: 9px 10px; cursor: pointer; background: #fff; text-align: left; }
  .item.active { border: 2px solid var(--coral); background: #FFF8F5; }
  .item-top { display: flex; justify-content: space-between; font-weight: 700; font-size: 13px; }
  .item-sub { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .badge { font-size: 11px; padding: 2px 7px; border-radius: 999px; font-weight: 700; background: #EFECE6; }
  .badge.Approved { background: var(--ok-bg); color: #165B33; }
  .badge.Rejected { background: var(--err-bg); color: #9C2222; }
  .badge.Trim { background: var(--warn-bg); color: #8A5A00; }
  .media-grid { display: grid; grid-template-columns: 1fr 1.2fr; gap: 14px; margin-bottom: 14px; }
  @media (max-width: 900px) { .media-grid { grid-template-columns: 1fr; } }
  video, img.sheet { width: 100%; border-radius: 10px; border: 1px solid var(--border); background: #111; max-height: 360px; object-fit: contain; }
  .warn-box { background: var(--warn-bg); border: 1px solid var(--warn-bd); border-radius: 10px; padding: 10px 12px; margin-bottom: 14px; }
  .warn-box strong { color: #7B4B00; display: block; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }
  .ts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin-bottom: 14px; background: #F7F4EE; padding: 10px; border-radius: 10px; }
  form .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 10px; }
  @media (max-width: 720px) { form .row-2 { grid-template-columns: 1fr; } }
  label { display: block; font-size: 12px; font-weight: 700; margin-bottom: 4px; color: var(--forest); }
  input, select, textarea { width: 100%; padding: 8px 10px; border: 1px solid #C8BFB0; border-radius: 8px; font-size: 14px; background: #fff; }
  .btn-bar { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  button { cursor: pointer; border: none; border-radius: 9px; padding: 9px 14px; font-weight: 700; font-size: 13px; }
  .btn-primary { background: var(--forest); color: #fff; }
  .btn-soft { background: #EFEAE1; color: var(--ink); }
  .btn-danger { background: #FDE2E2; color: #991B1B; }
  .msg { margin-top: 10px; padding: 10px 12px; border-radius: 9px; font-size: 13px; display: none; }
  .msg.ok { display: block; background: var(--ok-bg); border: 1px solid var(--ok-bd); color: #14532D; }
  .msg.err { display: block; background: var(--err-bg); border: 1px solid var(--err-bd); color: #7F1D1D; }
</style>
</head>
<body>
<header>
  <div>
    <h1>Sign X — ISL Educator Annotation Review</h1>
    <div style="font-size:12px;opacity:.85;">0 labels auto-approved &bull; OCR subtitles are unverified reference only &bull; Backups + audit log created automatically</div>
  </div>
  <div style="display:flex;gap:8px;align-items:center;">
    <span class="pill" id="statsPill">Loading...</span>
    <a class="pill" style="color:#fff;text-decoration:none;" href="/api/media?path=dataset/processed/human_review_v2/signx_u_y_visual_review_v2.pdf" target="_blank">Open U/Y Visual PDF</a>
  </div>
</header>

<div class="layout">
  <aside class="panel">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong style="font-size:14px;">Review Queue</strong>
      <select id="tierFilter" style="width:auto;padding:4px 8px;font-size:12px;">
        <option value="priority_u_y">Priority U / Y (6)</option>
        <option value="all">All Isolated (77)</option>
      </select>
    </div>
    <div class="sample-list" id="sampleList"></div>
  </aside>

  <main class="panel" id="mainPanel">
    <p>Select a candidate clip from the left queue to begin human ISL verification.</p>
  </main>
</div>

<script>
let allItems = [];
let selectedId = null;

async function loadQueue() {
  const res = await fetch('/api/review/candidates');
  const data = await res.json();
  allItems = data.candidates || [];
  document.getElementById('statsPill').textContent = `Approved: ${data.approved_count} / ${data.total_count} (Priority U/Y first)`;
  if (!selectedId && allItems.length > 0) selectedId = allItems[0].sample_id;
  renderList();
  renderDetail();
}

function badgeClass(st) {
  const s = (st || '').toLowerCase();
  if (s === 'approved') return 'Approved';
  if (s === 'rejected') return 'Rejected';
  if (s.includes('trim')) return 'Trim';
  return '';
}

function renderList() {
  const filter = document.getElementById('tierFilter').value;
  const shown = filter === 'priority_u_y' ? allItems.filter(x => x.priority_tier === 'priority_u_y') : allItems;
  const listEl = document.getElementById('sampleList');
  listEl.innerHTML = '';
  for (const item of shown) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'item' + (item.sample_id === selectedId ? ' active' : '');
    btn.onclick = () => { selectedId = item.sample_id; renderList(); renderDetail(); };
    btn.innerHTML = `
      <div class="item-top">
        <span>${item.sample_id} (${item.video_id})</span>
        <span class="badge ${badgeClass(item.approval_status)}">${item.approval_status}</span>
      </div>
      <div class="item-sub">Unverified OCR: "${item.unverified_candidate_label}" &bull; Verified: ${item.final_verified_label || '<em>blank</em>'}</div>
    `;
    listEl.appendChild(btn);
  }
}

function renderDetail() {
  const item = allItems.find(x => x.sample_id === selectedId);
  const el = document.getElementById('mainPanel');
  if (!item) { el.innerHTML = '<p>No sample selected.</p>'; return; }

  const clipUrl = item.clip_path ? `/api/media?path=${encodeURIComponent(item.clip_path)}` : '';
  const sheetPath = item.contact_sheet_path || item.frames_path;
  const sheetUrl = sheetPath ? `/api/media?path=${encodeURIComponent(sheetPath)}` : '';
  const framesUrl = item.frames_path ? `/api/media?path=${encodeURIComponent(item.frames_path)}` : '';

  el.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
      <h2 style="margin:0;font-size:18px;">${item.sample_id} &mdash; Video ${item.video_id} (Track ${item.track_id ?? '-'})</h2>
      <span class="badge ${badgeClass(item.approval_status)}">Current Status: ${item.approval_status}</span>
    </div>

    <div class="warn-box">
      <strong>UNVERIFIED MACHINE OCR REFERENCE ONLY (NEVER TREAT AS ISL GROUND TRUTH)</strong>
      <div style="margin-top:4px;font-size:13px;">
        Candidate OCR Tag: <code>${item.unverified_candidate_label || '(none)'}</code>
        &nbsp;|&nbsp; Raw OCR Text: <code>${item.unverified_ocr_text || '(none)'}</code>
        &nbsp;|&nbsp; Hands: <b>${item.frames_with_hands} frames</b> (${item.handedness_pattern || 'unknown'})
      </div>
      ${item.ai_provisional_note ? `<div style="margin-top:4px;font-size:12px;color:#5A3E00;"><b>Machine Audit Note:</b> ${item.ai_provisional_note}</div>` : ''}
    </div>

    <div class="media-grid">
      <div>
        <label>Candidate Video Clip</label>
        ${item.clip_exists ? `<video controls muted loop playsinline src="${clipUrl}"></video>` : '<div style="padding:18px;background:#eee;border-radius:8px;">Clip file unavailable</div>'}
      </div>
      <div>
        <label>Temporal Contact Sheet / Representative Frames</label>
        ${(item.contact_sheet_exists || item.frames_exists) ? `<img class="sheet" src="${sheetUrl || framesUrl}" alt="Temporal frames" />` : '<div style="padding:18px;background:#eee;border-radius:8px;">Contact sheet unavailable</div>'}
      </div>
    </div>

    <div class="ts-grid">
      <div><label>Original Window</label><div>${item.original_start_sec ?? '-'}s &ndash; ${item.original_end_sec ?? '-'}s</div></div>
      <div><label>Proposed Boundary Window</label><div>${item.proposed_start_sec !== null ? `${item.proposed_start_sec}s &ndash; ${item.proposed_end_sec}s` : 'N/A (No clean trim)'}</div></div>
      <div><label>Proposed Action</label><div><b>${item.proposed_boundary_action || 'Pending visual check'}</b></div></div>
      <div style="display:flex;gap:6px;align-items:end;flex-wrap:wrap;">
        <button type="button" class="btn-soft" onclick="applyOrigBounds()">Use Original Bounds</button>
        ${item.proposed_start_sec !== null ? `<button type="button" class="btn-soft" onclick="applyPropBounds()">Use Proposed Bounds</button>` : ''}
      </div>
    </div>

    <form id="reviewForm" onsubmit="submitDecision(event)">
      <div class="row-2">
        <div>
          <label>1. Gesture visually confirmed? *</label>
          <select id="f_vis">
            ${['Pending human confirmation','Yes','No','Uncertain'].map(o => `<option value="${o}" ${item.gesture_visually_confirmed===o?'selected':''}>${o}</option>`).join('')}
          </select>
        </div>
        <div>
          <label>2. Correct ISL meaning? *</label>
          <select id="f_isl">
            ${['Pending human confirmation','Yes','No','Uncertain'].map(o => `<option value="${o}" ${item.correct_isl_meaning===o?'selected':''}>${o}</option>`).join('')}
          </select>
        </div>
      </div>

      <div class="row-2">
        <div>
          <label>3. Final verified label * (Must be typed manually if Approved)</label>
          <input id="f_lbl" value="${item.final_verified_label}" placeholder="Leave blank unless visually confirmed as real ISL" />
        </div>
        <div>
          <label>4. Signer ID * (Known creator e.g. @silentsigns111 or Signer_02)</label>
          <input id="f_signer" value="${item.signer_id}" placeholder="@silentsigns111" />
        </div>
      </div>

      <div class="row-2">
        <div>
          <label>5. Confirmed start time (sec) *</label>
          <input id="f_start" type="number" step="0.01" value="${item.confirmed_start_time ?? ''}" placeholder="e.g. 40.85" />
        </div>
        <div>
          <label>6. Confirmed end time (sec) *</label>
          <input id="f_end" type="number" step="0.01" value="${item.confirmed_end_time ?? ''}" placeholder="e.g. 43.75" />
        </div>
      </div>

      <div class="row-2">
        <div>
          <label>7. Boundary Confirmation Flag</label>
          <select id="f_use_prop">
            ${['','Yes','No','Custom'].map(o => `<option value="${o}" ${item.use_proposed_boundaries===o?'selected':''}>${o || '(Not specified)'}</option>`).join('')}
          </select>
        </div>
        <div>
          <label>8. Approval status *</label>
          <select id="f_status">
            ${['Pending','Trim Needed','Needs Review','Uncertain','Rejected','Approved'].map(o => `<option value="${o}" ${item.approval_status===o?'selected':''}>${o}</option>`).join('')}
          </select>
        </div>
      </div>

      <div>
        <label>Reviewer notes</label>
        <textarea id="f_notes" rows="2">${item.reviewer_notes}</textarea>
      </div>

      <div class="btn-bar">
        <button type="submit" class="btn-primary">Save Decision to CSV</button>
        <button type="button" class="btn-soft" onclick="markStatus('Uncertain')">Mark Uncertain</button>
        <button type="button" class="btn-danger" onclick="markStatus('Rejected')">Mark Rejected</button>
      </div>
      <div id="saveMsg" class="msg"></div>
    </form>
  `;
}

function applyOrigBounds() {
  const item = allItems.find(x => x.sample_id === selectedId);
  if (!item) return;
  document.getElementById('f_start').value = item.original_start_sec ?? '';
  document.getElementById('f_end').value = item.original_end_sec ?? '';
  document.getElementById('f_use_prop').value = 'No';
}

function applyPropBounds() {
  const item = allItems.find(x => x.sample_id === selectedId);
  if (!item || item.proposed_start_sec === null) return;
  document.getElementById('f_start').value = item.proposed_start_sec;
  document.getElementById('f_end').value = item.proposed_end_sec;
  document.getElementById('f_use_prop').value = 'Yes';
}

function markStatus(st) {
  document.getElementById('f_status').value = st;
  document.getElementById('reviewForm').requestSubmit();
}

async function submitDecision(ev) {
  ev.preventDefault();
  const msgEl = document.getElementById('saveMsg');
  msgEl.className = 'msg';
  const sVal = document.getElementById('f_start').value;
  const eVal = document.getElementById('f_end').value;
  const payload = {
    sample_id: selectedId,
    gesture_visually_confirmed: document.getElementById('f_vis').value,
    correct_isl_meaning: document.getElementById('f_isl').value,
    final_verified_label: document.getElementById('f_lbl').value,
    signer_id: document.getElementById('f_signer').value,
    confirmed_start_time: sVal === '' ? null : Number(sVal),
    confirmed_end_time: eVal === '' ? null : Number(eVal),
    use_proposed_boundaries: document.getElementById('f_use_prop').value,
    approval_status: document.getElementById('f_status').value,
    reviewer_notes: document.getElementById('f_notes').value,
  };
  const res = await fetch('/api/review/decision', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  if (!res.ok) {
    msgEl.className = 'msg err';
    msgEl.textContent = body.detail || 'Save blocked by verification rules.';
    return;
  }
  msgEl.className = 'msg ok';
  msgEl.textContent = `Saved ${body.sample_id} (${body.approval_status}). Backup & audit log recorded.`;
  await loadQueue();
}

document.getElementById('tierFilter').addEventListener('change', renderList);
loadQueue();
</script>
</body>
</html>"""


def create_review_app(
    approved_csv: Path = DEFAULT_APPROVED_CSV,
    review_xlsx: Path = DEFAULT_REVIEW_XLSX,
    validated_xlsx: Path = DEFAULT_VALIDATED_XLSX,
    inventory_csv: Path = INVENTORY_DIR / "dataset_inventory.csv",
    audit_log_path: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
) -> FastAPI:
    """Create a FastAPI review app bound cleanly to the specified CSV, Excel, and log paths."""
    app = FastAPI(title="Sign X Human Annotation Review", version="1.0.0")
    csv_path = Path(approved_csv)
    log_path = Path(audit_log_path) if audit_log_path else csv_path.parent / "review_audit_log.jsonl"
    bak_dir = Path(backup_dir) if backup_dir else csv_path.parent / "backups"
    durations = _load_video_durations(inventory_csv)

    @app.get("/", response_class=HTMLResponse)
    def review_home():
        return HTMLResponse(_render_ui_html())

    @app.get("/api/review/candidates")
    def list_candidates():
        catalog = _load_candidates_catalog(csv_path, review_xlsx, validated_xlsx)
        approved_cnt = sum(1 for c in catalog if _clean_str(c["approval_status"]).lower() == "approved")
        return {
            "total_count": len(catalog),
            "approved_count": approved_cnt,
            "candidates": catalog,
        }

    @app.get("/api/media")
    def get_media_file(path: str = Query(...)):
        rel = Path(path)
        target = (PROJECT_ROOT / rel).resolve()
        proc_root = PROCESSED_DIR.resolve()
        try:
            target.relative_to(proc_root)
        except ValueError:
            raise HTTPException(status_code=403, detail="Access denied outside dataset/processed/")
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail=f"Media file not found: {path}")
        return FileResponse(str(target))

    @app.post("/api/review/decision")
    def save_review_decision(req: ReviewDecisionRequest):
        catalog = _load_candidates_catalog(csv_path, review_xlsx, validated_xlsx)
        item = next((c for c in catalog if c["sample_id"] == req.sample_id), None)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Unknown Sample ID: {req.sample_id}")

        vid_dur = durations.get(item["video_id"])
        errors = validate_review_decision(req, video_duration=vid_dur)
        if errors:
            raise HTTPException(status_code=422, detail=" | ".join(errors))

        if not csv_path.exists():
            raise HTTPException(status_code=500, detail=f"Target CSV missing: {csv_path}")

        # 1. Create timestamped backup before editing CSV
        bak_dir.mkdir(parents=True, exist_ok=True)
        ts_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        bak_path = bak_dir / f"approved_annotations_backup_{ts_slug}_{req.sample_id}.csv"
        shutil.copy2(csv_path, bak_path)

        # 2. Load CSV preserving unrelated rows untouched
        df = pd.read_csv(csv_path, keep_default_na=False)
        for col in TEMPLATE_COLUMNS:
            if col not in df.columns:
                df[col] = ""

        mask = df["Sample ID"].astype(str).str.strip() == req.sample_id
        prev_state: Dict[str, Any] = {}
        if mask.any():
            row_idx = int(df.index[mask][0])
            prev_state = df.loc[row_idx].to_dict()
        else:
            # Append new row from catalog (e.g., from Likely_Valid_Isolated_77) without touching prior rows
            new_row = {col: "" for col in df.columns}
            new_row.update(
                {
                    "Sample ID": req.sample_id,
                    "Video ID": item["video_id"],
                    "Track ID": item["track_id"] if item["track_id"] is not None else "",
                    "Candidate Label (Unverified)": item["unverified_candidate_label"],
                    "Start Time (sec)": item["original_start_sec"] if item["original_start_sec"] is not None else "",
                    "End Time (sec)": item["original_end_sec"] if item["original_end_sec"] is not None else "",
                    "Proposed Start Time (sec)": item["proposed_start_sec"] if item["proposed_start_sec"] is not None else "",
                    "Proposed End Time (sec)": item["proposed_end_sec"] if item["proposed_end_sec"] is not None else "",
                    "Proposed Boundary Action": item["proposed_boundary_action"],
                }
            )
            df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
            row_idx = len(df) - 1

        # Update ONLY human-decision columns on the target row
        df.loc[row_idx, "Gesture visually confirmed?"] = _clean_str(req.gesture_visually_confirmed)
        df.loc[row_idx, "Correct ISL meaning?"] = _clean_str(req.correct_isl_meaning)
        df.loc[row_idx, "Final verified label"] = _clean_str(req.final_verified_label)
        df.loc[row_idx, "Signer ID"] = _clean_str(req.signer_id)
        df.loc[row_idx, "Confirmed Start Time (sec)"] = (
            "" if req.confirmed_start_time is None else round(float(req.confirmed_start_time), 3)
        )
        df.loc[row_idx, "Confirmed End Time (sec)"] = (
            "" if req.confirmed_end_time is None else round(float(req.confirmed_end_time), 3)
        )
        df.loc[row_idx, "Use Proposed Boundaries?"] = _clean_str(req.use_proposed_boundaries)
        df.loc[row_idx, "Approval status"] = _clean_str(req.approval_status)
        df.loc[row_idx, "Reviewer notes"] = _clean_str(req.reviewer_notes)

        df.to_csv(csv_path, index=False, encoding="utf-8")

        # 3. Append immutable audit log entry
        log_path.parent.mkdir(parents=True, exist_ok=True)
        audit_entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "sample_id": req.sample_id,
            "approval_status": _clean_str(req.approval_status),
            "final_verified_label": _clean_str(req.final_verified_label),
            "gesture_visually_confirmed": _clean_str(req.gesture_visually_confirmed),
            "correct_isl_meaning": _clean_str(req.correct_isl_meaning),
            "signer_id": _clean_str(req.signer_id),
            "confirmed_start_time": req.confirmed_start_time,
            "confirmed_end_time": req.confirmed_end_time,
            "backup_file": str(bak_path),
            "previous_state": prev_state,
        }
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")

        return {
            "success": True,
            "sample_id": req.sample_id,
            "approval_status": _clean_str(req.approval_status),
            "backup_file": str(bak_path),
            "audit_log": str(log_path),
        }

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local Sign X human annotation review app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--approved-csv", type=Path, default=DEFAULT_APPROVED_CSV)
    args = parser.parse_args()

    import uvicorn

    app = create_review_app(approved_csv=args.approved_csv)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
