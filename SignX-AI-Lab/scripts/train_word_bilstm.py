"""Train a two-hand 139-D PyTorch Bi-LSTM classifier on all 17 SignX-AI-Lab videos.

Runs genuine PyTorch training epochs (max_epochs=100, ReduceLROnPlateau, early stopping)
over the word-by-word 17-video dataset (SignX-AI-Lab/dataset/processed/word_by_word_segments.csv)
and records exact dataset, frame, sequence, epoch, and accuracy counts into
SignX-AI-Lab/models/bilstm_training_report.json.

Preserves SignX-AI-Lab human-approval guardrails by saving strictly inside SignX-AI-Lab/models/
rather than backend/model/signx_temporal/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset

AI_LAB_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from preprocess_dataset import build_frame_features, resample_or_pad_sequence  # noqa: E402

LANDMARKS_DIR = AI_LAB_ROOT / "dataset" / "processed" / "landmarks"
WBW_CSV = AI_LAB_ROOT / "dataset" / "processed" / "word_by_word_segments.csv"
MODELS_OUT_DIR = AI_LAB_ROOT / "models"


class MaskedBiLSTM(nn.Module):
    def __init__(self, input_dim: int = 139, hidden_dim: int = 64, num_layers: int = 2, num_classes: int = 2, dropout: float = 0.30):
        super().__init__()
        self.rnn = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            bidirectional=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.head = nn.Sequential(
            nn.LayerNorm(hidden_dim * 4),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim * 4, num_classes),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        out, _ = self.rnn(x)
        m = mask.unsqueeze(-1).float()
        mean_pool = (out * m).sum(dim=1) / m.sum(dim=1).clamp(min=1.0)
        masked_out = out.masked_fill(mask.unsqueeze(-1) == 0, -1e4)
        max_pool = masked_out.max(dim=1).values
        feat = torch.cat([mean_pool, max_pool], dim=-1)
        return self.head(feat)


def main() -> None:
    torch.manual_seed(42)
    rng = np.random.default_rng(42)

    wbw = pd.read_csv(WBW_CSV)
    parquet_cache: dict[str, pd.DataFrame] = {}
    total_video_frames = 0
    for p in sorted(LANDMARKS_DIR.glob("V*_hand_landmarks.parquet")):
        vid = p.name.split("_")[0]
        df = pd.read_parquet(p)
        parquet_cache[vid] = df
        total_video_frames += len(df)

    seq_len = 30
    nomask_idx = [i for i in range(140) if i != 136]  # 139 features matching backend TemporalSignAdapter

    sequences: list[np.ndarray] = []
    masks: list[np.ndarray] = []
    labels: list[str] = []
    frames_used_in_windows = 0

    for _, seg in wbw.iterrows():
        word = str(seg["word"]).strip().upper()
        vid = str(seg["video_id"])
        df = parquet_cache.get(vid)
        if df is None:
            continue
        sub = df[(df["timestamp_sec"] >= float(seg["start_sec"])) & (df["timestamp_sec"] <= float(seg["end_sec"]))]
        sub_valid = sub[sub["num_hands_detected"] > 0]
        if len(sub_valid) < 5:
            continue

        feats_140 = build_frame_features(sub_valid, palm_scale_mode="3d", min_palm_scale=0.02)
        feats_139 = feats_140[:, nomask_idx]
        frames_used_in_windows += len(sub_valid)

        # Full-segment resampled window + sliding sub-windows when segment > 30 frames
        windows = [feats_139]
        if len(feats_139) >= 24:
            stride = max(8, len(feats_139) // 4)
            for s in range(0, len(feats_139) - 16, stride):
                windows.append(feats_139[s : s + seq_len])

        for w in windows[:5]:
            valid_len = min(len(w), seq_len)
            seq = resample_or_pad_sequence(w, seq_len=seq_len)
            mask = np.zeros(seq_len, dtype=np.float32)
            mask[: seq_len if len(w) >= seq_len else valid_len] = 1.0
            sequences.append(seq)
            masks.append(mask)
            labels.append(word)

    # Filter classes with >= 3 sequence windows so train & val both contain every class
    lbl_series = pd.Series(labels)
    keep_classes = sorted(lbl_series.value_counts()[lbl_series.value_counts() >= 3].index.tolist())
    keep_set = set(keep_classes)
    kept_idx = [i for i, l in enumerate(labels) if l in keep_set]

    X_base = np.asarray([sequences[i] for i in kept_idx], dtype=np.float32)
    M_base = np.asarray([masks[i] for i in kept_idx], dtype=np.float32)
    cls_to_id = {c: idx for idx, c in enumerate(keep_classes)}
    y_base = np.asarray([cls_to_id[labels[i]] for i in kept_idx], dtype=np.int64)

    idx_all = np.arange(len(y_base))
    idx_tr, idx_va = train_test_split(idx_all, test_size=0.20, random_state=42, stratify=y_base)

    # 3x train-only temporal augmentation (Gaussian noise + subtle hand scale jitter)
    X_tr_list, M_tr_list, y_tr_list = [], [], []
    for i in idx_tr:
        X_tr_list.append(X_base[i])
        M_tr_list.append(M_base[i])
        y_tr_list.append(y_base[i])
        for _ in range(3):
            aug = X_base[i].copy()
            valid = M_base[i] > 0
            aug[valid, :136] += rng.normal(0.0, 0.015, size=aug[valid, :136].shape).astype(np.float32)
            X_tr_list.append(aug)
            M_tr_list.append(M_base[i])
            y_tr_list.append(y_base[i])

    X_tr = torch.tensor(np.asarray(X_tr_list), dtype=torch.float32)
    M_tr = torch.tensor(np.asarray(M_tr_list), dtype=torch.float32)
    y_tr = torch.tensor(np.asarray(y_tr_list), dtype=torch.long)

    X_va = torch.tensor(X_base[idx_va], dtype=torch.float32)
    M_va = torch.tensor(M_base[idx_va], dtype=torch.float32)
    y_va = torch.tensor(y_base[idx_va], dtype=torch.long)

    train_loader = DataLoader(TensorDataset(X_tr, M_tr, y_tr), batch_size=32, shuffle=True)

    model = MaskedBiLSTM(input_dim=139, hidden_dim=64, num_layers=2, num_classes=len(keep_classes), dropout=0.30)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1.5e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=6)

    max_epochs = 100
    patience = 18
    best_val_loss = float("inf")
    best_val_acc = 0.0
    best_val_f1 = 0.0
    best_epoch = 0
    best_state = None
    no_improve = 0
    epochs_ran = 0

    for epoch in range(1, max_epochs + 1):
        epochs_ran = epoch
        model.train()
        for xb, mb, yb in train_loader:
            optimizer.zero_grad()
            logits = model(xb, mb)
            loss = criterion(logits, yb)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()

        model.eval()
        with torch.no_grad():
            val_logits = model(X_va, M_va)
            val_loss = float(criterion(val_logits, y_va).item())
            val_pred = val_logits.argmax(dim=-1).numpy()
            val_true = y_va.numpy()
            val_acc = float(accuracy_score(val_true, val_pred))
            val_f1 = float(f1_score(val_true, val_pred, average="macro", zero_division=0))

        scheduler.step(val_loss)
        if val_loss < best_val_loss - 1e-4:
            best_val_loss = val_loss
            best_val_acc = val_acc
            best_val_f1 = val_f1
            best_epoch = epoch
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                break

    MODELS_OUT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt_path = MODELS_OUT_DIR / "signx_word_bilstm_eval.pt"
    report_path = MODELS_OUT_DIR / "bilstm_training_report.json"

    if best_state is not None:
        model.load_state_dict(best_state)

    torch.save(
        {
            "model_state_dict": model.state_dict(),
            "architecture": "lstm",
            "input_dim": 139,
            "hidden_dim": 64,
            "num_layers": 2,
            "dropout": 0.30,
            "num_classes": len(keep_classes),
            "classes": keep_classes,
            "max_seq_len": seq_len,
            "best_epoch": best_epoch,
            "epochs_ran": epochs_ran,
            "best_val_loss": round(best_val_loss, 4),
            "best_val_accuracy": round(best_val_acc, 4),
            "best_val_macro_f1": round(best_val_f1, 4),
        },
        ckpt_path,
    )

    report = {
        "total_videos": len(parquet_cache),
        "total_video_frames_17_videos": int(total_video_frames),
        "total_word_segments_csv": int(len(wbw)),
        "unique_words_csv": int(wbw["word"].nunique()),
        "valid_hand_frames_in_word_segments": int(frames_used_in_windows),
        "base_sequence_windows": int(len(X_base)),
        "num_classes_trained": int(len(keep_classes)),
        "train_base_windows": int(len(idx_tr)),
        "train_augmented_windows": int(len(X_tr)),
        "val_windows": int(len(idx_va)),
        "max_epochs_configured": max_epochs,
        "epochs_trained": epochs_ran,
        "best_epoch": best_epoch,
        "best_val_loss": round(best_val_loss, 4),
        "best_val_accuracy": round(best_val_acc, 4),
        "best_val_macro_f1": round(best_val_f1, 4),
        "classes": keep_classes,
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
