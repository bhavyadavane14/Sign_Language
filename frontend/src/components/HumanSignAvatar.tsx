import React, { useEffect, useRef } from 'react';

export interface AvatarPose {
  head: [number, number, number];
  ls: [number, number, number];
  rs: [number, number, number];
  le: [number, number, number];
  re: [number, number, number];
  lw: [number, number, number];
  rw: [number, number, number];
}

export interface AvatarKeyframe {
  p: AvatarPose;
  lh: number[][] | null;
  rh: number[][] | null;
}

export interface HumanSignAvatarProps {
  activeWord: string | null;
  keyframes: AvatarKeyframe[] | null;
  isPlaying: boolean;
  playbackSpeed?: number;
  sourceBadge?: string | null;
  replayKey?: string | number;
  onWordComplete?: () => void;
}

const NEUTRAL_POSE: AvatarPose = {
  head: [0.0, -0.46, 0.0],
  ls: [0.48, 0.0, 0.0],
  rs: [-0.48, 0.0, 0.0],
  le: [0.66, 0.52, -0.05],
  re: [-0.66, 0.52, -0.05],
  lw: [0.46, 0.88, -0.10],
  rw: [-0.46, 0.88, -0.10],
};

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function lerpVec3(a: [number, number, number], b: [number, number, number], t: number): [number, number, number] {
  return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
}

function lerpPose(a: AvatarPose, b: AvatarPose, t: number): AvatarPose {
  return {
    head: lerpVec3(a.head, b.head, t),
    ls: lerpVec3(a.ls, b.ls, t),
    rs: lerpVec3(a.rs, b.rs, t),
    le: lerpVec3(a.le, b.le, t),
    re: lerpVec3(a.re, b.re, t),
    lw: lerpVec3(a.lw, b.lw, t),
    rw: lerpVec3(a.rw, b.rw, t),
  };
}

function makeRestingHand(side: 'left' | 'right'): number[][] {
  const dir = side === 'left' ? 1 : -1;
  const pts: number[][] = [];
  pts.push([0, 0, 0]);
  // Softly relaxed thumb
  pts.push(
    [-0.035 * dir, 0.035, -0.01],
    [-0.055 * dir, 0.075, -0.02],
    [-0.06 * dir, 0.11, -0.02],
    [-0.05 * dir, 0.14, -0.02]
  );
  // Relaxed 4 fingers hanging naturally
  const xs = [-0.038 * dir, -0.012 * dir, 0.016 * dir, 0.042 * dir];
  const lens = [0.165, 0.18, 0.165, 0.135];
  for (let f = 0; f < 4; f++) {
    const bx = xs[f];
    const L = lens[f];
    pts.push([bx, L * 0.45, -0.005]);
    pts.push([bx, L * 0.72, -0.01]);
    pts.push([bx, L * 0.90, -0.015]);
    pts.push([bx, L * 1.02, -0.02]);
  }
  return pts;
}

const REST_LH = makeRestingHand('left');
const REST_RH = makeRestingHand('right');

function lerpHand(a: number[][] | null, b: number[][] | null, fallback: number[][], t: number): number[][] {
  const srcA = a && a.length === 21 ? a : fallback;
  const srcB = b && b.length === 21 ? b : fallback;
  return srcA.map((pt, i) => [
    lerp(pt[0], srcB[i][0], t),
    lerp(pt[1], srcB[i][1], t),
    lerp(pt[2] ?? 0, srcB[i][2] ?? 0, t),
  ]);
}

function drawShadedCapsuleLimb(
  ctx: CanvasRenderingContext2D,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  w1: number,
  w2: number,
  colorLight: string,
  colorShade: string,
  borderColor?: string
) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len < 0.5) {
    ctx.beginPath();
    ctx.arc(x1, y1, Math.max(w1, w2) * 0.5, 0, Math.PI * 2);
    ctx.fillStyle = colorLight;
    ctx.fill();
    return;
  }
  const nx = -dy / len;
  const ny = dx / len;

  const grad = ctx.createLinearGradient(
    x1 - nx * w1 * 0.5,
    y1 - ny * w1 * 0.5,
    x1 + nx * w1 * 0.5,
    y1 + ny * w1 * 0.5
  );
  grad.addColorStop(0, colorLight);
  grad.addColorStop(0.6, colorLight);
  grad.addColorStop(1, colorShade);

  if (borderColor) {
    ctx.fillStyle = borderColor;
    ctx.beginPath();
    ctx.moveTo(x1 + nx * (w1 * 0.5 + 1.2), y1 + ny * (w1 * 0.5 + 1.2));
    ctx.lineTo(x2 + nx * (w2 * 0.5 + 1.2), y2 + ny * (w2 * 0.5 + 1.2));
    ctx.lineTo(x2 - nx * (w2 * 0.5 + 1.2), y2 - ny * (w2 * 0.5 + 1.2));
    ctx.lineTo(x1 - nx * (w1 * 0.5 + 1.2), y1 - ny * (w1 * 0.5 + 1.2));
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x1, y1, w1 * 0.5 + 1.2, 0, Math.PI * 2);
    ctx.arc(x2, y2, w2 * 0.5 + 1.2, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.moveTo(x1 + nx * (w1 * 0.5), y1 + ny * (w1 * 0.5));
  ctx.lineTo(x2 + nx * (w2 * 0.5), y2 + ny * (w2 * 0.5));
  ctx.lineTo(x2 - nx * (w2 * 0.5), y2 - ny * (w2 * 0.5));
  ctx.lineTo(x1 - nx * (w1 * 0.5), y1 - ny * (w1 * 0.5));
  ctx.closePath();
  ctx.fill();

  ctx.beginPath();
  ctx.arc(x1, y1, w1 * 0.5, 0, Math.PI * 2);
  ctx.arc(x2, y2, w2 * 0.5, 0, Math.PI * 2);
  ctx.fill();
}

function drawFingerCapsule(
  ctx: CanvasRenderingContext2D,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  width: number,
  skinFill: string,
  outlineColor: string
) {
  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.strokeStyle = outlineColor;
  ctx.lineWidth = width + 1.8;
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.strokeStyle = skinFill;
  ctx.lineWidth = width;
  ctx.stroke();
  ctx.restore();
}

function drawArticulatedHand(
  ctx: CanvasRenderingContext2D,
  wristX: number,
  wristY: number,
  handRel: number[][],
  unitScale: number
) {
  const skinLight = '#F9DCC7';
  const skinBase = '#F3C7AA';
  const skinOutline = 'rgba(162, 102, 74, 0.42)';

  const pts = handRel.map(([rx, ry, rz]) => ({
    x: wristX + rx * unitScale,
    y: wristY + ry * unitScale,
    z: rz || 0,
  }));

  // Soft wrist/palm gradient fill
  const palmGrad = ctx.createRadialGradient(
    pts[9].x - 3,
    pts[9].y - 3,
    2,
    pts[9].x,
    pts[9].y,
    Math.max(unitScale * 0.24, 16)
  );
  palmGrad.addColorStop(0, skinLight);
  palmGrad.addColorStop(1, skinBase);

  const palmOrder = [0, 1, 2, 5, 9, 13, 17];
  ctx.save();
  ctx.lineJoin = 'round';
  ctx.beginPath();
  palmOrder.forEach((idx, i) => {
    const pt = pts[idx];
    if (i === 0) ctx.moveTo(pt.x, pt.y);
    else ctx.lineTo(pt.x, pt.y);
  });
  ctx.closePath();
  ctx.fillStyle = palmGrad;
  ctx.fill();
  ctx.strokeStyle = skinOutline;
  ctx.lineWidth = 1.8;
  ctx.stroke();
  ctx.restore();

  // Order fingers back-to-front by average depth so overlapping grasps layer cleanly
  const fingers: Array<{ joints: number[]; baseWidth: number }> = [
    { joints: [1, 2, 3, 4], baseWidth: 6.2 },
    { joints: [5, 6, 7, 8], baseWidth: 5.4 },
    { joints: [9, 10, 11, 12], baseWidth: 5.6 },
    { joints: [13, 14, 15, 16], baseWidth: 5.1 },
    { joints: [17, 18, 19, 20], baseWidth: 4.5 },
  ].sort((fa, fb) => {
    const za = fa.joints.reduce((s, idx) => s + pts[idx].z, 0) / fa.joints.length;
    const zb = fb.joints.reduce((s, idx) => s + pts[idx].z, 0) / fb.joints.length;
    return zb - za;
  });

  const scaleFactor = Math.max(unitScale / 118, 0.72);
  for (const finger of fingers) {
    for (let s = 0; s < finger.joints.length - 1; s++) {
      const p1 = pts[finger.joints[s]];
      const p2 = pts[finger.joints[s + 1]];
      const segW = finger.baseWidth * scaleFactor * (1 - s * 0.13);
      drawFingerCapsule(ctx, p1.x, p1.y, p2.x, p2.y, segW, skinLight, skinOutline);
    }
  }
}

export default function HumanSignAvatar({
  activeWord,
  keyframes,
  isPlaying,
  playbackSpeed = 1,
  sourceBadge,
  replayKey,
  onWordComplete,
}: HumanSignAvatarProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const animStateRef = useRef<{
    progress: number;
    lastTime: number;
    currentPose: AvatarPose;
    currentLh: number[][];
    currentRh: number[][];
    completedWordKey: string | null;
  }>({
    progress: 0,
    lastTime: performance.now(),
    currentPose: NEUTRAL_POSE,
    currentLh: REST_LH,
    currentRh: REST_RH,
    completedWordKey: null,
  });

  const propsRef = useRef({ activeWord, keyframes, isPlaying, playbackSpeed, sourceBadge, replayKey, onWordComplete });
  propsRef.current = { activeWord, keyframes, isPlaying, playbackSpeed, sourceBadge, replayKey, onWordComplete };

  // Reset segment progress cleanly when word or loop iteration changes while preserving smooth pose blending
  useEffect(() => {
    animStateRef.current.progress = 0;
    animStateRef.current.completedWordKey = null;
  }, [activeWord, keyframes, replayKey]);

  useEffect(() => {
    let rafId = 0;

    const renderFrame = (now: number) => {
      const canvas = canvasRef.current;
      if (!canvas) {
        rafId = requestAnimationFrame(renderFrame);
        return;
      }
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const cssW = canvas.clientWidth || 520;
      const cssH = canvas.clientHeight || 420;
      if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
        canvas.width = Math.round(cssW * dpr);
        canvas.height = Math.round(cssH * dpr);
      }

      const ctx = canvas.getContext('2d');
      if (!ctx) {
        rafId = requestAnimationFrame(renderFrame);
        return;
      }

      ctx.save();
      ctx.scale(dpr, dpr);

      const st = animStateRef.current;
      const dt = Math.min((now - st.lastTime) / 1000, 0.08);
      st.lastTime = now;

      const {
        activeWord: word,
        keyframes: kfs,
        isPlaying: playing,
        playbackSpeed: speed,
        sourceBadge: currentBadge,
        onWordComplete: doneCb,
      } = propsRef.current;

      // Gentle breathing & head liveliness when idle or paused
      const breath = Math.sin(now * 0.0024) * 0.010;
      let targetPose: AvatarPose = {
        ...NEUTRAL_POSE,
        ls: [NEUTRAL_POSE.ls[0], NEUTRAL_POSE.ls[1] + breath, 0],
        rs: [NEUTRAL_POSE.rs[0], NEUTRAL_POSE.rs[1] + breath, 0],
        head: [Math.sin(now * 0.0012) * 0.012, NEUTRAL_POSE.head[1] + breath * 0.5, 0],
      };
      let targetLh = REST_LH;
      let targetRh = REST_RH;

      if (kfs && kfs.length > 0 && playing) {
        const segDuration = Math.max(0.95, Math.min(1.65, 1.3 / Math.max(speed, 0.4)));
        st.progress += dt / segDuration;
        if (st.progress >= 1.0) {
          st.progress = 1.0;
          const key = `${word || ''}_${kfs.length}_${propsRef.current.replayKey ?? ''}`;
          if (st.completedWordKey !== key) {
            st.completedWordKey = key;
            doneCb?.();
          }
        }
        const fPos = Math.min(st.progress, 0.9999) * (kfs.length - 1);
        const i0 = Math.floor(fPos);
        const i1 = Math.min(i0 + 1, kfs.length - 1);
        const frac = fPos - i0;
        const smoothFrac = frac * frac * (3 - 2 * frac);

        targetPose = lerpPose(kfs[i0].p, kfs[i1].p, smoothFrac);
        targetLh = lerpHand(kfs[i0].lh, kfs[i1].lh, REST_LH, smoothFrac);
        targetRh = lerpHand(kfs[i0].rh, kfs[i1].rh, REST_RH, smoothFrac);
      } else if (kfs && kfs.length > 0) {
        const idx = Math.min(Math.floor(st.progress * (kfs.length - 1)), kfs.length - 1);
        targetPose = kfs[idx].p;
        targetLh = lerpHand(kfs[idx].lh, kfs[idx].lh, REST_LH, 0);
        targetRh = lerpHand(kfs[idx].rh, kfs[idx].rh, REST_RH, 0);
      }

      const blend = 1 - Math.exp(-dt * 14);
      st.currentPose = lerpPose(st.currentPose, targetPose, blend);
      st.currentLh = lerpHand(st.currentLh, targetLh, REST_LH, blend);
      st.currentRh = lerpHand(st.currentRh, targetRh, REST_RH, blend);

      // Soft, warm educational studio backdrop
      const bgGrad = ctx.createRadialGradient(cssW * 0.5, cssH * 0.36, 24, cssW * 0.5, cssH * 0.52, cssW * 0.72);
      bgGrad.addColorStop(0, '#FFFDF9');
      bgGrad.addColorStop(0.65, '#F8F2E8');
      bgGrad.addColorStop(1, '#EFE5D6');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, cssW, cssH);

      // Soft ambient pedestal shadow at bottom
      const shadowGrad = ctx.createRadialGradient(cssW * 0.5, cssH - 8, 12, cssW * 0.5, cssH - 8, cssW * 0.25);
      shadowGrad.addColorStop(0, 'rgba(120, 96, 74, 0.14)');
      shadowGrad.addColorStop(1, 'rgba(120, 96, 74, 0)');
      ctx.fillStyle = shadowGrad;
      ctx.beginPath();
      ctx.ellipse(cssW * 0.5, cssH - 8, cssW * 0.25, 16, 0, 0, Math.PI * 2);
      ctx.fill();

      // Friendly Pixar-like cartoon proportions centered comfortably inside the stage
      const cx = cssW * 0.5;
      const cy = cssH * 0.50;
      const shoulderPx = Math.min(cssW * 0.27, cssH * 0.295);

      // Keep shoulders cozy and grounded while preserving real arm/wrist gesture coordinates
      const clampShoulder = (v: [number, number, number]): [number, number, number] => [
        Math.max(-0.56, Math.min(0.56, v[0])),
        Math.max(-0.12, Math.min(0.12, v[1])),
        v[2],
      ];

      const toPx = (v: [number, number, number]) => ({
        x: cx + v[0] * shoulderPx,
        y: cy + v[1] * shoulderPx,
        z: v[2] || 0,
      });

      const ls = toPx(clampShoulder(st.currentPose.ls));
      const rs = toPx(clampShoulder(st.currentPose.rs));
      const le = toPx(st.currentPose.le);
      const re = toPx(st.currentPose.re);
      const lw = toPx(st.currentPose.lw);
      const rw = toPx(st.currentPose.rw);

      // Cute compact neck offset so head stays closely connected (zero long stiff neck)
      const headOffsetY = Math.max(-0.62, Math.min(-0.44, st.currentPose.head[1] * 0.85));
      const head = toPx([
        Math.max(-0.12, Math.min(0.12, st.currentPose.head[0] * 0.6)),
        headOffsetY,
        st.currentPose.head[2],
      ]);

      // Warm friendly pastel 3D color palette inspired by learning companion style
      const skinHighlight = '#FBE2CF';
      const skinBase = '#F3C5A6';
      const skinShade = '#DEA27E';
      const hairHighlight = '#7A5444';
      const hairBase = '#5B3C2F';
      const hairDark = '#3E261D';
      const sageLight = '#B4C9A9';
      const sageBase = '#9AB38D';
      const sageShade = '#7D9771';
      const strapBase = '#7D5150';
      const strapShade = '#5E3B3A';

      const shoulderMidX = (ls.x + rs.x) * 0.5;
      const shoulderMidY = (ls.y + rs.y) * 0.5;
      const torsoBottomY = Math.min(cssH - 18, shoulderMidY + shoulderPx * 1.15);
      const waistHalfW = shoulderPx * 0.52;

      // 1. Subtle cozy pants / lower tunic silhouette below rounded tee hem
      const pantsGrad = ctx.createLinearGradient(cx, torsoBottomY - 12, cx, cssH);
      pantsGrad.addColorStop(0, '#85775B');
      pantsGrad.addColorStop(1, '#6C6047');
      ctx.fillStyle = pantsGrad;
      ctx.beginPath();
      ctx.moveTo(shoulderMidX - waistHalfW * 0.90, torsoBottomY - 6);
      ctx.lineTo(shoulderMidX + waistHalfW * 0.90, torsoBottomY - 6);
      ctx.lineTo(shoulderMidX + waistHalfW * 0.82, cssH + 4);
      ctx.lineTo(shoulderMidX - waistHalfW * 0.82, cssH + 4);
      ctx.closePath();
      ctx.fill();

      // 2. Back arms (behind/beside torso) & Short T-shirt sleeves
      // First draw soft backpack edge curves behind shoulders
      ctx.fillStyle = strapShade;
      ctx.beginPath();
      ctx.roundRect(rs.x - 10, shoulderMidY + 4, ls.x - rs.x + 20, shoulderPx * 0.72, 22);
      ctx.fill();

      // 3. Softly contoured sage-green t-shirt torso (NOT a boxy block)
      const shirtGrad = ctx.createRadialGradient(
        shoulderMidX - 12,
        shoulderMidY + 20,
        14,
        shoulderMidX,
        shoulderMidY + 55,
        shoulderPx * 1.15
      );
      shirtGrad.addColorStop(0, sageLight);
      shirtGrad.addColorStop(0.65, sageBase);
      shirtGrad.addColorStop(1, sageShade);

      ctx.save();
      ctx.beginPath();
      ctx.moveTo(rs.x + 2, rs.y + 4);
      ctx.quadraticCurveTo(shoulderMidX, shoulderMidY - 12, ls.x - 2, ls.y + 4);
      ctx.quadraticCurveTo(ls.x - 4, shoulderMidY + shoulderPx * 0.6, shoulderMidX + waistHalfW, torsoBottomY - 10);
      ctx.quadraticCurveTo(shoulderMidX, torsoBottomY + 8, shoulderMidX - waistHalfW, torsoBottomY - 10);
      ctx.quadraticCurveTo(rs.x + 4, shoulderMidY + shoulderPx * 0.6, rs.x + 2, rs.y + 4);
      ctx.closePath();
      ctx.fillStyle = shirtGrad;
      ctx.fill();
      ctx.strokeStyle = 'rgba(92, 114, 83, 0.35)';
      ctx.lineWidth = 1.5;
      ctx.stroke();

      // Cozy round t-shirt neckline rib
      ctx.beginPath();
      ctx.ellipse(shoulderMidX, shoulderMidY + 3, 21, 10, 0, 0, Math.PI);
      ctx.fillStyle = skinShade;
      ctx.fill();
      ctx.strokeStyle = sageShade;
      ctx.lineWidth = 2.6;
      ctx.stroke();

      // Backpack straps on shoulders for friendly companion silhouette
      for (const dir of [-1, 1]) {
        const sxTop = shoulderMidX + dir * (shoulderPx * 0.31);
        const sxBot = shoulderMidX + dir * (shoulderPx * 0.37);
        drawShadedCapsuleLimb(
          ctx,
          sxTop,
          shoulderMidY - 2,
          sxBot,
          torsoBottomY - 36,
          10,
          9,
          strapBase,
          strapShade
        );
      }
      ctx.restore();

      // 4. Short cute neck with soft chin shadow
      drawShadedCapsuleLimb(ctx, shoulderMidX, shoulderMidY + 2, head.x, head.y + 22, 22, 19, skinBase, skinShade);
      ctx.fillStyle = 'rgba(178, 115, 86, 0.28)';
      ctx.beginPath();
      ctx.ellipse(head.x, head.y + 24, 13, 6, 0, 0, Math.PI * 2);
      ctx.fill();

      // 5. Rounded Pixar-style 3D Cartoon Head, Messy Bun, Bangs & Glasses
      const headRx = shoulderPx * 0.40;
      const headRy = shoulderPx * 0.37;

      // Top messy bun (3D radial sphere shading)
      const bunX = head.x - headRx * 0.08;
      const bunY = head.y - headRy * 1.15;
      const bunGrad = ctx.createRadialGradient(bunX - 6, bunY - 8, 4, bunX, bunY, headRx * 0.48);
      bunGrad.addColorStop(0, hairHighlight);
      bunGrad.addColorStop(0.65, hairBase);
      bunGrad.addColorStop(1, hairDark);
      ctx.beginPath();
      ctx.ellipse(bunX, bunY, headRx * 0.44, headRy * 0.36, -0.1, 0, Math.PI * 2);
      ctx.fillStyle = bunGrad;
      ctx.fill();
      // Subtle hair tie fold inside bun
      ctx.beginPath();
      ctx.arc(bunX + 3, bunY + 4, headRx * 0.25, Math.PI * 1.05, Math.PI * 1.85);
      ctx.strokeStyle = hairDark;
      ctx.lineWidth = 1.6;
      ctx.stroke();

      // Back hair silhouette around crown & temples
      const crownGrad = ctx.createRadialGradient(head.x - 10, head.y - headRy * 0.65, 8, head.x, head.y - 6, headRx * 1.25);
      crownGrad.addColorStop(0, hairHighlight);
      crownGrad.addColorStop(0.6, hairBase);
      crownGrad.addColorStop(1, hairDark);
      ctx.beginPath();
      ctx.ellipse(head.x, head.y - 8, headRx * 1.10, headRy * 1.04, 0, 0, Math.PI * 2);
      ctx.fillStyle = crownGrad;
      ctx.fill();

      // Cute soft round ears
      for (const dir of [-1, 1]) {
        const earX = head.x + dir * (headRx * 0.98);
        const earY = head.y + 6;
        ctx.fillStyle = skinBase;
        ctx.beginPath();
        ctx.ellipse(earX, earY, 8.5, 11.5, dir * 0.15, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = 'rgba(175, 112, 82, 0.35)';
        ctx.lineWidth = 1.2;
        ctx.stroke();
        ctx.fillStyle = skinShade;
        ctx.beginPath();
        ctx.ellipse(earX - dir * 1.5, earY + 1, 4, 6, dir * 0.15, 0, Math.PI * 2);
        ctx.fill();
      }

      // Soft chubby-cheeked rounded 3D face
      const faceGrad = ctx.createRadialGradient(
        head.x - headRx * 0.22,
        head.y - headRy * 0.24,
        10,
        head.x,
        head.y + 4,
        headRx * 1.15
      );
      faceGrad.addColorStop(0, skinHighlight);
      faceGrad.addColorStop(0.68, skinBase);
      faceGrad.addColorStop(1, skinShade);

      ctx.beginPath();
      ctx.ellipse(head.x, head.y + 2, headRx, headRy, 0, 0, Math.PI * 2);
      ctx.fillStyle = faceGrad;
      ctx.fill();
      ctx.strokeStyle = 'rgba(175, 112, 82, 0.24)';
      ctx.lineWidth = 1.4;
      ctx.stroke();

      // Soft rosy cheek blush
      for (const dir of [-1, 1]) {
        const blushX = head.x + dir * (headRx * 0.56);
        const blushY = head.y + headRy * 0.26;
        const blushGrad = ctx.createRadialGradient(blushX, blushY, 1, blushX, blushY, 13);
        blushGrad.addColorStop(0, 'rgba(238, 128, 114, 0.34)');
        blushGrad.addColorStop(1, 'rgba(238, 128, 114, 0)');
        ctx.fillStyle = blushGrad;
        ctx.beginPath();
        ctx.arc(blushX, blushY, 13, 0, Math.PI * 2);
        ctx.fill();
      }

      // Wispy parted front bangs
      ctx.fillStyle = crownGrad;
      ctx.beginPath();
      ctx.moveTo(head.x - headRx * 1.04, head.y + 2);
      ctx.quadraticCurveTo(head.x - headRx * 0.95, head.y - headRy * 1.05, head.x + headRx * 0.08, head.y - headRy * 0.98);
      ctx.quadraticCurveTo(head.x - headRx * 0.24, head.y - headRy * 0.45, head.x - headRx * 0.92, head.y + 8);
      ctx.quadraticCurveTo(head.x - headRx * 1.02, head.y + 12, head.x - headRx * 1.04, head.y + 2);
      ctx.closePath();
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(head.x + headRx * 0.02, head.y - headRy * 0.98);
      ctx.quadraticCurveTo(head.x + headRx * 0.98, head.y - headRy * 0.98, head.x + headRx * 1.04, head.y + 4);
      ctx.quadraticCurveTo(head.x + headRx * 0.94, head.y + 10, head.x + headRx * 0.88, head.y - 2);
      ctx.quadraticCurveTo(head.x + headRx * 0.45, head.y - headRy * 0.44, head.x + headRx * 0.02, head.y - headRy * 0.98);
      ctx.closePath();
      ctx.fill();

      // Natural blinking & warm emotional expressions
      const blinkCycle = (now % 3900) / 3900;
      const eyeScaleY = blinkCycle > 0.955 ? 0.14 : 1.0;
      const upperWord = (word || '').toUpperCase();
      const isAngry = upperWord === 'ANGRY';
      const isSad = upperWord === 'SAD' || upperWord === 'SORRY';
      const isSurprised = upperWord === 'SHOCKED' || upperWord === 'SCARED';
      const isHappy =
        upperWord === 'HAPPY' ||
        upperWord === 'HELLO' ||
        upperWord === 'NICE' ||
        upperWord === 'FRIEND' ||
        upperWord === 'LOVE';

      const eyeY = head.y + 2;
      const eyeOffsetX = headRx * 0.37;
      const eyeRx = 9.2;
      const eyeRy = isSurprised ? 10.6 : 9.4;

      for (const dir of [-1, 1]) {
        const ex = head.x + dir * eyeOffsetX;

        // Warm cream sclera
        ctx.fillStyle = '#FFFDF9';
        ctx.beginPath();
        ctx.ellipse(ex, eyeY, eyeRx, eyeRy * eyeScaleY, 0, 0, Math.PI * 2);
        ctx.fill();

        if (eyeScaleY > 0.3) {
          // Big warm chestnut-brown cartoon iris + pupil + dual sparkle highlights
          ctx.fillStyle = '#5D3628';
          ctx.beginPath();
          ctx.arc(ex, eyeY + 0.5, 6.2, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = '#24140E';
          ctx.beginPath();
          ctx.arc(ex, eyeY + 0.5, 3.4, 0, Math.PI * 2);
          ctx.fill();

          // Large specular catchlight + tiny lower reflection (makes avatar warm & friendly)
          ctx.fillStyle = '#FFFFFF';
          ctx.beginPath();
          ctx.arc(ex - 2.0, eyeY - 1.8, 2.0, 0, Math.PI * 2);
          ctx.arc(ex + 2.0, eyeY + 2.2, 0.9, 0, Math.PI * 2);
          ctx.fill();
        }

        // Soft upper lash curve
        ctx.beginPath();
        ctx.ellipse(ex, eyeY, eyeRx + 0.4, eyeRy * eyeScaleY, 0, Math.PI * 1.08, Math.PI * 1.92);
        ctx.strokeStyle = hairDark;
        ctx.lineWidth = 2.0;
        ctx.lineCap = 'round';
        ctx.stroke();

        // Friendly rounded eyebrows cleanly above glasses frame
        ctx.beginPath();
        const browY = eyeY - (isSurprised ? 18 : 16);
        const innerLift = isSad ? -3 : isAngry ? 3.5 : -0.5;
        const outerLift = isAngry ? -2.5 : 1.5;
        ctx.moveTo(ex - dir * 8.5, browY + innerLift);
        ctx.quadraticCurveTo(ex, browY - 3.5, ex + dir * 9.5, browY + outerLift);
        ctx.strokeStyle = hairBase;
        ctx.lineWidth = 3.2;
        ctx.lineCap = 'round';
        ctx.stroke();
      }

      // Adorable round glasses framing the eyes (matching friendly companion style)
      const glassR = 13.8;
      ctx.save();
      for (const dir of [-1, 1]) {
        const gx = head.x + dir * eyeOffsetX;
        // Subtle glossy lens tint
        ctx.fillStyle = 'rgba(255, 255, 255, 0.14)';
        ctx.beginPath();
        ctx.arc(gx, eyeY + 1, glassR, 0, Math.PI * 2);
        ctx.fill();

        ctx.strokeStyle = '#9EA4AA';
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.arc(gx, eyeY + 1, glassR, 0, Math.PI * 2);
        ctx.stroke();
      }
      // Nose bridge connecting round lenses
      ctx.beginPath();
      ctx.moveTo(head.x - eyeOffsetX + glassR - 1, eyeY);
      ctx.quadraticCurveTo(head.x, eyeY - 3, head.x + eyeOffsetX - glassR + 1, eyeY);
      ctx.strokeStyle = '#9EA4AA';
      ctx.lineWidth = 2.4;
      ctx.stroke();
      ctx.restore();

      // Cute rounded button nose
      ctx.fillStyle = skinShade;
      ctx.beginPath();
      ctx.ellipse(head.x, head.y + headRy * 0.25, 4.4, 3.1, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = skinHighlight;
      ctx.beginPath();
      ctx.arc(head.x - 1.2, head.y + headRy * 0.21, 1.4, 0, Math.PI * 2);
      ctx.fill();

      // Warm gentle smile
      const mouthY = head.y + headRy * 0.56;
      ctx.beginPath();
      if (isSurprised) {
        ctx.ellipse(head.x, mouthY, 5.2, 5.8, 0, 0, Math.PI * 2);
        ctx.fillStyle = '#A8574E';
        ctx.fill();
      } else {
        const smileCurve = isHappy ? 7.5 : isSad || isAngry ? -4.0 : 4.5;
        ctx.moveTo(head.x - 10, mouthY);
        ctx.quadraticCurveTo(head.x, mouthY + smileCurve, head.x + 10, mouthY);
        ctx.strokeStyle = '#B56358';
        ctx.lineWidth = 2.5;
        ctx.lineCap = 'round';
        ctx.stroke();
      }

      // 6. Articulated Arms + Pastel Short Sleeves + Real Video Hands
      const arms = [
        { side: 'right' as const, sh: rs, el: re, wr: rw, hand: st.currentRh, depth: (rw.z + re.z) * 0.5 },
        { side: 'left' as const, sh: ls, el: le, wr: lw, hand: st.currentLh, depth: (lw.z + le.z) * 0.5 },
      ].sort((a, b) => b.depth - a.depth);

      for (const arm of arms) {
        // Upper arm skin & forearm skin seamlessly connected without joint dots
        drawShadedCapsuleLimb(ctx, arm.sh.x, arm.sh.y + 8, arm.el.x, arm.el.y, 16, 13.5, skinBase, skinShade);
        drawShadedCapsuleLimb(ctx, arm.el.x, arm.el.y, arm.wr.x, arm.wr.y, 13.5, 11.5, skinHighlight, skinBase);

        // Natural cozy short sleeve tucked into shoulder line without puffed shoulder cap
        const sleeveEndX = lerp(arm.sh.x, arm.el.x, 0.46);
        const sleeveEndY = lerp(arm.sh.y + 8, arm.el.y, 0.46);
        drawShadedCapsuleLimb(
          ctx,
          arm.sh.x,
          arm.sh.y + 9,
          sleeveEndX,
          sleeveEndY,
          20,
          23,
          sageLight,
          sageShade
        );

        // Articulated 21-joint hand driven by real 17-video landmarks
        drawArticulatedHand(ctx, arm.wr.x, arm.wr.y, arm.hand, shoulderPx);
      }

      // Clean SignX status pills
      if (word) {
        ctx.fillStyle = 'rgba(28, 25, 23, 0.84)';
        ctx.font = '700 13px system-ui, -apple-system, sans-serif';
        const tw = ctx.measureText(word).width;
        const pillW = tw + 28;
        ctx.beginPath();
        ctx.roundRect(14, 14, pillW, 28, 14);
        ctx.fill();
        ctx.fillStyle = '#34D399';
        ctx.beginPath();
        ctx.arc(26, 28, 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(word, 35, 32.5);
      }

      if (currentBadge) {
        ctx.font = '600 11px system-ui, -apple-system, sans-serif';
        const sw = ctx.measureText(currentBadge).width + 20;
        const bx = cssW - sw - 14;
        ctx.fillStyle = 'rgba(255, 255, 255, 0.90)';
        ctx.beginPath();
        ctx.roundRect(bx, 14, sw, 24, 12);
        ctx.fill();
        ctx.strokeStyle = 'rgba(229, 221, 208, 0.9)';
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.fillStyle = '#57534E';
        ctx.fillText(currentBadge, bx + 10, 30);
      }

      ctx.restore();
      rafId = requestAnimationFrame(renderFrame);
    };

    rafId = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(rafId);
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-label="SignX 17-Video Human Sign Avatar"
      className="w-full h-[380px] sm:h-[440px] rounded-3xl border-2 border-cream-300 shadow-card bg-cream-100 block"
    />
  );
}
