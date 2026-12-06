"""Temporal sequence compatibility adapter for SignX-AI-Lab PyTorch LSTM/GRU bundles.

Guarantees exact training-time feature parity with SignX-AI-Lab Experiment 3 & 4:
- 139 non-mask features per frame (3D wrist-to-middle-MCP palm-scale normalization,
  wrist-relative origin pinned to 0.0, inter-hand displacement & distance, and
  [left_present, right_present, both_present] indicators).
- Session-scoped temporal ring buffer with missing-hand streak handling and
  minimum valid frame gating.
- PyTorch pack_padded_sequence + masked mean/max pooling inference.
"""

from __future__ import annotations

import json
import logging
import os
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn

logger = logging.getLogger(__name__)

NUM_TEMPORAL_FEATURES = 139
DEFAULT_SEQ_LEN = 30
DEFAULT_MIN_PALM_SCALE = 0.02
DEFAULT_MIN_VALID_FRAMES = 5
DEFAULT_EMPTY_STREAK_RESET = 5


class MaskedRecurrentSignClassifier(nn.Module):
    """Bidirectional LSTM or GRU matching SignX_Final_Experiments_3_4.ipynb."""

    def __init__(
        self,
        rnn_type: str = "lstm",
        input_dim: int = NUM_TEMPORAL_FEATURES,
        hidden_dim: int = 32,
        num_classes: int = 2,
        num_layers: int = 2,
        dropout: float = 0.35,
    ) -> None:
        super().__init__()
        self.rnn_type = rnn_type.lower()
        if self.rnn_type not in {"lstm", "gru"}:
            raise ValueError(f"Unsupported architecture '{rnn_type}'; expected 'lstm' or 'gru'.")
        self.in_norm = nn.LayerNorm(input_dim)
        rnn_cls = nn.LSTM if self.rnn_type == "lstm" else nn.GRU
        self.rnn = rnn_cls(
            input_dim,
            hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            bidirectional=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.head = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(hidden_dim * 4, num_classes),
        )

    def forward(
        self, x: torch.Tensor, lengths: torch.Tensor, masks: torch.Tensor
    ) -> torch.Tensor:
        seq_len = x.size(1)
        x = self.in_norm(x)
        packed = nn.utils.rnn.pack_padded_sequence(
            x, lengths.clamp(min=1).cpu(), batch_first=True, enforce_sorted=False
        )
        packed_out, _ = self.rnn(packed)
        out, _ = nn.utils.rnn.pad_packed_sequence(
            packed_out, batch_first=True, total_length=seq_len
        )
        m = masks.unsqueeze(-1).float()
        mean_pool = (out * m).sum(dim=1) / m.sum(dim=1).clamp(min=1.0)
        max_pool = out.masked_fill(~masks.unsqueeze(-1), -1e9).max(dim=1).values
        return self.head(torch.cat([mean_pool, max_pool], dim=-1))


def normalize_hand_coords_array(hand: Any) -> Optional[np.ndarray]:
    """Convert list of dicts ({x,y,z}) or nested sequences into (21, 3) float32 array."""
    if hand is None:
        return None
    if isinstance(hand, np.ndarray):
        arr = hand.astype(np.float32)
        if arr.shape == (63,):
            arr = arr.reshape(21, 3)
        return arr if arr.shape == (21, 3) else None

    if not isinstance(hand, (list, tuple)) or len(hand) != 21:
        return None

    pts: List[List[float]] = []
    for p in hand:
        if isinstance(p, dict):
            pts.append([float(p.get("x", 0.0)), float(p.get("y", 0.0)), float(p.get("z", 0.0))])
        elif isinstance(p, (list, tuple, np.ndarray)) and len(p) >= 2:
            pts.append([float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0])
        else:
            return None
    arr = np.asarray(pts, dtype=np.float32)
    return arr if arr.shape == (21, 3) else None


def parse_hands_payload(
    landmarks_input: Any = None,
    hands_input: Any = None,
    left_hand_input: Any = None,
    right_hand_input: Any = None,
) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """Resolve client hand payloads (structured two-hand or legacy single-hand) into (left_21x3, right_21x3)."""
    left_arr = normalize_hand_coords_array(left_hand_input)
    right_arr = normalize_hand_coords_array(right_hand_input)

    if hands_input and isinstance(hands_input, list):
        unlabeled: List[np.ndarray] = []
        for entry in hands_input:
            if isinstance(entry, dict):
                pts = normalize_hand_coords_array(entry.get("landmarks"))
                side = str(entry.get("handedness", "")).strip().lower()
                if pts is None:
                    continue
                if side == "left" and left_arr is None:
                    left_arr = pts
                elif side == "right" and right_arr is None:
                    right_arr = pts
                else:
                    unlabeled.append(pts)
            else:
                pts = normalize_hand_coords_array(entry)
                if pts is not None:
                    unlabeled.append(pts)
        for pts in unlabeled:
            if left_arr is None:
                left_arr = pts
            elif right_arr is None:
                right_arr = pts

    if left_arr is None and right_arr is None and landmarks_input is not None:
        if (
            isinstance(landmarks_input, list)
            and len(landmarks_input) > 0
            and isinstance(landmarks_input[0], list)
            and len(landmarks_input[0]) == 21
        ):
            # Nested [[21 pts], [21 pts]]
            left_arr = normalize_hand_coords_array(landmarks_input[0])
            if len(landmarks_input) > 1:
                right_arr = normalize_hand_coords_array(landmarks_input[1])
        else:
            left_arr = normalize_hand_coords_array(landmarks_input)

    return left_arr, right_arr


def _palm_normalize_3d(
    pts_21x3: Optional[np.ndarray], min_palm_scale: float = DEFAULT_MIN_PALM_SCALE
) -> Tuple[np.ndarray, np.ndarray, bool]:
    """Compute wrist (3,) and 3D palm-scale-normalized pose (63,) matching SignX-AI-Lab."""
    if pts_21x3 is None:
        return np.zeros(3, dtype=np.float32), np.zeros(63, dtype=np.float32), False
    pts = np.asarray(pts_21x3, dtype=np.float32)
    if pts.shape != (21, 3) or not np.all(np.isfinite(pts)):
        return np.zeros(3, dtype=np.float32), np.zeros(63, dtype=np.float32), False

    bbox_w = float(pts[:, 0].max() - pts[:, 0].min())
    bbox_h = float(pts[:, 1].max() - pts[:, 1].min())
    bbox_max = max(bbox_w, bbox_h)
    bbox_min = min(bbox_w, bbox_h)
    wrist = pts[0].copy()
    rel = pts - wrist
    scale = float(np.linalg.norm(rel[9]))
    if not np.isfinite(scale) or scale < 0.015 or bbox_max < 0.03 or bbox_min < 0.01 or (bbox_max / max(bbox_min, 1e-5)) > 7.5:
        return np.zeros(3, dtype=np.float32), np.zeros(63, dtype=np.float32), False
    if scale < min_palm_scale:
        scale = min_palm_scale
    norm_pts = rel / scale
    norm_pts[0] = 0.0  # pin wrist-relative origin strictly to zero
    return wrist.astype(np.float32), norm_pts.reshape(-1).astype(np.float32), True


def build_signx_frame_features_139(
    left_hand: Optional[np.ndarray] = None,
    right_hand: Optional[np.ndarray] = None,
    min_palm_scale: float = DEFAULT_MIN_PALM_SCALE,
) -> Tuple[np.ndarray, bool]:
    """Build the 139-D SignX-AI-Lab non-mask feature vector for a single live frame."""
    feat = np.zeros(NUM_TEMPORAL_FEATURES, dtype=np.float32)
    l_wrist, l_norm, l_ok = _palm_normalize_3d(left_hand, min_palm_scale=min_palm_scale)
    r_wrist, r_norm, r_ok = _palm_normalize_3d(right_hand, min_palm_scale=min_palm_scale)

    if l_ok:
        feat[0:3] = l_wrist
        feat[10:73] = l_norm
        feat[136] = 1.0  # left_present
    if r_ok:
        feat[3:6] = r_wrist
        feat[73:136] = r_norm
        feat[137] = 1.0  # right_present
    if l_ok and r_ok:
        disp = r_wrist - l_wrist
        feat[6:9] = disp
        feat[9] = float(np.linalg.norm(disp))
        feat[138] = 1.0  # both_present

    hand_detected = l_ok or r_ok
    return feat, hand_detected


class TemporalSessionBuffer:
    """Per-session sliding temporal buffer with missing-hand streak reset."""

    def __init__(
        self,
        max_seq_len: int = DEFAULT_SEQ_LEN,
        empty_streak_reset: int = DEFAULT_EMPTY_STREAK_RESET,
    ) -> None:
        self.max_seq_len = max_seq_len
        self.empty_streak_reset = empty_streak_reset
        self.frames: Deque[np.ndarray] = deque(maxlen=max_seq_len)
        self.empty_streak: int = 0

    def push_frame(self, feat_139: np.ndarray, hand_detected: bool) -> int:
        if hand_detected:
            self.empty_streak = 0
            self.frames.append(feat_139.astype(np.float32))
        else:
            self.empty_streak += 1
            if self.empty_streak >= self.empty_streak_reset:
                self.frames.clear()
        return len(self.frames)

    def to_padded_tensors(
        self,
    ) -> Tuple[np.ndarray, int, np.ndarray]:
        """Return (seq [T, 139], valid_len int, mask [T] bool)."""
        valid_len = len(self.frames)
        seq = np.zeros((self.max_seq_len, NUM_TEMPORAL_FEATURES), dtype=np.float32)
        if valid_len > 0:
            seq[:valid_len] = np.stack(list(self.frames), axis=0)
        mask = np.arange(self.max_seq_len) < valid_len
        return seq, valid_len, mask.astype(bool)

    def reset(self) -> None:
        self.frames.clear()
        self.empty_streak = 0


class TemporalSignAdapter:
    """Loads and executes validated PyTorch LSTM/GRU bundles exported by Experiments 3 & 4."""

    def __init__(self, bundle_dir: Optional[str | Path] = None, allow_synthetic: bool = False) -> None:
        self.bundle_dir = Path(bundle_dir) if bundle_dir else None
        self.allow_synthetic = allow_synthetic
        self.model: Optional[MaskedRecurrentSignClassifier] = None
        self.classes: List[str] = []
        self.is_loaded: bool = False
        self.architecture: str = "lstm"
        self.max_seq_len: int = DEFAULT_SEQ_LEN
        self.min_valid_frames: int = DEFAULT_MIN_VALID_FRAMES
        self.min_palm_scale: float = DEFAULT_MIN_PALM_SCALE
        self.default_confidence_threshold: float = 0.65
        self.preprocessing_config: Dict[str, Any] = {}
        self.experiment_metrics: Dict[str, Any] = {}
        self.single_signer: bool = True

        if self.bundle_dir is not None:
            self.load_bundle(self.bundle_dir, allow_synthetic=self.allow_synthetic)

    def load_bundle(self, bundle_dir: str | Path, allow_synthetic: Optional[bool] = None) -> bool:
        bdir = Path(bundle_dir)
        use_allow_synth = self.allow_synthetic if allow_synthetic is None else allow_synthetic
        model_path = bdir / "signx_temporal_model.pt"
        cmap_path = bdir / "class_mapping.json"
        if not (model_path.exists() and cmap_path.exists()):
            self.is_loaded = False
            return False

        try:
            payload = torch.load(model_path, map_location="cpu", weights_only=True)
        except TypeError:
            payload = torch.load(model_path, map_location="cpu")

        prep_path = bdir / "preprocessing_config.json"
        metrics_path = bdir / "experiment_metrics.json"
        prep_cfg = json.loads(prep_path.read_text(encoding="utf-8")) if prep_path.exists() else {}
        metrics_cfg = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
        is_synthetic = bool(
            payload.get("is_synthetic_smoke_test")
            or prep_cfg.get("is_synthetic_smoke_test")
            or metrics_cfg.get("is_synthetic_smoke_test")
        )
        if is_synthetic and not use_allow_synth:
            logger.warning(
                "Refusing to load synthetic smoke-test bundle (%s) as a production model.",
                bdir,
            )
            self.is_loaded = False
            return False

        cmap = json.loads(cmap_path.read_text(encoding="utf-8"))
        num_classes = int(cmap["num_classes"])
        classes = [cmap["index_to_label"][str(i)] for i in range(num_classes)]

        arch = str(payload.get("architecture", "lstm")).lower()
        input_dim = int(payload.get("input_dim", NUM_TEMPORAL_FEATURES))
        hidden_dim = int(payload.get("hidden_dim", 32))
        num_layers = int(payload.get("num_layers", 2))
        dropout = float(payload.get("dropout", 0.35))

        if input_dim != NUM_TEMPORAL_FEATURES:
            raise ValueError(
                f"Temporal bundle input_dim={input_dim} does not match expected {NUM_TEMPORAL_FEATURES}"
            )

        model = MaskedRecurrentSignClassifier(
            rnn_type=arch,
            input_dim=input_dim,
            hidden_dim=hidden_dim,
            num_classes=num_classes,
            num_layers=num_layers,
            dropout=dropout,
        )
        model.load_state_dict(payload["model_state_dict"], strict=True)
        model.eval()

        inf_path = bdir / "inference_config.json"
        if inf_path.exists():
            inf_cfg = json.loads(inf_path.read_text(encoding="utf-8"))
            self.max_seq_len = int(inf_cfg.get("max_seq_len", payload.get("max_seq_len", DEFAULT_SEQ_LEN)))
            self.min_valid_frames = int(inf_cfg.get("min_valid_frames", DEFAULT_MIN_VALID_FRAMES))
            self.min_palm_scale = float(inf_cfg.get("min_palm_scale", payload.get("min_palm_scale", DEFAULT_MIN_PALM_SCALE)))
            self.default_confidence_threshold = float(inf_cfg.get("default_confidence_threshold", 0.65))
        else:
            self.max_seq_len = int(payload.get("max_seq_len", DEFAULT_SEQ_LEN))
            self.min_palm_scale = float(payload.get("min_palm_scale", DEFAULT_MIN_PALM_SCALE))

        prep_path = bdir / "preprocessing_config.json"
        if prep_path.exists():
            self.preprocessing_config = json.loads(prep_path.read_text(encoding="utf-8"))
            self.single_signer = bool(self.preprocessing_config.get("single_signer", True))

        metrics_path = bdir / "experiment_metrics.json"
        if metrics_path.exists():
            self.experiment_metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

        self.bundle_dir = bdir
        self.model = model
        self.classes = classes
        self.architecture = arch
        self.is_loaded = True
        logger.info(
            "Loaded validated temporal %s bundle from %s (%d classes)",
            arch.upper(),
            bdir,
            len(self.classes),
        )
        return True

    def predict_sequence(
        self, seq_tx139: np.ndarray, valid_len: int, mask_t: np.ndarray
    ) -> Optional[np.ndarray]:
        if not self.is_loaded or self.model is None or valid_len < self.min_valid_frames:
            return None
        with torch.no_grad():
            xb = torch.tensor(seq_tx139[None, ...], dtype=torch.float32)
            lb = torch.tensor([int(valid_len)], dtype=torch.long)
            mb = torch.tensor(mask_t[None, ...], dtype=torch.bool)
            logits = self.model(xb, lb, mb)
            probs = torch.softmax(logits, dim=-1).cpu().numpy()
        return probs

    def predict_landmark_sequence(
        self,
        sequence_frames: List[Any],
        confidence_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Run end-to-end preprocessing, length tracking, and prediction over a landmark sequence."""
        threshold = (
            float(confidence_threshold)
            if confidence_threshold is not None
            else self.default_confidence_threshold
        )
        if not self.is_loaded or self.model is None:
            return {
                "success": False,
                "detected": False,
                "label": None,
                "confidence": 0.0,
                "status": "model_not_loaded",
                "message": "No validated temporal model bundle loaded.",
                "valid_length": 0,
                "top_predictions": [],
            }

        featurized_valid: List[np.ndarray] = []
        for frame_item in sequence_frames:
            if isinstance(frame_item, dict):
                l_pts, r_pts = parse_hands_payload(
                    landmarks_input=frame_item.get("landmarks"),
                    hands_input=frame_item.get("hands"),
                    left_hand_input=frame_item.get("left_hand"),
                    right_hand_input=frame_item.get("right_hand"),
                )
            else:
                l_pts, r_pts = parse_hands_payload(landmarks_input=frame_item)
            feat_139, hand_ok = build_signx_frame_features_139(
                l_pts, r_pts, min_palm_scale=self.min_palm_scale
            )
            if hand_ok:
                featurized_valid.append(feat_139)

        raw_valid_count = len(featurized_valid)
        if raw_valid_count == 0:
            return {
                "success": False,
                "detected": False,
                "label": None,
                "confidence": 0.0,
                "status": "no_detection",
                "message": "No valid hands detected across sequence frames.",
                "valid_length": 0,
                "top_predictions": [],
            }

        if raw_valid_count < self.min_valid_frames:
            return {
                "success": False,
                "detected": True,
                "label": None,
                "confidence": 0.0,
                "status": "insufficient_frames",
                "message": f"Insufficient valid hand frames ({raw_valid_count}/{self.min_valid_frames}).",
                "valid_length": raw_valid_count,
                "top_predictions": [],
            }

        stacked = np.stack(featurized_valid, axis=0).astype(np.float32)
        if len(stacked) >= self.max_seq_len:
            idx = np.linspace(0, len(stacked) - 1, num=self.max_seq_len, dtype=int)
            seq_padded = stacked[idx]
            valid_len = self.max_seq_len
        else:
            seq_padded = np.zeros((self.max_seq_len, NUM_TEMPORAL_FEATURES), dtype=np.float32)
            seq_padded[: len(stacked)] = stacked
            valid_len = len(stacked)
        mask_t = np.arange(self.max_seq_len) < valid_len

        probs = self.predict_sequence(seq_padded, valid_len, mask_t)
        if probs is None or len(probs) == 0:
            return {
                "success": False,
                "detected": True,
                "label": None,
                "confidence": 0.0,
                "status": "error",
                "message": "Temporal model forward pass failed.",
                "valid_length": valid_len,
                "top_predictions": [],
            }

        p_vec = probs[0]
        top_idx = int(np.argmax(p_vec))
        top_conf = float(p_vec[top_idx])
        top_label = self.classes[top_idx] if top_idx < len(self.classes) else "unknown"
        top_indices = np.argsort(p_vec)[::-1][:5]
        top_n = [
            {
                "class": self.classes[int(i)],
                "confidence": float(p_vec[int(i)]),
                "index": int(i),
            }
            for i in top_indices
            if int(i) < len(self.classes)
        ]

        if top_conf < threshold:
            return {
                "success": True,
                "detected": True,
                "label": None,
                "confidence": top_conf,
                "status": "uncertain",
                "message": f"Uncertain prediction ({top_conf:.2f} < {threshold:.2f}).",
                "valid_length": valid_len,
                "top_predictions": top_n,
            }

        return {
            "success": True,
            "detected": True,
            "label": top_label,
            "confidence": top_conf,
            "status": "recognized",
            "message": f"Recognized: {top_label}",
            "valid_length": valid_len,
            "top_predictions": top_n,
        }
