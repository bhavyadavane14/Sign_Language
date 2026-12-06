# Sign X — Model Training Readiness Report

**Audit Date:** 2026-12-06  
**Infrastructure Status:** **READY** (Colab T4 GPU verified by user; synthetic smoke tests passed locally & verified)  
**Real-Data Training Status:** **BLOCKED (`0` human-approved samples)**

---

## 1. Architecture & Pipeline Readiness
- **Features:** `139` non-mask 3D palm-normalized features per frame (`[0:3]` L-wrist, `[3:6]` R-wrist, `[6:10]` inter-hand disp/dist, `[10:73]` L-palm `21x3`, `[73:136]` R-palm `21x3`, `[136:139]` `[L, R, Both]`), strictly stripping col `136` (`frame_valid_mask`) to eliminate padding-length shortcuts.
- **Masking:** Explicit `lengths_*.npy` fed to `nn.utils.rnn.pack_padded_sequence` and boolean `masks_*.npy` fed to masked mean + max temporal pooling.
- **Models Compared:** Experiment 3 (`MaskedRecurrentSignClassifier('lstm')`) vs. Experiment 4 (`MaskedRecurrentSignClassifier('gru')`), same video-disjoint folds, `SEED = 42`, `AdamW`, gradient clipping (`1.0`), `ReduceLROnPlateau`, `val_loss` early stopping, and validation-only model selection before a single held-out Test evaluation.
- **Drive Path Compatibility Finding:** Existing `SignX_Final_Experiments_3_4_v2.ipynb` checks `/content/drive/MyDrive/SignX-AI-Lab`, whereas the user's connected Drive folder is **`SignX-AI-Lab (1)`**. **`notebooks/SignX_Production_Training.ipynb`** resolves `SignX-AI-Lab (1)` natively alongside `SignX-AI-Lab`.

## 2. What Has Passed vs. What Has NOT Happened Yet
- **Executed & Passed (Infrastructure Only):** `24 / 24` local pytest checks verifying 3D normalization invariants, gate stops, and synthetic `SYN_SMOKE_*` Bi-LSTM / Bi-GRU forward/backward training, checkpoint saving/loading, and export schema.
- **NOT Executed (Blocked on Human Approval):** Real ISL Bi-LSTM training, real ISL Bi-GRU training, real validation comparison, real held-out Test evaluation, and real production weight export.
- **No Unverified Models Used:** Legacy LSTM V1/V2 weights do not exist on disk and `colab_ready/` / `colab_ready_v2/` remain blocked from entering Experiments 3 & 4.
