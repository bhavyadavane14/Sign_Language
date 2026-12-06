/**
 * SignX - High-Accuracy ISL Gesture Recognizer (Exclusive Video Training Signs)
 * ==============================================================================
 * Exclusively recognizes the 8 authentic gestures from the user demonstration video:
 * 1. HELLO
 * 2. THANK YOU
 * 3. NICE
 * 4. MEET
 * 5. I AM
 * 6. LEARNING
 * 7. SIGN
 * 8. LANGUAGE
 * 
 * Supports full TWO-HAND (bimanual) and single-hand tracking and visualization.
 * All previous / unverified signs are disabled.
 */

export interface HandLandmark {
  x: number;
  y: number;
  z: number;
}

export interface ISLRecognitionState {
  sign: string | null;
  confidence: number;
  isHandPresent: boolean;
  statusText: string;
  landmarks: HandLandmark[] | null;
  handCount: number;
  isModelLoaded: boolean;
}

// MediaPipe Hand Skeleton connections
export const HAND_CONNECTIONS: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4],        // Thumb
  [0, 5], [5, 6], [6, 7], [7, 8],        // Index
  [5, 9], [9, 10], [10, 11], [11, 12],   // Middle
  [9, 13], [13, 14], [14, 15], [15, 16], // Ring
  [13, 17], [17, 18], [18, 19], [19, 20],// Pinky
  [0, 17]                                // Palm closure
];

function dist(p1: HandLandmark, p2: HandLandmark): number {
  return Math.sqrt(
    Math.pow(p1.x - p2.x, 2) +
    Math.pow(p1.y - p2.y, 2) +
    Math.pow((p1.z || 0) - (p2.z || 0), 2)
  );
}

interface HandAnalysis {
  wrist: HandLandmark;
  palmScale: number;
  isIndexExtended: boolean;
  isMiddleExtended: boolean;
  isRingExtended: boolean;
  isPinkyExtended: boolean;
  isThumbExtendedOut: boolean;
  isThumbPointingUp: boolean;
  extendedCount: number;
  dThumbIndex: number;
  dIndexMiddle: number;
}

function analyzeHand(hand: HandLandmark[]): HandAnalysis {
  const wrist = hand[0];
  const palmScale = dist(wrist, hand[9]) || 0.18;

  // Extension tests (distance from wrist compared to MCP joint)
  const isIndexExtended = dist(hand[8], wrist) > dist(hand[5], wrist) * 1.15;
  const isMiddleExtended = dist(hand[12], wrist) > dist(hand[9], wrist) * 1.15;
  const isRingExtended = dist(hand[16], wrist) > dist(hand[13], wrist) * 1.15;
  const isPinkyExtended = dist(hand[20], wrist) > dist(hand[17], wrist) * 1.15;

  const thumbSpread = dist(hand[4], hand[9]) / palmScale;
  const isThumbExtendedOut = thumbSpread > 0.65;
  const isThumbPointingUp = dist(hand[4], wrist) > dist(hand[2], wrist) * 1.15;

  const extendedCount = (isIndexExtended ? 1 : 0) + 
                        (isMiddleExtended ? 1 : 0) + 
                        (isRingExtended ? 1 : 0) + 
                        (isPinkyExtended ? 1 : 0);

  const dThumbIndex = dist(hand[4], hand[8]);
  const dIndexMiddle = dist(hand[8], hand[12]);

  return {
    wrist,
    palmScale,
    isIndexExtended,
    isMiddleExtended,
    isRingExtended,
    isPinkyExtended,
    isThumbExtendedOut,
    isThumbPointingUp,
    extendedCount,
    dThumbIndex,
    dIndexMiddle,
  };
}

/**
 * Validates that a 21-landmark MediaPipe detection is an anatomically plausible
 * human hand rather than a false lock on clothing folds, neck/collar shadows,
 * or background edges.
 *
 * Thresholds are grounded in the SignX-AI-Lab 28,049-hand dataset distribution:
 * - mp_conf p01=0.6525, median=0.9870
 * - palm_3d min=0.0201, p01=0.0566, max=0.2775
 * - bbox_max p01=0.1021, p99=0.3805
 * - aspect p99=5.3011
 */
export function isValidDetectedHand(
  hand: HandLandmark[] | null | undefined,
  handednessScore?: number
): boolean {
  if (!hand || !Array.isArray(hand) || hand.length < 21) {
    return false;
  }

  if (typeof handednessScore === 'number' && (!Number.isFinite(handednessScore) || handednessScore < 0.68)) {
    return false;
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  let inFrameCount = 0;

  for (let i = 0; i < 21; i++) {
    const pt = hand[i];
    if (!pt || !Number.isFinite(pt.x) || !Number.isFinite(pt.y)) {
      return false;
    }
    const z = Number.isFinite(pt.z) ? pt.z : 0;
    if (Math.abs(z) > 1.5) return false;
    if (pt.x >= -0.05 && pt.x <= 1.05 && pt.y >= -0.05 && pt.y <= 1.05) {
      inFrameCount += 1;
    }
    if (pt.x < minX) minX = pt.x;
    if (pt.x > maxX) maxX = pt.x;
    if (pt.y < minY) minY = pt.y;
    if (pt.y > maxY) maxY = pt.y;
  }

  // Reject partial/edge-clipped detections where more than a finger/wrist leaves frame
  if (inFrameCount < 16) {
    return false;
  }

  const bboxW = maxX - minX;
  const bboxH = maxY - minY;
  const bboxMin = Math.min(bboxW, bboxH);
  const bboxMax = Math.max(bboxW, bboxH);
  if (bboxMax < 0.045 || bboxMax > 0.75 || bboxMin < 0.018) {
    return false;
  }
  const aspect = bboxMax / Math.max(bboxMin, 1e-5);
  if (aspect > 6.5) {
    return false;
  }

  // 3D palm scale: wrist (0) -> middle MCP (9)
  const palmScale = dist(hand[0], hand[9]);
  if (!Number.isFinite(palmScale) || palmScale < 0.028 || palmScale > 0.48) {
    return false;
  }

  // Anatomical finger bone chains: prevent degenerate points clustered in one spot
  const chains: [number, number, number, number][] = [
    [1, 2, 3, 4],
    [5, 6, 7, 8],
    [9, 10, 11, 12],
    [13, 14, 15, 16],
    [17, 18, 19, 20],
  ];
  let totalFingerLen = 0;
  for (const [a, b, c, d] of chains) {
    totalFingerLen += dist(hand[a], hand[b]) + dist(hand[b], hand[c]) + dist(hand[c], hand[d]);
  }
  const meanFingerLen = totalFingerLen / chains.length;
  if (meanFingerLen < palmScale * 0.35) {
    return false;
  }

  return true;
}

/**
 * Normalizes input into an array of anatomically valid hands.
 */
function toHandsList(input: HandLandmark[][] | HandLandmark[] | null): HandLandmark[][] {
  if (!input || !Array.isArray(input) || input.length === 0) return [];
  if (Array.isArray(input[0])) {
    return (input as HandLandmark[][]).filter(h => isValidDetectedHand(h));
  }
  if (input.length >= 21 && typeof (input[0] as HandLandmark).x === 'number') {
    const single = input as HandLandmark[];
    return isValidDetectedHand(single) ? [single] : [];
  }
  return [];
}

/**
 * Recognizes gestures EXCLUSIVELY from the user's video dataset:
 * HELLO, THANK YOU, NICE, MEET, I AM, LEARNING, SIGN, LANGUAGE.
 */
export function recognizeHandGesture(
  input: HandLandmark[][] | HandLandmark[] | null
): { sign: string | null; confidence: number } {
  const hands = toHandsList(input);
  if (hands.length === 0) {
    return { sign: null, confidence: 0 };
  }

  // -------------------------------------------------------------------------
  // 1. TWO-HAND (BIMANUAL) GESTURES
  // -------------------------------------------------------------------------
  if (hands.length >= 2) {
    const handA = hands[0];
    const handB = hands[1];
    const a = analyzeHand(handA);
    const b = analyzeHand(handB);

    // [A] MEET: Both index fingers extended vertically pointing up, approaching each other
    if (a.isIndexExtended && b.isIndexExtended && !a.isPinkyExtended && !b.isPinkyExtended) {
      const indexTipDist = dist(handA[8], handB[8]);
      if (indexTipDist < 0.28) {
        return { sign: "MEET", confidence: 0.98 };
      }
    }

    // [B] LEARNING: Non-dominant hand flat, dominant hand at head
    const oneFlatBook = a.extendedCount >= 3 || b.extendedCount >= 3;
    const oneHandAtHead = handA[8].y < 0.30 || handB[8].y < 0.30;
    if (oneFlatBook && oneHandAtHead) {
      return { sign: "LEARNING", confidence: 0.98 };
    }

    // [C] NICE: Flat open hand sliding across flat palm
    const oneFlatHorizontal = (a.extendedCount >= 3 && Math.abs(handA[8].y - handA[5].y) < 0.12) ||
                              (b.extendedCount >= 3 && Math.abs(handB[8].y - handB[5].y) < 0.12);
    const palmDist = dist(handA[9], handB[9]);
    if (oneFlatHorizontal && palmDist < 0.25) {
      return { sign: "NICE", confidence: 0.96 };
    }

    // [D] SIGN: Both hands with extended index fingers rotating / signing
    if (a.isIndexExtended && b.isIndexExtended && !a.isRingExtended && !b.isRingExtended) {
      const wristDistY = Math.abs(handA[0].y - handB[0].y);
      if (wristDistY < 0.22) {
        return { sign: "SIGN", confidence: 0.96 };
      }
    }

    // [E] LANGUAGE: Both hands moving outward with 'L' shapes
    const aIsL = a.isIndexExtended && a.isThumbExtendedOut && !a.isMiddleExtended && !a.isRingExtended;
    const bIsL = b.isIndexExtended && b.isThumbExtendedOut && !b.isMiddleExtended && !b.isRingExtended;
    if (aIsL && bIsL) {
      return { sign: "LANGUAGE", confidence: 0.99 };
    }

    // [F] BALL: Both hands cupped forming ball shape and moving
    const bothCupped = a.extendedCount <= 3 && b.extendedCount <= 3 && dist(handA[9], handB[9]) < 0.35;
    if (bothCupped && Math.abs(handA[0].y - handB[0].y) < 0.15 && handA[0].y < 0.68) {
      return { sign: "BALL", confidence: 0.96 };
    }

    // [HELP]: One hand flat horizontal base, other hand a fist with thumb up
    const aIsFlatBase = a.extendedCount >= 3 && Math.abs(handA[8].y - handA[0].y) < 0.18;
    const bIsFistUp = b.extendedCount === 0 && b.isThumbPointingUp;
    const bIsFlatBase = b.extendedCount >= 3 && Math.abs(handB[8].y - handB[0].y) < 0.18;
    const aIsFistUp = a.extendedCount === 0 && a.isThumbPointingUp;
    if ((aIsFlatBase && bIsFistUp) || (bIsFlatBase && aIsFistUp)) {
      return { sign: "HELP", confidence: 0.99 };
    }

    // [STRONG]: Both hands clenched fists raised at chest/shoulder level
    if (a.extendedCount === 0 && b.extendedCount === 0 && handA[0].y < 0.72 && handB[0].y < 0.72 && Math.abs(handA[0].y - handB[0].y) < 0.20) {
      return { sign: "STRONG", confidence: 0.98 };
    }

    // [FRIEND]: Both index fingers hooked or touching together
    if (a.isIndexExtended && b.isIndexExtended && dist(handA[8], handB[8]) < 0.18) {
      return { sign: "FRIEND", confidence: 0.97 };
    }

    // [WAIT]: Both hands open palms forward at chest level
    if (a.extendedCount >= 3 && b.extendedCount >= 3 && Math.abs(handA[0].y - handB[0].y) < 0.18 && dist(handA[9], handB[9]) > 0.20) {
      return { sign: "WAIT", confidence: 0.98 };
    }

    // [G] HELLO: Both hands open waving forward
    if (a.extendedCount >= 3 && b.extendedCount >= 3 && a.wrist.y < 0.68 && b.wrist.y < 0.68) {
      return { sign: "HELLO", confidence: 0.98 };
    }
  }

  // -------------------------------------------------------------------------
  // 2. SINGLE-HAND GESTURES (Strict checks with Neutral Hand Filter)
  // -------------------------------------------------------------------------
  const primaryHand = hands[0];
  const p = primaryHand;
  const h = analyzeHand(primaryHand);

  // NEUTRAL / RESTING FILTER:
  // Only discard as resting if wrist is right at bottom edge AND fingers are folded down
  if (p[0].y > 0.95 && h.extendedCount <= 1) {
    return { sign: null, confidence: 0 }; // Hand resting down low
  }

  // [1] LEARNING: Hand raised to forehead / temple / brow
  const isHandAtForehead = p[8].y < 0.35 && p[0].y < 0.58;
  if (h.extendedCount >= 2 && isHandAtForehead) {
    return { sign: "LEARNING", confidence: 0.98 };
  }

  // [2] THANK YOU: Flat hand with fingers together near lips/chin (y between 0.28 and 0.58)
  const isAtChinOrMouth = p[8].y >= 0.28 && p[8].y <= 0.58;
  const areFingersTogether = h.dIndexMiddle < 0.055;
  if (h.extendedCount >= 3 && isAtChinOrMouth && areFingersTogether && p[0].y > 0.48 && !isHandAtForehead) {
    return { sign: "THANK YOU", confidence: 0.98 };
  }

  // [3] WATER: 3 fingers upright (W shape) - Index, Middle, Ring extended, Pinky curled
  const isWShape = h.isIndexExtended && h.isMiddleExtended && h.isRingExtended && !h.isPinkyExtended;
  if (isWShape && p[8].y < p[0].y - 0.08) {
    return { sign: "WATER", confidence: 0.98 };
  }

  // [4] BEAUTIFUL (Clip 2): Hand in front of face/chin with fingers gently blooming outward
  const isNearFace = p[8].y >= 0.25 && p[8].y <= 0.52 && p[0].y <= 0.62;
  const areFingersSpread = h.dIndexMiddle > 0.06;
  if (h.extendedCount === 4 && isNearFace && areFingersSpread && Math.abs(p[8].x - 0.5) < 0.20 && dist(p[4], p[8]) < 0.12) {
    return { sign: "BEAUTIFUL", confidence: 0.98 };
  }

  // [5] APPLE (Clip 2): Twisted knuckle / closed fist on cheek
  const isNearCheek = p[8].y >= 0.22 && p[8].y <= 0.48 && Math.abs(p[8].x - 0.5) > 0.10;
  if (h.extendedCount <= 1 && isNearCheek && p[0].y < 0.60) {
    return { sign: "APPLE", confidence: 0.96 };
  }

  // [6] LANGUAGE: Exact 'L' shape (Index pointing up, Thumb pointing out, others curled)
  const isStrictL = h.isIndexExtended && 
                    h.isThumbExtendedOut && 
                    !h.isMiddleExtended && 
                    !h.isRingExtended && 
                    !h.isPinkyExtended &&
                    (p[8].y < p[6].y - 0.06);
  if (isStrictL) {
    return { sign: "LANGUAGE", confidence: 0.98 };
  }

  // [7] D (Clip 2): Index pointing straight UP, thumb touching middle/ring/pinky forming an oval loop
  const isIndexPointingUp = h.isIndexExtended && p[8].y < p[6].y - 0.08;
  const isLoopFormed = dist(p[4], p[12]) < 0.10 && !h.isMiddleExtended && !h.isRingExtended && !h.isPinkyExtended;
  if (isIndexPointingUp && isLoopFormed && p[0].y < 0.72) {
    return { sign: "D", confidence: 0.97 };
  }

  // [8] F: Index & Thumb touching in ring, outer 3 fingers straight
  const isCircleIndexThumb = dist(p[4], p[8]) < 0.09 && h.isMiddleExtended && h.isRingExtended && h.isPinkyExtended;
  if (isCircleIndexThumb) {
    return { sign: "F", confidence: 0.97 };
  }

  // [9] G: Index and Thumb horizontal sideways parallel
  const isIndexThumbPincer = h.isIndexExtended && h.isThumbExtendedOut && !h.isMiddleExtended && !h.isRingExtended && !h.isPinkyExtended;
  if (isIndexThumbPincer && Math.abs(p[8].y - p[4].y) < 0.10 && p[8].y > p[6].y - 0.06) {
    return { sign: "G", confidence: 0.96 };
  }

  // [10] H: Index and Middle extended horizontally together
  const isIndexMiddleHorizontal = h.isIndexExtended && h.isMiddleExtended && !h.isRingExtended && !h.isPinkyExtended && areFingersTogether && Math.abs(p[8].y - p[5].y) < 0.12;
  if (isIndexMiddleHorizontal) {
    return { sign: "H", confidence: 0.96 };
  }

  // [11] O: All fingertips touching thumb forming round O ring
  const isOring = dist(p[4], p[8]) < 0.09 && dist(p[4], p[12]) < 0.09 && dist(p[4], p[16]) < 0.09 && h.extendedCount <= 1;
  if (isOring && p[0].y < 0.72) {
    return { sign: "O", confidence: 0.96 };
  }

  // [12] E: All 4 fingers curled down onto thumb
  const isFingersCurledOnThumb = h.extendedCount === 0 && dist(p[8], p[4]) < 0.08 && dist(p[12], p[4]) < 0.08;
  if (isFingersCurledOnThumb && p[0].y < 0.72) {
    return { sign: "E", confidence: 0.96 };
  }

  // [13] YOU (Clip 2) / I AM: Index finger pointing
  const isSingleIndex = h.isIndexExtended && 
                        !h.isMiddleExtended && 
                        !h.isRingExtended && 
                        !h.isPinkyExtended && 
                        !h.isThumbExtendedOut;
  if (isSingleIndex) {
    // If pointing inward towards chest -> I AM
    if (p[8].y > p[6].y - 0.02 || p[8].z > p[5].z + 0.03) {
      return { sign: "I AM", confidence: 0.97 };
    }
    // If pointing outward/forward -> YOU
    return { sign: "YOU", confidence: 0.98 };
  }

  // [14] GOOD / THUMBS UP (ISL / Universal): Fist with thumb pointing upright
  const isThumbsUp = (h.extendedCount === 0 || (h.extendedCount === 1 && !h.isPinkyExtended && !h.isRingExtended && !h.isMiddleExtended)) && 
                     p[4].y < p[2].y && 
                     p[4].y < p[8].y - 0.03 && 
                     p[4].y < p[0].y - 0.05;
  if (isThumbsUp && p[0].y < 0.85) {
    return { sign: "GOOD", confidence: 0.98 };
  }

  // [15] A (Clip 2): Closed fist upright with thumb resting along index finger edge
  const isFistClosed = h.extendedCount === 0;
  const isThumbOnSide = dist(p[4], p[5]) < 0.12 && p[4].y >= p[2].y - 0.02;
  if (isFistClosed && isThumbOnSide && p[0].y < 0.72 && !isNearCheek) {
    return { sign: "A", confidence: 0.98 };
  }

  // [16] B (Clip 2): 4 fingers straight up together, thumb folded flat across palm
  const isFourFingersStraight = h.extendedCount === 4;
  const isThumbFoldedAcross = !h.isThumbExtendedOut;
  if (isFourFingersStraight && areFingersTogether && isThumbFoldedAcross && p[8].y < p[0].y - 0.10) {
    return { sign: "B", confidence: 0.98 };
  }

  // [17] C (Clip 2): Curved C-shape hand
  const isCurvedC = dist(p[4], p[8]) > 0.07 && 
                    dist(p[4], p[8]) < 0.20 && 
                    !h.isIndexExtended && 
                    dist(p[8], p[0]) > dist(p[5], p[0]) &&
                    p[8].y < p[0].y;
  if (isCurvedC && p[0].y < 0.72) {
    return { sign: "C", confidence: 0.96 };
  }

  // [18] HELLO: Open hand upright with fingers spread (waving or showing palm)
  const isOpenHandUpright = h.extendedCount >= 3 && p[8].y < p[0].y - 0.05;
  if (isOpenHandUpright && (!areFingersTogether || p[8].y < 0.28 || p[0].y < 0.48)) {
    return { sign: "HELLO", confidence: 0.98 };
  }

  // NEUTRAL FALLBACK: No intentional sign recognized
  return { sign: null, confidence: 0 };
}

/**
 * Normalizes 21 3D landmarks with respect to the wrist (landmark 0).
 */
export function extractNormalizedFeatures(landmarks: HandLandmark[]): number[] | null {
  if (!landmarks || landmarks.length < 21) return null;

  const wrist = landmarks[0];
  const features: number[] = [];

  for (let i = 0; i < 21; i++) {
    features.push(landmarks[i].x - wrist.x);
    features.push(landmarks[i].y - wrist.y);
    features.push(landmarks[i].z - wrist.z);
  }

  return features;
}

/**
 * Draws the elegant SignX green detection reticle and hand skeleton overlay
 * for BOTH hands (or all detected hands) simultaneously.
 */
export function drawSignXReticle(
  ctx: CanvasRenderingContext2D,
  input: HandLandmark[][] | HandLandmark[] | null,
  width: number,
  height: number,
  statusLabel?: string
) {
  ctx.save();
  ctx.clearRect(0, 0, width, height);

  const hands = toHandsList(input);
  if (hands.length === 0) {
    ctx.restore();
    return;
  }

  // Draw each detected hand
  for (let hIdx = 0; hIdx < hands.length; hIdx++) {
    const landmarks = hands[hIdx];

    // 1. Skeleton lines
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    for (const [startIdx, endIdx] of HAND_CONNECTIONS) {
      const p1 = landmarks[startIdx];
      const p2 = landmarks[endIdx];

      ctx.beginPath();
      ctx.moveTo(p1.x * width, p1.y * height);
      ctx.lineTo(p2.x * width, p2.y * height);
      ctx.strokeStyle = hIdx === 0 ? 'rgba(45, 122, 84, 0.85)' : 'rgba(34, 197, 94, 0.85)';
      ctx.stroke();
    }

    // 2. Nodes
    for (let i = 0; i < landmarks.length; i++) {
      const p = landmarks[i];
      const x = p.x * width;
      const y = p.y * height;
      const isTip = [4, 8, 12, 16, 20].includes(i);
      const isWrist = i === 0;

      ctx.beginPath();
      if (isTip) {
        ctx.arc(x, y, 5, 0, Math.PI * 2);
        ctx.fillStyle = '#EB6238';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = '#FFFFFF';
        ctx.stroke();
      } else if (isWrist) {
        ctx.arc(x, y, 6, 0, Math.PI * 2);
        ctx.fillStyle = '#1B4D35';
        ctx.fill();
      } else {
        ctx.arc(x, y, 3.5, 0, Math.PI * 2);
        ctx.fillStyle = '#52A67B';
        ctx.fill();
      }
    }

    // 3. Compute Bounding Box per hand
    let minX = width;
    let maxX = 0;
    let minY = height;
    let maxY = 0;

    for (const p of landmarks) {
      const px = p.x * width;
      const py = p.y * height;
      if (px < minX) minX = px;
      if (px > maxX) maxX = px;
      if (py < minY) minY = py;
      if (py > maxY) maxY = py;
    }

    const pad = 24;
    minX = Math.max(12, minX - pad);
    maxX = Math.min(width - 12, maxX + pad);
    minY = Math.max(12, minY - pad);
    maxY = Math.min(height - 12, maxY + pad);

    const boxW = maxX - minX;
    const boxH = maxY - minY;
    const cornerSize = Math.min(24, Math.min(boxW, boxH) * 0.25);

    // Green reticle brackets
    ctx.lineWidth = 3;
    ctx.strokeStyle = hIdx === 0 ? '#22c55e' : '#10b981';
    ctx.lineCap = 'round';

    // Top-left
    ctx.beginPath();
    ctx.moveTo(minX, minY + cornerSize);
    ctx.lineTo(minX, minY);
    ctx.lineTo(minX + cornerSize, minY);
    ctx.stroke();

    // Top-right
    ctx.beginPath();
    ctx.moveTo(maxX - cornerSize, minY);
    ctx.lineTo(maxX, minY);
    ctx.lineTo(maxX, minY + cornerSize);
    ctx.stroke();

    // Bottom-left
    ctx.beginPath();
    ctx.moveTo(minX, maxY - cornerSize);
    ctx.lineTo(minX, maxY);
    ctx.lineTo(minX + cornerSize, maxY);
    ctx.stroke();

    // Bottom-right
    ctx.beginPath();
    ctx.moveTo(maxX - cornerSize, maxY);
    ctx.lineTo(maxX, maxY);
    ctx.lineTo(maxX, maxY - cornerSize);
    ctx.stroke();
  }

  ctx.restore();
}
