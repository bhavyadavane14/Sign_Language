# Sign X — Model Comparison Report

**Status:** Pending Real Human-Approved Training (No Real Experiment 3/4 Model Has Been Trained Yet)  
**Verification Basis:** Inspected existing artifacts, `colab_ready_v2` Experiment 2 audit, `Sign_Language-main/backend/model/trained_model/evaluation_metrics.json`, and local smoke execution of [SignX_Final_Experiments_3_4.ipynb](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/notebooks/SignX_Final_Experiments_3_4.ipynb).

---

## 1. Real Status of All Models Across Both Projects

| Model / Experiment | Location & Artifacts | Feature Format | Verified Training / Eval Status | Honest Accuracy / Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **App Legacy Fallback: Random Forest** | `Sign_Language-main/.../backend/model/trained_model/sign_language_rf_model.joblib` | `72` single-frame 1-hand invariant features | Pre-existing `.joblib` (`40` classes, `41,629` samples from `5` videos) | Reported `94.65%` (`F1=0.9463`) in `evaluation_metrics.json`; **preserved untouched as fallback**. |
| **App Legacy Prototypes: `.h5` & `isl_bilstm_best.pth`** | Referenced in `MODEL_STATUS.md` & `model_adapter.py` | `63` (CNN) / `32x225` (BiLSTM) | **Weight files do NOT exist on disk** | Non-functional without external weight download. |
| **SignX-AI-Lab Experiment 1 & 2 (LSTM V1 / V2)** | `dataset/processed/colab_ready/` & `colab_ready_v2/` (**no saved weights locally**) | `30x140` (unmasked, incl. mask col `136`) | Trained earlier externally on **unverified OCR labels**; **retired from production consideration** | Experiment 2 scored `5/6` (`83.3%`) Val, **`0/9` (`0%`) Test** due to wrong OCR labels (`4/9`), boundary/duration mismatches (`5/9`), padding leakage (`col 136`), and class imbalance. |
| **Experiment 3: Masked Bi-LSTM Baseline** | Implemented in [SignX_Final_Experiments_3_4.ipynb](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/notebooks/SignX_Final_Experiments_3_4.ipynb) | `30x139` (`nomask`) + `lengths` + `masks` | **Blocked on 0 approved samples.** Code + bundle export verified via 2-epoch synthetic pytest smoke test (`test_final_notebook_lstm_and_gru_smoke_execution`). | **No real metrics yet** (must NOT invent metrics). |
| **Experiment 4: Masked Bi-GRU Comparison** | Implemented in [SignX_Final_Experiments_3_4.ipynb](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/notebooks/SignX_Final_Experiments_3_4.ipynb) | `30x139` (`nomask`) + `lengths` + `masks` | **Blocked on 0 approved samples.** Uses identical approved splits, seed, class weighting, early stopping on `val_loss`, and validation-only selection. | **No real metrics yet**; compares LSTM vs. GRU strictly on Validation before single-shot Test evaluation. |

---

## 2. Architectural Improvements (Experiments 3 & 4 vs. Retired Experiment 2)

1. **Zero Feature/Length Leakage:** Removes column `136` (`frame_valid_mask`) from inputs (`139` features instead of `140`), feeding valid lengths to `nn.utils.rnn.pack_padded_sequence` and temporal `masks` to masked mean + max pooling (`MaskedRecurrentSignClassifier`).
2. **Input Stabilization:** Adds `nn.LayerNorm(139)` before recurrent layers alongside 3D wrist-to-middle-MCP palm normalization (`min_palm_scale = 0.02`, wrist-relative origin pinned to `0.0`).
3. **Human Approval & Boundary Hygiene:** Admits only human-approved annotations (`Final verified label` explicitly supplied) and confirmed trim bounds.
4. **Class-Weighted Cross-Entropy & Early Stopping:** Computes inverse-frequency class weights from base train counts and saves checkpoints strictly on lowest `val_loss` (never tuning or selecting on `test`).
5. **Bi-LSTM vs. Bi-GRU Selection Protocol:** Trains both architectures on identical folds, selects the winner strictly by `(val_f1_macro, -val_loss)`, and evaluates the held-out `test` split **only once**.

---

## 3. Known Limitations Until Additional Data Is Collected
- **0 approved classes today:** Even if `U` and `Y` are verified manually, `U` (`V05, V09`) and `Y` (`V05, V11`) only appear in `2` source videos each, which cannot fill `>= 3` disjoint `Train / Val / Test` videos per class.
- **Single-creator dataset:** All `17` videos (`V01`–`V17`) originate from `@silentsigns111`, so signer-independent generalization cannot be claimed from Experiment 3 or 4 until multi-signer clips are added.
