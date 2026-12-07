"""End-to-end integration tests for Sign X backend, temporal adapter, and recorded clips."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient

APP_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = APP_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.ml.inference import InferenceEngine, set_inference_engine
from app.ml.model_adapter import ModelAdapter
from app.ml.temporal_adapter import (
    MaskedRecurrentSignClassifier,
    TemporalSignAdapter,
    TemporalSessionBuffer,
    build_signx_frame_features_139,
)

SIGNX_LAB_ROOT = (
    (APP_ROOT / "SignX-AI-Lab")
    if (APP_ROOT / "SignX-AI-Lab").exists()
    else (APP_ROOT.parents[1] / "SignX-AI-Lab")
)


def _make_sample_hand(scale: float = 0.2, offset_x: float = 0.5) -> List[Dict[str, float]]:
    pts = []
    # Wrist
    pts.append({"x": offset_x, "y": 0.7, "z": 0.0})
    for i in range(1, 21):
        # Middle MCP is idx 9 -> distance >= scale
        y = 0.7 - (scale if i == 9 else 0.05 * (i % 5 + 1))
        x = offset_x + 0.02 * ((i - 1) // 4)
        pts.append({"x": float(x), "y": float(y), "z": float(-0.01 * (i % 3))})
    return pts


def _make_synthetic_temporal_bundle(bundle_dir: Path, arch: str = "gru") -> Path:
    bundle_dir.mkdir(parents=True, exist_ok=True)
    classes = ["SYN_U", "SYN_Y"]
    torch.manual_seed(42)
    model = MaskedRecurrentSignClassifier(
        rnn_type=arch,
        input_dim=139,
        hidden_dim=16,
        num_classes=len(classes),
        num_layers=2,
        dropout=0.1,
    )
    torch.save(
        {
            "model_state_dict": model.state_dict(),
            "architecture": arch,
            "input_dim": 139,
            "hidden_dim": 16,
            "num_layers": 2,
            "dropout": 0.1,
            "num_classes": len(classes),
            "classes": classes,
            "max_seq_len": 30,
            "min_palm_scale": 0.02,
        },
        bundle_dir / "signx_temporal_model.pt",
    )
    (bundle_dir / "class_mapping.json").write_text(
        json.dumps(
            {
                "num_classes": 2,
                "label_to_index": {"SYN_U": 0, "SYN_Y": 1},
                "index_to_label": {"0": "SYN_U", "1": "SYN_Y"},
            }
        ),
        encoding="utf-8",
    )
    (bundle_dir / "inference_config.json").write_text(
        json.dumps(
            {
                "architecture": arch,
                "input_dim": 139,
                "max_seq_len": 30,
                "min_valid_frames": 5,
                "min_palm_scale": 0.02,
                "default_confidence_threshold": 0.45,
            }
        ),
        encoding="utf-8",
    )
    (bundle_dir / "preprocessing_config.json").write_text(
        json.dumps({"single_signer": True, "palm_scale_mode": "3d"}), encoding="utf-8"
    )
    return bundle_dir


def test_default_model_loading_preserves_rf_fallback() -> None:
    """Default ModelAdapter preserves RF .joblib fallback when no validated temporal bundle is installed."""
    adapter = ModelAdapter()
    assert adapter.is_loaded is True
    assert adapter._framework == "scikit-learn"
    assert len(adapter.get_classes()) == 40
    info = adapter.get_model_info()
    assert info["model_status"] == "loaded"
    metrics_path = BACKEND_DIR / "model" / "trained_model" / "evaluation_metrics.json"
    expected_pct = f"{json.loads(metrics_path.read_text(encoding='utf-8'))['accuracy'] * 100:.2f}%"
    assert expected_pct in info["accuracy"]


def test_temporal_bundle_loading_lstm_and_gru(tmp_path: Path) -> None:
    """TemporalSignAdapter and ModelAdapter load both validated LSTM and GRU bundles cleanly."""
    for arch in ("lstm", "gru"):
        bdir = _make_synthetic_temporal_bundle(tmp_path / f"bundle_{arch}", arch=arch)
        adapter = ModelAdapter(temporal_dir=str(bdir))
        assert adapter.is_loaded is True
        assert adapter._framework == "signx_temporal"
        assert adapter.get_classes() == ["SYN_U", "SYN_Y"]
        info = adapter.get_model_info()
        assert arch.upper() in info["model_type"]
        assert info["single_signer_warning"] is True


def test_feature_shape_normalization_and_missing_hands() -> None:
    """Verify 139-D 3D palm-scale normalization, wrist origin zeroing, and missing-hand gating."""
    left_pts = np.array([[p["x"], p["y"], p["z"]] for p in _make_sample_hand(0.2, 0.6)], dtype=np.float32)
    right_pts = np.array([[p["x"], p["y"], p["z"]] for p in _make_sample_hand(0.25, 0.3)], dtype=np.float32)

    feat_both, ok_both = build_signx_frame_features_139(left_pts, right_pts)
    assert ok_both is True
    assert feat_both.shape == (139,)
    assert np.all(np.isfinite(feat_both))
    # Wrist-relative origin must stay strictly zero
    assert np.allclose(feat_both[10:13], 0.0)
    assert np.allclose(feat_both[73:76], 0.0)
    assert np.allclose(feat_both[136:139], [1.0, 1.0, 1.0])

    # Left hand missing -> left features and inter-hand displacement must be 0.0
    feat_r_only, ok_r = build_signx_frame_features_139(None, right_pts)
    assert ok_r is True
    assert np.all(feat_r_only[0:3] == 0.0)
    assert np.all(feat_r_only[6:10] == 0.0)
    assert np.all(feat_r_only[10:73] == 0.0)
    assert np.allclose(feat_r_only[136:139], [0.0, 1.0, 0.0])

    # Both hands absent -> all zeros & hand_detected=False
    feat_none, ok_none = build_signx_frame_features_139(None, None)
    assert ok_none is False
    assert np.all(feat_none == 0.0)


def test_sequence_padding_and_missing_streak_reset() -> None:
    """Verify TemporalSessionBuffer padding, exact valid_len/masks, and 5-frame empty streak reset."""
    buf = TemporalSessionBuffer(max_seq_len=30, empty_streak_reset=5)
    left_pts = np.array([[p["x"], p["y"], p["z"]] for p in _make_sample_hand()], dtype=np.float32)
    feat, _ = build_signx_frame_features_139(left_pts, None)

    for _ in range(7):
        buf.push_frame(feat, hand_detected=True)
    seq, valid_len, mask = buf.to_padded_tensors()
    assert seq.shape == (30, 139)
    assert valid_len == 7
    assert bool(mask[:7].all())
    assert not bool(mask[7:].any())
    assert np.all(seq[7:] == 0.0)

    # 5 consecutive empty frames clear stale buffer
    for _ in range(5):
        buf.push_frame(np.zeros(139, dtype=np.float32), hand_detected=False)
    _, len_after, mask_after = buf.to_padded_tensors()
    assert len_after == 0
    assert not bool(mask_after.any())


def test_api_endpoints_thresholds_duplicate_suppression_and_recorded_clip(tmp_path: Path) -> None:
    """End-to-end API test via TestClient covering temporal buffering, threshold, no-hand, duplicate suppression, and recorded clip."""
    bdir = _make_synthetic_temporal_bundle(tmp_path / "bundle_api", arch="gru")
    orig_adapter = ModelAdapter(temporal_dir=str(bdir))
    engine = InferenceEngine(
        confidence_threshold=0.45,
        stability_threshold=2,
        cooldown_seconds=5.0,
        model_adapter=orig_adapter,
    )
    set_inference_engine(engine)
    client = TestClient(app)

    try:
        # 1. Incomplete gesture frames (<5) return insufficient_frames, never hallucinating a sign
        hand = _make_sample_hand()
        for step in range(1, 5):
            r = client.post(
                "/api/translate/predict",
                json={"hands": [{"landmarks": hand, "handedness": "Left"}], "session_id": "s1"},
            )
            assert r.status_code == 200
            body = r.json()
            assert body["prediction_status"] == "insufficient_frames"
            assert body["valid_frames"] == step
            assert body["sign"] is None
            assert body["accepted"] is False

        # 2. High confidence threshold rejects uncertain predictions
        r_unc = client.post(
            "/api/translate/predict",
            json={
                "hands": [{"landmarks": hand, "handedness": "Left"}],
                "session_id": "s1",
                "confidence_threshold": 0.999,
            },
        )
        assert r_unc.status_code == 200
        b_unc = r_unc.json()
        assert b_unc["prediction_status"] == "uncertain"
        assert b_unc["sign"] is None
        assert b_unc["accepted"] is False

        # 3. Permissive threshold allows recognition + stability + duplicate suppression
        recognized_count = 0
        suppressed_seen = False
        for _ in range(4):
            r_ok = client.post(
                "/api/translate/predict",
                json={
                    "hands": [{"landmarks": hand, "handedness": "Left"}],
                    "session_id": "s1",
                    "confidence_threshold": 0.10,
                },
            )
            assert r_ok.status_code == 200
            b_ok = r_ok.json()
            assert b_ok["success"] is True
            assert b_ok["sign"] in {"SYN_U", "SYN_Y"}
            assert b_ok["predicted_label"] == b_ok["sign"]
            if b_ok["accepted"]:
                recognized_count += 1
            if b_ok["prediction_status"] == "duplicate_suppressed":
                suppressed_seen = True

        assert recognized_count == 1
        assert suppressed_seen is True

        # 4. No-hand blank frame via /api/translate/frame returns no_detection gracefully
        blank = np.zeros((120, 120, 3), dtype=np.uint8)
        ok_enc, buf = cv2.imencode(".jpg", blank)
        assert ok_enc
        blank_b64 = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
        r_blank = client.post(
            "/api/translate/frame",
            json={"frame": blank_b64, "session_id": "s_blank"},
        )
        assert r_blank.status_code == 200
        b_blank = r_blank.json()
        assert b_blank["hand_detected"] is False
        assert b_blank["detected"] is False
        assert b_blank["status"] == "no_detection"
        assert b_blank["sign"] is None
        assert b_blank["label"] is None

        # 5. Repeatable recorded clip test (actual SignX gallery video frames via OpenCV -> /api/translate/frame)
        clip_path = SIGNX_LAB_ROOT / "dataset" / "processed" / "review_gallery" / "u__b2c7c0" / "V09_T006_clip.mp4"
        if clip_path.exists():
            cap = cv2.VideoCapture(str(clip_path))
            assert cap.isOpened()
            client.post("/api/translate/session/reset", json={"session_id": "clip_v09"})
            clip_responses = []
            for _ in range(8):
                ok_f, frame = cap.read()
                if not ok_f:
                    break
                _, enc = cv2.imencode(".jpg", frame)
                b64 = "data:image/jpeg;base64," + base64.b64encode(enc.tobytes()).decode("ascii")
                resp = client.post(
                    "/api/translate/frame",
                    json={"frame": b64, "session_id": "clip_v09", "confidence_threshold": 0.10},
                )
                assert resp.status_code == 200
                clip_responses.append(resp.json())
            cap.release()
            assert len(clip_responses) >= 6
            assert any(r["hand_detected"] for r in clip_responses)

        # 6. Status and Session Reset endpoints match contract
        st = client.get("/api/translate/status", params={"session_id": "s1"})
        assert st.status_code == 200
        assert st.json()["model_loaded"] is True
        rst = client.post("/api/translate/session/reset", json={"session_id": "s1"})
        assert rst.status_code == 200
        assert rst.json()["sentence"] == ""
    finally:
        set_inference_engine(None)


def test_frontend_contract_files_present_and_compatible() -> None:
    """Verify Sign X frontend service, hook, and camera capture files preserve expected contracts."""
    ts_service = (APP_ROOT / "frontend" / "src" / "services" / "translatorService.ts").read_text(encoding="utf-8")
    hook_mp = (APP_ROOT / "frontend" / "src" / "hooks" / "useMediaPipeHands.ts").read_text(encoding="utf-8")
    hook_cam = (APP_ROOT / "frontend" / "src" / "hooks" / "useCamera.ts").read_text(encoding="utf-8")

    assert "/api/translate/predict" in ts_service
    assert "predictLandmarks" in ts_service
    assert "predictSign" in ts_service
    assert "multiHandedness" in hook_mp
    assert "insufficient_frames" in hook_mp
    assert "getUserMedia" in hook_cam
    assert "captureFrame" in hook_cam


def test_cross_repo_139_feature_parity_with_signx_ai_lab() -> None:
    """Verify live backend build_signx_frame_features_139 equals training build_frame_features minus col 136."""
    pq_path = SIGNX_LAB_ROOT / "dataset" / "processed" / "landmarks" / "V05_video_05_hand_landmarks.parquet"
    scripts_dir = SIGNX_LAB_ROOT / "scripts"
    if not (pq_path.exists() and scripts_dir.exists()):
        pytest.skip("SignX-AI-Lab landmark parquet not found")

    import pandas as pd

    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from preprocess_dataset import build_frame_features

    df = pd.read_parquet(pq_path)
    sub = df[df["left_present"] & (df["timestamp_sec"] >= 40.85) & (df["timestamp_sec"] <= 41.5)].head(5)
    assert len(sub) > 0

    train_140 = build_frame_features(sub, palm_scale_mode="3d")
    nomask_indices = list(range(136)) + [137, 138, 139]
    train_139 = train_140[:, nomask_indices]

    for row_idx, (_, row) in enumerate(sub.iterrows()):
        l_pts = (
            np.array(
                [[row[f"left_lm{i:02d}_x"], row[f"left_lm{i:02d}_y"], row[f"left_lm{i:02d}_z"]] for i in range(21)],
                dtype=np.float32,
            )
            if bool(row["left_present"])
            else None
        )
        r_pts = (
            np.array(
                [[row[f"right_lm{i:02d}_x"], row[f"right_lm{i:02d}_y"], row[f"right_lm{i:02d}_z"]] for i in range(21)],
                dtype=np.float32,
            )
            if bool(row["right_present"])
            else None
        )
        live_139, hand_ok = build_signx_frame_features_139(l_pts, r_pts, min_palm_scale=0.02)
        assert hand_ok is True
        assert np.allclose(live_139, train_139[row_idx], atol=1e-5)


class _TestOnlyMockTemporalAdapter(TemporalSignAdapter):
    """Test-only mock adapter returning deterministic probabilities (explicitly tagged is_mock)."""

    def __init__(self, classes: List[str], probs: List[float]) -> None:
        super().__init__(bundle_dir=None)
        self.classes = list(classes)
        self.model = object()  # non-None sentinel
        self.is_loaded = True
        self._fixed_probs = np.array([probs], dtype=np.float32)

    def predict_sequence(self, seq_tx139: np.ndarray, valid_len: int, mask_t: np.ndarray):
        if valid_len < self.min_valid_frames:
            return None
        return self._fixed_probs


class _TestOnlyMockModelAdapter(ModelAdapter):
    """Wraps _TestOnlyMockTemporalAdapter strictly for API integration tests (never production)."""

    def __init__(self, classes: List[str], probs: List[float]) -> None:
        self.model_path = None
        self.temporal_dir = None
        self.temporal_adapter = _TestOnlyMockTemporalAdapter(classes, probs)
        self.model = self.temporal_adapter.model
        self.classes = list(classes)
        self.is_loaded = True
        self._framework = "signx_temporal"
        self._model_format = ".mock"
        self._mean = None
        self._std = None
        self._history_buffer = []
        self.is_mock = True


def test_sequence_interface_and_mock_api_schema_validation() -> None:
    """Test TemporalSignAdapter.predict_landmark_sequence, /api/translate/sequence, and HTTP 422 validation."""
    # Direct unit test of uninitialized adapter (no fake hallucinated predictions)
    unloaded = TemporalSignAdapter()
    res_unloaded = unloaded.predict_landmark_sequence([{"landmarks": _make_sample_hand()}])
    assert res_unloaded["success"] is False
    assert res_unloaded["detected"] is False
    assert res_unloaded["status"] == "model_not_loaded"
    assert res_unloaded["label"] is None

    mock_adapter = _TestOnlyMockModelAdapter(["MOCK_U", "MOCK_Y"], [0.91, 0.09])
    engine = InferenceEngine(
        confidence_threshold=0.60,
        stability_threshold=1,
        cooldown_seconds=5.0,
        model_adapter=mock_adapter,
    )
    set_inference_engine(engine)
    client = TestClient(app)

    try:
        hand = _make_sample_hand()

        # 1. Input validation checks (HTTP 422 / 400)
        assert client.post("/api/translate/sequence", json={"sequence": []}).status_code == 422
        assert client.post("/api/translate/predict", json={"landmarks": hand[:5]}).status_code == 422
        assert client.post("/api/translate/predict", json={"landmarks": hand, "confidence_threshold": 1.5}).status_code == 422
        assert client.post("/api/translate/predict", json={}).status_code == 400

        # 2. Sequence with only missing-hand frames -> no_detection
        r_empty_seq = client.post(
            "/api/translate/sequence",
            json={"sequence": [{"landmarks": []}, {"left_hand": None, "right_hand": None}]},
        )
        assert r_empty_seq.status_code == 200
        b_empty = r_empty_seq.json()
        assert b_empty["detected"] is False
        assert b_empty["status"] == "no_detection"
        assert b_empty["label"] is None
        assert b_empty["is_mock"] is True

        # 3. Sequence with <5 valid frames -> insufficient_frames
        r_short = client.post(
            "/api/translate/sequence",
            json={"sequence": [{"landmarks": hand}, {"landmarks": []}, {"landmarks": hand}]},
        )
        assert r_short.status_code == 200
        b_short = r_short.json()
        assert b_short["detected"] is True
        assert b_short["status"] == "insufficient_frames"
        assert b_short["valid_frames"] == 2
        assert b_short["label"] is None

        # 4. Valid 7-frame sequence (5 valid + 2 missing-hand frames) -> recognized MOCK_U cleanly
        mixed_seq = [{"landmarks": hand}, {"landmarks": []}, {"landmarks": hand}] * 2 + [{"landmarks": hand}]
        # 5 valid hands inside mixed_seq (index 0,2,3,5,6)
        r_valid = client.post(
            "/api/translate/sequence",
            json={"sequence": mixed_seq, "confidence_threshold": 0.70, "session_id": "seq_mock"},
        )
        assert r_valid.status_code == 200
        b_valid = r_valid.json()
        assert set(["success", "detected", "label", "confidence", "status", "message"]).issubset(b_valid.keys())
        assert b_valid["success"] is True
        assert b_valid["detected"] is True
        assert b_valid["label"] == "MOCK_U"
        assert b_valid["confidence"] == pytest.approx(0.91, abs=1e-4)
        assert b_valid["status"] == "recognized"
        assert b_valid["valid_frames"] == 5
        assert b_valid["is_mock"] is True

        # 5. Raising threshold above mock probability 0.91 -> uncertain
        r_unc = client.post(
            "/api/translate/sequence",
            json={"sequence": mixed_seq, "confidence_threshold": 0.95, "session_id": "seq_mock_low"},
        )
        assert r_unc.status_code == 200
        b_unc = r_unc.json()
        assert b_unc["detected"] is True
        assert b_unc["label"] is None
        assert b_unc["status"] == "uncertain"
        assert b_unc["is_mock"] is True
    finally:
        set_inference_engine(None)


def test_synthetic_checkpoint_rejected_in_production_mode(tmp_path: Path) -> None:
    """Production TemporalSignAdapter (allow_synthetic=False) must refuse synthetic smoke bundles."""
    bdir = _make_synthetic_temporal_bundle(tmp_path / "synth_bundle", arch="gru")
    (bdir / "experiment_metrics.json").write_text(
        json.dumps({"is_synthetic_smoke_test": True}), encoding="utf-8"
    )
    prod_adapter = TemporalSignAdapter(bdir)  # default allow_synthetic=False
    assert prod_adapter.is_loaded is False

    # ModelAdapter falls back cleanly to legacy RF without crashing or activating synthetic weights
    ma = ModelAdapter(temporal_dir=str(bdir))
    assert ma._framework == "scikit-learn"
    assert ma.get_model_info()["deployment_mode"] == "development_legacy_fallback"


def test_learning_videos_api_lists_and_streams_all_17_videos() -> None:
    """Verify /api/learning/videos exposes all 17 @silentsigns111 videos with HTTP Range streaming."""
    client = TestClient(app)
    res = client.get("/api/learning/videos")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["total_videos"] == 17
    assert body["creator"] == "@silentsigns111"
    assert body["single_signer"] is True
    assert len(body["videos"]) == 17

    for idx, item in enumerate(body["videos"], start=1):
        vid = f"V{idx:02d}"
        assert item["id"] == vid
        assert item["ocr_labels_verified"] is False
        r_range = client.get(item["stream_url"], headers={"Range": "bytes=0-1023"})
        assert r_range.status_code == 206
        assert r_range.headers["accept-ranges"] == "bytes"
        assert len(r_range.content) == 1024

    assert client.get("/api/learning/videos/V99/stream").status_code == 404


def test_health_reports_temporal_readiness_honestly() -> None:
    """Verify /health reports temporal_model_ready=False in legacy fallback mode."""
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "healthy"
    assert data["temporal_model_ready"] is False
    assert data["deployment_mode"] == "development_legacy_fallback"




