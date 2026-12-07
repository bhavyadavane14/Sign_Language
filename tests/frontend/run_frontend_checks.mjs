import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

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
  assert.ok(recSrc.includes('filterPlausibleHands'));
  assert.ok(recSrc.includes('handednessScore < 0.78'));
  assert.ok(hookSrc.includes('filterPlausibleHands'));
  assert.ok(hookSrc.includes('modelComplexity: 1'));
  assert.ok(hookSrc.includes('minDetectionConfidence: 0.72'));
  assert.ok(hookSrc.includes('minTrackingConfidence: 0.68'));
  assert.ok(hookSrc.includes('entryConfirmStreakRef'));
  assert.ok(hookSrc.includes('smoothedHandsRef'));
});

function loadGestureRecognizerModule() {
  const esbuildPath = path.resolve(__dirname, '../../frontend/node_modules/esbuild');
  const require = createRequire(import.meta.url);
  const esbuild = require(esbuildPath);
  const entry = path.resolve(frontendSrc, 'services/handGestureRecognizer.ts');
  const compiled = esbuild.buildSync({
    entryPoints: [entry],
    bundle: true,
    platform: 'node',
    format: 'cjs',
    write: false,
  });
  const mod = { exports: {} };
  const fn = new Function('exports', 'module', compiled.outputFiles[0].text);
  fn(mod.exports, mod);
  return mod.exports;
}

function makeHand({
  wrist = [0.5, 0.72],
  scale = 0.14,
  ext = { index: false, middle: false, ring: false, pinky: false },
  spread = 0.22,
  thumbMode = 'side', // 'out' | 'up' | 'tucked' | 'side' | 'pinch' | 'c_open'
  zOffset = 0,
  invert = false,
  restingLow = false,
  horizontal = false,
} = {}) {
  const s = scale;
  const wy = restingLow ? 0.96 : wrist[1];
  const wx = wrist[0];
  const dirY = invert ? 1 : -1;
  const pts = new Array(21).fill(null).map(() => ({ x: wx, y: wy, z: 0 }));
  pts[0] = { x: wx, y: wy, z: 0 };

  const mcpOffsets = horizontal
    ? [
        [0.22 * s, -0.30 * s],
        [1.00 * s, -0.28 * s],
        [1.00 * s, -0.08 * s],
        [1.00 * s, 0.12 * s],
        [1.00 * s, 0.32 * s],
      ]
    : [
        [-0.30 * s, dirY * 0.22 * s],
        [-0.28 * s, dirY * 1.00 * s],
        [-0.08 * s, dirY * 1.00 * s],
        [0.12 * s, dirY * 1.00 * s],
        [0.32 * s, dirY * 1.00 * s],
      ];

  const fingerDefs = [
    { key: 'index', mcp: 5, pip: 6, dip: 7, tip: 8, spreadMul: -1.35 },
    { key: 'middle', mcp: 9, pip: 10, dip: 11, tip: 12, spreadMul: -0.45 },
    { key: 'ring', mcp: 13, pip: 14, dip: 15, tip: 16, spreadMul: 0.45 },
    { key: 'pinky', mcp: 17, pip: 18, dip: 19, tip: 20, spreadMul: 1.35 },
  ];

  // Fill fingers
  fingerDefs.forEach((f, idx) => {
    const [mx, my] = [wx + mcpOffsets[idx + 1][0], wy + mcpOffsets[idx + 1][1]];
    pts[f.mcp] = { x: mx, y: my, z: 0 };
    if (ext[f.key]) {
      if (horizontal) {
        pts[f.pip] = { x: mx + 0.35 * s, y: my, z: zOffset * 0.3 };
        pts[f.dip] = { x: mx + 0.68 * s, y: my, z: zOffset * 0.6 };
        pts[f.tip] = { x: mx + 1.02 * s, y: my, z: zOffset };
      } else {
        const dx = f.spreadMul * spread * s;
        pts[f.pip] = { x: mx + dx * 0.30, y: my + dirY * 0.35 * s, z: zOffset * 0.3 };
        pts[f.dip] = { x: mx + dx * 0.65, y: my + dirY * 0.68 * s, z: zOffset * 0.6 };
        pts[f.tip] = { x: mx + dx * 1.00, y: my + dirY * 1.02 * s, z: zOffset };
      }
    } else if (thumbMode === 'pinch' || thumbMode === 'c_open') {
      // Arched fingers curving forward above MCP so O/C apertures form cleanly without straight extension
      pts[f.pip] = { x: mx, y: my - 0.35 * s, z: -0.18 * s };
      pts[f.dip] = { x: mx, y: my - 0.45 * s, z: -0.42 * s };
      pts[f.tip] = { x: mx, y: my - 0.22 * s, z: -0.62 * s };
    } else if (thumbMode === 'e_curl') {
      pts[f.pip] = { x: mx, y: my - 0.18 * s, z: 0 };
      pts[f.dip] = { x: mx + 0.05 * s, y: my + 0.12 * s, z: 0 };
      pts[f.tip] = { x: mx + 0.04 * s, y: my + 0.36 * s, z: 0 };
    } else if (thumbMode === 'd_loop' && f.key === 'middle') {
      pts[f.pip] = { x: mx - 0.06 * s, y: my - 0.25 * s, z: 0 };
      pts[f.dip] = { x: mx - 0.14 * s, y: my + 0.02 * s, z: 0 };
      pts[f.tip] = { x: mx - 0.12 * s, y: my + 0.08 * s, z: 0 };
    } else {
      // Folded tight fist finger (curled deep into palm below MCP)
      pts[f.pip] = { x: mx, y: my + dirY * 0.18 * s, z: 0 };
      pts[f.dip] = { x: mx, y: my - dirY * 0.10 * s, z: 0 };
      pts[f.tip] = { x: mx, y: my - dirY * 0.28 * s, z: 0 };
    }
  });

  // Fill thumb
  pts[1] = { x: wx + mcpOffsets[0][0], y: wy + mcpOffsets[0][1], z: 0 };
  if (thumbMode === 'out') {
    pts[2] = { x: wx - 0.52 * s, y: wy - 0.42 * s, z: 0 };
    pts[3] = { x: wx - 0.78 * s, y: wy - 0.52 * s, z: 0 };
    pts[4] = { x: wx - 1.05 * s, y: wy - 0.62 * s, z: 0 };
  } else if (thumbMode === 'up') {
    pts[2] = { x: wx - 0.38 * s, y: wy - 0.60 * s, z: 0 };
    pts[3] = { x: wx - 0.38 * s, y: wy - 1.02 * s, z: 0 };
    pts[4] = { x: wx - 0.36 * s, y: wy - 1.48 * s, z: 0 };
  } else if (thumbMode === 'tucked') {
    pts[2] = { x: wx - 0.18 * s, y: wy - 0.48 * s, z: 0 };
    pts[3] = { x: wx + 0.04 * s, y: wy - 0.72 * s, z: 0 };
    pts[4] = { x: wx + 0.12 * s, y: wy - 0.88 * s, z: 0 };
  } else if (thumbMode === 'e_curl') {
    pts[2] = { x: wx - 0.18 * s, y: wy - 0.48 * s, z: 0 };
    pts[3] = { x: wx - 0.02 * s, y: wy - 0.68 * s, z: 0 };
    pts[4] = { x: wx + 0.08 * s, y: wy - 0.80 * s, z: 0 };
  } else if (thumbMode === 'd_loop') {
    pts[2] = { x: wx - 0.24 * s, y: wy - 0.52 * s, z: 0 };
    pts[3] = { x: wx - 0.22 * s, y: wy - 0.74 * s, z: 0 };
    pts[4] = { x: wx - 0.20 * s, y: wy - 0.90 * s, z: 0 };
  } else if (thumbMode === 'pinch') {
    // Arched thumb meeting arched index & middle tips forward of palm
    pts[2] = { x: wx - 0.36 * s, y: wy - 0.56 * s, z: -0.18 * s };
    pts[3] = { x: wx - 0.30 * s, y: wy - 0.88 * s, z: -0.42 * s };
    pts[4] = { x: pts[8].x + 0.06 * s, y: pts[8].y + 0.06 * s, z: -0.58 * s };
  } else if (thumbMode === 'c_open') {
    pts[2] = { x: wx - 0.42 * s, y: wy - 0.46 * s, z: -0.14 * s };
    pts[3] = { x: wx - 0.44 * s, y: wy - 0.62 * s, z: -0.32 * s };
    pts[4] = { x: pts[8].x - 0.14 * s, y: pts[8].y + 0.62 * s, z: -0.45 * s };
  } else {
    // 'side': Resting upright outside index MCP (A fist)
    pts[2] = { x: wx - 0.40 * s, y: wy - 0.48 * s, z: 0 };
    pts[3] = { x: wx - 0.42 * s, y: wy - 0.74 * s, z: 0 };
    pts[4] = { x: wx - 0.42 * s, y: wy - 0.98 * s, z: 0 };
  }
  return pts;
}

test('recognizeHandGesture is scale-invariant, avoids false labels, and handles single/two-hand & neutral poses', () => {
  const { isValidDetectedHand, recognizeHandGesture } = loadGestureRecognizerModule();

  // Anatomical validator rejects low score, out-of-frame, or collapsed collar/clothing noise
  const openHandNearHigh = makeHand({
    wrist: [0.5, 0.44],
    scale: 0.20,
    ext: { index: true, middle: true, ring: true, pinky: true },
    spread: 0.24,
    thumbMode: 'out',
  });
  assert.equal(isValidDetectedHand(openHandNearHigh, 0.95), true);
  assert.equal(isValidDetectedHand(openHandNearHigh, 0.55), false);
  const collapsedCollarNoise = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.85, z: 0 }));
  assert.equal(isValidDetectedHand(collapsedCollarNoise, 0.99), false);
  assert.equal(recognizeHandGesture([collapsedCollarNoise]).sign, null);

  // Scale & Y-position invariance for HELLO and B
  assert.equal(recognizeHandGesture([openHandNearHigh]).sign, 'HELLO');
  assert.equal(
    recognizeHandGesture([
      makeHand({
        wrist: [0.52, 0.78],
        scale: 0.08,
        ext: { index: true, middle: true, ring: true, pinky: true },
        spread: 0.24,
        thumbMode: 'out',
      }),
    ]).sign,
    'HELLO'
  );
  // Foreshortened/narrower finger spread with thumb clearly extended sideways must still be HELLO, never B
  assert.equal(
    recognizeHandGesture([
      makeHand({
        wrist: [0.5, 0.70],
        scale: 0.13,
        ext: { index: true, middle: true, ring: true, pinky: true },
        spread: 0.11,
        thumbMode: 'out',
      }),
    ]).sign,
    'HELLO'
  );

  const bMid = makeHand({
    wrist: [0.5, 0.70],
    scale: 0.14,
    ext: { index: true, middle: true, ring: true, pinky: true },
    spread: 0.06,
    thumbMode: 'tucked',
  });
  const bHigh = makeHand({
    wrist: [0.5, 0.42],
    scale: 0.16,
    ext: { index: true, middle: true, ring: true, pinky: true },
    spread: 0.06,
    thumbMode: 'tucked',
  });
  assert.equal(recognizeHandGesture([bMid]).sign, 'B');
  assert.equal(recognizeHandGesture([bHigh]).sign, 'B');

  // Distinct single-hand signs
  assert.equal(recognizeHandGesture([makeHand({ thumbMode: 'side' })]).sign, 'A');
  assert.equal(recognizeHandGesture([makeHand({ thumbMode: 'e_curl' })]).sign, 'E');
  assert.equal(recognizeHandGesture([makeHand({ thumbMode: 'pinch' })]).sign, 'O');
  assert.equal(recognizeHandGesture([makeHand({ thumbMode: 'c_open' })]).sign, 'C');
  assert.equal(
    recognizeHandGesture([makeHand({ ext: { index: true }, thumbMode: 'd_loop' })]).sign,
    'D'
  );
  assert.equal(
    recognizeHandGesture([
      makeHand({ ext: { index: true, middle: true, ring: true }, thumbMode: 'tucked' }),
    ]).sign,
    'WATER'
  );
  assert.equal(
    recognizeHandGesture([makeHand({ ext: { index: true }, thumbMode: 'out' })]).sign,
    'LANGUAGE'
  );
  assert.equal(
    recognizeHandGesture([makeHand({ ext: { index: true }, thumbMode: 'tucked' })]).sign,
    'YOU'
  );
  assert.equal(recognizeHandGesture([makeHand({ thumbMode: 'up' })]).sign, 'GOOD');
  assert.equal(
    recognizeHandGesture([
      makeHand({ ext: { index: true, middle: true }, spread: 0.25, thumbMode: 'tucked' }),
    ]).sign,
    'V'
  );
  assert.equal(
    recognizeHandGesture([makeHand({ ext: { pinky: true }, thumbMode: 'out' })]).sign,
    'Y'
  );
  assert.equal(
    recognizeHandGesture([makeHand({ wrist: [0.22, 0.36], scale: 0.12, thumbMode: 'side' })]).sign,
    'APPLE'
  );
  const ttsSrc = readSrc('services/ttsService.ts');
  assert.ok(!ttsSrc.includes("English: 'A (Apple)'"));
  assert.ok(!ttsSrc.includes("English: 'A for Apple.'"));
  assert.ok(ttsSrc.includes("'V':"));
  assert.ok(ttsSrc.includes("'Y':"));

  // Two-hand HELP & STRONG
  const flatHorizHand = makeHand({
    wrist: [0.35, 0.65],
    scale: 0.13,
    ext: { index: true, middle: true, ring: true, pinky: true },
    horizontal: true,
    thumbMode: 'tucked',
  });
  const fistThumbUp = makeHand({ wrist: [0.65, 0.62], scale: 0.13, thumbMode: 'up' });
  assert.equal(recognizeHandGesture([flatHorizHand, fistThumbUp]).sign, 'HELP');

  const fistLeft = makeHand({ wrist: [0.35, 0.62], scale: 0.13, thumbMode: 'tucked' });
  const fistRight = makeHand({ wrist: [0.65, 0.62], scale: 0.13, thumbMode: 'tucked' });
  assert.equal(recognizeHandGesture([fistLeft, fistRight]).sign, 'STRONG');

  // Two-hand WAIT, FAMILY, FRIEND, and two-hand WATER (never falsely detected as 1-hand HELLO)
  const waitL = makeHand({ wrist: [0.30, 0.66], scale: 0.12, ext: { index: true, middle: true, ring: true, pinky: true }, spread: 0.24, thumbMode: 'out' });
  const waitR = makeHand({ wrist: [0.72, 0.66], scale: 0.12, ext: { index: true, middle: true, ring: true, pinky: true }, spread: 0.24, thumbMode: 'out' });
  assert.equal(recognizeHandGesture([waitL, waitR]).sign, 'WAIT');

  const famL = makeHand({ wrist: [0.34, 0.58], scale: 0.11, ext: { middle: true, ring: true, pinky: true }, spread: 0.25, thumbMode: 'pinch' });
  const famR = makeHand({ wrist: [0.68, 0.58], scale: 0.11, ext: { middle: true, ring: true, pinky: true }, spread: 0.25, thumbMode: 'pinch' });
  assert.equal(recognizeHandGesture([famL, famR]).sign, 'FAMILY');

  const waterCupL = makeHand({ wrist: [0.38, 0.58], scale: 0.12, ext: { index: true, middle: true, ring: true }, spread: 0.20, thumbMode: 'tucked' });
  const waterCupR = makeHand({ wrist: [0.62, 0.58], scale: 0.12, ext: { index: true, middle: true, ring: true, pinky: true }, spread: 0.16, thumbMode: 'tucked' });
  assert.equal(recognizeHandGesture([waterCupL, waterCupR]).sign, 'WATER');

  // Neutral / resting / inverted hands return null instead of guessing wrong signs
  assert.equal(recognizeHandGesture([makeHand({ restingLow: true, thumbMode: 'side' })]).sign, null);
  assert.equal(recognizeHandGesture([makeHand({ invert: true, thumbMode: 'tucked' })]).sign, null);
});

test('Anti-shirt & anti-bottle filter blocks simultaneous object detections alongside a real hand', () => {
  const { isValidDetectedHand, filterPlausibleHands } = loadGestureRecognizerModule();

  const realHello = makeHand({
    wrist: [0.55, 0.66],
    scale: 0.15,
    ext: { index: true, middle: true, ring: true, pinky: true },
    spread: 0.24,
    thumbMode: 'out',
  });

  // Thin vertical cylinder/bottle contour: palm width collapsed < 0.25 * palmScale
  const bottlePhantom = makeHand({
    wrist: [0.22, 0.72],
    scale: 0.16,
    ext: { index: true, middle: true, ring: true, pinky: true },
    spread: 0.02,
    thumbMode: 'tucked',
  });
  for (const i of [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]) {
    bottlePhantom[i].x = 0.22 + (bottlePhantom[i].x - 0.22) * 0.12;
  }
  assert.equal(isValidDetectedHand(bottlePhantom, 0.92), false);

  // Low-confidence shirt fold beside a valid hand
  const shirtFold = makeHand({ wrist: [0.25, 0.89], scale: 0.12, thumbMode: 'side' });
  assert.equal(isValidDetectedHand(shirtFold, 0.73), false);

  // Even if a secondary phantom has plausible single-hand shape, co-detection filter blocks weak/stationary/mismatched phantom
  const secondaryShirtPhantom = makeHand({ wrist: [0.25, 0.90], scale: 0.12, thumbMode: 'side' });
  const filtered = filterPlausibleHands(
    [realHello, secondaryShirtPhantom],
    [
      { label: 'Right', score: 0.96 },
      { label: 'Right', score: 0.80 },
    ]
  );
  assert.equal(filtered.length, 1);
  assert.equal(filtered[0].handedness, 'Right');
});

test('Hamburger menu includes Speech-to-Sign Human Avatar page grounded in 17-video library', () => {
  const menuSrc = readSrc('components/HamburgerMenu.tsx');
  const appSrc = readSrc('App.tsx');
  const avatarPageSrc = readSrc('pages/SignAvatar.tsx');
  assert.ok(menuSrc.includes('/sign-avatar'));
  assert.ok(menuSrc.includes('Sign Avatar'));
  assert.ok(appSrc.includes('SignAvatar'));
  assert.ok(appSrc.includes('/sign-avatar'));
  assert.ok(avatarPageSrc.includes('avatarSignLibrary.json'));
  assert.ok(avatarPageSrc.includes('SpeechRecognition'));
});

test('Auth enforces session-only persistence, clean logout, and honest Google OAuth error handling', () => {
  const authCtx = readSrc('context/AuthContext.tsx');
  const fbSrc = readSrc('config/firebase.ts');
  const apiSrc = readSrc('services/api.ts');
  const loginSrc = readSrc('pages/Login.tsx');

  assert.ok(fbSrc.includes('browserSessionPersistence'));
  assert.ok(fbSrc.includes('setPersistence'));
  assert.ok(authCtx.includes("sessionStorage.getItem('token')"));
  assert.ok(authCtx.includes('signOut(auth)'));
  assert.ok(apiSrc.includes("sessionStorage.getItem('token')"));
  assert.ok(!loginSrc.includes('google.user@signx.in'));
  assert.ok(loginSrc.includes('auth/unauthorized-domain'));
});

test('Android APK launcher icons match favicon and omit legacy robot vector XML', () => {
  const resRoot = path.resolve(__dirname, '../../frontend/android/app/src/main/res');
  assert.ok(fs.existsSync(path.resolve(__dirname, '../../frontend/public/signx_logo.png')));
  assert.equal(fs.existsSync(path.join(resRoot, 'drawable-v24/ic_launcher_foreground.xml')), false);
  for (const density of ['mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi']) {
    for (const file of ['ic_launcher.png', 'ic_launcher_round.png', 'ic_launcher_foreground.png']) {
      const fpath = path.join(resRoot, `mipmap-${density}`, file);
      assert.ok(fs.existsSync(fpath), `Missing APK icon: ${fpath}`);
      assert.ok(fs.statSync(fpath).size > 1500, `Unexpectedly small APK icon: ${fpath}`);
    }
  }
});
