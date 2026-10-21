import React, { useRef, useState } from 'react';
import { 
  ChevronLeft, Play, Pause, RotateCcw, Volume2, VolumeX, 
  Sparkles, CheckCircle2, Video, ArrowRight, BookOpen, Clock, 
  Hand, Award, Flame, ExternalLink 
} from 'lucide-react';
import { useNavigate, Link } from 'react-router-dom';

interface GestureTimestamp {
  sign: string;
  label: string;
  timestamp: number; // in seconds
  endTimestamp: number;
  description: string;
  tip: string;
  hands: 'One Hand' | 'Two Hands';
}

const VIDEO_1_GESTURES: GestureTimestamp[] = [
  {
    sign: 'HELLO',
    label: 'Hello (Namaste / Greeting)',
    timestamp: 0.8,
    endTimestamp: 3.8,
    description: 'Open right palm upright beside face waving politely from left to right.',
    tip: 'Keep fingers extended and palm facing forward toward the camera.',
    hands: 'One Hand',
  },
  {
    sign: 'THANK YOU',
    label: 'Thank You (Gratitude)',
    timestamp: 5.5,
    endTimestamp: 11.2,
    description: 'Flat open hand touches near lips/chin then extends forward toward listener.',
    tip: 'Ensure fingertips touch chin gently before smooth forward movement.',
    hands: 'One Hand',
  },
  {
    sign: 'NICE',
    label: 'Nice (Pleasant)',
    timestamp: 11.8,
    endTimestamp: 14.5,
    description: 'Right open palm slides smoothly across left open horizontal palm.',
    tip: 'Keep base hand stable and slide dominant hand across smoothly.',
    hands: 'Two Hands',
  },
  {
    sign: 'MEET',
    label: 'Meet (To Meet Someone)',
    timestamp: 15.0,
    endTimestamp: 18.2,
    description: 'Both index fingers point upward with other fingers curled, coming together in center.',
    tip: 'Form upright pillars with both index fingers and bring them together.',
    hands: 'Two Hands',
  },
  {
    sign: 'I AM',
    label: 'I Am (Self Reference)',
    timestamp: 19.0,
    endTimestamp: 20.8,
    description: 'Dominant index finger gently points toward the center of your chest.',
    tip: 'Maintain clear index finger extension pointing toward torso.',
    hands: 'One Hand',
  },
  {
    sign: 'LEARNING',
    label: 'Learning (Acquiring Knowledge)',
    timestamp: 21.5,
    endTimestamp: 25.5,
    description: 'Fingertips grasp upward from flat left palm and lift toward forehead.',
    tip: 'Represents picking up knowledge and putting it into the mind.',
    hands: 'Two Hands',
  },
  {
    sign: 'SIGN',
    label: 'Sign (Sign Language / Signing)',
    timestamp: 25.8,
    endTimestamp: 27.5,
    description: 'Both hands cycle in alternate inward circles in front of the chest.',
    tip: 'Keep both hands visible to camera with steady circular motion.',
    hands: 'Two Hands',
  },
  {
    sign: 'LANGUAGE',
    label: 'Language (Communication)',
    timestamp: 28.0,
    endTimestamp: 32.5,
    description: 'Both hands form symmetrical signs moving horizontally outward with a ripple.',
    tip: 'Start hands close in center and trace outward ripples to both sides.',
    hands: 'Two Hands',
  },
];

const VIDEO_2_GESTURES: GestureTimestamp[] = [
  {
    sign: 'A',
    label: 'Letter A',
    timestamp: 8.5,
    endTimestamp: 9.8,
    description: 'Closed fist with upright thumb resting against the side of the index finger.',
    tip: 'Thumb rests alongside the curled index finger, not across.',
    hands: 'One Hand',
  },
  {
    sign: 'APPLE',
    label: 'Apple (Fruit)',
    timestamp: 13.5,
    endTimestamp: 17.2,
    description: 'Knuckle of bent index finger twists against cheek like dimple.',
    tip: 'Twist the knuckle on your cheek twice with light pressure.',
    hands: 'One Hand',
  },
  {
    sign: 'B',
    label: 'Letter B',
    timestamp: 18.0,
    endTimestamp: 21.0,
    description: 'Four fingers upright and touching together, thumb tucked across palm.',
    tip: 'Keep four fingers straight and held firmly together.',
    hands: 'One Hand',
  },
  {
    sign: 'BALL',
    label: 'Ball (Sphere / Toy)',
    timestamp: 22.0,
    endTimestamp: 25.5,
    description: 'Both cupped hands outline the curvature of a round ball.',
    tip: 'Fingertips curve toward each other shaping a spherical volume.',
    hands: 'Two Hands',
  },
  {
    sign: 'C',
    label: 'Letter C',
    timestamp: 26.5,
    endTimestamp: 32.5,
    description: 'Hand forms a curved C-shape with curved thumb and fingers.',
    tip: 'Turn hand slightly so camera clearly captures the open arc of the C.',
    hands: 'One Hand',
  },
  {
    sign: 'D',
    label: 'Letter D',
    timestamp: 33.5,
    endTimestamp: 37.5,
    description: 'Index finger straight up, while thumb touches middle and ring tips forming a circle.',
    tip: 'Index points straight up while thumb and middle finger touch at tips.',
    hands: 'One Hand',
  },
  {
    sign: 'YOU',
    label: 'You (Second Person)',
    timestamp: 43.0,
    endTimestamp: 45.0,
    description: 'Index finger pointing directly forward at the person you are communicating with.',
    tip: 'Clear direct point toward the webcam lens.',
    hands: 'One Hand',
  },
  {
    sign: 'BEAUTIFUL',
    label: 'Beautiful (You are beautiful)',
    timestamp: 45.5,
    endTimestamp: 48.8,
    description: 'Five fingers open and sweep gracefully in front of face, closing gently.',
    tip: 'Fluid circular sweep framing the face expressing beauty.',
    hands: 'One Hand',
  },
];

export default function LearnFromHere() {
  const navigate = useNavigate();

  // Video 1 state
  const video1Ref = useRef<HTMLVideoElement>(null);
  const [isPlaying1, setIsPlaying1] = useState(false);
  const [isMuted1, setIsMuted1] = useState(true);
  const [activeSign1, setActiveSign1] = useState<string>('HELLO');

  // Video 2 state
  const video2Ref = useRef<HTMLVideoElement>(null);
  const [isPlaying2, setIsPlaying2] = useState(false);
  const [isMuted2, setIsMuted2] = useState(true);
  const [activeSign2, setActiveSign2] = useState<string>('A');

  const seekVideo = (
    videoRef: React.RefObject<HTMLVideoElement>, 
    seconds: number, 
    signName: string, 
    setSign: (s: string) => void,
    setPlaying: (p: boolean) => void
  ) => {
    if (videoRef.current) {
      videoRef.current.currentTime = seconds;
      videoRef.current.play().then(() => {
        setPlaying(true);
      }).catch(() => {});
      setSign(signName);
    }
  };

  const togglePlay = (
    videoRef: React.RefObject<HTMLVideoElement>,
    isPlaying: boolean,
    setPlaying: (p: boolean) => void
  ) => {
    if (videoRef.current) {
      if (isPlaying) {
        videoRef.current.pause();
        setPlaying(false);
      } else {
        videoRef.current.play().then(() => setPlaying(true)).catch(() => {});
      }
    }
  };

  const toggleMute = (
    videoRef: React.RefObject<HTMLVideoElement>,
    isMuted: boolean,
    setMuted: (m: boolean) => void
  ) => {
    if (videoRef.current) {
      videoRef.current.muted = !isMuted;
      setMuted(!isMuted);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-charcoal-900 font-sans pb-16 selection:bg-coral-200">
      
      {/* Top Header */}
      <header className="sticky top-0 z-40 bg-[#FAF7F2]/90 backdrop-blur-md border-b border-cream-300 px-4 py-3 sm:px-6">
        <div className="max-w-5xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/translator')}
              aria-label="Back to dashboard"
              className="w-10 h-10 rounded-2xl bg-white border border-cream-300 flex items-center justify-center text-charcoal-700 hover:text-coral-500 hover:border-coral-300 transition-all shadow-sm active:scale-95"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-lg sm:text-xl font-extrabold text-charcoal-900 font-display flex items-center gap-2">
                Learn From Here
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-coral-100 text-coral-600 border border-coral-200">
                  AI Training Videos
                </span>
              </h1>
              <p className="text-xs text-charcoal-500 hidden sm:block">
                Exact ground-truth video guides used to train the SignX AI recognition model
              </p>
            </div>
          </div>

          <Link
            to="/translator"
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-coral-500 hover:bg-coral-600 text-white font-bold text-xs shadow-btn transition-all"
          >
            <span>Practice Live</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-5xl mx-auto px-4 sm:px-6 pt-6 space-y-8">
        
        {/* Intro Banner */}
        <div className="p-5 sm:p-6 rounded-3xl bg-gradient-to-r from-coral-50 via-cream-100 to-forest-50 border border-coral-200 shadow-sm relative overflow-hidden">
          <div className="max-w-2xl space-y-2 relative z-10">
            <div className="flex items-center gap-2 text-coral-600 text-xs font-bold uppercase tracking-wider font-display">
              <Sparkles className="w-4 h-4 text-coral-500" />
              Official Model Dataset Reference
            </div>
            <h2 className="text-xl sm:text-2xl font-black text-charcoal-900 font-display leading-tight">
              Learn the Exact Signs Recognized by SignX AI
            </h2>
            <p className="text-xs sm:text-sm text-charcoal-600 leading-relaxed">
              These two videos are the precise training source for our 16-gesture Indian Sign Language classifier. 
              Click any sign button below to jump directly to that exact second in the video, observe the palm orientation, and mirror the motion in front of your camera.
            </p>
          </div>
          <div className="absolute -right-6 -bottom-8 opacity-10 pointer-events-none text-charcoal-900">
            <Video className="w-48 h-48" />
          </div>
        </div>

        {/* Video 1 Section: Conversational Signs */}
        <section className="bg-white rounded-3xl border border-cream-300 p-5 sm:p-7 shadow-card space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-cream-200">
            <div>
              <div className="flex items-center gap-2">
                <span className="w-7 h-7 rounded-lg bg-coral-500 text-white font-bold text-xs flex items-center justify-center font-display shadow-sm">
                  1
                </span>
                <h3 className="text-lg sm:text-xl font-extrabold text-charcoal-900 font-display">
                  Conversational Indian Sign Language (8 Core Signs)
                </h3>
              </div>
              <p className="text-xs text-charcoal-500 mt-1">
                Essential greeting, introduction, and everyday conversational gestures.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-cream-100 text-charcoal-700 border border-cream-300 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-coral-500" /> 36 Seconds Duration
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Video Player Column */}
            <div className="lg:col-span-6 flex flex-col items-center">
              <div className="relative w-full max-w-sm rounded-2xl overflow-hidden bg-charcoal-950 border border-cream-300 shadow-md aspect-[9/16] sm:aspect-[3/4] flex items-center justify-center">
                <video
                  ref={video1Ref}
                  src="/videos/conversational_isl_guide.mp4"
                  playsInline
                  muted={isMuted1}
                  onPlay={() => setIsPlaying1(true)}
                  onPause={() => setIsPlaying1(false)}
                  className="w-full h-full object-contain"
                />

                {/* Video Overlay Controls */}
                <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between px-3 py-2 rounded-xl bg-charcoal-900/80 backdrop-blur-md border border-white/10 text-white">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => togglePlay(video1Ref, isPlaying1, setIsPlaying1)}
                      className="w-8 h-8 rounded-lg bg-coral-500 hover:bg-coral-600 flex items-center justify-center transition-all shadow-sm"
                      title={isPlaying1 ? 'Pause' : 'Play'}
                    >
                      {isPlaying1 ? <Pause className="w-4 h-4 fill-white" /> : <Play className="w-4 h-4 fill-white ml-0.5" />}
                    </button>
                    <button
                      onClick={() => {
                        if (video1Ref.current) {
                          video1Ref.current.currentTime = 0;
                          video1Ref.current.play();
                          setIsPlaying1(true);
                        }
                      }}
                      className="w-8 h-8 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
                      title="Replay from start"
                    >
                      <RotateCcw className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="text-xs font-mono font-bold text-coral-300 tracking-wider">
                    {activeSign1 ? `CURRENT: ${activeSign1}` : 'ISL CONVERSATION'}
                  </div>

                  <button
                    onClick={() => toggleMute(video1Ref, isMuted1, setIsMuted1)}
                    className="w-8 h-8 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
                    title={isMuted1 ? 'Unmute' : 'Mute'}
                  >
                    {isMuted1 ? <VolumeX className="w-4 h-4 text-white/70" /> : <Volume2 className="w-4 h-4 text-coral-400" />}
                  </button>
                </div>
              </div>
              <p className="text-[11px] text-charcoal-400 mt-2 text-center">
                Tap any gesture chip to seek video to that exact sign
              </p>
            </div>

            {/* Gesture Timestamps & Tips Column */}
            <div className="lg:col-span-6 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-charcoal-600 font-display">
                  Interactive Timestamps
                </span>
                <span className="text-xs text-charcoal-400">8 Gestures</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {VIDEO_1_GESTURES.map((item) => {
                  const isSelected = activeSign1 === item.sign;
                  return (
                    <button
                      key={item.sign}
                      onClick={() => seekVideo(video1Ref, item.timestamp, item.sign, setActiveSign1, setIsPlaying1)}
                      className={`p-3 rounded-2xl border text-left transition-all flex flex-col justify-between group ${
                        isSelected
                          ? 'bg-coral-50 border-coral-400 shadow-sm ring-1 ring-coral-300'
                          : 'bg-cream-50/60 border-cream-300 hover:bg-white hover:border-coral-200'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className={`text-xs font-black font-display tracking-wide ${isSelected ? 'text-coral-600' : 'text-charcoal-900 group-hover:text-coral-600'}`}>
                          {item.sign}
                        </span>
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-mono font-bold bg-white border border-cream-300 text-charcoal-600">
                          {Math.floor(item.timestamp / 60)}:{Math.floor(item.timestamp % 60).toString().padStart(2, '0')}
                        </span>
                      </div>
                      <p className="text-[11px] text-charcoal-500 line-clamp-2 leading-tight">
                        {item.description}
                      </p>
                      <div className="mt-2 flex items-center justify-between text-[10px] font-semibold text-charcoal-400">
                        <span>{item.hands}</span>
                        <span className="text-coral-500 opacity-0 group-hover:opacity-100 transition-opacity font-bold">
                          Jump to sign →
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Active Sign Deep Dive Tip */}
              {activeSign1 && (() => {
                const cur = VIDEO_1_GESTURES.find(g => g.sign === activeSign1);
                if (!cur) return null;
                return (
                  <div className="p-3.5 rounded-2xl bg-forest-50 border border-forest-200 text-xs space-y-1 mt-4">
                    <div className="flex items-center gap-1.5 font-bold text-forest-800">
                      <Hand className="w-3.5 h-3.5 text-forest-600" />
                      Pro Tip for "{cur.sign}":
                    </div>
                    <p className="text-forest-700 text-[11px] leading-relaxed">
                      {cur.tip} Keep your hand inside the frame and hold still for 0.5s so the AI detector recognizes it with high confidence!
                    </p>
                  </div>
                );
              })()}
            </div>
          </div>
        </section>

        {/* Video 2 Section: Alphabets & Vocabulary */}
        <section className="bg-white rounded-3xl border border-cream-300 p-5 sm:p-7 shadow-card space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-cream-200">
            <div>
              <div className="flex items-center gap-2">
                <span className="w-7 h-7 rounded-lg bg-forest-700 text-white font-bold text-xs flex items-center justify-center font-display shadow-sm">
                  2
                </span>
                <h3 className="text-lg sm:text-xl font-extrabold text-charcoal-900 font-display">
                  ISL Alphabets & Everyday Vocabulary (8 Signs)
                </h3>
              </div>
              <p className="text-xs text-charcoal-500 mt-1">
                Foundation alphabet letters and expressive word gestures trained in the model.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-cream-100 text-charcoal-700 border border-cream-300 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-forest-600" /> 49 Seconds Duration
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Video Player Column */}
            <div className="lg:col-span-6 flex flex-col items-center">
              <div className="relative w-full max-w-sm rounded-2xl overflow-hidden bg-charcoal-950 border border-cream-300 shadow-md aspect-[9/16] sm:aspect-[3/4] flex items-center justify-center">
                <video
                  ref={video2Ref}
                  src="/videos/alphabets_vocabulary_guide.mp4"
                  playsInline
                  muted={isMuted2}
                  onPlay={() => setIsPlaying2(true)}
                  onPause={() => setIsPlaying2(false)}
                  className="w-full h-full object-contain"
                />

                {/* Video Overlay Controls */}
                <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between px-3 py-2 rounded-xl bg-charcoal-900/80 backdrop-blur-md border border-white/10 text-white">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => togglePlay(video2Ref, isPlaying2, setIsPlaying2)}
                      className="w-8 h-8 rounded-lg bg-forest-600 hover:bg-forest-700 flex items-center justify-center transition-all shadow-sm"
                      title={isPlaying2 ? 'Pause' : 'Play'}
                    >
                      {isPlaying2 ? <Pause className="w-4 h-4 fill-white" /> : <Play className="w-4 h-4 fill-white ml-0.5" />}
                    </button>
                    <button
                      onClick={() => {
                        if (video2Ref.current) {
                          video2Ref.current.currentTime = 0;
                          video2Ref.current.play();
                          setIsPlaying2(true);
                        }
                      }}
                      className="w-8 h-8 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
                      title="Replay from start"
                    >
                      <RotateCcw className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="text-xs font-mono font-bold text-emerald-300 tracking-wider">
                    {activeSign2 ? `CURRENT: ${activeSign2}` : 'ALPHABETS & WORDS'}
                  </div>

                  <button
                    onClick={() => toggleMute(video2Ref, isMuted2, setIsMuted2)}
                    className="w-8 h-8 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
                    title={isMuted2 ? 'Unmute' : 'Mute'}
                  >
                    {isMuted2 ? <VolumeX className="w-4 h-4 text-white/70" /> : <Volume2 className="w-4 h-4 text-emerald-400" />}
                  </button>
                </div>
              </div>
              <p className="text-[11px] text-charcoal-400 mt-2 text-center">
                Tap any gesture chip to seek video to that exact sign
              </p>
            </div>

            {/* Gesture Timestamps & Tips Column */}
            <div className="lg:col-span-6 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-charcoal-600 font-display">
                  Interactive Timestamps
                </span>
                <span className="text-xs text-charcoal-400">8 Gestures</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {VIDEO_2_GESTURES.map((item) => {
                  const isSelected = activeSign2 === item.sign;
                  return (
                    <button
                      key={item.sign}
                      onClick={() => seekVideo(video2Ref, item.timestamp, item.sign, setActiveSign2, setIsPlaying2)}
                      className={`p-3 rounded-2xl border text-left transition-all flex flex-col justify-between group ${
                        isSelected
                          ? 'bg-forest-50 border-forest-400 shadow-sm ring-1 ring-forest-300'
                          : 'bg-cream-50/60 border-cream-300 hover:bg-white hover:border-forest-200'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className={`text-xs font-black font-display tracking-wide ${isSelected ? 'text-forest-800' : 'text-charcoal-900 group-hover:text-forest-700'}`}>
                          {item.sign}
                        </span>
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-mono font-bold bg-white border border-cream-300 text-charcoal-600">
                          {Math.floor(item.timestamp / 60)}:{Math.floor(item.timestamp % 60).toString().padStart(2, '0')}
                        </span>
                      </div>
                      <p className="text-[11px] text-charcoal-500 line-clamp-2 leading-tight">
                        {item.description}
                      </p>
                      <div className="mt-2 flex items-center justify-between text-[10px] font-semibold text-charcoal-400">
                        <span>{item.hands}</span>
                        <span className="text-forest-700 opacity-0 group-hover:opacity-100 transition-opacity font-bold">
                          Jump to sign →
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Active Sign Deep Dive Tip */}
              {activeSign2 && (() => {
                const cur = VIDEO_2_GESTURES.find(g => g.sign === activeSign2);
                if (!cur) return null;
                return (
                  <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs space-y-1 mt-4">
                    <div className="flex items-center gap-1.5 font-bold text-amber-900">
                      <Award className="w-3.5 h-3.5 text-amber-700" />
                      Pro Tip for "{cur.sign}":
                    </div>
                    <p className="text-amber-800 text-[11px] leading-relaxed">
                      {cur.tip} Ensure good lighting on the hand so MediaPipe can detect all 21 joint landmarks accurately.
                    </p>
                  </div>
                );
              })()}
            </div>
          </div>
        </section>

        {/* Practice Call to Action Card */}
        <div className="p-6 rounded-3xl bg-charcoal-900 text-white shadow-xl flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="space-y-1 text-center sm:text-left">
            <h3 className="text-lg font-extrabold font-display text-white">
              Ready to test what you learned?
            </h3>
            <p className="text-xs text-cream-200">
              Turn on your camera and practice these 16 signs with instant real-time AI feedback!
            </p>
          </div>
          <Link
            to="/translator"
            className="px-6 py-3 rounded-2xl bg-gradient-to-r from-coral-500 to-coral-600 hover:from-coral-600 hover:to-coral-700 text-white font-bold text-sm shadow-btn transition-all flex items-center gap-2 hover:scale-105 active:scale-95 shrink-0"
          >
            <span>Open Camera Translator</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>

      </main>
    </div>
  );
}
