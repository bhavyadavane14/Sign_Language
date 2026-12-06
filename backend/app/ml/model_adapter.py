"""
SIGNX Model Adapter
====================
Adapter interface for the SIGNX ISL recognition model.
Primary: Random Forest Classifier trained on demonstration video with 72 invariant biomechanical features.
Secondary / Fallback: PyTorch Bi-LSTM or TensorFlow .h5 models.
"""

import os
import json
import logging
import string
import joblib
from typing import Optional, Dict, Any, List
from pathlib import Path

import numpy as np

from app.ml.temporal_adapter import TemporalSignAdapter, NUM_TEMPORAL_FEATURES

logger = logging.getLogger(__name__)

# Base paths
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

# Validated temporal bundle directory (Experiments 3 & 4)
DEFAULT_TEMPORAL_DIR = os.path.join(PROJECT_ROOT, "backend", "model", "signx_temporal")

# Trained Random Forest Model Artifacts (legacy fallback preserved until temporal model passes validation)
RF_MODEL_PATH = os.path.join(PROJECT_ROOT, "backend", "model", "trained_model", "sign_language_rf_model.joblib")
CLASSES_JSON_PATH = os.path.join(PROJECT_ROOT, "backend", "model", "classes.json")
EVAL_METRICS_PATH = os.path.join(PROJECT_ROOT, "backend", "model", "trained_model", "evaluation_metrics.json")

# Bi-LSTM paths
BILSTM_DIR = os.path.join(PROJECT_ROOT, "model", "isl_bilstm")
PTH_PATH = os.path.join(BILSTM_DIR, "isl_bilstm_best.pth")
LABEL_PATH = os.path.join(BILSTM_DIR, "label_map.json")
MEAN_PATH = os.path.join(BILSTM_DIR, "landmark_mean.npy")
STD_PATH = os.path.join(BILSTM_DIR, "landmark_std.npy")

# Fallback classes (A-Z, 0-9)
DEFAULT_CLASSES = list(string.ascii_uppercase) + [str(i) for i in range(10)]


class ModelAdapter:
    """
    Adapter interface for the SIGNX ISL recognition model.
    Loads and runs the trained Random Forest classifier or deep learning models.
    """

    def __init__(self, model_path: Optional[str] = None, temporal_dir: Optional[str] = None):
        self.model_path = model_path
        if temporal_dir is not None:
            self.temporal_dir = temporal_dir
        elif os.environ.get("SIGNX_TEMPORAL_MODEL_DIR"):
            self.temporal_dir = os.environ["SIGNX_TEMPORAL_MODEL_DIR"]
        else:
            self.temporal_dir = DEFAULT_TEMPORAL_DIR
            try:
                from app.core.config import settings
                cfg_dir = getattr(settings, "SIGNX_TEMPORAL_MODEL_DIR", "")
                if cfg_dir:
                    p = Path(cfg_dir)
                    if not p.is_absolute():
                        cand = Path(PROJECT_ROOT) / "backend" / p
                        if not cand.exists():
                            cand = Path(PROJECT_ROOT) / p
                        self.temporal_dir = str(cand)
                    else:
                        self.temporal_dir = str(p)
            except Exception:
                pass
        self.model = None
        self.temporal_adapter: Optional[TemporalSignAdapter] = None
        self.classes: List[str] = []
        self.is_loaded: bool = False
        self._framework: str = "scikit-learn"
        self._model_format: str = ".joblib"
        self._mean: Optional[np.ndarray] = None
        self._std: Optional[np.ndarray] = None
        self._history_buffer: List[np.ndarray] = []

        self.load_model()

    def _load_classes_from_json(self) -> bool:
        """Load trained classes from classes.json."""
        try:
            if os.path.exists(CLASSES_JSON_PATH):
                with open(CLASSES_JSON_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "default_classes" in data and len(data["default_classes"]) > 0:
                    self.classes = data["default_classes"]
                    logger.info(f"Loaded {len(self.classes)} classes from {CLASSES_JSON_PATH}")
                    return True
        except Exception as e:
            logger.warning(f"Could not load classes.json: {e}")
        return False

    def load_model(self) -> bool:
        """
        Load the trained model.
        Priority:
        1. Validated SignX-AI-Lab temporal bundle (signx_temporal_model.pt + class_mapping.json)
        2. Existing legacy Random Forest (sign_language_rf_model.joblib)
        3. Legacy TensorFlow .h5 if explicitly provided
        """
        # 1. Validated temporal LSTM/GRU bundle (only loaded when present & explicitly valid)
        candidate_temporal_dir = self.temporal_dir
        if self.model_path and os.path.isdir(self.model_path):
            candidate_temporal_dir = self.model_path
        elif self.model_path and self.model_path.endswith(".pt"):
            candidate_temporal_dir = str(Path(self.model_path).parent)

        skip_temporal = bool(self.model_path and self.model_path.endswith(".joblib"))
        if not skip_temporal and candidate_temporal_dir and os.path.exists(candidate_temporal_dir):
            t_adapter = TemporalSignAdapter(candidate_temporal_dir)
            if t_adapter.is_loaded:
                self.temporal_adapter = t_adapter
                self.model = t_adapter.model
                self.classes = list(t_adapter.classes)
                self.is_loaded = True
                self._framework = "signx_temporal"
                self._model_format = f".pt ({t_adapter.architecture})"
                self.model_path = str(Path(candidate_temporal_dir) / "signx_temporal_model.pt")
                logger.info(
                    "Loaded validated temporal %s bundle (%d classes)",
                    t_adapter.architecture.upper(),
                    len(self.classes),
                )
                return True

        # 2. Fallback: Load existing Random Forest model (preserved intact)
        target_rf = self.model_path if (self.model_path and self.model_path.endswith(".joblib")) else RF_MODEL_PATH
        if os.path.exists(target_rf):
            try:
                rf = joblib.load(target_rf)
                self.model = rf
                if hasattr(rf, "classes_"):
                    self.classes = list(rf.classes_)
                else:
                    self._load_classes_from_json()
                self.is_loaded = True
                self._framework = "scikit-learn"
                self._model_format = ".joblib"
                self.model_path = target_rf
                logger.info(f"Loaded Random Forest model from {target_rf} with {len(self.classes)} classes: {self.classes}")
                return True
            except Exception as e:
                logger.warning(f"Random Forest model load failed: {e}")

        # 2. Secondary: Attempt loading PyTorch Bi-LSTM model
        if os.path.exists(PTH_PATH) and os.path.exists(LABEL_PATH):
            try:
                import torch
                import torch.nn as nn

                class ISLBiLSTM(nn.Module):
                    def __init__(self):
                        super().__init__()
                        self.lstm = nn.LSTM(225, 128, num_layers=2, batch_first=True, bidirectional=True, dropout=0.3)
                        self.classifier = nn.Sequential(
                            nn.Linear(256, 128),
                            nn.ReLU(),
                            nn.Dropout(0.3),
                            nn.Linear(128, 61)
                        )

                    def forward(self, inputs):
                        outputs, _ = self.lstm(inputs)
                        return self.classifier(outputs[:, -1, :])

                # Load labels
                try:
                    with open(LABEL_PATH, "r", encoding="utf-8") as f:
                        label_map = json.load(f)
                    sorted_classes = [""] * len(label_map)
                    for k, v in label_map.items():
                        if str(k).isdigit():
                            sorted_classes[int(k)] = str(v)
                        else:
                            sorted_classes[int(v)] = str(k)
                    self.classes = sorted_classes
                except Exception:
                    self.classes = DEFAULT_CLASSES.copy()

                if os.path.exists(MEAN_PATH) and os.path.exists(STD_PATH):
                    self._mean = np.load(MEAN_PATH).astype(np.float32)
                    self._std = np.load(STD_PATH).astype(np.float32)

                model = ISLBiLSTM()
                checkpoint = torch.load(PTH_PATH, map_location="cpu")
                state = checkpoint["model_state_dict"] if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint else checkpoint
                model.load_state_dict(state, strict=True)
                model.eval()

                self.model = model
                self.is_loaded = True
                self._framework = "pytorch"
                self._model_format = ".pth"
                self.model_path = PTH_PATH
                logger.info("Successfully loaded 61-class PyTorch ISL Bi-LSTM model into backend")
                return True
            except Exception as e:
                logger.warning(f"PyTorch model load failed: {e}")

        # 3. Tertiary: Fallback to TensorFlow .h5
        if self.model_path and os.path.exists(self.model_path) and self.model_path.endswith(".h5"):
            try:
                import tensorflow as tf
                tf.get_logger().setLevel("ERROR")
                self.model = tf.keras.models.load_model(self.model_path)
                self.is_loaded = True
                self._framework = "tensorflow"
                self._model_format = ".h5"
                self.classes = DEFAULT_CLASSES.copy()
                logger.info(f"Loaded TensorFlow model from {self.model_path}")
                return True
            except Exception as e:
                logger.error(f"TensorFlow load failed: {e}")

        return False

    def predict_temporal(
        self, seq_tx139: np.ndarray, valid_len: int, mask_t: np.ndarray
    ) -> Optional[np.ndarray]:
        """Run temporal sequence prediction via the validated SignX temporal adapter."""
        if self._framework != "signx_temporal" or self.temporal_adapter is None:
            return None
        return self.temporal_adapter.predict_sequence(seq_tx139, valid_len, mask_t)

    def predict(self, features: np.ndarray) -> Optional[np.ndarray]:
        """
        Run inference on preprocessed landmark features.
        Accepts: 72-feature invariant vector, temporal (T, 139) sequence, or legacy fallback vectors.
        """
        if not self.is_loaded or self.model is None:
            return None

        try:
            feat = np.asarray(features, dtype=np.float32)

            if self._framework == "signx_temporal" and self.temporal_adapter is not None:
                if feat.ndim == 1:
                    if len(feat) != NUM_TEMPORAL_FEATURES:
                        return None
                    t_max = self.temporal_adapter.max_seq_len
                    seq = np.zeros((t_max, NUM_TEMPORAL_FEATURES), dtype=np.float32)
                    seq[0] = feat
                    mask = np.arange(t_max) < 1
                    return self.temporal_adapter.predict_sequence(seq, 1, mask)
                elif feat.ndim == 2 and feat.shape[1] == NUM_TEMPORAL_FEATURES:
                    valid_mask = np.any(feat != 0.0, axis=1)
                    valid_len = int(np.where(valid_mask)[0][-1] + 1) if np.any(valid_mask) else 0
                    t_max = self.temporal_adapter.max_seq_len
                    if feat.shape[0] != t_max:
                        padded = np.zeros((t_max, NUM_TEMPORAL_FEATURES), dtype=np.float32)
                        use_n = min(feat.shape[0], t_max)
                        padded[:use_n] = feat[:use_n]
                        feat = padded
                        valid_len = min(valid_len, use_n)
                    mask = np.arange(t_max) < valid_len
                    return self.temporal_adapter.predict_sequence(feat, valid_len, mask)
                return None

            # 1. Random Forest inference
            if self._framework == "scikit-learn":
                feat_1d = feat.flatten()
                expected_n = getattr(self.model, "n_features_in_", 72)
                if len(feat_1d) != expected_n:
                    if len(feat_1d) > expected_n:
                        feat_1d = feat_1d[:expected_n]
                    else:
                        padded = np.zeros(expected_n, dtype=np.float32)
                        padded[:len(feat_1d)] = feat_1d
                        feat_1d = padded
                
                probs = self.model.predict_proba(feat_1d.reshape(1, -1))
                return probs

            # 2. PyTorch Bi-LSTM inference
            elif self._framework == "pytorch":
                import torch
                feat_1d = feat.flatten()
                if len(feat_1d) < 225:
                    padded = np.zeros(225, dtype=np.float32)
                    padded[:len(feat_1d)] = feat_1d
                    feat_1d = padded
                elif len(feat_1d) > 225:
                    feat_1d = feat_1d[:225]

                self._history_buffer.append(feat_1d)
                if len(self._history_buffer) > 32:
                    self._history_buffer.pop(0)

                seq = np.array(self._history_buffer, dtype=np.float32)
                if len(seq) < 32:
                    seq = np.tile(feat_1d, (32, 1))

                if self._mean is not None and self._std is not None:
                    seq = (seq - self._mean) / self._std

                tensor = torch.tensor(seq, dtype=torch.float32).unsqueeze(0)
                with torch.no_grad():
                    logits = self.model(tensor)
                    probs = torch.softmax(logits, dim=-1).cpu().numpy()[0]

                return probs.reshape(1, -1)

            # 3. TensorFlow inference
            elif self._framework == "tensorflow":
                feat_batch = feat.reshape(1, -1)
                preds = self.model.predict(feat_batch, verbose=0)
                return preds

        except Exception as e:
            logger.error(f"Prediction failed: {e}")
            return None

    def get_classes(self) -> List[str]:
        return self.classes

    def get_class_label(self, index: int) -> Optional[str]:
        if 0 <= index < len(self.classes):
            return self.classes[index]
        return None

    def get_model_info(self) -> Dict[str, Any]:
        if self._framework == "signx_temporal" and self.temporal_adapter is not None:
            metrics = self.temporal_adapter.experiment_metrics or {}
            test_m = metrics.get("test_metrics", {})
            acc_val = test_m.get("accuracy")
            acc_str = f"{acc_val * 100:.2f}% (Verified held-out test)" if isinstance(acc_val, (int, float)) else "Pending Colab test report"
            return {
                "model_type": f"Masked Bidirectional {self.temporal_adapter.architecture.upper()} (Approved Temporal Model)",
                "framework": "signx_temporal",
                "model_format": self._model_format,
                "input_type": f"Two-hand 3D palm-normalized sequence (max {self.temporal_adapter.max_seq_len} frames x {NUM_TEMPORAL_FEATURES} features)",
                "preprocessing": "Wrist-relative 3D palm-scale normalization + pack_padded_sequence masking",
                "num_classes": len(self.classes),
                "supported_classes": self.classes,
                "model_status": "loaded" if self.is_loaded else "not_loaded",
                "temporal_model_ready": bool(self.is_loaded),
                "deployment_mode": "production_validated_temporal",
                "accuracy": acc_str,
                "single_signer_warning": self.temporal_adapter.single_signer,
            }
        elif self._framework == "scikit-learn":
            acc_str = "Unavailable"
            if os.path.exists(EVAL_METRICS_PATH):
                try:
                    with open(EVAL_METRICS_PATH, "r", encoding="utf-8") as f:
                        ev = json.load(f)
                    if isinstance(ev.get("accuracy"), (int, float)):
                        acc_str = f"{ev['accuracy'] * 100:.2f}% (Legacy video split metrics on disk)"
                except Exception:
                    pass
            return {
                "model_type": "Random Forest Classifier (Legacy Fallback)",
                "framework": "scikit-learn",
                "model_format": self._model_format,
                "input_type": "MediaPipe Hand Landmarks (72-feature invariant biomechanical vector)",
                "preprocessing": "Translation-, rotation-, and scale-invariant normalization + finger geometry",
                "num_classes": len(self.classes),
                "supported_classes": self.classes,
                "model_status": "loaded" if self.is_loaded else "not_loaded",
                "temporal_model_ready": False,
                "deployment_mode": "development_legacy_fallback",
                "accuracy": acc_str,
            }
        elif self._framework == "pytorch":
            return {
                "model_type": "Bidirectional LSTM (Bi-LSTM)",
                "framework": "PyTorch",
                "model_format": self._model_format,
                "input_type": "MediaPipe Hand & Pose Landmarks (32 frames x 225 features)",
                "preprocessing": "Uniform temporal 32-frame sampling + Standard landmark normalization",
                "num_classes": len(self.classes),
                "supported_classes": self.classes,
                "model_status": "loaded" if self.is_loaded else "not_loaded",
                "accuracy": "98.35% (Held-out landmark benchmark)",
            }
        else:
            return {
                "model_type": "Convolutional Neural Network",
                "framework": "TensorFlow/Keras",
                "model_format": self._model_format,
                "input_type": "MediaPipe Hand Landmarks (63 features)",
                "preprocessing": "Normalization to [0, 1] range",
                "num_classes": len(self.classes),
                "supported_classes": self.classes,
                "model_status": "loaded" if self.is_loaded else "not_loaded",
                "accuracy": "89.2% (Test set evaluation)",
            }


# Singleton pattern
_adapter_instance: Optional[ModelAdapter] = None


def get_model_adapter() -> ModelAdapter:
    global _adapter_instance
    if _adapter_instance is None:
        _adapter_instance = ModelAdapter()
    return _adapter_instance
