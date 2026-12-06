import React, { useEffect, useRef, useState } from 'react';
import { 
  ChevronLeft, Play, Pause, RotateCcw, Volume2, VolumeX, 
  Sparkles, Video, ArrowRight, Clock, AlertCircle,
  Award, BookOpen, Layers
} from 'lucide-react';
import { useNavigate, Link } from 'react-router-dom';
import api from '../services/api';

export interface GestureTimestamp {
  sign: string;
  label: string;
  timestamp: number; // in seconds
  endTimestamp: number;
  description: string;
  tip: string;
  hands: 'One Hand' | 'Two Hands';
}

export interface VideoGuide {
  id: string;
  number: number;
  filename: string;
  badge: string;
  title: string;
  subtitle: string;
  duration: string;
  videoSrc: string;
  legacyPublicSrc?: string;
  themeColor: 'coral' | 'forest' | 'amber' | 'blue' | 'purple';
  gestures: GestureTimestamp[];
}

function resolveApiVideoSrc(streamPath: string): string {
  const base = api.defaults.baseURL || '';
  if (!base) return streamPath;
  return `${base.replace(/\/$/, '')}${streamPath}`;
}

const EXTRA_UNVERIFIED_VIDES: VideoGuide[] = [
    { num: 5, dur: '56s' },
    { num: 6, dur: '57s' },
    { num: 7, dur: '44s' },
    { num: 8, dur: '53s' },
    { num: 9, dur: '54s' },
    { num: 10, dur: '27s' },
    { num: 11, dur: '47s' },
    { num: 12, dur: '37s' },
    { num: 13, dur: '38s' },
    { num: 14, dur: '1m 01s' },
    { num: 15, dur: '59s' },
    { num: 16, dur: '56s' },
  ].map(({ num, dur }): VideoGuide => {
    const pad = String(num).padStart(2, '0');
    const vid = `V${pad}`;
    const fname = `video_${pad}.mp4`;
    const colors: Array<'coral' | 'forest' | 'amber' | 'blue' | 'purple'> = ['coral', 'forest', 'blue', 'amber', 'purple'];
    return {
      id: vid,
      number: num,
      filename: fname,
      badge: `Guide ${num} • ${fname}`,
      title: `ISL Video ${pad} (${fname})`,
      subtitle: `Source video ${fname} by @silentsigns111 (sign labels pending human verification).`,
      duration: dur,
      videoSrc: resolveApiVideoSrc(`/api/learning/videos/${vid}/stream`),
      themeColor: colors[(num - 1) % colors.length],
      gestures: [],
    };
  });

const INITIAL_VIDEO_GUIDES: VideoGuide[] = ([
  {
    id: 'V01',
    number: 1,
    filename: 'video_01.mp4',
    badge: 'Guide 1 • Conversational',
    title: 'Conversational Indian Sign Language',
    subtitle: '8 Core everyday greeting, introduction, and conversational gestures.',
    duration: '37s',
    videoSrc: resolveApiVideoSrc('/api/learning/videos/V01/stream'),
    legacyPublicSrc: '/videos/conversational_isl_guide.mp4',
    themeColor: 'coral',
    gestures: [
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
    ]
  },
  {
    id: 'V03',
    number: 3,
    filename: 'video_03.mp4',
    badge: 'Guide 3 • Alphabets & Words',
    title: 'Alphabets A to D & Core Words',
    subtitle: 'Foundation alphabet letters and expressive word gestures.',
    duration: '49s',
    videoSrc: resolveApiVideoSrc('/api/learning/videos/V03/stream'),
    legacyPublicSrc: '/videos/alphabets_vocabulary_guide.mp4',
    themeColor: 'forest',
    gestures: [
      {
        sign: 'A',
        label: 'Letter A',
        timestamp: 8.5,
        endTimestamp: 9.8,
        description: 'Closed fist with upright thumb resting against the side of the index finger.',
        tip: 'Keep your fist facing forward with thumb firmly resting on outer side.',
        hands: 'One Hand',
      },
      {
        sign: 'APPLE',
        label: 'Apple (Fruit)',
        timestamp: 12.0,
        endTimestamp: 17.5,
        description: 'Knuckle of closed fist placed against cheek and rotated back and forth.',
        tip: 'Rotate your wrist gently against cheek mimicking tasting a crisp apple.',
        hands: 'One Hand',
      },
      {
        sign: 'B',
        label: 'Letter B',
        timestamp: 18.0,
        endTimestamp: 21.0,
        description: 'Four fingers extended upward flat together with thumb tucked across palm.',
        tip: 'Keep the 4 vertical fingers tight together without spreading.',
        hands: 'One Hand',
      },
      {
        sign: 'BALL',
        label: 'Ball (Toy / Sport)',
        timestamp: 21.5,
        endTimestamp: 27.5,
        description: 'Both hands cupped facing each other mimicking holding a round ball bouncing.',
        tip: 'Curve fingertips inward creating a spherical space between palms.',
        hands: 'Two Hands',
      },
      {
        sign: 'C',
        label: 'Letter C',
        timestamp: 28.0,
        endTimestamp: 32.0,
        description: 'Fingers curved into a half-circle resembling the letter C.',
        tip: 'Form an open arc clearly visible to camera in side profile.',
        hands: 'One Hand',
      },
      {
        sign: 'D',
        label: 'Letter D',
        timestamp: 33.0,
        endTimestamp: 37.0,
        description: 'Index finger straight up while thumb and remaining 3 fingers form a round circle.',
        tip: 'Ensure only the index finger is extended straight upward.',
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
        label: 'Beautiful (Compliment)',
        timestamp: 45.5,
        endTimestamp: 48.8,
        description: 'Five fingers open and sweep gracefully in front of face, closing gently.',
        tip: 'Fluid circular sweep framing the face expressing beauty.',
        hands: 'One Hand',
      },
    ]
  },
  {
    id: 'V02',
    number: 2,
    filename: 'video_02.mp4',
    badge: 'Guide 2 • Essential Actions',
    title: 'Essential Words & Daily Actions',
    subtitle: 'Crucial life signs for help, hydration, companionship, and emotional strength.',
    duration: '50s',
    videoSrc: resolveApiVideoSrc('/api/learning/videos/V02/stream'),
    legacyPublicSrc: '/videos/basic_words_guide.mp4',
    themeColor: 'blue',
    gestures: [
      {
        sign: 'WAIT',
        label: 'Wait (Hold On / Pause)',
        timestamp: 10.0,
        endTimestamp: 13.8,
        description: 'Both palms held outward horizontally, gently gesturing to hold on.',
        tip: 'Keep hands level at chest height with palms facing forward.',
        hands: 'Two Hands',
      },
      {
        sign: 'HELP',
        label: 'Help (Assistance / Support)',
        timestamp: 14.0,
        endTimestamp: 21.0,
        description: 'Closed fist with thumb up resting on the flat horizontal base palm, lifted slightly.',
        tip: 'Shows lifting someone up to give help and assistance.',
        hands: 'Two Hands',
      },
      {
        sign: 'WATER',
        label: 'Water (Drink / Hydration)',
        timestamp: 21.5,
        endTimestamp: 27.8,
        description: 'Three middle fingers formed in a W shape tapped gently against the chin/lower lip.',
        tip: 'Ensure fingertips tap close to lips clearly.',
        hands: 'One Hand',
      },
      {
        sign: 'FRIEND',
        label: 'Friend (Companionship)',
        timestamp: 28.5,
        endTimestamp: 33.8,
        description: 'Both index fingers hook together, then reverse and hook the opposite way.',
        tip: 'Symbolizes an inseparable bond between two close friends.',
        hands: 'Two Hands',
      },
      {
        sign: 'FAMILY',
        label: 'Family (Household / Unity)',
        timestamp: 35.0,
        endTimestamp: 43.0,
        description: 'Both hands form F shapes touching together, sweeping in a full circle until pinkies touch.',
        tip: 'Represents the complete enclosing circle of family members.',
        hands: 'Two Hands',
      },
      {
        sign: 'STRONG',
        label: 'Strong (Power / Resilience)',
        timestamp: 43.5,
        endTimestamp: 47.5,
        description: 'Both fists clenched and flexed firmly outward in front of the shoulders.',
        tip: 'Hold fists rigid with elbows bent at 90 degrees.',
        hands: 'Two Hands',
      },
    ]
  },
  {
    id: 'V04',
    number: 4,
    filename: 'video_04.mp4',
    badge: 'Guide 4 • Alphabets D to H',
    title: 'Alphabets D to H & Animals / Feelings',
    subtitle: 'Hand shapes for D, E, F, G, H combined with dinner, elephant, fox, gift, and happy.',
    duration: '1m 15s',
    videoSrc: resolveApiVideoSrc('/api/learning/videos/V04/stream'),
    legacyPublicSrc: '/videos/letters_d_to_h_guide.mp4',
    themeColor: 'amber',
    gestures: [
      {
        sign: 'D',
        label: 'Letter D',
        timestamp: 10.0,
        endTimestamp: 14.5,
        description: 'Index finger straight up with thumb and outer fingers forming a closed circle.',
        tip: 'Stem of D upright pointing straight to the sky.',
        hands: 'One Hand',
      },
      {
        sign: 'DINNER',
        label: 'Dinner (Evening Meal)',
        timestamp: 15.0,
        endTimestamp: 22.0,
        description: 'Fingertips brought together to mouth mimicking eating food.',
        tip: 'Repeat eating gesture smoothly toward mouth.',
        hands: 'One Hand',
      },
      {
        sign: 'E',
        label: 'Letter E',
        timestamp: 23.0,
        endTimestamp: 27.5,
        description: 'All four fingers curled downward resting directly on top of the curled thumb.',
        tip: 'Ensure fingernails rest cleanly across thumb knuckle.',
        hands: 'One Hand',
      },
      {
        sign: 'ELEPHANT',
        label: 'Elephant (Trunk Wave)',
        timestamp: 28.0,
        endTimestamp: 33.5,
        description: 'Arm curls downward from nose curving forward like an elephant trunk swaying.',
        tip: 'Smooth downward and outward wave resembling a trunk.',
        hands: 'One Hand',
      },
      {
        sign: 'F',
        label: 'Letter F',
        timestamp: 34.0,
        endTimestamp: 37.5,
        description: 'Index finger and thumb touch to form an O ring while other three fingers fan upward.',
        tip: 'Hold 3 outer fingers straight and parallel.',
        hands: 'One Hand',
      },
      {
        sign: 'FOX',
        label: 'Fox (Pointed Snout)',
        timestamp: 38.0,
        endTimestamp: 45.0,
        description: 'Fingertips pinched at nose and rotated forward depicting fox whiskers.',
        tip: 'Keep hand at nasal bridge and rotate slightly.',
        hands: 'One Hand',
      },
      {
        sign: 'G',
        label: 'Letter G',
        timestamp: 46.0,
        endTimestamp: 55.5,
        description: 'Index finger and thumb extended horizontally parallel like small pincers.',
        tip: 'Fingers parallel and pointing sideways.',
        hands: 'One Hand',
      },
      {
        sign: 'GIFT',
        label: 'Gift (Present / Offering)',
        timestamp: 56.0,
        endTimestamp: 59.5,
        description: 'Both bent index fingers (X shapes) extend outward offering a gift forward.',
        tip: 'Smooth forward offering motion from chest.',
        hands: 'Two Hands',
      },
      {
        sign: 'H',
        label: 'Letter H',
        timestamp: 60.0,
        endTimestamp: 66.5,
        description: 'Index and middle fingers extended together horizontally pointing sideways.',
        tip: 'Keep index and middle fingers locked together flat.',
        hands: 'One Hand',
      },
      {
        sign: 'HAPPY',
        label: 'Happy (Joy / Excitement)',
        timestamp: 67.0,
        endTimestamp: 72.0,
        description: 'Open palms brush upward repeatedly against the chest with joyful movement.',
        tip: 'Upward brushing strokes expressing rising joy.',
        hands: 'Two Hands',
      },
    ]
  },
  {
    id: 'V17',
    number: 17,
    filename: 'video_17.mp4',
    badge: 'Guide 17 • Alphabets M to P',
    title: 'Alphabets M to P & Life Signs',
    subtitle: 'Hand shapes for M, N, O, P combined with mango, nose, orange, pen, and you matter.',
    duration: '1m 19s',
    videoSrc: resolveApiVideoSrc('/api/learning/videos/V17/stream'),
    legacyPublicSrc: '/videos/letters_m_to_p_guide.mp4',
    themeColor: 'purple',
    gestures: [
      {
        sign: 'M',
        label: 'Letter M',
        timestamp: 4.0,
        endTimestamp: 14.5,
        description: 'Thumb tucked under three fingers (index, middle, ring) showing 3 arches.',
        tip: 'Rest 3 fingers over thumb facing forward.',
        hands: 'One Hand',
      },
      {
        sign: 'MANGO',
        label: 'Mango (Sweet Fruit)',
        timestamp: 15.0,
        endTimestamp: 22.5,
        description: 'Cupped hand holds and rotates in front of mouth as if eating a sweet mango.',
        tip: 'Rotate wrist gently in front of mouth.',
        hands: 'One Hand',
      },
      {
        sign: 'N',
        label: 'Letter N',
        timestamp: 23.0,
        endTimestamp: 32.5,
        description: 'Thumb tucked under two fingers (index and middle) displaying 2 arches.',
        tip: 'Only index and middle fingers draped over thumb.',
        hands: 'One Hand',
      },
      {
        sign: 'NOSE',
        label: 'Nose (Facial Feature)',
        timestamp: 33.0,
        endTimestamp: 37.5,
        description: 'Index finger points directly to the tip of your nose.',
        tip: 'Touch or point clearly at nose tip.',
        hands: 'One Hand',
      },
      {
        sign: 'O',
        label: 'Letter O',
        timestamp: 38.0,
        endTimestamp: 41.5,
        description: 'All fingertips touch the thumb creating a circular O shape.',
        tip: 'Hold clear circle facing camera.',
        hands: 'One Hand',
      },
      {
        sign: 'ORANGE',
        label: 'Orange (Fruit / Citrus)',
        timestamp: 42.0,
        endTimestamp: 47.5,
        description: 'Hand squeezes gently near the chin as if squeezing an orange.',
        tip: 'Pumping squeeze motion near chin.',
        hands: 'One Hand',
      },
      {
        sign: 'P',
        label: 'Letter P',
        timestamp: 48.0,
        endTimestamp: 55.0,
        description: 'Hand forms letter K pointing downward with middle finger pointing down.',
        tip: 'Index forward, middle down, thumb resting between.',
        hands: 'One Hand',
      },
      {
        sign: 'PEN',
        label: 'Pen (Writing Instrument)',
        timestamp: 55.5,
        endTimestamp: 67.5,
        description: 'Thumb and index hold an imaginary pen scribbling across horizontal flat left palm.',
        tip: 'Mimic writing with pen on paper.',
        hands: 'Two Hands',
      },
      {
        sign: 'YOU',
        label: 'You (Personal Reference)',
        timestamp: 68.0,
        endTimestamp: 71.0,
        description: 'Index finger points forward directly toward the conversational partner.',
        tip: 'Clear direct point at webcam lens.',
        hands: 'One Hand',
      },
      {
        sign: 'MATTER',
        label: 'Matter (You Matter / Significant)',
        timestamp: 71.5,
        endTimestamp: 75.5,
        description: 'Affirmative deliberate gesture showing significance and care.',
        tip: 'Hold confidence in posture while gesturing.',
        hands: 'Two Hands',
      },
    ]
  },
] as VideoGuide[]).concat(EXTRA_UNVERIFIED_VIDES).sort((a, b) => a.number - b.number);

export default function LearnFromHere() {
  const navigate = useNavigate();

  // All 17 source videos from @silentsigns111 (hydrated from backend /api/learning/videos when available)
  const [videoGuides, setVideoGuides] = useState<VideoGuide[]>(INITIAL_VIDEO_GUIDES);
  const [selectedGuideIndex, setSelectedGuideIndex] = useState<number>(0);
  const currentGuide = videoGuides[selectedGuideIndex] || videoGuides[0];

  // Video state
  const videoRef = useRef<HTMLVideoElement>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [isMuted, setIsMuted] = useState<boolean>(true);
  const [activeSign, setActiveSign] = useState<string>(currentGuide.gestures[0]?.sign || '');
  const [videoError, setVideoError] = useState<string | null>(null);
  const [isVideoLoading, setIsVideoLoading] = useState<boolean>(true);
  const [activeVideoSrc, setActiveVideoSrc] = useState<string>(currentGuide.videoSrc);

  useEffect(() => {
    let active = true;
    api.get('/api/learning/videos', { timeout: 4000 })
      .then((res) => {
        if (!active || !res?.data?.videos || !Array.isArray(res.data.videos)) return;
        const apiVideos: any[] = res.data.videos;
        const byId = new Map(INITIAL_VIDEO_GUIDES.map((g) => [g.id, g]));
        const merged: VideoGuide[] = apiVideos.map((item) => {
          const existing = byId.get(item.id);
          const streamUrl = resolveApiVideoSrc(item.stream_url || `/api/learning/videos/${item.id}/stream`);
          if (existing) {
            return {
              ...existing,
              filename: item.filename || existing.filename,
              duration: item.duration || existing.duration,
              videoSrc: streamUrl,
            };
          }
          const colors: Array<'coral' | 'forest' | 'amber' | 'blue' | 'purple'> = ['coral', 'forest', 'blue', 'amber', 'purple'];
          return {
            id: item.id,
            number: Number(item.number) || 0,
            filename: item.filename,
            badge: item.badge || `Guide ${item.number} • ${item.filename}`,
            title: item.title || `ISL Video (${item.filename})`,
            subtitle: item.subtitle || `Source video ${item.filename} by @silentsigns111`,
            duration: item.duration || '--',
            videoSrc: streamUrl,
            legacyPublicSrc: item.legacy_public_src || undefined,
            themeColor: colors[((Number(item.number) || 1) - 1) % colors.length],
            gestures: [],
          };
        }).sort((a, b) => a.number - b.number);
        if (merged.length > 0) {
          setVideoGuides(merged);
        }
      })
      .catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    setActiveVideoSrc(currentGuide.videoSrc);
    setVideoError(null);
    setIsVideoLoading(true);
  }, [currentGuide.id, currentGuide.videoSrc]);

  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.pause();
      videoRef.current.load();
    }
  }, [activeVideoSrc]);

  // When switching guides, update active sign
  const handleSelectGuide = (idx: number) => {
    if (idx === selectedGuideIndex) {
      return;
    }
    if (videoRef.current) {
      videoRef.current.pause();
    }
    setSelectedGuideIndex(idx);
    const nextGuide = videoGuides[idx];
    setActiveSign(nextGuide?.gestures[0]?.sign || '');
    setIsPlaying(false);
    setVideoError(null);
    setIsVideoLoading(true);
    if (nextGuide) {
      setActiveVideoSrc(nextGuide.videoSrc);
    }
  };

  const handleVideoError = () => {
    if (currentGuide.legacyPublicSrc && activeVideoSrc !== currentGuide.legacyPublicSrc) {
      setActiveVideoSrc(currentGuide.legacyPublicSrc);
      setVideoError(null);
      setIsVideoLoading(true);
      return;
    }
    setIsPlaying(false);
    setIsVideoLoading(false);
    setVideoError(`Unable to load ${currentGuide.filename}. Please ensure the backend server is running and try again.`);
  };

  const handleRetryVideo = () => {
    setVideoError(null);
    setIsVideoLoading(true);
    setActiveVideoSrc(currentGuide.videoSrc);
    if (videoRef.current) {
      videoRef.current.load();
    }
  };

  const seekVideo = (seconds: number, signName: string) => {
    if (videoRef.current) {
      videoRef.current.currentTime = seconds;
      videoRef.current.play().then(() => {
        setIsPlaying(true);
      }).catch(() => {});
      setActiveSign(signName);
    }
  };

  const togglePlay = () => {
    if (videoRef.current) {
      if (isPlaying) {
        videoRef.current.pause();
        setIsPlaying(false);
      } else {
        videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
      }
    }
  };

  const toggleMute = () => {
    if (videoRef.current) {
      videoRef.current.muted = !isMuted;
      setIsMuted(!isMuted);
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
                  {videoGuides.length} Video Guides
                </span>
              </h1>
              <p className="text-xs text-charcoal-500 hidden sm:block">
                Complete @silentsigns111 dataset videos integrated into the SignX Learning section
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
      <main className="max-w-5xl mx-auto px-4 sm:px-6 pt-6 space-y-6">
        
        {/* Intro Banner */}
        <div className="p-5 sm:p-6 rounded-3xl bg-gradient-to-r from-coral-50 via-cream-100 to-forest-50 border border-coral-200 shadow-sm relative overflow-hidden">
          <div className="max-w-2xl space-y-2 relative z-10">
            <div className="flex items-center gap-2 text-coral-600 text-xs font-bold uppercase tracking-wider font-display">
              <Sparkles className="w-4 h-4 text-coral-500" />
              Official Model Dataset Reference • {videoGuides.length} Video Curricula
            </div>
            <h2 className="text-xl sm:text-2xl font-black text-charcoal-900 font-display leading-tight">
              Learn Indian Sign Language From Dataset Videos
            </h2>
            <p className="text-xs sm:text-sm text-charcoal-600 leading-relaxed">
              These {videoGuides.length} videos from @silentsigns111 form the active dataset corpus for SignX. 
              Select any video below to watch and practice; verified timestamps are shown where human-confirmed.
            </p>
          </div>
          <div className="absolute -right-6 -bottom-8 opacity-10 pointer-events-none text-charcoal-900">
            <Video className="w-48 h-48" />
          </div>
        </div>

        {/* Video Guide Selector Tabs */}
        <div className="space-y-2">
          <div className="flex items-center justify-between px-1">
            <span className="text-xs font-bold uppercase tracking-wider text-charcoal-500 font-display flex items-center gap-1.5">
              <Layers className="w-4 h-4 text-coral-500" />
              Choose Training Video Guide
            </span>
            <span className="text-xs text-charcoal-400 font-medium">
              Video {selectedGuideIndex + 1} of {videoGuides.length}
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
            {videoGuides.map((guide, idx) => {
              const isSelected = selectedGuideIndex === idx;
              return (
                <button
                  key={guide.id}
                  onClick={() => handleSelectGuide(idx)}
                  className={`p-3 rounded-2xl border text-left transition-all flex flex-col justify-between ${
                    isSelected
                      ? 'bg-white border-coral-500 shadow-md ring-2 ring-coral-300'
                      : 'bg-white/70 border-cream-300 hover:bg-white hover:border-cream-400'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span className={`w-6 h-6 rounded-lg text-xs font-bold flex items-center justify-center font-display ${
                      isSelected ? 'bg-coral-500 text-white' : 'bg-cream-200 text-charcoal-700'
                    }`}>
                      {guide.number}
                    </span>
                    <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-cream-100 text-charcoal-600 border border-cream-200">
                      {guide.duration}
                    </span>
                  </div>
                  <div>
                    <h4 className={`text-xs font-bold font-display line-clamp-1 ${
                      isSelected ? 'text-coral-600' : 'text-charcoal-800'
                    }`}>
                      {guide.title}
                    </h4>
                    <p className="text-[10px] text-charcoal-500 mt-0.5 font-medium">
                      {guide.gestures.length > 0 ? `${guide.gestures.length} Gestures` : guide.filename}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Active Video Player & Gestures Section */}
        <section className="bg-white rounded-3xl border border-cream-300 p-5 sm:p-7 shadow-card space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-cream-200">
            <div>
              <div className="flex items-center gap-2">
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-coral-100 text-coral-700 border border-coral-200">
                  {currentGuide.badge}
                </span>
                <h3 className="text-lg sm:text-xl font-extrabold text-charcoal-900 font-display">
                  {currentGuide.title}
                </h3>
              </div>
              <p className="text-xs text-charcoal-500 mt-1">
                {currentGuide.subtitle}
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-cream-100 text-charcoal-700 border border-cream-300 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-coral-500" /> {currentGuide.duration} Duration
              </span>
              <span className="px-3 py-1 rounded-full text-xs font-bold bg-forest-50 text-forest-700 border border-forest-200">
                {currentGuide.gestures.length > 0 ? `${currentGuide.gestures.length} Signs` : 'Source Video'}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Video Player Column */}
            <div className="lg:col-span-6 flex flex-col items-center">
              <div className="relative w-full max-w-sm rounded-2xl overflow-hidden bg-charcoal-950 border border-cream-300 shadow-md aspect-[9/16] sm:aspect-[3/4] flex items-center justify-center">
                <video
                  ref={videoRef}
                  src={activeVideoSrc}
                  playsInline
                  preload="metadata"
                  muted={isMuted}
                  onLoadStart={() => setIsVideoLoading(true)}
                  onLoadedData={() => {
                    setIsVideoLoading(false);
                    setVideoError(null);
                  }}
                  onCanPlay={() => setIsVideoLoading(false)}
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  onError={handleVideoError}
                  className="w-full h-full object-contain"
                />

                {isVideoLoading && !videoError && (
                  <div className="absolute inset-0 flex items-center justify-center bg-charcoal-950/60 text-white text-xs font-semibold pointer-events-none">
                    Loading {currentGuide.filename}...
                  </div>
                )}

                {videoError && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-charcoal-950/90 text-white space-y-3">
                    <AlertCircle className="w-8 h-8 text-coral-400" />
                    <p className="text-xs text-cream-200">{videoError}</p>
                    <button
                      type="button"
                      onClick={handleRetryVideo}
                      className="px-4 py-2 rounded-xl bg-coral-500 hover:bg-coral-600 text-white text-xs font-semibold transition-colors"
                    >
                      Retry Video
                    </button>
                  </div>
                )}

                {/* Video Overlay Controls */}
                <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between px-3 py-2 rounded-xl bg-charcoal-900/80 backdrop-blur-md border border-white/10 text-white">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={togglePlay}
                      className="w-8 h-8 rounded-lg bg-coral-500 hover:bg-coral-600 flex items-center justify-center transition-all shadow-sm"
                      title={isPlaying ? 'Pause' : 'Play'}
                    >
                      {isPlaying ? <Pause className="w-4 h-4 fill-white" /> : <Play className="w-4 h-4 fill-white ml-0.5" />}
                    </button>
                    <button
                      onClick={() => {
                        if (videoRef.current) {
                          videoRef.current.currentTime = 0;
                          videoRef.current.play();
                          setIsPlaying(true);
                        }
                      }}
                      className="w-8 h-8 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
                      title="Replay from start"
                    >
                      <RotateCcw className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="text-xs font-mono font-bold text-coral-300 tracking-wider">
                    {activeSign ? `SIGN: ${activeSign}` : 'ISL VIDEO GUIDE'}
                  </div>

                  <button
                    onClick={toggleMute}
                    className="w-8 h-8 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-all"
                    title={isMuted ? 'Unmute' : 'Mute'}
                  >
                    {isMuted ? <VolumeX className="w-4 h-4 text-white/70" /> : <Volume2 className="w-4 h-4 text-coral-400" />}
                  </button>
                </div>
              </div>
              <p className="text-[11px] text-charcoal-400 mt-2 text-center">
                {currentGuide.gestures.length > 0
                  ? 'Click any sign below to jump to that timestamp in the video'
                  : `Playing ${currentGuide.filename} (@silentsigns111)`}
              </p>
            </div>

            {/* Gesture Timestamps & Pro Tips Column */}
            <div className="lg:col-span-6 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold uppercase tracking-wider text-charcoal-600 font-display">
                  {currentGuide.gestures.length > 0
                    ? `Interactive Timestamps (${currentGuide.gestures.length})`
                    : 'Video Metadata & Verification Status'}
                </span>
                <span className="text-xs text-charcoal-400">
                  {currentGuide.gestures.length > 0 ? 'Click to seek' : currentGuide.filename}
                </span>
              </div>

              {currentGuide.gestures.length > 0 ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-[460px] overflow-y-auto pr-1">
                  {currentGuide.gestures.map((item) => {
                    const isSelected = activeSign === item.sign;
                    return (
                      <button
                        key={item.sign + item.timestamp}
                        onClick={() => seekVideo(item.timestamp, item.sign)}
                        className={`p-3 rounded-2xl border text-left transition-all flex flex-col justify-between group ${
                          isSelected
                            ? 'bg-coral-50 border-coral-400 shadow-sm ring-1 ring-coral-300'
                            : 'bg-cream-50/60 border-cream-300 hover:bg-white hover:border-coral-200'
                        }`}
                      >
                        <div className="flex items-center justify-between mb-1">
                          <span className={`text-xs font-black font-display tracking-wide ${isSelected ? 'text-coral-700' : 'text-charcoal-900 group-hover:text-coral-600'}`}>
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
                          <span className="text-coral-600 opacity-0 group-hover:opacity-100 transition-opacity font-bold">
                            Jump to sign →
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <div className="p-4 rounded-2xl bg-cream-50/60 border border-cream-300 text-xs space-y-2">
                  <div className="flex items-center gap-2 font-bold text-charcoal-900">
                    <BookOpen className="w-4 h-4 text-coral-500" />
                    <span>Pending Human Verification</span>
                  </div>
                  <p className="text-[11px] text-charcoal-600 leading-relaxed">
                    Video <strong>{currentGuide.filename}</strong> ({currentGuide.duration}, creator @silentsigns111) is available for full playback.
                    Verified sign timestamps and ISL meanings are intentionally omitted until human-confirmed — raw OCR captions are not shown as verified sign labels.
                  </p>
                </div>
              )}

              {/* Active Sign Deep Dive Tip */}
              {activeSign && (() => {
                const cur = currentGuide.gestures.find(g => g.sign === activeSign);
                if (!cur) return null;
                return (
                  <div className="p-3.5 rounded-2xl bg-coral-50/70 border border-coral-200 text-xs space-y-1 mt-3">
                    <div className="flex items-center gap-1.5 font-bold text-coral-900">
                      <Award className="w-3.5 h-3.5 text-coral-600" />
                      Pro Tip for "{cur.sign}":
                    </div>
                    <p className="text-coral-800 text-[11px] leading-relaxed">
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
              Turn on your camera and practice these 40 ISL signs with instant real-time AI feedback and multilingual translation!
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
