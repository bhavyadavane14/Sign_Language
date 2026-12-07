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
  head: [0.0, -0.58, 0.0],
  ls: [0.5, 0.0, 0.0],
  rs: [-0.5, 0.0, 0.0],
  le: [0.64, 0.62, -0.05],
  re: [-0.64, 0.62, -0.05],
  lw: [0.46, 1.04, -0.12],
  rw: [-0.46, 1.04, -0.12],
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
  // 21 landmarks relative to wrist [0,0,0] hanging naturally at hip/waist scale
  pts.push([0, 0, 0]);
  // Thumb 1..4
  pts.push([-0.035 * dir, 0.04, -0.01], [-0.055 * dir, 0.08, -0.02], [-0.06 * dir, 0.12, -0.02], [-0.05 * dir, 0.15, -0.02]);
  // Index, Middle, Ring, Pinky
  const xs = [-0.038 * dir, -0.012 * dir, 0.018 * dir, 0.045 * dir];
  const lens = [0.18, 0.20, 0.18, 0.15];
  for (let f = 0; f < 4; f++) {
    const bx = xs[f];
    const L = lens[f];
    pts.push([bx, L * 0.45, -0.005]);
    pts.push([bx, L * 0.72, -0.01]);
    pts.push([bx, L * 0.90, -0.015]);
    pts.push([bx, L * 1.04, -0.02]);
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

function drawRoundedLimb(
  ctx: CanvasRenderingContext2D,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  w1: number,
  w2: number,
  fill: string | CanvasGradient
) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len < 0.5) {
    ctx.beginPath();
    ctx.arc(x1, y1, Math.max(w1, w2) * 0.5, 0, Math.PI * 2);
    ctx.fillStyle = fill;
    ctx.fill();
    return;
  }
  const nx = -dy / len;
  const ny = dx / len;

  // Non-intersecting tapered quad + smooth circular endcaps (zero bow-tie sweep reversal)
  ctx.fillStyle = fill;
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
  unitScale: number,
  skinBase: string,
  skinShade: string
) {
  const pts = handRel.map(([rx, ry, rz]) => ({
    x: wristX + rx * unitScale,
    y: wristY + ry * unitScale,
    z: rz || 0,
  }));

  // Draw soft shaded palm silhouette [0, 1, 2, 5, 9, 13, 17]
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
  ctx.fillStyle = skinBase;
  ctx.fill();
  ctx.strokeStyle = skinShade;
  ctx.lineWidth = 2.0;
  ctx.stroke();
  ctx.restore();

  // Finger chains ordered back-to-front by average depth
  const fingers: Array<{ joints: number[]; baseWidth: number }> = [
    { joints: [1, 2, 3, 4], baseWidth: 6.4 },
    { joints: [5, 6, 7, 8], baseWidth: 5.5 },
    { joints: [9, 10, 11, 12], baseWidth: 5.7 },
    { joints: [13, 14, 15, 16], baseWidth: 5.2 },
    { joints: [17, 18, 19, 20], baseWidth: 4.6 },
  ].sort((fa, fb) => {
    const za = fa.joints.reduce((s, idx) => s + pts[idx].z, 0) / fa.joints.length;
    const zb = fb.joints.reduce((s, idx) => s + pts[idx].z, 0) / fb.joints.length;
    return zb - za;
  });

  const scaleFactor = Math.max(unitScale / 135, 0.72);
  for (const finger of fingers) {
    for (let s = 0; s < finger.joints.length - 1; s++) {
      const p1 = pts[finger.joints[s]];
      const p2 = pts[finger.joints[s + 1]];
      const segW = finger.baseWidth * scaleFactor * (1 - s * 0.14);
      drawFingerCapsule(ctx, p1.x, p1.y, p2.x, p2.y, segW, skinBase, 'rgba(165, 108, 78, 0.48)');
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

  // Reset segment progress cleanly when activeWord/keyframes/replayKey change (preserving currentPose blend!)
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

      const { activeWord: word, keyframes: kfs, isPlaying: playing, playbackSpeed: speed, sourceBadge: currentBadge, onWordComplete: doneCb } = propsRef.current;

      // Determine target pose & hands from keyframes or subtle idle breathing
      const breath = Math.sin(now * 0.0022) * 0.012;
      let targetPose: AvatarPose = {
        ...NEUTRAL_POSE,
        ls: [NEUTRAL_POSE.ls[0], NEUTRAL_POSE.ls[1] + breath, 0],
        rs: [NEUTRAL_POSE.rs[0], NEUTRAL_POSE.rs[1] + breath, 0],
        head: [Math.sin(now * 0.0011) * 0.015, NEUTRAL_POSE.head[1] + breath * 0.6, 0],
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

      // Studio radial cream background matching SignX theme
      const bgGrad = ctx.createRadialGradient(cssW * 0.5, cssH * 0.35, 30, cssW * 0.5, cssH * 0.5, cssW * 0.72);
      bgGrad.addColorStop(0, '#FFFDF9');
      bgGrad.addColorStop(0.65, '#F7F1E7');
      bgGrad.addColorStop(1, '#EFE5D6');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, cssW, cssH);

      // Coordinate system: shoulder center placed comfortably upper-mid canvas
      const cx = cssW * 0.5;
      const cy = cssH * 0.44;
      const shoulderPx = Math.min(cssW * 0.30, cssH * 0.34);

      const toPx = (v: [number, number, number]) => ({
        x: cx + v[0] * shoulderPx,
        y: cy + v[1] * shoulderPx,
        z: v[2] || 0,
      });

      const head = toPx(st.currentPose.head);
      const ls = toPx(st.currentPose.ls);
      const rs = toPx(st.currentPose.rs);
      const le = toPx(st.currentPose.le);
      const re = toPx(st.currentPose.re);
      const lw = toPx(st.currentPose.lw);
      const rw = toPx(st.currentPose.rw);

      const skinBase = '#EDC09E';
      const skinShade = '#C9906C';
      const shirtFill = '#1D4635'; // SignX forest-700 jacket/shirt
      const shirtLight = '#295F49';
      const collarAccent = '#EB6B4D'; // SignX coral-500 inner collar

      // 1. Torso & Shoulders
      const torsoGrad = ctx.createLinearGradient(cx, cy - 20, cx, cssH);
      torsoGrad.addColorStop(0, shirtLight);
      torsoGrad.addColorStop(1, shirtFill);

      const hipY = cssH + 14;
      const shoulderMidX = (ls.x + rs.x) * 0.5;
      const shoulderMidY = (ls.y + rs.y) * 0.5;
      ctx.beginPath();
      ctx.moveTo(rs.x - 16, rs.y + 8);
      ctx.quadraticCurveTo(shoulderMidX, shoulderMidY - 14, ls.x + 16, ls.y + 8);
      ctx.lineTo(ls.x + 10, hipY);
      ctx.lineTo(rs.x - 10, hipY);
      ctx.closePath();
      ctx.fillStyle = torsoGrad;
      ctx.fill();

      // Coral neckline / collar V-trim
      ctx.beginPath();
      ctx.moveTo(shoulderMidX - 24, shoulderMidY - 4);
      ctx.lineTo(shoulderMidX, shoulderMidY + 34);
      ctx.lineTo(shoulderMidX + 24, shoulderMidY - 4);
      ctx.closePath();
      ctx.fillStyle = collarAccent;
      ctx.fill();

      // 2. Neck & Shadow
      drawRoundedLimb(ctx, shoulderMidX, shoulderMidY + 2, head.x, head.y + 26, 26, 22, skinShade);

      // 3. Head, Hair, Ears, Facial Expression
      const headRadiusX = shoulderPx * 0.255;
      const headRadiusY = shoulderPx * 0.31;

      // Back hair silhouette
      ctx.beginPath();
      ctx.ellipse(head.x, head.y - 6, headRadiusX * 1.14, headRadiusY * 1.12, 0, Math.PI * 0.9, Math.PI * 2.1);
      ctx.fillStyle = '#262220';
      ctx.fill();

      // Ears
      ctx.fillStyle = skinShade;
      ctx.beginPath();
      ctx.ellipse(head.x - headRadiusX * 0.98, head.y + 4, 5, 10, -0.1, 0, Math.PI * 2);
      ctx.ellipse(head.x + headRadiusX * 0.98, head.y + 4, 5, 10, 0.1, 0, Math.PI * 2);
      ctx.fill();

      // Face oval
      const faceGrad = ctx.createRadialGradient(head.x - 6, head.y - 10, 8, head.x, head.y, headRadiusY * 1.1);
      faceGrad.addColorStop(0, '#F5CEB0');
      faceGrad.addColorStop(1, skinBase);
      ctx.beginPath();
      ctx.ellipse(head.x, head.y, headRadiusX, headRadiusY, 0, 0, Math.PI * 2);
      ctx.fillStyle = faceGrad;
      ctx.fill();
      ctx.strokeStyle = 'rgba(165, 110, 80, 0.25)';
      ctx.lineWidth = 1.2;
      ctx.stroke();

      // Front hair sweep
      ctx.beginPath();
      ctx.moveTo(head.x - headRadiusX * 1.02, head.y - 4);
      ctx.quadraticCurveTo(head.x - headRadiusX * 0.5, head.y - headRadiusY * 1.18, head.x + headRadiusX * 0.2, head.y - headRadiusY * 1.06);
      ctx.quadraticCurveTo(head.x + headRadiusX * 0.95, head.y - headRadiusY * 0.85, head.x + headRadiusX * 1.02, head.y - 4);
      ctx.quadraticCurveTo(head.x + headRadiusX * 0.3, head.y - headRadiusY * 0.62, head.x - headRadiusX * 0.2, head.y - headRadiusY * 0.72);
      ctx.quadraticCurveTo(head.x - headRadiusX * 0.72, head.y - headRadiusY * 0.65, head.x - headRadiusX * 1.02, head.y - 4);
      ctx.closePath();
      ctx.fillStyle = '#262220';
      ctx.fill();

      // Natural blinking + expression cues for emotion signs
      const blinkCycle = (now % 4200) / 4200;
      const eyeScaleY = blinkCycle > 0.96 ? 0.15 : 1.0;
      const upperWord = (word || '').toUpperCase();
      const isAngry = upperWord === 'ANGRY';
      const isSad = upperWord === 'SAD' || upperWord === 'SORRY';
      const isSurprised = upperWord === 'SHOCKED' || upperWord === 'SCARED';
      const isHappy = upperWord === 'HAPPY' || upperWord === 'HELLO' || upperWord === 'NICE' || upperWord === 'FRIEND';

      // Eyes
      const eyeY = head.y - 4;
      const eyeOffsetX = headRadiusX * 0.39;
      for (const dir of [-1, 1]) {
        const ex = head.x + dir * eyeOffsetX;
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath();
        ctx.ellipse(ex, eyeY, 5.8, (isSurprised ? 6.2 : 4.4) * eyeScaleY, 0, 0, Math.PI * 2);
        ctx.fill();

        if (eyeScaleY > 0.3) {
          ctx.fillStyle = '#2B211E';
          ctx.beginPath();
          ctx.arc(ex, eyeY, 3.0, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = '#FFFFFF';
          ctx.beginPath();
          ctx.arc(ex - 0.9, eyeY - 0.9, 1.0, 0, Math.PI * 2);
          ctx.fill();
        }

        // Eyebrow
        ctx.beginPath();
        const browY = eyeY - (isSurprised ? 11 : 8);
        const innerLift = isSad ? -3 : isAngry ? 3 : 0;
        const outerLift = isAngry ? -2 : 0;
        ctx.moveTo(ex - dir * 6, browY + innerLift);
        ctx.quadraticCurveTo(ex, browY - 2.5, ex + dir * 7, browY + outerLift);
        ctx.strokeStyle = '#262220';
        ctx.lineWidth = 2.2;
        ctx.lineCap = 'round';
        ctx.stroke();
      }

      // Subtle nose
      ctx.beginPath();
      ctx.moveTo(head.x, eyeY + 3);
      ctx.lineTo(head.x - 2, head.y + 9);
      ctx.lineTo(head.x + 2, head.y + 10);
      ctx.strokeStyle = 'rgba(165, 110, 80, 0.45)';
      ctx.lineWidth = 1.4;
      ctx.stroke();

      // Mouth
      const mouthY = head.y + headRadiusY * 0.50;
      ctx.beginPath();
      if (isSurprised) {
        ctx.ellipse(head.x, mouthY, 5.5, 6.5, 0, 0, Math.PI * 2);
        ctx.fillStyle = '#8F423B';
        ctx.fill();
      } else {
        const smileCurve = isHappy ? 6 : isSad || isAngry ? -4 : 2.5;
        ctx.moveTo(head.x - 9, mouthY);
        ctx.quadraticCurveTo(head.x, mouthY + smileCurve, head.x + 9, mouthY);
        ctx.strokeStyle = '#9D534B';
        ctx.lineWidth = 2.2;
        ctx.lineCap = 'round';
        ctx.stroke();
      }

      // 4. Arms + Articulated Hands (sorted so closer arm renders cleanly on top if crossed)
      const arms = [
        { side: 'right' as const, sh: rs, el: re, wr: rw, hand: st.currentRh, depth: (rw.z + re.z) * 0.5 },
        { side: 'left' as const, sh: ls, el: le, wr: lw, hand: st.currentLh, depth: (lw.z + le.z) * 0.5 },
      ].sort((a, b) => b.depth - a.depth);

      for (const arm of arms) {
        // Soft shoulder joint cap + sleeve down past elbow, forearm overlapping smoothly
        drawRoundedLimb(ctx, arm.sh.x, arm.sh.y + 4, arm.el.x, arm.el.y, 28, 22, shirtFill);
        drawRoundedLimb(ctx, arm.el.x, arm.el.y, arm.wr.x, arm.wr.y, 19, 13, skinBase);
        // Subtle sleeve cuff highlight at elbow
        ctx.fillStyle = shirtLight;
        ctx.beginPath();
        ctx.arc(arm.el.x, arm.el.y, 10.5, 0, Math.PI * 2);
        ctx.fill();
        // Articulated 21-joint hand
        drawArticulatedHand(ctx, arm.wr.x, arm.wr.y, arm.hand, shoulderPx, skinBase, skinShade);
      }

      // Top overlay status badge matching SignX glass pills
      if (word) {
        ctx.fillStyle = 'rgba(28, 25, 23, 0.84)';
        const labelText = word;
        ctx.font = '700 13px system-ui, -apple-system, sans-serif';
        const tw = ctx.measureText(labelText).width;
        const pillW = tw + 28;
        const pillX = 14;
        const pillY = 14;
        ctx.beginPath();
        ctx.roundRect(pillX, pillY, pillW, 28, 14);
        ctx.fill();
        ctx.fillStyle = '#34D399';
        ctx.beginPath();
        ctx.arc(pillX + 12, pillY + 14, 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(labelText, pillX + 21, pillY + 18.5);
      }

      if (currentBadge) {
        ctx.font = '600 11px system-ui, -apple-system, sans-serif';
        const sw = ctx.measureText(currentBadge).width + 20;
        const bx = cssW - sw - 14;
        const by = 14;
        ctx.fillStyle = 'rgba(255, 255, 255, 0.88)';
        ctx.beginPath();
        ctx.roundRect(bx, by, sw, 24, 12);
        ctx.fill();
        ctx.strokeStyle = 'rgba(229, 221, 208, 0.9)';
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.fillStyle = '#57534E';
        ctx.fillText(currentBadge, bx + 10, by + 16);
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
