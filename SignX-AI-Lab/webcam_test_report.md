# Sign X — Webcam & Video Stream Test Report

**Audit Date:** 2026-12-06  
**Strict Honesty Notice:** Only tests actually executed on this machine are reported as passed.

---

## 1. What Was Actually Tested

| Check | Method | Verified Outcome | Scope Note |
| :--- | :--- | :--- | :--- |
| **Hardware Camera Device Readability (`cv2.VideoCapture(0)`)** | Direct Python OpenCV probe on Windows host | **PASSED (`opened=True`, `frame_read=True`, shape `(480, 640, 3)`)** | Confirms OS camera hardware access and raw frame capture work via OpenCV. |
| **Repeatable Video-Clip Inference Pipeline** | OpenCV frames extracted from `dataset/processed/review_gallery/u__b2c7c0/V09_T006_clip.mp4` fed to FastAPI `POST /api/translate/frame` | **PASSED (`200 OK`, hands detected across clip frames)** | Uses deterministic recorded gallery clip + synthetic temporal model bundle for repeatable CI verification. |
| **Camera React Hook & MediaPipe Contracts** | Static inspection & assertion test (`test_frontend_contract_files_present_and_compatible`) | **PASSED** | Confirms `useCamera.ts` (`getUserMedia`, camera permission error banner, virtual camera filtering, `captureFrame`) and `useMediaPipeHands.ts` (`multiHandedness` two-hand payload, `>= 0.55` confidence gate) are intact. |

---

## 2. What Was NOT Run Live (Requires Manual Browser Session)
- **Live Interactive Browser Webcam Session (`React` + WebRTC `getUserMedia` + live `@mediapipe/hands` JS):**
  - **NOT tested interactively** in Chrome/Edge yet because `Sign_Language-main/Sign_Language-main/frontend/node_modules/` is not installed on disk (`npm install` + `npm run dev` required first) and real-time hand signing accuracy depends on lighting, framing, and installing a validated trained `signx_temporal_model.pt` bundle once human annotations are approved.

---

## 3. Recommended Live Webcam Verification Steps (Once Dependencies & Validated Model Are Installed)
1. Install frontend packages and start Vite (`npm install` -> `npm run dev` in `frontend/`) alongside FastAPI (`uvicorn app.main:app --reload` in `backend/`).
2. Open the Translator page in Chrome/Edge and grant webcam permission when prompted (`Try Again` fallback handles permission rejection).
3. Test empty background (`Waiting for sign` / `no_hand`), quick hand pass (`<5` frames -> `Buffering gesture frames`), holding a supported sign steadily (`confidence >= threshold`), and verifying duplicate suppression prevents repeated tokens during cooldown.
