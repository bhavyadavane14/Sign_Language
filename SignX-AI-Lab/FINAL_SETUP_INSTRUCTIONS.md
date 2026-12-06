# Sign X — Final Setup, Colab Training & Deployment Instructions

---

## 1. Exact Google Colab Notebook & Dataset Paths

- **Google Colab Notebook to Upload/Open:**
  `SignX-AI-Lab/notebooks/SignX_Final_Experiments_3_4.ipynb`
- **Dataset Folder to Generate & Upload to Google Drive (ONLY AFTER Human Approval):**
  `SignX-AI-Lab/dataset/processed/colab_ready_approved/`
  - Upload destination in Google Drive: `MyDrive/SignX-AI-Lab/colab_ready_approved/`
  - *(Do **not** train Experiments 3 & 4 on legacy unverified `colab_ready/` or `colab_ready_v2/`.)*

---

## 2. Step-by-Step Workflow Before Running Colab

1. **Human Review & Data Expansion:**
   - Visually verify clips using [signx_u_y_visual_review_v2.pdf](file:///c:/Users/Bhavya%20Davane/OneDrive/Desktop/Bhavya/Capstone%20Project/SignX-AI-Lab/dataset/processed/human_review_v2/signx_u_y_visual_review_v2.pdf).
   - Record additional isolated multi-video & multi-signer clips per `final_dataset_validation_report.md` so each class has `>= 3–4` distinct source videos (`>= 3` signers).
   - Fill out `Use Proposed Boundaries?` (`Yes`/`No` or custom timestamps), `Gesture visually confirmed? = Yes`, `Correct ISL meaning? = Yes`, `Final verified label`, and `Approval status = Approved` inside `dataset/processed/human_review_v2/approved_annotations_template.csv` (or your expanded approval CSV).
2. **Generate Leakage-Free Approved Tensors Locally:**
   ```powershell
   cd "C:\Users\Bhavya Davane\OneDrive\Desktop\Bhavya\Capstone Project\SignX-AI-Lab"
   python scripts/prepare_approved_dataset.py --approved-file dataset/processed/human_review_v2/approved_annotations_template.csv
   ```
3. **Train & Export in Google Colab:**
   - Upload `dataset/processed/colab_ready_approved/` to `MyDrive/SignX-AI-Lab/colab_ready_approved/`.
   - Open `notebooks/SignX_Final_Experiments_3_4.ipynb` in Colab (enable GPU runtime) and run all cells top-to-bottom.
   - Download the generated files from `/content/signx_export_bundle/`.

---

## 3. Exact Files to Copy Into Sign X (`Sign_Language-main`)

Copy ONLY these 5 validated files from your Colab export into **`Sign_Language-main/Sign_Language-main/backend/model/signx_temporal/`**:
1. `signx_temporal_model.pt`
2. `class_mapping.json`
3. `preprocessing_config.json`
4. `inference_config.json`
5. `experiment_metrics.json`

*(Do NOT copy raw MP4s, Parquet landmark archives, `.xlsx` review sheets, or `.ipynb` notebooks into `Sign_Language-main`.)*

---

## 4. Running the Sign X Backend & Frontend Locally

### Backend (FastAPI)
```powershell
cd "C:\Users\Bhavya Davane\OneDrive\Desktop\Bhavya\Capstone Project\Sign_Language-main\Sign_Language-main\backend"
# Copy .env.example to .env and configure DATABASE_URL / GEMINI_API_KEY / CORS_ORIGINS if needed
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- Verify health at `http://localhost:8000/health` and active model info at `http://localhost:8000/api/model/info`.

### Frontend (React + Vite)
```powershell
cd "C:\Users\Bhavya Davane\OneDrive\Desktop\Bhavya\Capstone Project\Sign_Language-main\Sign_Language-main\frontend"
npm install
npm run dev
```
- Open `http://localhost:5173` in Chrome or Edge.
