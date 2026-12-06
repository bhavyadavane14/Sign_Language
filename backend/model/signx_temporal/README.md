# Sign X Validated Temporal Model Directory (`signx_temporal`)

This directory stores the **human-approved, validated** PyTorch temporal model bundle exported by `SignX-AI-Lab/notebooks/SignX_Final_Experiments_3_4.ipynb`.

## Expected Files (Copied After Colab Training Passes Validation)
- `signx_temporal_model.pt` — Checkpoint containing `model_state_dict`, `architecture` (`lstm` or `gru`), `input_dim` (`139`), `hidden_dim`, `num_layers`, `dropout`, `num_classes`, `classes`, `max_seq_len` (`30`), `palm_scale_mode` (`"3d"`), and verified metrics.
- `class_mapping.json` — Label-to-index and index-to-label mappings from `colab_ready_approved/`.
- `preprocessing_config.json` — Verified preprocessing configuration and signer warnings.
- `inference_config.json` — `default_confidence_threshold`, `min_valid_frames`, `stability_threshold`, `cooldown_seconds`.
- `experiment_metrics.json` — Validation comparison and single held-out Test evaluation metrics.

## Loading Behavior
- When `signx_temporal_model.pt` + `class_mapping.json` + `inference_config.json` exist here (or in `SIGNX_TEMPORAL_MODEL_DIR`), `backend/app/ml/model_adapter.py` loads `TemporalSignAdapter` automatically.
- Until human-approved training is completed and validated assets are copied here, the backend preserves its existing fallback (`backend/model/trained_model/sign_language_rf_model.joblib`) rather than deploying unvalidated LSTM V1/V2 weights.
