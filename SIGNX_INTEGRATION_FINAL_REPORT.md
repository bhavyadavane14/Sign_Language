# Sign X — Integration, Debugging, Testing & Deployment Report

## 1. Project Architecture & Dependency Map

```mermaid
flowchart LR
    Cam["Browser / Android WebView Camera"] --> MP["MediaPipe Hands WASM + TFLite (/mediapipe/*)"]
    MP -->|21-pt Left/Right Landmarks + Handedness| Hook["useMediaPipeHands.ts (Buffer <= 30 frames)"]
    Hook -->|POST /api/translate/predict| API["FastAPI Backend (backend/app/main.py)"]
    API --> IE["InferenceEngine (Session-scoped TemporalSessionBuffer)"]
    IE --> MA["ModelAdapter"]
    MA -->|Priority 1 when verified .pt exists| TA["TemporalSignAdapter (2-layer Bi-LSTM/GRU, 139-D)"]
    MA -->|Current active fallback| RF["Random Forest (sign_language_rf_model.joblib, 40 classes)"]
    API --> Learn["GET /api/learning/videos & /stream (Range 206)"]
    Learn --> Raw["SignX-AI-Lab/dataset/raw_videos (V01-V17 .mp4)"]
    AuthUI["Login.tsx + firebase.ts (<= 600ms profile race + cache)"] --> Firebase["Firebase Auth / Firestore"]
    API --> DB["SQLAlchemy Async (PostgreSQL or SQLite signx.db + bcrypt)"]
    Mobile["Capacitor Android App (com.signx.translator)"] --> Dist["frontend/dist + res/mipmap-* SignX Icons"]
```

- **Frontend (`frontend/`)**: React + TypeScript + Vite (`vite v5.4.21`), Tailwind CSS, `@mediapipe/hands@0.4.1675469240`, Firebase JS SDK (`firebase@^12.19.0`), Capacitor Android (`@capacitor/android@^8.5.2`).
- **Backend (`backend/`)**: FastAPI + Uvicorn + SQLAlchemy async + direct `bcrypt` JWT auth + `InferenceEngine` / `ModelAdapter` / `TemporalSignAdapter`.
- **AI Lab (`SignX-AI-Lab/`)**: 17-video `@silentsigns111` corpus (`71.22 MB` total), `17` extracted Parquet landmark files (`17.79 MB`), preprocessing & 139-D sequence export (`prepare_active_dataset.py`, `preprocess_dataset.py`, `prepare_approved_dataset.py`), and Colab notebooks (`SignX_Production_Training.ipynb`, `SignX_Final_Experiments_3_4.ipynb`).

---

## 2. Trained AI Model Inspection Results

Direct workspace and `origin/main` inspection found:
- **`model/isl_bilstm/`**: Contains `hand_landmarker.task`, `pose_landmarker.task`, `label_map.json` (61 classes), `landmark_mean.npy` (1,028 bytes), `landmark_std.npy` (1,028 bytes), and `live_test.py` — **`isl_bilstm_best.pth` is NOT present** locally or in `origin/main`.
- **`backend/model/signx_temporal/`**: Contains only `README.md` — **`signx_temporal_model.pt` is NOT present** (because `SignX-AI-Lab/dataset/processed/human_review_v2/approved_annotations_template.csv` still has **0 human-approved rows**, so the hard training gate correctly blocks unverified training).
- **Active Deployed Model**: `backend/model/trained_model/sign_language_rf_model.joblib` (`33.66 MB`, 40 static classes).
- **Honest Deployment State**: `/health` reports `model_status: "loaded"`, `temporal_model_ready: false`, `deployment_mode: "development_legacy_fallback"`. Production `TemporalSignAdapter` refuses synthetic smoke checkpoints (`allow_synthetic=False`), and the backend never mislabels the RF fallback as a temporal Bi-LSTM/GRU model.

---

## 3. Model-to-App Runtime Pipeline

1. Camera frames from `Translator.tsx` (`useCamera`) pass into `useMediaPipeHands.ts`.
2. MediaPipe Hands extracts up to 2 hands (21 `x,y,z` landmarks each + handedness) and draws the SignX green reticle & skeleton on `<canvas>`.
3. `translatorService.predictLandmarks` posts `landmarks`, `hands`, and `session_id` to `POST /api/translate/predict`.
4. `InferenceEngine` maintains per-session buffers and routes frames through `ModelAdapter` -> prediction + confidence filtering + hold-to-confirm sentence synthesis (`SentenceBuilder`).
5. Clearing the sentence triggers `POST /api/translate/session/reset`.

---

## 4. Root Cause & Fix for `"Waiting for sign..."` on `/translator`

- **Observed Symptom**: Active webcam feed on `http://localhost:5173/translator` with a clearly visible hand showed yellow dot `"Position your hand inside frame"`, `"Waiting for sign..."`, and no green reticle.
- **Root Cause Found in Live Chrome Console**:
  - `useMediaPipeHands.ts` configures `locateFile` on `localhost`/`127.0.0.1`/Capacitor to fetch assets from `/mediapipe/${file}`.
  - `frontend/public/mediapipe/` was missing `hand_landmark_lite.tflite` (`2,071,408` bytes) and `hand_landmark_full.tflite` (`5,478,688` bytes) because `*.tflite` was globally ignored in `.gitignore`.
  - Vite dev server's SPA fallback returned `index.html` (`200 text/html`) for `/mediapipe/hand_landmark_lite.tflite`. MediaPipe WASM read the HTML prefix (`'ctyp'` instead of `'TFL3'`), threw `TfLiteModelCalculator` `RET_CHECK failure`, and aborted WASM (`RuntimeError: Aborted(native code called abort())`) on every frame so `validHands` stayed `0`.
- **Fixes Applied**:
  - Restored `hand_landmark_lite.tflite` and `hand_landmark_full.tflite` from `frontend/node_modules/@mediapipe/hands/` into `frontend/public/mediapipe/`.
  - Added `!frontend/public/mediapipe/*.tflite` exception in `.gitignore` so runtime browser models stay tracked on GitHub.
  - Updated `frontend/src/hooks/useMediaPipeHands.ts` to prefer local `/mediapipe/hands.js` on `localhost`/`127.0.0.1` and Capacitor before falling back to CDN, and ensured all recognized/buffering/low-confidence API responses update state cleanly.
- **Verification**: In headless Chrome fed with real hand frames (`video_01.mp4` converted to `.y4m`), all MediaPipe assets returned `200`, zero TFLite/WASM abort errors occurred, the green SignX reticle rendered around the hand, `"Buffering gesture (5/5)..."` -> `"Low confidence — hold sign steadily"` appeared in the UI, and `POST /api/translate/predict` calls returned HTTP `200`.

---

## 5. `SignX-AI-Lab` Dataset & Training Integration

- **Active Dataset**: Replaced the legacy dataset in active training configs (`backend/dataset/active_dataset_config.json`, `backend/dataset/prepare_active_dataset.py`) with the **17 `@silentsigns111` videos** (`video_01.mp4`–`video_17.mp4`, `71.22 MB` total, single creator: `single_signer: true`). Legacy scripts/metrics were backed up with SHA-256 checksums to `backend/dataset/legacy_backup/`.
- **Temporal & Preprocessing Architecture**: `SignX-AI-Lab` extracts 139-D non-mask features (3D palm-normalized left/right hand coordinates, hand presence indicators, delta velocities) with video-disjoint splits and strict `approved_count > 0` gate. OCR subtitles remain flagged as unverified (`ocr_labels_verified: false`).

---

## 6. Learning Section (17 Videos) Integration

- `backend/app/api/learning.py` exposes `GET /api/learning/videos` (all 17 guides `V01`–`V17`, single signer `@silentsigns111`, without fabricated meanings) and `GET /api/learning/videos/{video_id}/stream` (1 MB bounded `206 Partial Content` HTTP Range streaming).
- `frontend/src/pages/LearnFromHere.tsx` loads and plays all 17 videos inside the original 5-column selector grid and single shared `<video>` player.
- Playwright verified **17/17** videos loaded (`readyState >= 2`, `videoWidth > 0`) and played without errors.

---

## 7. Slow Login Diagnosis, Fix & Measurements

- **Root Causes**:
  1. **Frontend (`frontend/src/config/firebase.ts`, `frontend/src/pages/Login.tsx`)**: `getUserProfile(uid)` awaited Firestore `getDoc()` with **no timeout** (causing 10–30+ second hangs when Firestore WebChannel stalled or offline), `saveUserProfile` blocked navigation up to `1200ms`, and signup waited an extra hardcoded `500ms` `setTimeout`.
  2. **Backend (`backend/app/core/security.py`, `backend/app/services/auth_service.py`, `backend/app/core/database.py`, `backend/app/main.py`)**: `passlib` crashed with `ValueError: password cannot be longer than 72 bytes` against `bcrypt >= 4.1`, synchronous hashing blocked the async event loop, and `Base.metadata.create_all` was missing during lifespan startup for SQLite fallback.
- **Fixes Applied**:
  - Bounded `getUserProfile(uid, 600)` to `<= 600ms` with `localStorage` caching (`signx_profile_cache_<uid>`) and non-blocking background profile refresh + background `saveUserProfile(...)`.
  - Replaced `passlib` with direct `bcrypt` (`BCRYPT_ROUNDS = 10`, UTF-8 72-byte cap) dispatched via `asyncio.to_thread(...)` in `auth_service.py`, plus async `init_db()` table creation & fast `2s` Postgres connect timeout fallback in `database.py`.
- **Measured Backend Latency**:
  - Before: HTTP 500 `ValueError` crash on register/login (`passlib` bug).
  - After: `bcrypt` hash `90.7 ms`, verify `89.7 ms`; `POST /api/auth/register` `201 Created` in `145.6 ms`; `POST /api/auth/login` `200 OK` in `136.7 ms`; invalid password `401 Unauthorized` in `93.6 ms`.

---

## 8. Android APK Launcher Icon & Splash Update

- Compared `frontend/public/signx_logo.png` (`1024x1024` SignX hands + orange/green ring logo, matching `<link rel="icon" href="/signx_logo.png">` in `frontend/index.html`) against `frontend/android/app/src/main/res/`: found generic blue/white Capacitor `><` launcher PNGs and default Android robot vector foreground.
- Regenerated from `frontend/public/signx_logo.png` (preserving 1:1 aspect ratio, 80% safe-zone adaptive foreground centering, soft edge feathering, and `#FEFDF9` matching background in `values/ic_launcher_background.xml`):
  - `mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher.png` (`48, 72, 96, 144, 192`)
  - `mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher_round.png` (`48, 72, 96, 144, 192`)
  - `mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher_foreground.png` (`108, 162, 216, 324, 432`)
  - All `drawable*/splash.png` assets.
- **Validation**: PIL + ElementTree verification passed (`26 PNG assets and 10 XML resources`), and official Android SDK `build-tools/35.0.0/aapt2.exe compile --dir frontend/android/app/src/main/res` succeeded with exit code `0`.

---

## 9. UI Preservation Verification

- Preserved `#FAF7F2` background, `Plus Jakarta Sans` typography, headers, cards, Translator layout, Learning layout, and responsive sizing.
- Pixel comparison against BEFORE screenshots:
  - `/translator` desktop (`1280x800`): `0.034%` diff
  - `/translator` mobile (`390x844`): `0.062%` diff
  - `/learn` desktop (`1280x800`): `0.019%` diff
  - `/learn` mobile (`390x844`): `0.057%` diff

---

## 10. Automated Test Results

| Check | Command | Result | Scope / Notes |
|---|---|---|---|
| Backend + AI-Lab suite | `python -m pytest -v tests/ SignX-AI-Lab/tests/` | **64 passed, 0 failed** (`55.78s`) | Includes new real SQLite auth tests in `tests/backend/test_auth.py` |
| TypeScript & Vite build | `cd frontend && npm run build` | **Passed** (`0` errors, `10.76s`) | `tsc && vite build` |
| Frontend contract checks | `node tests/frontend/run_frontend_checks.mjs` | **7 passed, 0 failed** | Verifies MediaPipe `.tflite` `TFL3` headers, `useMediaPipeHands`, `firebase.ts` timeout |
| Frontend ESLint | `cd frontend && npm run lint` | **Not run (`eslint` missing)** | `eslint` not installed in `frontend/node_modules` |
| Android resource compile | `aapt2.exe compile --dir frontend/android/app/src/main/res` | **Passed (`ExitCode=0`)** | Compiled `1,813,164` bytes |
| Playwright E2E Chromium | `verify_ui_and_videos.py` + live `/translator` `.y4m` hand test + `/login` check | **Passed** | `17/17` videos playable; green hand reticle + `/api/translate/predict` HTTP 200; `0` JS page errors on `/login` |

---

## 11. GitHub Push & Excluded Files

- **Secrets Audit**: Only `.env.example` templates exist; `.env`, `__pycache__/`, `node_modules/`, `.venv/`, and `dist/` remain ignored.
- **Large File / Push Strategy**: An initial single `480.66 MiB` push timed out (`HTTP 408`). To ensure clean, fast pushes within GitHub limits while keeping all code, notebooks, scripts, MediaPipe runtime `.tflite` files, Android icons, and all 17 `raw_videos/` MP4s (`1.79 MB – 7.07 MB` each) tracked on GitHub:
  - Excluded `SignX-AI-Lab/dataset/processed/review_gallery/` (`282.64 MB`) and `SignX-AI-Lab/dataset/processed/priority1_ai_review/` (`32.00 MB`) in `.gitignore` (local regenerable preview contact-sheet PNGs remain intact on disk).
  - Staged and committed cleanly on local `main` in 4 chunked commits (`4026581`, `39d8686`, `c79fea9`, `ab29478`, `< 40 MB` per chunk) ready to push to `https://github.com/bhavyadavane14/Sign_Language`.
  - **Push Status**: Blocked on network connectivity from this environment (`fatal: unable to access 'https://github.com/bhavyadavane14/Sign_Language.git/': Failed to connect to github.com port 443 after 207 ms: Could not connect to server`). Push once internet/DNS access to `github.com:443` is available via:
    ```powershell
    git push origin 4026581:refs/heads/main
    git push origin 39d8686:refs/heads/main
    git push origin c79fea9:refs/heads/main
    git push -u origin main
    ```

---

## 12. Setup & Run Commands

```powershell
# 1. Start Backend (PowerShell from repo root)
cd backend
& "C:\Users\Bhavya Davane\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Start Frontend (new terminal from repo root)
cd frontend
npm install
npm run dev

# 3. Run Automated Tests
& "C:\Users\Bhavya Davane\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest -v tests/ SignX-AI-Lab/tests/
node tests/frontend/run_frontend_checks.mjs
```

### Remaining Manual Steps (Outside Codebase Automation)
1. Review and approve genuine ISL sign boundaries in `SignX-AI-Lab/dataset/processed/human_review_v2/approved_annotations_template.csv` (currently `0` approved rows).
2. Run `SignX-AI-Lab/notebooks/SignX_Final_Experiments_3_4.ipynb` on Colab GPU after approvals and place the resulting `signx_temporal_model.pt` + metadata JSONs inside `backend/model/signx_temporal/` to activate temporal Bi-LSTM/GRU inference.
3. Configure real `GEMINI_API_KEY` and production secrets in `.env` before deployment, and run `npx cap sync android` + `./gradlew assembleDebug` in Android Studio to package the updated launcher icon into a new signed `.apk`.
