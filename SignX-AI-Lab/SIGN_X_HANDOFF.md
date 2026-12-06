# Sign X — Simple Next-Step Handoff Guide

Everything technical (data pipeline, Google Colab GPU notebook, safety gates, FastAPI backend adapter, frontend webcam hooks, and 54 automated tests) is built and verified. **Only human ISL confirmation and Colab GPU execution remain:**

1. **Review the Candidate Clips (`15–20 mins`):**
   - Open [human_annotation_review.xlsx](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/human_annotation_review.xlsx) (start on sheet `Priority_U_Y_Verification` paired with [signx_u_y_visual_review_v2.pdf](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/signx_u_y_visual_review_v2.pdf)).
   - For valid signs, record your decisions in `dataset/processed/human_review_v2/approved_annotations_template.csv`:
     - `Use Proposed Boundaries?` = `Yes` (or `No` / custom `Confirmed Start Time (sec)` & `Confirmed End Time (sec)`)
     - `Gesture visually confirmed?` = `Yes`
     - `Correct ISL meaning?` = `Yes`
     - `Final verified label` = exact verified ISL label (e.g. `U`, `Y`)
     - `Approval status` = `Approved` *(leave `V05_T026` as `Rejected`)*
   - **Important:** For a valid 3-way `Train / Val / Test` benchmark across more than one signer, record additional clips from `>= 2–3` other signers so every class has `>= 3–4` distinct source videos.

2. **Generate Clean Training Tensors Locally:**
   ```powershell
   cd "C:\Users\Bhavya Davane\OneDrive\Desktop\Bhavya\Capstone Project\SignX-AI-Lab"
   python scripts/prepare_approved_dataset.py --approved-file dataset/processed/human_review_v2/approved_annotations_template.csv
   ```

3. **Run Real Training in Google Colab (`T4 GPU`):**
   - Upload your generated `dataset/processed/colab_ready_approved/` folder AND the updated `approved_annotations_template.csv` into your Drive folder `MyDrive/SignX-AI-Lab (1)/`.
   - Open `notebooks/SignX_Production_Training.ipynb` in Colab (`Runtime -> Change runtime type -> T4 GPU`) and click **Run all**.

4. **Deploy Exported Model Into Sign X & Launch App:**
   - Copy the `5` exported files (`signx_temporal_model.pt`, `class_mapping.json`, `preprocessing_config.json`, `inference_config.json`, `experiment_metrics.json`) into `Sign_Language-main\Sign_Language-main\backend\model\signx_temporal\`.
   - Start backend: `cd ..\Sign_Language-main\Sign_Language-main\backend` -> `uvicorn app.main:app --reload`
   - Start frontend: `cd ..\Sign_Language-main\Sign_Language-main\frontend` -> `npm install` -> `npm run dev`
   - Verify `/health` shows `"temporal_model_ready": true` and test live signing in Chrome/Edge.
