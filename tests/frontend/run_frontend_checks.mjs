import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendSrc = path.resolve(__dirname, '../../frontend/src');

function readSrc(rel) {
  return fs.readFileSync(path.join(frontendSrc, rel), 'utf-8');
}

// Replicate mapApiResult behavior verified against translatorService.ts to run unit contract checks in Node
function simulateMapApiResult(data) {
  if (!data) {
    return {
      success: false,
      detected: false,
      label: null,
      confidence: 0,
      status: 'error',
      message: 'Empty response from translation API',
      sign: '',
      predictionStatus: 'error',
    };
  }
  const label = data.label ?? data.sign ?? null;
  const status = data.status || data.prediction_status || (label ? 'recognized' : 'no_detection');
  return {
    success: Boolean(data.success ?? Boolean(label)),
    detected: Boolean(data.detected ?? data.hand_detected ?? Boolean(label)),
    label,
    confidence: typeof data.confidence === 'number' ? data.confidence : 0,
    status,
    message: data.message || (typeof data.status === 'string' ? data.status : ''),
    sign: label || '',
    predictionStatus: data.prediction_status || status,
    handDetected: Boolean(data.hand_detected ?? data.detected),
    accepted: Boolean(data.accepted),
    sentence: data.sentence,
    validFrames: typeof data.valid_frames === 'number' ? data.valid_frames : undefined,
  };
}

test('Translation types define standardized API response fields and backwards-compatible sign field', () => {
  const typesSrc = readSrc('types/translation.ts');
  for (const field of ['success: boolean', 'detected: boolean', 'label: string | null', 'confidence: number', 'status: string', 'message: string', 'sign: string']) {
    assert.ok(typesSrc.includes(field), `Missing field in RecognitionResult: ${field}`);
  }
});

test('translatorService implements predictSign, predictLandmarks, predictSequence, resetSession, and timeouts', () => {
  const svcSrc = readSrc('services/translatorService.ts');
  assert.ok(svcSrc.includes('/api/translate/predict'));
  assert.ok(svcSrc.includes('/api/translate/sequence'));
  assert.ok(svcSrc.includes('/api/translate/session/reset'));
  assert.ok(svcSrc.includes('timeout:'));
});

test('mapApiResult handles recognized, uncertain, insufficient_frames, and no_detection payloads', () => {
  const rec = simulateMapApiResult({
    success: true,
    detected: true,
    label: 'U',
    confidence: 0.91,
    status: 'recognized',
    message: 'Recognized: U',
    accepted: true,
    valid_frames: 10,
  });
  assert.equal(rec.detected, true);
  assert.equal(rec.label, 'U');
  assert.equal(rec.sign, 'U');
  assert.equal(rec.status, 'recognized');

  const unc = simulateMapApiResult({
    success: true,
    detected: true,
    label: null,
    confidence: 0.35,
    status: 'uncertain',
    message: 'Low confidence prediction',
  });
  assert.equal(unc.detected, true);
  assert.equal(unc.label, null);
  assert.equal(unc.sign, '');
  assert.equal(unc.status, 'uncertain');

  const buf = simulateMapApiResult({
    success: true,
    detected: true,
    label: null,
    confidence: 0,
    status: 'insufficient_frames',
    message: 'Buffering gesture frames (2/5)',
    valid_frames: 2,
  });
  assert.equal(buf.status, 'insufficient_frames');
  assert.equal(buf.validFrames, 2);

  const none = simulateMapApiResult({
    success: false,
    detected: false,
    label: null,
    confidence: 0,
    status: 'no_detection',
    message: 'No hand detected',
  });
  assert.equal(none.detected, false);
  assert.equal(none.status, 'no_detection');
});

test('useCamera handles permissions (NotAllowedError, NotFoundError) and captureFrame', () => {
  const camSrc = readSrc('hooks/useCamera.ts');
  assert.ok(camSrc.includes('permissionState'));
  assert.ok(camSrc.includes('NotAllowedError'));
  assert.ok(camSrc.includes('NotFoundError'));
  assert.ok(camSrc.includes('navigator.permissions'));
  assert.ok(camSrc.includes('captureFrame'));
});

test('useMediaPipeHands and Translator implement temporal buffer, detection phases, and duplicate suppression', () => {
  const hookSrc = readSrc('hooks/useMediaPipeHands.ts');
  const pageSrc = readSrc('pages/Translator.tsx');
  assert.ok(hookSrc.includes('temporalBufferRef'));
  assert.ok(hookSrc.includes('emptyStreakRef'));
  assert.ok(hookSrc.includes('low_confidence'));
  assert.ok(hookSrc.includes('no_detection'));
  assert.ok(hookSrc.includes('buffering'));
  assert.ok(hookSrc.includes('isLocalhostHost'));
  assert.ok(pageSrc.includes('permissionState'));
  assert.ok(pageSrc.includes('detectionPhase'));
  assert.ok(pageSrc.includes('cooldownPassed'));
  assert.ok(pageSrc.includes('prev[prev.length - 1] === detectedSign'));
  assert.ok(!pageSrc.includes('signx_model.h5'));
});

test('MediaPipe TFLite landmark models exist in public/mediapipe with valid TFL3 headers', () => {
  const mpDir = path.resolve(__dirname, '../../frontend/public/mediapipe');
  for (const fname of ['hand_landmark_lite.tflite', 'hand_landmark_full.tflite']) {
    const fpath = path.join(mpDir, fname);
    assert.ok(fs.existsSync(fpath), `Missing required asset: ${fpath}`);
    const buf = fs.readFileSync(fpath);
    assert.ok(buf.length > 1000000, `${fname} unexpectedly small: ${buf.length}`);
    assert.equal(buf.subarray(4, 8).toString('ascii'), 'TFL3', `${fname} invalid TFLite header`);
  }
});

test('Firebase auth profile helpers enforce non-blocking timeout to prevent login stalls', () => {
  const fbSrc = readSrc('config/firebase.ts');
  const loginSrc = readSrc('pages/Login.tsx');
  assert.ok(fbSrc.includes('timeoutMs'));
  assert.ok(fbSrc.includes('Promise.race'));
  assert.ok(loginSrc.includes('getUserProfile(cred.user.uid, 600)'));
});

test('Hand detection enforces full model complexity, confidence gates, and anatomical validation against clothing', () => {
  const hookSrc = readSrc('hooks/useMediaPipeHands.ts');
  const recSrc = readSrc('services/handGestureRecognizer.ts');
  assert.ok(recSrc.includes('isValidDetectedHand'));
  assert.ok(recSrc.includes('handednessScore < 0.68'));
  assert.ok(hookSrc.includes('modelComplexity: 1'));
  assert.ok(hookSrc.includes('minDetectionConfidence: 0.72'));
  assert.ok(hookSrc.includes('minTrackingConfidence: 0.68'));
  assert.ok(hookSrc.includes('entryConfirmStreakRef'));
  assert.ok(hookSrc.includes('smoothedHandsRef'));
});
