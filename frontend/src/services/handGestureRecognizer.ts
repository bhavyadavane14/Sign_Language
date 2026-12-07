/**
 * SignX - High-Accuracy ISL Gesture Recognizer (17-Video & Live Calibration)
 * ==============================================================================
 * Supports both single-hand and bimanual (two-hand) ISL signs grounded in the
 * 17 @silentsigns111 videos:
 * - Strict 1-hand HELLO (never triggers on 2-hand signs like WATER / WAIT)
 * - Bimanual WAIT, HELP, FAMILY, FRIEND, WATER, MEET, SIGN, LANGUAGE, NICE, STRONG
 * - Scale-invariant A-Z & core vocabulary (A, APPLE, B, C, D, E, F, G, H, O, V, Y, YOU, GOOD)
 * - Strict anatomical & anti-shirt/collar/bottle co-detection guard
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

function vecSub(a: HandLandmark, b: HandLandmark): [number, number, number] {
  return [a.x - b.x, a.y - b.y, (a.z || 0) - (b.z || 0)];
}

function jointCosine(a: HandLandmark, b: HandLandmark, c: HandLandmark): number {
  const [x1, y1, z1] = vecSub(b, a);
  const [x2, y2, z2] = vecSub(c, b);
  const n1 = Math.hypot(x1, y1, z1);
  const n2 = Math.hypot(x2, y2, z2);
  if (n1 < 1e-6 || n2 < 1e-6) return 0;
  return (x1 * x2 + y1 * y2 + z1 * z2) / (n1 * n2);
}

function isFingerExtended(
  hand: HandLandmark[],
  mcp: number,
  pip: number,
  dip: number,
  tip: number
): boolean {
  const wrist = hand[0];
  const dTipWrist = dist(hand[tip], wrist);
  const dPipWrist = dist(hand[pip], wrist);
  const dTipMcp = dist(hand[tip], hand[mcp]);
  const dPipMcp = dist(hand[pip], hand[mcp]);
  const straightness = jointCosine(hand[mcp], hand[pip], hand[dip]);
  const tipAlign = jointCosine(hand[pip], hand[dip], hand[tip]);
  return (
    dTipWrist > dPipWrist * 1.10 &&
    dTipMcp > dPipMcp * 1.32 &&
    straightness > 0.35 &&
    tipAlign > 0.25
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
  isThumbTuckedAcrossPalm: boolean;
  extendedCount: number;
  dThumbIndexNorm: number;
  dThumbMiddleNorm: number;
  dThumbRingNorm: number;
  dIndexMiddleNorm: number;
  dMiddleRingNorm: number;
  dRingPinkyNorm: number;
  meanFingerSpreadNorm: number;
}

function analyzeHand(hand: HandLandmark[]): HandAnalysis {
  const wrist = hand[0];
  const palmScale = Math.max(dist(wrist, hand[9]), 0.03);

  const isIndexExtended = isFingerExtended(hand, 5, 6, 7, 8);
  const isMiddleExtended = isFingerExtended(hand, 9, 10, 11, 12);
  const isRingExtended = isFingerExtended(hand, 13, 14, 15, 16);
  const isPinkyExtended = isFingerExtended(hand, 17, 18, 19, 20);

  const thumbCos = jointCosine(hand[1], hand[2], hand[4]);
  const thumbToIndexMcpNorm = dist(hand[4], hand[5]) / palmScale;
  const thumbToMiddleMcpNorm = dist(hand[4], hand[9]) / palmScale;
  const thumbToPinkyMcpNorm = dist(hand[4], hand[17]) / palmScale;
  const isThumbExtendedOut =
    thumbToIndexMcpNorm > 0.38 &&
    thumbToMiddleMcpNorm > 0.56 &&
    thumbToPinkyMcpNorm > 0.88 &&
    thumbCos > 0.40;

  const isThumbPointingUp =
    (hand[2].y - hand[4].y) / palmScale > 0.35 &&
    (hand[5].y - hand[4].y) / palmScale > 0.22 &&
    dist(hand[4], wrist) > dist(hand[2], wrist) * 1.15 &&
    thumbCos > 0.45;

  const isThumbTuckedAcrossPalm =
    dist(hand[4], hand[13]) / palmScale < 0.52 ||
    (dist(hand[4], hand[9]) < dist(hand[4], hand[5]) && dist(hand[4], hand[9]) / palmScale < 0.55);

  const extendedCount =
    (isIndexExtended ? 1 : 0) +
    (isMiddleExtended ? 1 : 0) +
    (isRingExtended ? 1 : 0) +
    (isPinkyExtended ? 1 : 0);

  const dThumbIndexNorm = dist(hand[4], hand[8]) / palmScale;
  const dThumbMiddleNorm = dist(hand[4], hand[12]) / palmScale;
  const dThumbRingNorm = dist(hand[4], hand[16]) / palmScale;
  const dIndexMiddleNorm = dist(hand[8], hand[12]) / palmScale;
  const dMiddleRingNorm = dist(hand[12], hand[16]) / palmScale;
  const dRingPinkyNorm = dist(hand[16], hand[20]) / palmScale;
  const meanFingerSpreadNorm = (dIndexMiddleNorm + dMiddleRingNorm + dRingPinkyNorm) / 3.0;

  return {
    wrist,
    palmScale,
    isIndexExtended,
    isMiddleExtended,
    isRingExtended,
    isPinkyExtended,
    isThumbExtendedOut,
    isThumbPointingUp,
    isThumbTuckedAcrossPalm,
    extendedCount,
    dThumbIndexNorm,
    dThumbMiddleNorm,
    dThumbRingNorm,
    dIndexMiddleNorm,
    dMiddleRingNorm,
    dRingPinkyNorm,
    meanFingerSpreadNorm,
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
  handednessScore?: number,
  options: { minScore?: number } = {}
): boolean {
  if (!hand || !Array.isArray(hand) || hand.length < 21) {
    return false;
  }

  const effectiveMinScore = typeof options.minScore === 'number' ? options.minScore : 0.78;
  // Default standalone gate: handednessScore < 0.78 (secondary bimanual hands pass explicit minScore)
  if (typeof handednessScore === 'number' && (!Number.isFinite(handednessScore) || handednessScore < effectiveMinScore)) {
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
    if (Math.abs(z) > 0.85) return false;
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
  const palmScale = dist(hand[0], hand[9]);
  const isHorizontalEdgePalm = bboxW > bboxH * 1.35 && palmScale >= 0.045;
  const minBboxMin = isHorizontalEdgePalm ? 0.008 : 0.022;
  const maxAspect = isHorizontalEdgePalm ? 16.0 : 5.8;
  if (bboxMax < 0.045 || bboxMax > 0.75 || bboxMin < minBboxMin) {
    return false;
  }
  const aspect = bboxMax / Math.max(bboxMin, 1e-5);
  if (aspect > maxAspect) {
    return false;
  }

  // 3D palm scale: wrist (0) -> middle MCP (9)
  if (!Number.isFinite(palmScale) || palmScale < 0.028 || palmScale > 0.48) {
    return false;
  }

  // Palm width & knuckle ridge coherence: rejects vertical bottles, cups, poles, and thin shirt folds
  // while permitting genuine edge-on horizontal flat palms (used in HELP / NICE).
  const palmWidth = dist(hand[5], hand[17]);
  const knuckleRidge = dist(hand[5], hand[9]) + dist(hand[9], hand[13]) + dist(hand[13], hand[17]);
  const minPalmWidthFactor = isHorizontalEdgePalm ? 0.11 : 0.30;
  const minKnuckleFactor = isHorizontalEdgePalm ? 0.14 : 0.36;
  if (palmWidth < palmScale * minPalmWidthFactor || palmWidth > palmScale * 1.65) {
    return false;
  }
  if (knuckleRidge < palmScale * minKnuckleFactor || knuckleRidge > palmScale * 1.85) {
    return false;
  }

  // Wrist-to-knuckle distance consistency across all four finger MCPs
  for (const mcpIdx of [5, 9, 13, 17]) {
    const dMcp = dist(hand[0], hand[mcpIdx]);
    if (dMcp < palmScale * 0.50 || dMcp > palmScale * 1.48) {
      return false;
    }
  }

  // Anatomical finger bone chains: prevent degenerate points, bottle edges, or clothing blobs
  const chains: [number, number, number, number][] = [
    [1, 2, 3, 4],
    [5, 6, 7, 8],
    [9, 10, 11, 12],
    [13, 14, 15, 16],
    [17, 18, 19, 20],
  ];
  let totalFingerLen = 0;
  let validChains = 0;
  for (const [a, b, c, d] of chains) {
    const len = dist(hand[a], hand[b]) + dist(hand[b], hand[c]) + dist(hand[c], hand[d]);
    totalFingerLen += len;
    if (len >= palmScale * 0.42 && len <= palmScale * 2.60) {
      validChains += 1;
    }
  }
  const meanFingerLen = totalFingerLen / chains.length;
  if (meanFingerLen < palmScale * 0.42 || validChains < 3) {
    return false;
  }

  return true;
}

export interface PlausibleHandEntry {
  landmarks: HandLandmark[];
  handedness?: string;
  score?: number;
}

/**
 * Multi-hand co-detection filter: prevents simultaneous false detections on
 * shirts, collars, bottles, cups, or background textures while a real hand signs.
 */
export function filterPlausibleHands(
  rawHands: HandLandmark[][],
  rawHandedness: Array<{ label?: string; score?: number }> = []
): PlausibleHandEntry[] {
  if (!Array.isArray(rawHands) || rawHands.length === 0) return [];

  const candidates: Array<PlausibleHandEntry & { palmScale: number }> = [];
  for (let i = 0; i < rawHands.length; i++) {
    const hand = rawHands[i];
    const meta = rawHandedness[i];
    const score = typeof meta?.score === 'number' ? meta.score : undefined;
    // Allow secondary/occluded bimanual hand down to 0.54 when anatomical checks pass;
    // standalone low-bottom shirt phantoms still require higher confidence.
    const scoreFloor = rawHands.length >= 2 && hand?.[0]?.y <= 0.84 ? 0.54 : 0.74;
    if (!isValidDetectedHand(hand, score, { minScore: scoreFloor })) continue;
    candidates.push({
      landmarks: hand,
      handedness: meta?.label || undefined,
      score,
      palmScale: dist(hand[0], hand[9]),
    });
  }

  if (candidates.length === 0) {
    return [];
  }

  // Re-rank best-scoring anatomical hand first
  candidates.sort((a, b) => (b.score ?? 0.9) - (a.score ?? 0.9));
  const primary = candidates[0];
  // If only 1 candidate survived and it has weak confidence or sits at torso bottom border, drop it
  if (typeof primary.score === 'number' && (primary.score < 0.74 || (primary.landmarks[0].y > 0.85 && primary.score < 0.84))) {
    return [];
  }

  if (candidates.length === 1) {
    return [{ landmarks: primary.landmarks, handedness: primary.handedness, score: primary.score }];
  }

  const accepted: PlausibleHandEntry[] = [
    { landmarks: primary.landmarks, handedness: primary.handedness, score: primary.score },
  ];

  for (let i = 1; i < candidates.length; i++) {
    const sec = candidates[i];
    if (typeof sec.score === 'number' && sec.score < 0.54) {
      continue;
    }
    const scaleRatio = sec.palmScale / Math.max(primary.palmScale, 1e-4);
    if (scaleRatio < 0.45 || scaleRatio > 2.20) {
      continue;
    }
    // Reject duplicate lock on same hand/sleeve or overlapping background object
    const centerDist = dist(sec.landmarks[9], primary.landmarks[9]);
    if (centerDist < primary.palmScale * 0.42) {
      continue;
    }
    // Reject identical-handedness phantom secondary lock only when close to same wrist/shoulder OR low torso fold
    const wristDist = dist(sec.landmarks[0], primary.landmarks[0]);
    if (
      primary.handedness &&
      sec.handedness &&
      primary.handedness === sec.handedness &&
      (sec.landmarks[0].y > 0.84 || wristDist < primary.palmScale * 1.1) &&
      (primary.score ?? 1) - (sec.score ?? 1) > 0.08
    ) {
      continue;
    }
    // Reject stationary torso/collar phantom below bottom border
    if (sec.landmarks[0].y > 0.85 && sec.landmarks[12].y > sec.landmarks[0].y - 0.18 * sec.palmScale) {
      continue;
    }
    accepted.push({ landmarks: sec.landmarks, handedness: sec.handedness, score: sec.score });
  }

  return accepted;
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
 * Recognizes single-hand and bimanual (two-hand) ISL signs grounded in the 17-video dataset.
 * HELLO is strictly single-hand and never triggers on two-hand gestures like WAIT or WATER.
 */
export function recognizeHandGesture(
  input: HandLandmark[][] | HandLandmark[] | null
): { sign: string | null; confidence: number } {
  const hands = toHandsList(input);
  if (hands.length === 0) {
    return { sign: null, confidence: 0 };
  }

  // -------------------------------------------------------------------------
  // 1. TWO-HAND (BIMANUAL) GESTURES — Strictly Scale-Normalized
  // -------------------------------------------------------------------------
  if (hands.length >= 2) {
    const handA = hands[0];
    const handB = hands[1];
    const a = analyzeHand(handA);
    const b = analyzeHand(handB);
    const avgScale = Math.max((a.palmScale + b.palmScale) * 0.5, 0.03);
    const palmDistNorm = dist(handA[9], handB[9]) / avgScale;
    const wristDistNorm = dist(handA[0], handB[0]) / avgScale;
    const tipDistNorm = dist(handA[8], handB[8]) / avgScale;

    // [HELP]: One flat/tilted base palm + other closed/curled fist with thumb up (or stacked above base)
    const isFlatBase = (hand: HandLandmark[], ha: HandAnalysis) => {
      const horizSpan = Math.abs(hand[8].y - hand[0].y) < 1.15 * ha.palmScale;
      const flatExtended = ha.extendedCount >= 2 && horizSpan;
      const foreshortenedFlat =
        jointCosine(hand[5], hand[6], hand[7]) > 0.05 &&
        jointCosine(hand[9], hand[10], hand[11]) > 0.05 &&
        Math.abs(hand[8].y - hand[5].y) < 0.72 * ha.palmScale &&
        ha.dIndexMiddleNorm < 0.52;
      const edgeOnPalm =
        dist(hand[5], hand[17]) / ha.palmScale < 0.35 &&
        Math.abs(hand[8].x - hand[0].x) > 0.85 * ha.palmScale;
      return flatExtended || foreshortenedFlat || edgeOnPalm;
    };
    const isFistThumbUp = (hand: HandLandmark[], ha: HandAnalysis) =>
      ha.extendedCount <= 1 &&
      ((hand[2].y - hand[4].y) / ha.palmScale > 0.20 || (hand[5].y - hand[4].y) / ha.palmScale > 0.14 || ha.isThumbPointingUp);
    const aBase = isFlatBase(handA, a);
    const bBase = isFlatBase(handB, b);
    const aFistUp = isFistThumbUp(handA, a);
    const bFistUp = isFistThumbUp(handB, b);
    if ((aBase && bFistUp && !aFistUp) || (bBase && aFistUp && !bFistUp) || ((aBase || bBase) && (aFistUp || bFistUp) && palmDistNorm < 2.8)) {
      return { sign: 'HELP', confidence: 0.96 };
    }

    // [GOOD] (two-hand context: one clear thumb-up fist without flat open palm base & close/relaxed companion)
    if (
      (aFistUp !== bFistUp) &&
      !aBase &&
      !bBase &&
      a.extendedCount === 0 &&
      b.extendedCount === 0 &&
      wristDistNorm < 2.8
    ) {
      return { sign: 'GOOD', confidence: 0.95 };
    }

    // [FAMILY]: Both hands in 'F' pinch/circle (thumb+index pinched < 0.72, middle & ring raised apart from index)
    const isFShape = (hand: HandLandmark[], ha: HandAnalysis) =>
      ha.dThumbIndexNorm < 0.72 &&
      ha.dIndexMiddleNorm > 0.68 &&
      (ha.isMiddleExtended || dist(hand[12], hand[0]) > dist(hand[10], hand[0]) * 1.12) &&
      (ha.isRingExtended || dist(hand[16], hand[0]) > dist(hand[14], hand[0]) * 1.12);
    if (isFShape(handA, a) && isFShape(handB, b)) {
      return { sign: 'FAMILY', confidence: 0.96 };
    }

    // [WATER] (Two-Hand): Either hand in 3-finger W-shape OR cupped/pouring near chin/chest
    const isWShape = (hand: HandLandmark[], ha: HandAnalysis) =>
      ha.isIndexExtended &&
      ha.isMiddleExtended &&
      ha.isRingExtended &&
      !ha.isPinkyExtended &&
      hand[8].y < hand[0].y - 0.45 * ha.palmScale &&
      hand[16].y < hand[0].y - 0.40 * ha.palmScale;
    if (isWShape(handA, a) || isWShape(handB, b)) {
      return { sign: 'WATER', confidence: 0.96 };
    }
    const minHandY = Math.min(handA[8].y, handB[8].y);
    const asymmetricCupOrPour =
      ((a.extendedCount >= 3 && b.extendedCount <= 2 && !bFistUp) ||
        (b.extendedCount >= 3 && a.extendedCount <= 2 && !aFistUp)) &&
      minHandY < 0.65 &&
      palmDistNorm < 3.2;
    if (asymmetricCupOrPour) {
      return { sign: 'WATER', confidence: 0.93 };
    }

    // [MEET] / [FRIEND] / [SIGN]: Both hands single-index prominent (check close MEET before L!)
    const aOnlyIdx =
      (a.isIndexExtended || dist(handA[8], handA[0]) > dist(handA[6], handA[0]) * 1.12) &&
      !a.isMiddleExtended &&
      !a.isRingExtended &&
      !a.isPinkyExtended;
    const bOnlyIdx =
      (b.isIndexExtended || dist(handB[8], handB[0]) > dist(handB[6], handB[0]) * 1.12) &&
      !b.isMiddleExtended &&
      !b.isRingExtended &&
      !b.isPinkyExtended;
    if (aOnlyIdx && bOnlyIdx) {
      const aVertRise = (handA[0].y - handA[8].y) / a.palmScale;
      const bVertRise = (handB[0].y - handB[8].y) / b.palmScale;
      // FRIEND: hooked / crossed / angled lower across chest with thumb tucked on middle (dTM < 0.62)
      if ((a.dThumbMiddleNorm < 0.62 && b.dThumbMiddleNorm < 0.62) || (aVertRise < 1.25 && bVertRise < 1.25 && tipDistNorm < 2.2)) {
        return { sign: 'FRIEND', confidence: 0.95 };
      }
      // MEET: two vertical upright index fingers approaching near center
      if (!a.isThumbExtendedOut && !b.isThumbExtendedOut && tipDistNorm < 1.65) {
        return { sign: 'MEET', confidence: 0.95 };
      }
      if (aVertRise > 1.35 && bVertRise > 1.35 && tipDistNorm < 1.35) {
        return { sign: 'MEET', confidence: 0.95 };
      }
      if (!a.isThumbExtendedOut && !b.isThumbExtendedOut && Math.abs(handA[0].y - handB[0].y) < 1.5 * avgScale) {
        return { sign: 'SIGN', confidence: 0.94 };
      }
    }

    // [LANGUAGE]: Both hands strict 'L' shapes (index + thumb wide out)
    const aIsL =
      a.isIndexExtended &&
      a.isThumbExtendedOut &&
      !a.isMiddleExtended &&
      !a.isRingExtended &&
      !a.isPinkyExtended;
    const bIsL =
      b.isIndexExtended &&
      b.isThumbExtendedOut &&
      !b.isMiddleExtended &&
      !b.isRingExtended &&
      !b.isPinkyExtended;
    if (aIsL && bIsL) {
      return { sign: 'LANGUAGE', confidence: 0.97 };
    }

    // [WAIT]: Both hands upright open palms side-by-side in front of chest (NEVER HELLO)
    if (
      a.extendedCount >= 3 &&
      b.extendedCount >= 3 &&
      handA[8].y < handA[0].y - 0.45 * a.palmScale &&
      handB[8].y < handB[0].y - 0.45 * b.palmScale &&
      (palmDistNorm >= 1.25 || wristDistNorm >= 1.35)
    ) {
      return { sign: 'WAIT', confidence: 0.95 };
    }

    // [NICE]: Horizontal flat hand close to other palm
    const aFlatHoriz =
      a.extendedCount >= 3 && Math.abs(handA[8].y - handA[5].y) < 0.72 * a.palmScale;
    const bFlatHoriz =
      b.extendedCount >= 3 && Math.abs(handB[8].y - handB[5].y) < 0.72 * b.palmScale;
    if ((aFlatHoriz || bFlatHoriz) && palmDistNorm < 1.85) {
      return { sign: 'NICE', confidence: 0.94 };
    }

    // [STRONG]: Both hands clenched fists raised level & well separated horizontally (prevents close swirling LANGUAGE collision)
    if (
      a.extendedCount === 0 &&
      b.extendedCount === 0 &&
      !a.isThumbPointingUp &&
      !b.isThumbPointingUp &&
      handA[0].y < 0.82 &&
      handB[0].y < 0.82 &&
      Math.abs(handA[0].y - handB[0].y) < 1.2 * avgScale &&
      wristDistNorm > 0.8 &&
      (tipDistNorm >= 1.60 || wristDistNorm > 3.1 || a.dThumbIndexNorm > 0.58 || b.dThumbIndexNorm > 0.58)
    ) {
      return { sign: 'STRONG', confidence: 0.95 };
    }

    // [LANGUAGE] (dual compact curved/pinch hands swirling near chest)
    if (a.extendedCount <= 1 && b.extendedCount <= 1 && a.dThumbIndexNorm <= 0.58 && b.dThumbIndexNorm <= 0.58 && palmDistNorm < 3.4) {
      return { sign: 'LANGUAGE', confidence: 0.92 };
    }
  }

  // -------------------------------------------------------------------------
  // 2. SINGLE-HAND GESTURES — 100% Scale-Normalized Biomechanical Features
  // -------------------------------------------------------------------------
  const primaryHand = hands[0];
  const p = primaryHand;
  const h = analyzeHand(primaryHand);
  const ps = h.palmScale;

  // Neutral / resting / inverted filter
  if (p[0].y > 0.94 && h.extendedCount <= 1) {
    return { sign: null, confidence: 0 };
  }
  if (p[9].y > p[0].y + 0.35 * ps && h.extendedCount <= 1) {
    return { sign: null, confidence: 0 };
  }

  // [Y]: Thumb out + Pinky raised upright, Index/Middle/Ring folded (check before GOOD)
  const pinkyRaised =
    h.isPinkyExtended ||
    ((p[17].y - p[20].y) > 0.40 * ps && dist(p[20], p[0]) > dist(p[18], p[0]) * 1.06);
  const thumbOutForY =
    h.isThumbExtendedOut ||
    (dist(p[4], p[5]) / ps > 0.42 && dist(p[4], p[17]) / ps > 0.85);
  if (
    !h.isIndexExtended &&
    !h.isMiddleExtended &&
    !h.isRingExtended &&
    pinkyRaised &&
    thumbOutForY
  ) {
    return { sign: 'Y', confidence: 0.96 };
  }

  // [WATER] (Single-Hand): 3-finger W-shape (Index, Middle, Ring up; Pinky folded)
  const pinkyFoldedForW = !h.isPinkyExtended || dist(p[20], p[0]) < dist(p[18], p[0]) * 1.12;
  if (
    h.isIndexExtended &&
    h.isMiddleExtended &&
    h.isRingExtended &&
    pinkyFoldedForW &&
    p[8].y < p[0].y - 0.50 * ps &&
    p[16].y < p[0].y - 0.45 * ps
  ) {
    return { sign: 'WATER', confidence: 0.96 };
  }

  // [F]: Thumb + Index pinched in circle, Middle + Ring + Pinky straight up
  if (
    !h.isIndexExtended &&
    h.dThumbIndexNorm < 0.52 &&
    (h.isMiddleExtended || dist(p[12], p[0]) > dist(p[10], p[0]) * 1.10) &&
    (h.isRingExtended || dist(p[16], p[0]) > dist(p[14], p[0]) * 1.08) &&
    (h.isPinkyExtended || dist(p[20], p[0]) > dist(p[18], p[0]) * 1.06)
  ) {
    return { sign: 'F', confidence: 0.96 };
  }

  // [D] (Single-Hand V04 upright index + thumb-middle loop; check BEFORE V & YOU!)
  // Index tip MUST be cleanly extended AND middle finger forms an O-loop rather than a closed fist (so YOU stays distinct).
  const indexRiseD = (p[5].y - p[8].y) / ps;
  const thumbPinchesMiddleOrRing =
    h.dThumbMiddleNorm < 0.56 ||
    dist(p[4], p[10]) / ps < 0.50 ||
    dist(p[4], p[16]) / ps < 0.56;
  const middleLoopOutForD =
    p[12].y < p[9].y + 0.16 * ps ||
    h.isMiddleExtended ||
    (dist(p[12], p[0]) > dist(p[10], p[0]) * 0.86 && dist(p[4], p[13]) / ps > 0.44);
  const middleLowerThanIndex = (p[12].y - p[8].y) > 0.28 * ps || !h.isMiddleExtended;
  if (
    h.isIndexExtended &&
    !h.isPinkyExtended &&
    !h.isRingExtended &&
    indexRiseD > 0.45 &&
    middleLoopOutForD &&
    middleLowerThanIndex &&
    h.dIndexMiddleNorm >= 0.45 &&
    thumbPinchesMiddleOrRing
  ) {
    return { sign: 'D', confidence: 0.96 };
  }
  // V03 sideways curved D-loop: thumb-index pinch above curled fingers while index stands higher than middle/ring
  if (
    !h.isIndexExtended &&
    h.dThumbIndexNorm < 0.48 &&
    !h.isMiddleExtended &&
    !h.isRingExtended &&
    dist(p[8], p[0]) > dist(p[12], p[0]) * 1.15 &&
    (p[12].y - p[8].y) > 0.18 * ps &&
    p[8].y < p[0].y - 0.35 * ps &&
    p[0].y >= 0.46
  ) {
    return { sign: 'D', confidence: 0.94 };
  }

  // [GOOD]: Closed fist + thumb extended clearly ABOVE index knuckle (distinct from A alongside fist)
  if (
    h.extendedCount === 0 &&
    !pinkyRaised &&
    h.isThumbPointingUp &&
    (p[5].y - p[4].y) > 0.42 * ps &&
    dist(p[4], p[5]) / ps > 0.44
  ) {
    return { sign: 'GOOD', confidence: 0.97 };
  }

  // [LANGUAGE] (L) & [G] (horizontal pinch): Index + Thumb out only
  if (
    h.isIndexExtended &&
    h.isThumbExtendedOut &&
    !h.isMiddleExtended &&
    !h.isRingExtended &&
    !h.isPinkyExtended
  ) {
    const indexVerticalRise = (p[5].y - p[8].y) / ps;
    const indexHorizSpan = Math.abs(p[8].x - p[5].x) / ps;
    if (indexVerticalRise > 0.50 && indexVerticalRise > indexHorizSpan * 0.9) {
      return { sign: 'LANGUAGE', confidence: 0.97 };
    }
    if (
      Math.abs(p[8].y - p[4].y) / ps < 0.60 &&
      indexHorizSpan > 0.45
    ) {
      return { sign: 'G', confidence: 0.95 };
    }
  }

  // [YOU] / [I AM]: Single index extended, thumb NOT out sideways and no thumb-middle loop
  if (
    h.isIndexExtended &&
    !h.isMiddleExtended &&
    !h.isRingExtended &&
    !h.isPinkyExtended &&
    !h.isThumbExtendedOut
  ) {
    const indexVerticalRise = (p[5].y - p[8].y) / ps;
    if ((p[8].z || 0) > (p[5].z || 0) + 0.045) {
      return { sign: 'I AM', confidence: 0.94 };
    }
    if (indexVerticalRise > 0.45 || (p[8].z || 0) < (p[5].z || 0) - 0.015) {
      return { sign: 'YOU', confidence: 0.96 };
    }
  }

  // [H]: Index & Middle extended horizontally together
  if (
    h.isIndexExtended &&
    h.isMiddleExtended &&
    !h.isRingExtended &&
    !h.isPinkyExtended &&
    h.dIndexMiddleNorm < 0.38 &&
    Math.abs(p[8].y - p[5].y) / ps < 0.60 &&
    Math.abs(p[8].x - p[5].x) / ps > 0.50
  ) {
    return { sign: 'H', confidence: 0.95 };
  }

  // [V]: Index & Middle extended upright in a V; Ring & Pinky folded; NO thumb-middle/index loop (prevents D->V)
  if (
    h.isIndexExtended &&
    h.isMiddleExtended &&
    !h.isRingExtended &&
    !h.isPinkyExtended &&
    (p[0].y - p[8].y) > 0.55 * ps &&
    (p[0].y - p[12].y) > 0.55 * ps &&
    h.dIndexMiddleNorm >= 0.24 &&
    h.dThumbMiddleNorm >= 0.56 &&
    h.dThumbIndexNorm >= 0.52
  ) {
    return { sign: 'V', confidence: 0.96 };
  }

  // [C] (curved 4-finger C-aperture before HELLO/B): fingertips tightly grouped & arched
  const avgCurlCos =
    (jointCosine(p[5], p[6], p[7]) + jointCosine(p[9], p[10], p[11]) + jointCosine(p[13], p[14], p[15])) / 3.0;
  if (
    h.extendedCount >= 3 &&
    h.dThumbIndexNorm >= 0.40 &&
    h.dThumbIndexNorm <= 0.92 &&
    h.dIndexMiddleNorm < 0.24 &&
    h.dMiddleRingNorm < 0.24 &&
    avgCurlCos < 0.88
  ) {
    return { sign: 'C', confidence: 0.94 };
  }

  // [HELLO] vs [B]: Strictly SINGLE-HAND four fingers cleanly extended upright
  if (hands.length === 1 && h.extendedCount === 4 && (p[0].y - p[8].y) > 0.60 * ps) {
    const thumbInsidePalm =
      h.isThumbTuckedAcrossPalm ||
      (!h.isThumbExtendedOut && dist(p[4], p[17]) / ps < 0.86);
    const tightlyTogether =
      h.dIndexMiddleNorm < 0.40 &&
      h.dMiddleRingNorm < 0.40 &&
      h.dRingPinkyNorm < 0.42;
    if (tightlyTogether && thumbInsidePalm) {
      return { sign: 'B', confidence: 0.96 };
    }
    if (h.meanFingerSpreadNorm >= 0.30 || h.isThumbExtendedOut || h.dRingPinkyNorm >= 0.38) {
      return { sign: 'HELLO', confidence: 0.97 };
    }
  }

  // [APPLE] / [A] / [E] / [O] / [C]: Fist & curved single-hand shapes (zero straight fingers)
  if (h.extendedCount === 0 && (p[5].y - p[4].y) <= 0.56 * ps) {
    // [APPLE]: Closed/curved fist held near upper cheek/face region
    if (p[0].y < 0.50 && p[9].y < 0.44 && dist(p[8], p[0]) < dist(p[5], p[0]) * 1.15) {
      return { sign: 'APPLE', confidence: 0.95 };
    }
    const thumbSideNorm = Math.min(dist(p[4], p[5]), dist(p[4], p[6])) / ps;
    // [A]: Tight closed fist with thumb resting upright alongside index side (fingers folded down)
    if (
      thumbSideNorm < 0.62 &&
      dist(p[4], p[9]) >= dist(p[4], p[5]) * 0.95 &&
      dist(p[8], p[0]) < dist(p[5], p[0]) * 1.10 &&
      p[4].y <= p[1].y &&
      !h.isThumbTuckedAcrossPalm
    ) {
      return { sign: 'A', confidence: 0.96 };
    }
    // [E]: Thumb tucked across palm with fingertips curled onto thumb
    if (
      h.isThumbTuckedAcrossPalm &&
      h.dThumbIndexNorm < 0.54 &&
      h.dThumbMiddleNorm < 0.54
    ) {
      return { sign: 'E', confidence: 0.95 };
    }
    // [O]: Arched fingertips pinching thumb tip to form an O aperture
    if (
      !h.isThumbTuckedAcrossPalm &&
      dist(p[8], p[0]) >= dist(p[5], p[0]) * 1.05 &&
      h.dThumbIndexNorm < 0.42 &&
      h.dThumbMiddleNorm < 0.52
    ) {
      return { sign: 'O', confidence: 0.95 };
    }
    // [C]: Open C-aperture between curved index & thumb
    if (
      h.dThumbIndexNorm >= 0.46 &&
      h.dThumbIndexNorm <= 1.30 &&
      dist(p[8], p[0]) > dist(p[5], p[0]) * 1.10 &&
      p[8].y < p[0].y
    ) {
      return { sign: 'C', confidence: 0.94 };
    }
  }

  // NEUTRAL FALLBACK: Ambiguous / transitional posture -> no false label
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
