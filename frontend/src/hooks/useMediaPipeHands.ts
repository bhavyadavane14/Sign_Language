/**
 * SignX - MediaPipe Hands Hook
 * ==============================
 * Initializes and manages Google MediaPipe Hands in the browser.
 * Extracts 21 3D spatial landmarks and runs real-time ISL Gesture Recognition.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { 
  HandLandmark, 
  drawSignXReticle, 
  isValidDetectedHand,
  recognizeHandGesture 
} from '../services/handGestureRecognizer';
import { translatorService } from '../services/translatorService';
import api from '../services/api';

declare global {
  interface Window {
    Hands?: any;
    Camera?: any;
  }
}

export type DetectionPhase =
  | 'initializing'
  | 'no_detection'
  | 'buffering'
  | 'low_confidence'
  | 'recognized'
  | 'error';

export interface HandDetectionState {
  isReady: boolean;
  isDetecting: boolean;
  fps: number;
  detectedSign: string | null;
  confidence: number;
  landmarks: HandLandmark[] | null;
  handCount: number;
  bufferedFrames: number;
  detectionPhase: DetectionPhase;
  statusText: string;
  isModelLoaded: boolean;
  temporalModelReady: boolean;
  error: string | null;
}

export function useMediaPipeHands(
  videoRef: React.RefObject<HTMLVideoElement | null>,
  canvasRef: React.RefObject<HTMLCanvasElement | null>,
  isActive: boolean
) {
  const [state, setState] = useState<HandDetectionState>({
    isReady: false,
    isDetecting: false,
    fps: 0,
    detectedSign: null,
    confidence: 0,
    landmarks: null,
    handCount: 0,
    bufferedFrames: 0,
    detectionPhase: 'initializing',
    statusText: 'Position your hand inside the frame.',
    isModelLoaded: true, // Updated dynamically from backend /health when available
    temporalModelReady: false,
    error: null,
  });

  const handsInstanceRef = useRef<any>(null);
  const cameraInstanceRef = useRef<any>(null);
  const frameCountRef = useRef(0);
  const lastFpsTimeRef = useRef(Date.now());
  const isProcessingRef = useRef(false);

  // Temporal smoothing & frame buffer for stable gesture recognition
  const temporalBufferRef = useRef<Array<Array<{ landmarks: HandLandmark[]; handedness?: string }>>>([]);
  const emptyStreakRef = useRef<number>(0);
  const entryConfirmStreakRef = useRef<number>(0);
  const hadActiveHandRef = useRef<boolean>(false);
  const smoothedHandsRef = useRef<HandLandmark[][]>([]);
  const recentPredictionsRef = useRef<Array<{ sign: string; conf: number }>>([]);
  const lastStableSignRef = useRef<string | null>(null);
  const lastBackendCallRef = useRef<number>(0);
  const isBackendCallingRef = useRef<boolean>(false);
  const backendReachableRef = useRef<boolean | null>(null);
  const temporalModelReadyRef = useRef<boolean>(false);
  const sessionIdRef = useRef<string>(`web_${Date.now()}`);

  const resetSession = useCallback(() => {
    temporalBufferRef.current = [];
    emptyStreakRef.current = 0;
    entryConfirmStreakRef.current = 0;
    hadActiveHandRef.current = false;
    smoothedHandsRef.current = [];
    recentPredictionsRef.current = [];
    lastStableSignRef.current = null;
    translatorService.resetSession(sessionIdRef.current);
  }, []);

  // Probe backend /health once on mount so temporal readiness & model availability are accurate
  useEffect(() => {
    let active = true;
    const hasCustomBackend = Boolean(import.meta.env.VITE_API_URL);
    const isLocalhost = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
    if (!hasCustomBackend && !isLocalhost) {
      // Static web deployments (e.g. Vercel without VITE_API_URL) use local geometric recognition directly
      backendReachableRef.current = false;
      return;
    }

    api.get('/health', { timeout: 2500 })
      .then(res => {
        if (!active || !res?.data) return;
        backendReachableRef.current = true;
        const loaded = res.data.model_status === 'loaded';
        const temporalReady = Boolean(res.data.temporal_model_ready);
        temporalModelReadyRef.current = temporalReady;
        if (!temporalReady) {
          console.warn(
            `SignX model notice: temporal_model_ready=false (${res.data.deployment_mode || 'development_legacy_fallback'}).`
          );
        }
        setState(s => ({
          ...s,
          isModelLoaded: loaded,
          temporalModelReady: temporalReady,
        }));
      })
      .catch(() => {
        if (!active) return;
        backendReachableRef.current = false;
      });
    return () => { active = false; };
  }, []);

  // 1. Load MediaPipe Hands dynamically
  useEffect(() => {
    let isMounted = true;

    async function loadMediaPipe() {
      try {
        const isCapacitor = Boolean(
          (window as any).Capacitor?.isNativePlatform?.() || 
          window.location.protocol === 'capacitor:' || 
          (window.location.protocol === 'http:' && window.location.hostname === 'localhost' && !window.location.port)
        );

        const isLocalhostHost = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';

        if (!window.Hands) {
          await new Promise<void>((resolve, reject) => {
            const script = document.createElement('script');
            script.src = (isCapacitor || isLocalhostHost)
              ? '/mediapipe/hands.js'
              : 'https://cdn.jsdelivr.net/npm/@mediapipe/hands@0.4.1675469240/hands.js';
            script.crossOrigin = 'anonymous';
            script.onload = () => resolve();
            script.onerror = () => {
              const fallbackScript = document.createElement('script');
              fallbackScript.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/hands@0.4.1675469240/hands.js';
              fallbackScript.crossOrigin = 'anonymous';
              fallbackScript.onload = () => resolve();
              fallbackScript.onerror = () => reject(new Error('Failed to load MediaPipe Hands SDK'));
              document.head.appendChild(fallbackScript);
            };
            document.head.appendChild(script);
          });
        }

        if (!isMounted) return;

        const hands = new window.Hands({
          locateFile: (file: string) => {
            if (isCapacitor || isLocalhostHost) {
              return `/mediapipe/${file}`;
            }
            return `https://cdn.jsdelivr.net/npm/@mediapipe/hands@0.4.1675469240/${file}`;
          },
        });

        hands.setOptions({
          maxNumHands: 2,
          modelComplexity: 1,
          minDetectionConfidence: 0.72,
          minTrackingConfidence: 0.68,
        });

        hands.onResults((results: any) => {
          if (!isMounted) return;

          // FPS calculation
          frameCountRef.current++;
          const now = Date.now();
          if (now - lastFpsTimeRef.current >= 1000) {
            const currentFps = frameCountRef.current;
            frameCountRef.current = 0;
            lastFpsTimeRef.current = now;
            setState(s => ({ ...s, fps: currentFps }));
          }

          const canvas = canvasRef.current;
          const video = videoRef.current;
          if (!canvas || !video) return;

          const ctx = canvas.getContext('2d');
          if (!ctx) return;

          const w = video.videoWidth || video.clientWidth || 640;
          const h = video.videoHeight || video.clientHeight || 480;
          if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w;
            canvas.height = h;
          }

          // Strict multi-stage validation: handedness confidence + anatomical geometry
          const rawHands = results.multiHandLandmarks || [];
          const rawHandedness = results.multiHandedness || [];
          const validEntries: Array<{ landmarks: HandLandmark[]; handedness?: string }> = [];
          for (let idx = 0; idx < rawHands.length; idx++) {
            const handPts = rawHands[idx] as HandLandmark[];
            const handedMeta = rawHandedness[idx];
            const score = typeof handedMeta?.score === 'number' ? handedMeta.score : undefined;
            if (isValidDetectedHand(handPts, score)) {
              validEntries.push({
                landmarks: handPts,
                handedness: handedMeta?.label || undefined,
              });
            }
          }

          // Consecutive entry confirmation prevents 1-frame clothing/background blips
          if (validEntries.length > 0) {
            entryConfirmStreakRef.current += 1;
            emptyStreakRef.current = 0;
          } else {
            entryConfirmStreakRef.current = 0;
          }

          const isConfirmedHand = validEntries.length > 0 && entryConfirmStreakRef.current >= 2;
          const handCount = isConfirmedHand ? validEntries.length : 0;

          if (handCount > 0) {
            // Temporal EMA smoothing with anti-teleport reset if tracking jumps across scene
            const prevSmoothed = smoothedHandsRef.current;
            const nextSmoothed: HandLandmark[][] = validEntries.map((entry, idx) => {
              const curr = entry.landmarks;
              const prev = prevSmoothed[idx];
              if (!prev || prev.length !== 21) {
                return curr.map(p => ({ x: p.x, y: p.y, z: p.z || 0 }));
              }
              const wristJump = Math.hypot(curr[0].x - prev[0].x, curr[0].y - prev[0].y);
              if (wristJump > 0.35) {
                return curr.map(p => ({ x: p.x, y: p.y, z: p.z || 0 }));
              }
              const alpha = 0.65;
              return curr.map((p, j) => ({
                x: alpha * p.x + (1 - alpha) * prev[j].x,
                y: alpha * p.y + (1 - alpha) * prev[j].y,
                z: alpha * (p.z || 0) + (1 - alpha) * (prev[j].z || 0),
              }));
            });
            smoothedHandsRef.current = nextSmoothed;
            hadActiveHandRef.current = true;

            const validHands = nextSmoothed;
            const primaryHand = (validHands[0] || []) as HandLandmark[];
            const handsPayload = validEntries.map((entry, idx) => ({
              landmarks: validHands[idx],
              handedness: entry.handedness,
            }));
            temporalBufferRef.current.push(handsPayload);
            if (temporalBufferRef.current.length > 30) {
              temporalBufferRef.current.shift();
            }
            const bufLen = temporalBufferRef.current.length;

            // 1. Draw SignX Green Reticle & Skeleton for genuine hands
            drawSignXReticle(ctx, validHands, canvas.width, canvas.height);

            // 2. Query backend inference adapter (sends both hands + handedness & primaryHand fallback)
            const nowTime = Date.now();
            const hasCustomBackend = Boolean(import.meta.env.VITE_API_URL);
            const isLocalhost = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
            const canUseBackend = (hasCustomBackend || isLocalhost) && backendReachableRef.current !== false;

            const applyDominantPrediction = () => {
              if (recentPredictionsRef.current.length === 0) return;
              const counts: Record<string, { count: number; confSum: number }> = {};
              recentPredictionsRef.current.forEach(item => {
                if (!counts[item.sign]) counts[item.sign] = { count: 0, confSum: 0 };
                counts[item.sign].count += 1;
                counts[item.sign].confSum += item.conf;
              });

              let dominantSign = recentPredictionsRef.current[recentPredictionsRef.current.length - 1].sign;
              let maxCount = 0;
              for (const [sign, stats] of Object.entries(counts)) {
                if (stats.count > maxCount) {
                  maxCount = stats.count;
                  dominantSign = sign;
                }
              }
              const dominantConf = counts[dominantSign]
                ? counts[dominantSign].confSum / counts[dominantSign].count
                : 0.0;

              if (maxCount < 2) {
                setState(s => ({
                  ...s,
                  isDetecting: true,
                  handCount,
                  bufferedFrames: bufLen,
                  detectionPhase: bufLen < 5 ? 'buffering' : 'low_confidence',
                  landmarks: primaryHand,
                  detectedSign: null,
                  confidence: dominantConf,
                  statusText: `${handCount > 1 ? 'Both hands detected: ' : ''}Stabilizing gesture...`,
                  isModelLoaded: true,
                }));
                return;
              }

              lastStableSignRef.current = dominantSign;

              setState(s => ({
                ...s,
                isDetecting: true,
                handCount,
                bufferedFrames: bufLen,
                detectionPhase: 'recognized',
                landmarks: primaryHand,
                detectedSign: dominantSign,
                confidence: dominantConf,
                statusText: `${handCount > 1 ? 'Both hands detected: ' : ''}Recognized ${dominantSign} (${Math.round(dominantConf * 100)}%)`,
                isModelLoaded: true,
              }));
            };

            if (canUseBackend && nowTime - lastBackendCallRef.current > 180 && !isBackendCallingRef.current && primaryHand.length === 21) {
              lastBackendCallRef.current = nowTime;
              isBackendCallingRef.current = true;
              translatorService.predictLandmarks(primaryHand, handsPayload, sessionIdRef.current)
                .then(res => {
                  if (!res) return;
                  if (res.status === 'offline') {
                    backendReachableRef.current = false;
                    return;
                  }
                  backendReachableRef.current = true;

                  if (res.status === 'model_not_loaded') {
                    recentPredictionsRef.current = [];
                    setState(s => ({
                      ...s,
                      isDetecting: true,
                      handCount,
                      bufferedFrames: bufLen,
                      detectionPhase: 'no_detection',
                      landmarks: primaryHand,
                      detectedSign: null,
                      confidence: 0,
                      isModelLoaded: false,
                      statusText: res.message || 'Model not loaded.',
                    }));
                  } else if (res.status === 'insufficient_frames') {
                    recentPredictionsRef.current = [];
                    setState(s => ({
                      ...s,
                      isDetecting: true,
                      handCount,
                      bufferedFrames: res.validFrames ?? bufLen,
                      detectionPhase: 'buffering',
                      landmarks: primaryHand,
                      detectedSign: null,
                      confidence: 0,
                      statusText: res.message || `Buffering temporal frames (${bufLen}/5)...`,
                    }));
                  } else if (res.status === 'uncertain') {
                    if (!temporalModelReadyRef.current) {
                      const geom = recognizeHandGesture(validHands);
                      if (geom.sign) {
                        recentPredictionsRef.current.push({ sign: geom.sign, conf: geom.confidence });
                        if (recentPredictionsRef.current.length > 5) {
                          recentPredictionsRef.current.shift();
                        }
                        applyDominantPrediction();
                        return;
                      }
                    }
                    recentPredictionsRef.current = [];
                    setState(s => ({
                      ...s,
                      isDetecting: true,
                      handCount,
                      bufferedFrames: res.validFrames ?? bufLen,
                      detectionPhase: 'low_confidence',
                      landmarks: primaryHand,
                      detectedSign: null,
                      confidence: res.confidence,
                      statusText: res.message || 'Low confidence gesture — hold steady.',
                    }));
                  } else if (res.detected && res.label && (temporalModelReadyRef.current ? (res.status === 'recognized' || res.confidence >= 0.55) : res.confidence >= 0.80)) {
                    // When only the unvalidated legacy RF fallback is running, avoid over-trusting noisy <0.80 RF guesses
                    // when clean geometric handshape classification disagrees.
                    const geom = !temporalModelReadyRef.current ? recognizeHandGesture(validHands) : null;
                    const chosenSign = geom?.sign || res.label;
                    const chosenConf = geom?.sign ? geom.confidence : res.confidence;
                    recentPredictionsRef.current.push({ sign: chosenSign, conf: chosenConf });
                    if (recentPredictionsRef.current.length > 5) {
                      recentPredictionsRef.current.shift();
                    }
                    applyDominantPrediction();
                  } else if (res.detected) {
                    if (!temporalModelReadyRef.current) {
                      const geom = recognizeHandGesture(validHands);
                      if (geom.sign) {
                        recentPredictionsRef.current.push({ sign: geom.sign, conf: geom.confidence });
                        if (recentPredictionsRef.current.length > 5) {
                          recentPredictionsRef.current.shift();
                        }
                        applyDominantPrediction();
                        return;
                      }
                    }
                    recentPredictionsRef.current = [];
                    setState(s => ({
                      ...s,
                      isDetecting: true,
                      handCount,
                      bufferedFrames: res.validFrames ?? bufLen,
                      detectionPhase: 'low_confidence',
                      landmarks: primaryHand,
                      detectedSign: null,
                      confidence: res.confidence,
                      statusText: res.message || 'Low confidence gesture — hold steady.',
                    }));
                  }
                })
                .catch(() => {})
                .finally(() => {
                  isBackendCallingRef.current = false;
                });
            }

            // Offline-only fallback when backend is unreachable (never mixes with validated temporal predictions)
            if (backendReachableRef.current === false) {
              const recognition = recognizeHandGesture(validHands);
              if (recognition.sign) {
                recentPredictionsRef.current.push({ sign: recognition.sign, conf: recognition.confidence });
                if (recentPredictionsRef.current.length > 5) {
                  recentPredictionsRef.current.shift();
                }
                applyDominantPrediction();
              } else {
                setState(s => ({
                  ...s,
                  isDetecting: true,
                  handCount,
                  bufferedFrames: bufLen,
                  detectionPhase: bufLen < 5 ? 'buffering' : 'low_confidence',
                  landmarks: primaryHand,
                  statusText: bufLen < 5 ? `Buffering hand frames (${bufLen}/5)...` : (handCount > 1 ? 'Analyzing both hands posture...' : 'Analyzing hand posture...'),
                  isModelLoaded: true,
                }));
              }
            } else if (recentPredictionsRef.current.length === 0) {
              setState(s => ({
                ...s,
                isDetecting: true,
                handCount,
                bufferedFrames: bufLen,
                detectionPhase: bufLen < 5 ? 'buffering' : 'low_confidence',
                landmarks: primaryHand,
                statusText: bufLen < 5 ? `Buffering hand frames (${bufLen}/5)...` : (handCount > 1 ? 'Analyzing both hands posture...' : 'Analyzing hand posture...'),
              }));
            }
          } else {
            // No confirmed hand in frame (includes rejected clothing/background detections & single-frame blips)
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            emptyStreakRef.current += 1;
            if (emptyStreakRef.current >= 5) {
              temporalBufferRef.current = [];
              smoothedHandsRef.current = [];
              if (hadActiveHandRef.current) {
                hadActiveHandRef.current = false;
                translatorService.resetSession(sessionIdRef.current);
              }
            }
            recentPredictionsRef.current = [];
            lastStableSignRef.current = null;

            setState(s => ({
              ...s,
              isDetecting: false,
              handCount: 0,
              bufferedFrames: temporalBufferRef.current.length,
              detectionPhase: 'no_detection',
              landmarks: null,
              detectedSign: null,
              confidence: 0,
              statusText: 'Waiting for sign... Position hand in frame.',
              isModelLoaded: true,
            }));
          }
        });

        handsInstanceRef.current = hands;
        setState(s => ({ ...s, isReady: true, isModelLoaded: true }));
      } catch (err: any) {
        console.error('MediaPipe initialization error:', err);
        setState(s => ({ ...s, detectionPhase: 'error', error: err.message || 'MediaPipe load failed' }));
      }
    }

    loadMediaPipe();

    return () => {
      isMounted = false;
      if (handsInstanceRef.current) {
        try {
          handsInstanceRef.current.close();
        } catch (_) {}
      }
    };
  }, [videoRef, canvasRef]);

  // 2. Stream Camera Frames to MediaPipe Hands
  useEffect(() => {
    if (!isActive) {
      temporalBufferRef.current = [];
      emptyStreakRef.current = 0;
      recentPredictionsRef.current = [];
      if (cameraInstanceRef.current) {
        try {
          cameraInstanceRef.current.stop();
        } catch (_) {}
      }
      return;
    }

    let isRunning = true;
    let animId: number;
    let offscreenCanvas: HTMLCanvasElement | null = null;
    let offscreenCtx: CanvasRenderingContext2D | null = null;

    async function sendFrameLoop() {
      if (!isRunning) return;

      const video = videoRef.current;
      const hands = handsInstanceRef.current;

      if (
        video && 
        hands && 
        !video.paused && 
        video.readyState >= 2 && 
        video.videoWidth > 0 && 
        video.videoHeight > 0 && 
        !isProcessingRef.current
      ) {
        isProcessingRef.current = true;
        try {
          const vw = video.videoWidth;
          const vh = video.videoHeight;

          if (!offscreenCanvas) {
            offscreenCanvas = document.createElement('canvas');
            offscreenCtx = offscreenCanvas.getContext('2d', { willReadFrequently: true });
          }

          if (offscreenCanvas.width !== vw || offscreenCanvas.height !== vh) {
            offscreenCanvas.width = vw;
            offscreenCanvas.height = vh;
          }

          if (offscreenCtx) {
            offscreenCtx.drawImage(video, 0, 0, vw, vh);
            await hands.send({ image: offscreenCanvas });
          } else {
            await hands.send({ image: video });
          }
        } catch (frameErr) {
          console.warn('Frame processing attempt notice:', frameErr);
          try {
            await hands.send({ image: video });
          } catch (_) {}
        } finally {
          isProcessingRef.current = false;
        }
      }

      if (isRunning) {
        animId = requestAnimationFrame(sendFrameLoop);
      }
    }

    animId = requestAnimationFrame(sendFrameLoop);

    return () => {
      isRunning = false;
      if (animId) {
        cancelAnimationFrame(animId);
      }
    };
  }, [isActive, state.isReady]);

  return {
    ...state,
    resetSession,
  };
}
