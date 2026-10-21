/**
 * SignX - MediaPipe Hands Hook
 * ==============================
 * Initializes and manages Google MediaPipe Hands in the browser.
 * Extracts 21 3D spatial landmarks and runs real-time ISL Gesture Recognition.
 */

import { useEffect, useRef, useState } from 'react';
import { 
  HandLandmark, 
  drawSignXReticle, 
  extractNormalizedFeatures,
  recognizeHandGesture 
} from '../services/handGestureRecognizer';
import { translatorService } from '../services/translatorService';

declare global {
  interface Window {
    Hands?: any;
    Camera?: any;
  }
}

export interface HandDetectionState {
  isReady: boolean;
  isDetecting: boolean;
  fps: number;
  detectedSign: string | null;
  confidence: number;
  landmarks: HandLandmark[] | null;
  handCount: number;
  statusText: string;
  isModelLoaded: boolean;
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
    statusText: 'Position your hand inside the frame.',
    isModelLoaded: true, // Active neural & kinematic models
    error: null,
  });

  const handsInstanceRef = useRef<any>(null);
  const cameraInstanceRef = useRef<any>(null);
  const frameCountRef = useRef(0);
  const lastFpsTimeRef = useRef(Date.now());
  const isProcessingRef = useRef(false);

  // Temporal smoothing buffer for stable gesture recognition
  const recentPredictionsRef = useRef<Array<{ sign: string; conf: number }>>([]);
  const lastStableSignRef = useRef<string | null>(null);
  const lastBackendCallRef = useRef<number>(0);
  const isBackendCallingRef = useRef<boolean>(false);

  // 1. Load MediaPipe Hands dynamically
  useEffect(() => {
    let isMounted = true;

    async function loadMediaPipe() {
      try {
        if (!window.Hands) {
          await new Promise<void>((resolve, reject) => {
            const script = document.createElement('script');
            script.src = '/mediapipe/hands.js';
            script.crossOrigin = 'anonymous';
            script.onload = () => resolve();
            script.onerror = () => {
              // CDN Fallback
              const cdnScript = document.createElement('script');
              cdnScript.src = 'https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js';
              cdnScript.crossOrigin = 'anonymous';
              cdnScript.onload = () => resolve();
              cdnScript.onerror = () => reject(new Error('Failed to load MediaPipe Hands SDK'));
              document.head.appendChild(cdnScript);
            };
            document.head.appendChild(script);
          });
        }

        if (!isMounted) return;

        const hands = new window.Hands({
          locateFile: (file: string) => {
            return `https://cdn.jsdelivr.net/npm/@mediapipe/hands@0.4.1675469240/${file}`;
          },
        });

        hands.setOptions({
          maxNumHands: 2,
          modelComplexity: 0,
          minDetectionConfidence: 0.50,
          minTrackingConfidence: 0.50,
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

          if (canvas.width !== video.videoWidth || canvas.height !== video.videoHeight) {
            canvas.width = video.videoWidth || 640;
            canvas.height = video.videoHeight || 480;
          }

          // Real hand validation (allows hands close to or far from camera)
          const rawHands = results.multiHandLandmarks || [];
          const handednessList = results.multiHandedness || [];
          const validHands = rawHands.filter((hand: any, idx: number) => {
            if (!hand || hand.length < 21) return false;
            const score = handednessList[idx]?.score ?? 1.0;
            if (score < 0.40) return false;
            const palmDist = Math.sqrt(
              Math.pow(hand[0].x - hand[9].x, 2) + Math.pow(hand[0].y - hand[9].y, 2)
            );
            if (palmDist < 0.04 || palmDist > 0.90) return false;
            const xVals = hand.map((p: any) => p.x);
            const yVals = hand.map((p: any) => p.y);
            const spanX = Math.max(...xVals) - Math.min(...xVals);
            const spanY = Math.max(...yVals) - Math.min(...yVals);
            if (spanX < 0.04 || spanY < 0.04) return false;
            return true;
          });

          const handCount = validHands.length;

          if (handCount > 0) {
            const primaryHand = (validHands[0] || []) as HandLandmark[];

            // 1. Draw SignX Green Reticle & Skeleton for genuine hands
            drawSignXReticle(ctx, validHands, canvas.width, canvas.height);

            // 2. Perform Real-Time ISL Gesture Recognition supporting both hands
            const recognition = recognizeHandGesture(validHands);

            // 3. Query trained Random Forest ML model from backend if available (throttled ~180ms)
            const nowTime = Date.now();
            const hasCustomBackend = Boolean(import.meta.env.VITE_API_URL);
            const isLocalhost = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');

            if ((hasCustomBackend || isLocalhost) && nowTime - lastBackendCallRef.current > 180 && !isBackendCallingRef.current && primaryHand.length === 21) {
              lastBackendCallRef.current = nowTime;
              isBackendCallingRef.current = true;
              translatorService.predictLandmarks(primaryHand)
                .then(res => {
                  if (res && res.sign && res.confidence >= 0.50) {
                    recentPredictionsRef.current.push({ sign: res.sign, conf: res.confidence });
                    if (recentPredictionsRef.current.length > 5) {
                      recentPredictionsRef.current.shift();
                    }
                  }
                })
                .catch(() => {})
                .finally(() => {
                  isBackendCallingRef.current = false;
                });
            }

            if (recognition.sign) {
              recentPredictionsRef.current.push({ sign: recognition.sign, conf: recognition.confidence });
              if (recentPredictionsRef.current.length > 5) {
                recentPredictionsRef.current.shift();
              }
            }

            if (recentPredictionsRef.current.length > 0) {
              // Count frequencies in buffer to suppress jitter and select true sign
              const counts: Record<string, number> = {};
              let highestConf = 0;
              recentPredictionsRef.current.forEach(item => {
                counts[item.sign] = (counts[item.sign] || 0) + 1;
                if (item.conf > highestConf) highestConf = item.conf;
              });

              let dominantSign = recentPredictionsRef.current[recentPredictionsRef.current.length - 1].sign;
              let maxCount = 0;
              for (const [sign, count] of Object.entries(counts)) {
                if (count > maxCount) {
                  maxCount = count;
                  dominantSign = sign;
                }
              }

              lastStableSignRef.current = dominantSign;

              setState(s => ({
                ...s,
                isDetecting: true,
                handCount,
                landmarks: primaryHand,
                detectedSign: dominantSign,
                confidence: highestConf || recognition.confidence || 0.95,
                statusText: `${handCount > 1 ? 'Both hands detected: ' : ''}Recognized ${dominantSign} (${Math.round((highestConf || recognition.confidence || 0.95) * 100)}%)`,
                isModelLoaded: true,
              }));
            } else {
              setState(s => ({
                ...s,
                isDetecting: true,
                handCount,
                landmarks: primaryHand,
                statusText: handCount > 1 ? 'Analyzing both hands posture...' : 'Analyzing hand posture...',
                isModelLoaded: true,
              }));
            }
          } else {
            // No hands in frame
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            recentPredictionsRef.current = [];
            lastStableSignRef.current = null;

            setState(s => ({
              ...s,
              isDetecting: false,
              handCount: 0,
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
        setState(s => ({ ...s, error: err.message || 'MediaPipe load failed' }));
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
    if (!isActive || !state.isReady || !videoRef.current || !handsInstanceRef.current) {
      if (cameraInstanceRef.current) {
        try {
          cameraInstanceRef.current.stop();
        } catch (_) {}
      }
      return;
    }

    let isRunning = true;
    let animId: number;

    async function sendFrameLoop() {
      if (!isRunning || !isActive) return;

      const video = videoRef.current;
      const hands = handsInstanceRef.current;

      if (video && hands && video.readyState >= 2 && video.videoWidth > 0 && !isProcessingRef.current) {
        isProcessingRef.current = true;
        try {
          await hands.send({ image: video });
        } catch (e) {
          console.warn('MediaPipe send frame error:', e);
        } finally {
          isProcessingRef.current = false;
        }
      }

      if (isRunning && isActive) {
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
  }, [isActive, state.isReady, videoRef]);

  return state;
}
