import React, { useRef, useState, useEffect } from 'react';
import { 
  Camera, CameraOff, Volume1, Volume2, Image as ImageIcon, 
  RotateCw, RefreshCw, MessageSquare, AlertCircle, Sparkles, Check, Info,
  Copy, Trash2, Undo2, Globe
} from 'lucide-react';
import { useCamera } from '../hooks/useCamera';
import { useApp, SupportedLanguage } from '../context/AppContext';
import { useMediaPipeHands } from '../hooks/useMediaPipeHands';
import SignXHeader from '../components/SignXHeader';
import HamburgerMenu from '../components/HamburgerMenu';
import SignXAssistantDrawer from '../components/SignXAssistantDrawer';
import TranslationOutputCard from '../components/TranslationOutputCard';
import { historyService } from '../services/historyService';
import { ttsService, synthesizeSentence } from '../services/ttsService';

export default function Translator() {
  const { isCameraActive, startCamera, stopCamera, switchCamera, videoRef, availableCameras, activeCameraId, error: cameraError, permissionState } = useCamera();
  const { t, language, setLanguage } = useApp();
  const canvasRef = useRef<HTMLCanvasElement>(null);

  // Live MediaPipe landmark extraction (Strictly vision preprocessing, no fake classification)
  const { 
    isReady: isModelReady, 
    isDetecting, 
    fps, 
    detectedSign, 
    confidence, 
    handCount,
    bufferedFrames,
    detectionPhase,
    statusText,
    isModelLoaded,
    error: visionError,
    resetSession
  } = useMediaPipeHands(videoRef, canvasRef, isCameraActive);

  // Navigation & UI States
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isAssistantOpen, setIsAssistantOpen] = useState(false);
  const [viewMode, setViewMode] = useState<'camera' | 'output'>('camera');
  
  // Real active translation text
  const [currentSign, setCurrentSign] = useState<string>('');
  const [isSpeaking, setIsSpeaking] = useState(false);

  // Continuous Sentence Building State with Hold-to-Confirm & Anti-Spam
  const [sentenceTokens, setSentenceTokens] = useState<string[]>([]);
  const [copiedSentence, setCopiedSentence] = useState(false);
  const [holdingState, setHoldingState] = useState<{ sign: string; progress: number } | null>(null);

  const candidateRef = useRef<{ sign: string; startTime: number }>({ sign: '', startTime: 0 });
  const lastCommittedRef = useRef<{ sign: string; time: number }>({ sign: '', time: 0 });

  // Auto-start camera when mounting Home screen for immediate usability
  useEffect(() => {
    startCamera();
    return () => {
      stopCamera();
    };
  }, []);

  // Update current sign and accumulate into continuous sentence with Hold-to-Confirm
  useEffect(() => {
    if (!detectedSign) {
      candidateRef.current = { sign: '', startTime: 0 };
      setHoldingState(null);
      return;
    }

    setCurrentSign(detectedSign);
    const now = Date.now();

    // Check if user is actively holding the same sign
    if (candidateRef.current.sign !== detectedSign) {
      candidateRef.current = { sign: detectedSign, startTime: now };
      setHoldingState({ sign: detectedSign, progress: 15 });
    } else {
      const holdDuration = now - candidateRef.current.startTime;
      const targetDuration = 600; // 600ms required hold duration
      const pct = Math.min(100, Math.round((holdDuration / targetDuration) * 100));
      setHoldingState({ sign: detectedSign, progress: pct });

      if (holdDuration >= targetDuration) {
        // Sign confirmed! Anti-repetition check
        const isSameAsLast = lastCommittedRef.current.sign === detectedSign;
        const cooldownPassed = now - lastCommittedRef.current.time > 3000; // 3 sec cooldown to re-add same word

        if (!isSameAsLast || cooldownPassed) {
          lastCommittedRef.current = { sign: detectedSign, time: now };

          setSentenceTokens(prev => {
            // Strict duplicate prevention: do not add consecutive identical token
            if (prev.length > 0 && prev[prev.length - 1] === detectedSign) {
              return prev;
            }
            // Strict ping-pong prevention: do not bounce between two tokens (e.g. A -> B -> A -> B)
            if (prev.length >= 2 && prev[prev.length - 2] === detectedSign && !cooldownPassed) {
              return prev;
            }
            return [...prev, detectedSign];
          });

          // Save translation to user history
          historyService.addHistoryItem({
            id: Date.now().toString(),
            signText: detectedSign,
            translatedText: detectedSign,
            language: 'en-IN',
            timestamp: new Date().toISOString(),
          });
        }
      }
    }
  }, [detectedSign, isModelLoaded]);

  // Synthesized continuous sentence across multiple words
  const synthesizedSentence = synthesizeSentence(sentenceTokens, language);

  // Get localized translation for detected sign
  const translatedSign = currentSign ? ttsService.translateSign(currentSign, language) : '';

  const handleSpeak = (textToSpeak?: string) => {
    if (isSpeaking) {
      ttsService.stop();
      setIsSpeaking(false);
      return;
    }

    const rawText = textToSpeak || currentSign || (isDetecting ? "Detecting gesture" : "Waiting for sign");
    if (!rawText) return;

    ttsService.speak(rawText, language, {
      onStart: () => setIsSpeaking(true),
      onEnd: () => setIsSpeaking(false),
      onError: () => setIsSpeaking(false)
    });
  };

  const handleClearSentence = () => {
    setSentenceTokens([]);
    candidateRef.current = { sign: '', startTime: 0 };
    lastCommittedRef.current = { sign: '', time: 0 };
    setHoldingState(null);
    resetSession();
  };

  const handleUndoWord = () => {
    setSentenceTokens(prev => prev.slice(0, -1));
  };

  const handleCopySentence = () => {
    const textToCopy = synthesizedSentence.translatedText || synthesizedSentence.englishText;
    if (!textToCopy) return;
    navigator.clipboard.writeText(textToCopy);
    setCopiedSentence(true);
    setTimeout(() => setCopiedSentence(false), 2000);
  };

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-charcoal-900 font-sans flex flex-col justify-between">
      
      {/* 1. Top Web Header matching Screens 4 & 5 */}
      <SignXHeader 
        onOpenMenu={() => setIsMenuOpen(true)} 
        
      />

      {/* 2. Main Studio Viewport (Responsive: Mobile centered, Desktop side-by-side) */}
      <main className="flex-1 w-full max-w-5xl mx-auto px-4 sm:px-6 py-6 sm:py-8 flex flex-col justify-center">
        
        {viewMode === 'camera' ? (
          /* ============================================================
             SCREEN 4: HOME / LIVE ISL DETECTION
             ============================================================ */
          <div className="w-full grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            
            {/* Left / Top: Camera Viewport with Green Reticle & Live Hands */}
            <div className="lg:col-span-7 flex flex-col items-center">
              <div className="relative aspect-[3/4] sm:aspect-[4/3] w-full max-w-lg rounded-3xl bg-charcoal-900 overflow-hidden shadow-card border-2 border-cream-300">
                
                {/* HTML5 Video Element */}
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  className={`w-full h-full object-cover transition-opacity duration-300 ${
                    isCameraActive ? 'opacity-100' : 'opacity-0'
                  }`}
                  style={{ transform: 'scaleX(-1)' }} // Mirror view for natural interaction
                />

                {/* Landmark Canvas with Green Reticle Brackets */}
                <canvas
                  ref={canvasRef}
                  className="absolute inset-0 w-full h-full object-cover pointer-events-none"
                  style={{ transform: 'scaleX(-1)' }}
                />

                {/* Camera Inactive Fallback */}
                {!isCameraActive && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-cream-200/95 text-charcoal-700 space-y-3">
                    <div className="w-16 h-16 rounded-3xl bg-white border border-cream-300 flex items-center justify-center text-coral-500 shadow-sm">
                      <CameraOff className="w-8 h-8" />
                    </div>
                    <div>
                      <h3 className="font-bold text-base sm:text-lg text-charcoal-900 font-display">{t('camera_paused')}</h3>
                      <p className="text-xs sm:text-sm text-charcoal-500 mt-1 max-w-xs">
                        Click the center button below to activate your webcam for live Indian Sign Language capture.
                      </p>
                    </div>
                    {cameraError && (
                      <p className="text-xs sm:text-sm text-coral-700 max-w-sm" role="alert">
                        {cameraError}
                      </p>
                    )}
                    <button
                      type="button"
                      onClick={() => startCamera()}
                      className="px-4 py-2 rounded-xl bg-coral-500 text-white text-sm font-semibold hover:bg-coral-600 transition-colors"
                    >
                      Try Again
                    </button>
                  </div>
                )}

                {/* Status Pill Badge matching Screen 4: "Detecting..." / t('waiting_for_sign') */}
                {isCameraActive && (
                  <div className="absolute bottom-4 inset-x-0 flex justify-center pointer-events-none">
                    <div className="px-4 py-1.5 rounded-full bg-charcoal-900/85 backdrop-blur-md text-white text-xs font-semibold flex items-center gap-2 border border-white/20 shadow-md">
                      <span className={`w-2.5 h-2.5 rounded-full ${
                        holdingState && holdingState.progress >= 100 
                          ? 'bg-emerald-400 ring-2 ring-emerald-300' 
                          : isDetecting 
                            ? 'bg-emerald-400 animate-ping' 
                            : 'bg-amber-400'
                      }`} />
                      <span>
                        {visionError
                          ? `Vision: ${visionError}`
                          : permissionState === 'denied'
                            ? 'Camera permission denied'
                            : holdingState && holdingState.progress < 100 
                              ? `Holding ${holdingState.sign} (${holdingState.progress}%)`
                              : holdingState && holdingState.progress >= 100
                                ? `✓ Added "${holdingState.sign}"`
                                : detectionPhase === 'buffering'
                                  ? `Buffering gesture (${Math.min(bufferedFrames, 5)}/5)...`
                                  : detectionPhase === 'low_confidence'
                                    ? 'Low confidence — hold sign steadily'
                                    : isDetecting 
                                      ? 'Detecting gestures...' 
                                      : t('position_hand')
                        }
                      </span>
                    </div>
                  </div>
                )}

                {/* Model Status Floating Banner */}
                {!isModelLoaded && isCameraActive && (
                  <div className="absolute top-3 inset-x-3 pointer-events-none">
                    <div className="p-3 rounded-2xl bg-white/95 backdrop-blur-md border border-amber-300 text-charcoal-800 text-xs flex items-center gap-2.5 shadow-sm">
                      <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
                      <span className="truncate">
                        MediaPipe vision active • Awaiting validated Sign X temporal bundle
                      </span>
                    </div>
                  </div>
                )}

              </div>

              {/* Camera Controls matching Screen 4: [Gallery] [Record/Stop] [Switch] */}
              <div className="w-full max-w-lg flex items-center justify-around pt-4 px-6">
                
                {/* Left: Gallery */}
                <button
                  onClick={() => alert("Upload gesture: Use real-time webcam video stream for optimal multi-frame ISL recognition.")}
                  className="flex flex-col items-center gap-1.5 text-charcoal-600 hover:text-coral-600 transition-colors"
                >
                  <div className="w-12 h-12 rounded-2xl bg-white border border-cream-300 flex items-center justify-center shadow-sm hover:border-coral-300 transition-colors">
                    <ImageIcon className="w-5 h-5" />
                  </div>
                  <span className="text-xs font-semibold">Gallery</span>
                </button>

                {/* Center: Large Record / Stop Toggle (Red/Coral circle matching Screen 4) */}
                <button
                  onClick={isCameraActive ? stopCamera : () => startCamera()}
                  aria-label={isCameraActive ? "Stop Camera" : "Start Camera"}
                  className="w-16 h-16 rounded-full bg-gradient-to-tr from-coral-500 to-coral-600 p-1.5 shadow-btn flex items-center justify-center hover:scale-105 active:scale-95 transition-all"
                >
                  <div className="w-full h-full rounded-full border-2 border-white flex items-center justify-center bg-coral-500">
                    {isCameraActive ? (
                      <div className="w-5 h-5 bg-white rounded-md shadow-sm" />
                    ) : (
                      <Camera className="w-6 h-6 text-white" />
                    )}
                  </div>
                </button>

                {/* Right: Switch Camera */}
                <button
                  onClick={() => {
                    stopCamera();
                    setTimeout(() => startCamera(), 300);
                  }}
                  className="flex flex-col items-center gap-1.5 text-charcoal-600 hover:text-coral-600 transition-colors"
                >
                  <div className="w-12 h-12 rounded-2xl bg-white border border-cream-300 flex items-center justify-center shadow-sm hover:border-coral-300 transition-colors">
                    <RotateCw className="w-5 h-5" />
                  </div>
                  <span className="text-xs font-semibold">Switch</span>
                </button>

              </div>
            </div>

            {/* Right / Bottom: Translation Card & Status Info matching Screen 4 */}
            <div className="lg:col-span-5 w-full max-w-lg mx-auto space-y-4">
              
              {/* TRANSLATE LANGUAGE SELECTOR TOOLBAR */}
              <div className="p-3.5 bg-white rounded-2xl border border-cream-300 shadow-sm flex flex-wrap items-center justify-between gap-2.5">
                <div className="flex items-center gap-2">
                  <div className="w-8 h-8 rounded-xl bg-coral-50 border border-coral-200 flex items-center justify-center text-coral-600 shadow-xs">
                    <Globe className="w-4 h-4" />
                  </div>
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-charcoal-400 font-display block leading-none">
                      Translate Into
                    </span>
                    <span className="text-xs font-black text-charcoal-900 font-display">
                      {language === 'Marathi' ? 'मराठी (Marathi)' : (language === 'Hindi' ? 'हिन्दी (Hindi)' : language)}
                    </span>
                  </div>
                </div>

                {/* Quick Selector Pills & Dropdown */}
                <div className="flex items-center gap-1.5 flex-wrap">
                  {/* Quick Marathi Button */}
                  <button
                    type="button"
                    onClick={() => setLanguage('Marathi')}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1 ${
                      language === 'Marathi'
                        ? 'bg-coral-500 text-white shadow-sm ring-2 ring-coral-200'
                        : 'bg-cream-100 hover:bg-cream-200 text-charcoal-700 border border-cream-300'
                    }`}
                  >
                    <span>मराठी</span>
                  </button>

                  {/* Quick Hindi Button */}
                  <button
                    type="button"
                    onClick={() => setLanguage('Hindi')}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                      language === 'Hindi'
                        ? 'bg-coral-500 text-white shadow-sm ring-2 ring-coral-200'
                        : 'bg-cream-100 hover:bg-cream-200 text-charcoal-700 border border-cream-300'
                    }`}
                  >
                    <span>हिन्दी</span>
                  </button>

                  {/* Quick English Button */}
                  <button
                    type="button"
                    onClick={() => setLanguage('English')}
                    className={`px-2.5 py-1.5 rounded-xl text-xs font-bold transition-all ${
                      language === 'English'
                        ? 'bg-coral-500 text-white shadow-sm ring-2 ring-coral-200'
                        : 'bg-cream-100 hover:bg-cream-200 text-charcoal-700 border border-cream-300'
                    }`}
                  >
                    <span>EN</span>
                  </button>

                  {/* Full Dropdown for all languages */}
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
                    className="text-xs font-bold text-charcoal-800 bg-cream-100 hover:bg-cream-200 border border-cream-300 rounded-xl px-2.5 py-1.5 outline-none cursor-pointer focus:ring-2 focus:ring-coral-200"
                  >
                    <option value="Marathi">मराठी (Marathi)</option>
                    <option value="Hindi">हिन्दी (Hindi)</option>
                    <option value="English">English</option>
                    <option value="Tamil">தமிழ் (Tamil)</option>
                    <option value="Telugu">తెలుగు (Telugu)</option>
                    <option value="Bengali">বাংলা (Bengali)</option>
                  </select>
                </div>
              </div>

              {/* 1. CONTINUOUS SENTENCE BUILDER CARD */}
              <div className="signx-card p-5 bg-gradient-to-br from-[#1b3d2b] to-[#122b1e] text-white shadow-card border border-forest-600/40 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse" />
                    <span className="text-xs font-bold uppercase tracking-wider text-emerald-300 font-display">
                      Continuous Sentence
                    </span>
                  </div>

                  {sentenceTokens.length > 0 && (
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={handleUndoWord}
                        title="Undo last word"
                        className="p-1 rounded-lg hover:bg-white/10 text-emerald-200 hover:text-white transition-colors"
                      >
                        <Undo2 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={handleClearSentence}
                        title="Clear full sentence"
                        className="p-1 rounded-lg hover:bg-white/10 text-emerald-200 hover:text-white transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Synthesized Whole Sentence Display */}
                <div className="min-h-[52px] flex flex-col justify-center">
                  {sentenceTokens.length > 0 ? (
                    <div>
                      <h4 className="text-xl sm:text-2xl font-black text-white tracking-tight leading-snug">
                        {language === 'English' 
                          ? synthesizedSentence.englishText 
                          : (synthesizedSentence.translatedText || synthesizedSentence.englishText)}
                      </h4>
                      {language !== 'English' && synthesizedSentence.englishText && (
                        <p className="text-xs font-medium text-emerald-200/80 mt-1">
                          Original ISL: {synthesizedSentence.englishText}
                        </p>
                      )}
                    </div>
                  ) : (
                    <p className="text-xs text-emerald-200/70 italic">
                      {language === 'Marathi'
                        ? 'पूर्ण वाक्य बनवण्यासाठी एकामागून एक संकेत दाखवा (उदा. "मी" → "सांकेतिक" → "भाषा" → "शिकत आहे")...'
                        : 'Sign in sequence to combine words into whole sentences (e.g. "I am" → "Learning" → "Sign" → "Language")...'}
                    </p>
                  )}
                </div>

                {/* Sequential Word Chips Tag Ribbon */}
                {sentenceTokens.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-forest-700/50">
                    {sentenceTokens.map((token, idx) => (
                      <span
                        key={idx}
                        className="px-2.5 py-1 rounded-lg text-xs font-bold bg-white/10 text-emerald-100 border border-white/15 shadow-sm flex items-center gap-1"
                      >
                        <span>{token}</span>
                        {language !== 'English' && (
                          <span className="text-[11px] font-semibold text-emerald-300">
                            ({ttsService.translateSign(token, language)})
                          </span>
                        )}
                        {idx < sentenceTokens.length - 1 && (
                          <span className="text-emerald-400 font-normal">→</span>
                        )}
                      </span>
                    ))}
                  </div>
                )}

                {/* Footer Controls for the Combined Sentence */}
                {sentenceTokens.length > 0 && (
                  <div className="pt-2 flex items-center justify-between text-xs border-t border-forest-700/50">
                    <span className="text-emerald-200/70 text-[11px]">
                      {sentenceTokens.length} {sentenceTokens.length === 1 ? 'word' : 'words'} chained
                    </span>

                    <div className="flex items-center gap-2">
                      <button
                        onClick={handleCopySentence}
                        className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-semibold flex items-center gap-1.5 transition-colors text-xs active:scale-95"
                      >
                        {copiedSentence ? <Check className="w-3.5 h-3.5 text-emerald-300" /> : <Copy className="w-3.5 h-3.5" />}
                        <span>{copiedSentence ? 'Copied!' : 'Copy'}</span>
                      </button>

                      <button
                        onClick={() => handleSpeak(synthesizedSentence.translatedText || synthesizedSentence.englishText)}
                        className="px-3 py-1.5 rounded-xl bg-coral-500 hover:bg-coral-600 text-white font-semibold flex items-center gap-1.5 transition-colors text-xs shadow-sm active:scale-95"
                      >
                        <Volume2 className="w-3.5 h-3.5" />
                        <span>{language === 'Marathi' ? 'मराठीत बोला' : 'Speak Sentence'}</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Detected Sign Output Card matching Screen 4 */}
              <div className="signx-card p-6 bg-white shadow-card space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-bold text-coral-600 uppercase tracking-wider font-display">
                    <span className="w-2.5 h-2.5 rounded-full bg-coral-500" />
                    <span>{isModelLoaded ? "Detected Sign" : "Vision Status"}</span>
                  </div>

                  {/* Compact In-Card Translate Dropdown */}
                  <div className="flex items-center gap-2">
                    <div className="flex items-center gap-1 bg-cream-100 rounded-lg px-2 py-0.5 border border-cream-300">
                      <Globe className="w-3 h-3 text-coral-500" />
                      <select
                        value={language}
                        onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
                        className="text-[11px] font-bold text-charcoal-700 bg-transparent outline-none cursor-pointer"
                        title="Change translation language"
                      >
                        <option value="Marathi">मराठी</option>
                        <option value="Hindi">हिन्दी</option>
                        <option value="English">English</option>
                        <option value="Tamil">தமிழ்</option>
                        <option value="Telugu">తెలుగు</option>
                        <option value="Bengali">বাংলা</option>
                      </select>
                    </div>

                    {currentSign && (
                      <button
                        onClick={() => setViewMode('output')}
                        className="text-xs font-bold text-coral-600 hover:text-coral-700 underline"
                      >
                        Details →
                      </button>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-between gap-4">
                  <div>
                    <h3 className="text-2xl sm:text-3xl font-extrabold text-charcoal-900 tracking-tight font-display flex items-baseline gap-2 flex-wrap">
                      <span>
                        {isModelLoaded 
                          ? (currentSign || (isDetecting ? t('detecting') : (language === 'Marathi' ? 'संकेताची प्रतीक्षा करत आहे...' : t('waiting_for_sign'))))
                          : (isDetecting ? "Hand Tracked (MediaPipe)" : t('position_hand'))}
                      </span>
                      {currentSign && translatedSign && (
                        <span className="text-lg sm:text-xl font-bold text-coral-600 bg-coral-50 px-2.5 py-0.5 rounded-lg border border-coral-200">
                          {translatedSign}
                        </span>
                      )}
                    </h3>
                    
                    <p className="text-xs text-charcoal-500 mt-1 leading-relaxed">
                      {isModelLoaded 
                        ? (currentSign 
                            ? `${language}: "${translatedSign || currentSign}" • Click speaker to hear audio in ${language}` 
                            : (language === 'Marathi' ? 'कॅमेऱ्यासमोर हात दाखवा (Show Your Sign)' : t('show_your_sign')))
                        : (isDetecting 
                            ? "21 3D landmarks extracted • Awaiting verified model weights" 
                            : t('position_hand'))}
                    </p>
                  </div>

                  {/* Speaker Button */}
                  <button
                    onClick={() => handleSpeak(translatedSign || currentSign)}
                    aria-label="Speak translated answer"
                    title={isSpeaking ? "Click to stop speaking" : `Speak in ${language}`}
                    className={`w-12 h-12 rounded-2xl flex items-center justify-center transition-all shadow-btn active:scale-95 ${
                      isSpeaking 
                        ? 'bg-forest-700 text-white animate-pulse ring-4 ring-forest-200' 
                        : currentSign
                          ? 'bg-coral-500 hover:bg-coral-600 text-white shadow-btn'
                          : 'bg-cream-200 text-charcoal-600 hover:bg-cream-300'
                    }`}
                  >
                    {isSpeaking ? (
                      <Volume1 className="w-5 h-5 animate-bounce" />
                    ) : (
                      <Volume2 className="w-5 h-5" />
                    )}
                  </button>
                </div>
              </div>



              {/* Quick Navigation to Learn ISL */}
              <div className="p-4 rounded-2xl bg-white border border-cream-300 flex items-center justify-between shadow-sm">
                <div>
                  <h5 className="text-xs font-bold text-charcoal-900">Want to learn authentic signs?</h5>
                  <p className="text-[11px] text-charcoal-500">Explore official ISLRTC dictionary entries</p>
                </div>
                <button
                  onClick={() => window.location.href = '/learn'}
                  className="py-2 px-3.5 rounded-xl bg-forest-700 text-white text-xs font-bold shadow-btn-forest hover:bg-forest-800 transition-colors"
                >
                  Learn ISL →
                </button>
              </div>

            </div>

          </div>
        ) : (
          /* ============================================================
             SCREEN 5: TRANSLATION OUTPUT
             ============================================================ */
          <TranslationOutputCard
            detectedSign={currentSign || ""}
            confidence={confidence}
            onTryAnother={() => setViewMode('camera')}
            autoSpeak={true}
          />
        )}

      </main>


      {/* Floating SignX Assistant Chatbot Button */}
      <div className="fixed bottom-6 right-6 z-30">
        <button
          onClick={() => setIsAssistantOpen(true)}
          aria-label="Open SignX Assistant"
          className="group relative flex items-center gap-2.5 px-4 py-3 rounded-full bg-gradient-to-r from-coral-500 via-coral-600 to-forest-700 text-white shadow-btn hover:shadow-xl hover:scale-105 active:scale-95 transition-all"
        >
          <div className="relative">
            <MessageSquare className="w-5 h-5" />
            <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-white animate-ping" />
          </div>
          <span className="font-bold text-xs tracking-wide font-display hidden sm:inline">
            SignX Assistant
          </span>
        </button>
      </div>

      {/* Hamburger Menu Drawer */}
      <HamburgerMenu
        isOpen={isMenuOpen}
        onClose={() => setIsMenuOpen(false)}
        onOpenAssistant={() => setIsAssistantOpen(true)}
      />

      {/* SignX Assistant Chatbot Drawer */}
      <SignXAssistantDrawer
        isOpen={isAssistantOpen}
        onClose={() => setIsAssistantOpen(false)}
      />

      {/* Footer Branding Banner */}
      <footer className="py-3 text-center border-t border-cream-200 bg-white/50 text-xs text-charcoal-500 font-medium">
        <span>Bridge • Understand • Include &nbsp;|&nbsp; </span>
        <span className="font-hand text-coral-600 text-base font-bold">Different Hands Same World ♥</span>
      </footer>

    </div>
  );
}
