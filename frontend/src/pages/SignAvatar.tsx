import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Mic,
  MicOff,
  Play,
  Pause,
  RotateCcw,
  Send,
  Sparkles,
  Volume2,
  Video,
  Gauge,
} from 'lucide-react';
import SignXHeader from '../components/SignXHeader';
import HamburgerMenu from '../components/HamburgerMenu';
import SignXAssistantDrawer from '../components/SignXAssistantDrawer';
import HumanSignAvatar, { AvatarKeyframe } from '../components/HumanSignAvatar';
import avatarLibraryData from '../data/avatarSignLibrary.json';

interface AvatarWordEntry {
  word: string;
  videoId: string;
  filename: string;
  startSec: number;
  endSec: number;
  handMode: string;
  aliasOf?: string;
  frames: AvatarKeyframe[];
}

interface AvatarLibraryBundle {
  version: string;
  source: string;
  wordCount: number;
  words: Record<string, AvatarWordEntry>;
}

interface QueueToken {
  displayWord: string;
  lookupWord: string;
  isFingerspelled: boolean;
  entry: AvatarWordEntry | null;
}

const LIBRARY = avatarLibraryData as unknown as AvatarLibraryBundle;

const QUICK_PROMPTS = [
  'Hello',
  'A for Apple',
  'Thank you nice to meet you',
  'I am sorry',
  'Help water friend',
  'Today is Monday',
  'Happy',
];

function buildWordQueue(sentence: string): QueueToken[] {
  const cleaned = sentence
    .toUpperCase()
    .replace(/[^A-Z0-9\s-]/g, ' ')
    .trim();
  if (!cleaned) return [];

  const rawTokens = cleaned.split(/\s+/).filter(Boolean);
  const queue: QueueToken[] = [];

  for (const tok of rawTokens) {
    if (LIBRARY.words[tok]) {
      queue.push({
        displayWord: tok,
        lookupWord: tok,
        isFingerspelled: false,
        entry: LIBRARY.words[tok],
      });
      continue;
    }

    // Fallback: word-by-word fingerspelling using individual A-Z / 0-9 signs studied from the 17 videos
    const chars = tok.replace(/[^A-Z0-9]/g, '').split('');
    if (chars.length === 0) continue;
    for (const ch of chars) {
      queue.push({
        displayWord: `${tok} (${ch})`,
        lookupWord: ch,
        isFingerspelled: true,
        entry: LIBRARY.words[ch] || null,
      });
    }
  }

  return queue;
}

export default function SignAvatar() {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isAssistantOpen, setIsAssistantOpen] = useState(false);

  const [inputText, setInputText] = useState('Hello');
  const [spokenPhrase, setSpokenPhrase] = useState('Hello');
  const [isListening, setIsListening] = useState(false);
  const [speechError, setSpeechError] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(true);
  const [isLooping, setIsLooping] = useState(true);
  const [activeIndex, setActiveIndex] = useState(0);
  const [loopNonce, setLoopNonce] = useState(0);
  const [speed, setSpeed] = useState<number>(1.0);

  const recognitionRef = useRef<any>(null);

  const speechSupported = useMemo(() => {
    if (typeof window === 'undefined') return false;
    return Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
  }, []);

  const wordQueue = useMemo(() => buildWordQueue(spokenPhrase), [spokenPhrase]);
  const currentItem = wordQueue[activeIndex] || null;

  const allVocabWords = useMemo(() => Object.keys(LIBRARY.words).sort(), []);

  const triggerPhrase = useCallback((phrase: string) => {
    const trimmed = phrase.trim();
    if (!trimmed) return;
    setInputText(trimmed);
    setSpokenPhrase(trimmed);
    setActiveIndex(0);
    setIsPlaying(true);
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    triggerPhrase(inputText);
  };

  const handleWordComplete = useCallback(() => {
    setActiveIndex((prev) => {
      if (prev + 1 < wordQueue.length) {
        return prev + 1;
      }
      if (isLooping) {
        setLoopNonce((n) => n + 1);
        return 0;
      }
      setIsPlaying(false);
      return prev;
    });
  }, [wordQueue.length, isLooping]);

  const handleReplay = () => {
    if (wordQueue.length === 0) return;
    setActiveIndex(0);
    setLoopNonce((n) => n + 1);
    setIsPlaying(true);
  };

  const toggleListening = () => {
    setSpeechError(null);
    if (isListening) {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore stop errors
      }
      setIsListening(false);
      return;
    }

    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setSpeechError('Voice recognition is not supported in this browser. Type a word or phrase below.');
      return;
    }

    try {
      const rec = new SpeechRec();
      rec.lang = 'en-US';
      rec.interimResults = true;
      rec.continuous = false;
      recognitionRef.current = rec;

      rec.onstart = () => setIsListening(true);
      rec.onresult = (event: any) => {
        let transcript = '';
        let isFinal = false;
        for (let i = event.resultIndex; i < event.results.length; i++) {
          transcript += event.results[i][0].transcript;
          if (event.results[i].isFinal) isFinal = true;
        }
        const clean = transcript.trim();
        if (clean) {
          setInputText(clean);
          if (isFinal) {
            triggerPhrase(clean);
          }
        }
      };
      rec.onerror = (event: any) => {
        setSpeechError(`Mic error: ${event?.error || 'Could not capture audio'}`);
        setIsListening(false);
      };
      rec.onend = () => {
        setIsListening(false);
      };
      rec.start();
    } catch (err: any) {
      setSpeechError(err?.message || 'Unable to start microphone speech recognition.');
      setIsListening(false);
    }
  };

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore cleanup error
      }
    };
  }, []);

  const badgeLabel = currentItem?.entry
    ? `${currentItem.entry.videoId} (${currentItem.entry.startSec}s–${currentItem.entry.endSec}s) • ${currentItem.entry.handMode}`
    : null;

  return (
    <div className="min-h-screen bg-cream-100 flex flex-col">
      <SignXHeader onOpenMenu={() => setIsMenuOpen(true)} />

      <HamburgerMenu
        isOpen={isMenuOpen}
        onClose={() => setIsMenuOpen(false)}
        onOpenAssistant={() => setIsAssistantOpen(true)}
      />

      <SignXAssistantDrawer
        isOpen={isAssistantOpen}
        onClose={() => setIsAssistantOpen(false)}
      />

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 py-6 sm:px-6 space-y-6">
        {/* Title Strip */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-cream-300 text-xs font-bold text-coral-600 shadow-xs mb-2">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Speech-to-Sign Human Model • Studied from All 17 Videos</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-black text-charcoal-900 font-display tracking-tight">
              Human Sign Avatar
            </h1>
            <p className="text-xs sm:text-sm text-charcoal-600 mt-1">
              Speak a word or sentence (e.g. &ldquo;Hello&rdquo; or &ldquo;A for Apple&rdquo;) and watch our human avatar sign each word studied from the 17 @silentsigns111 videos.
            </p>
          </div>

          <div className="flex items-center gap-2 text-xs font-semibold text-charcoal-700 bg-white px-3.5 py-2 rounded-2xl border border-cream-300 shadow-xs self-start">
            <Video className="w-4 h-4 text-forest-700" />
            <span>{LIBRARY.wordCount} word &amp; letter signs indexed (V01–V17)</span>
          </div>
        </div>

        {/* Main Stage Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left: Human-Like Avatar Stage */}
          <div className="lg:col-span-7 space-y-3">
            <HumanSignAvatar
              activeWord={currentItem ? currentItem.displayWord : null}
              keyframes={currentItem?.entry?.frames || null}
              isPlaying={isPlaying}
              playbackSpeed={speed}
              sourceBadge={badgeLabel}
              replayKey={`${activeIndex}-${loopNonce}`}
              onWordComplete={handleWordComplete}
            />

            {/* Playback Toolbar */}
            <div className="signx-card p-3.5 bg-white flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  disabled={wordQueue.length === 0}
                  className="px-4 py-2 rounded-xl bg-coral-500 hover:bg-coral-600 disabled:opacity-50 text-white text-xs font-bold flex items-center gap-1.5 transition-colors shadow-sm"
                >
                  {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  <span>{isPlaying ? 'Pause' : 'Play'}</span>
                </button>

                <button
                  type="button"
                  onClick={handleReplay}
                  disabled={wordQueue.length === 0}
                  className="px-3.5 py-2 rounded-xl bg-cream-100 hover:bg-cream-200 border border-cream-300 text-charcoal-800 text-xs font-bold flex items-center gap-1.5 transition-colors"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Replay</span>
                </button>

                <button
                  type="button"
                  onClick={() => setIsLooping((v) => !v)}
                  className={`px-3 py-2 rounded-xl border text-xs font-bold transition-colors ${
                    isLooping
                      ? 'bg-forest-700 text-white border-forest-800'
                      : 'bg-cream-100 text-charcoal-700 border-cream-300 hover:bg-cream-200'
                  }`}
                >
                  {isLooping ? 'Loop: ON' : 'Loop: OFF'}
                </button>
              </div>

              <div className="flex items-center gap-1.5">
                <Gauge className="w-3.5 h-3.5 text-charcoal-500 mr-1" />
                {[0.6, 1.0, 1.4].map((sp) => (
                  <button
                    key={sp}
                    type="button"
                    onClick={() => setSpeed(sp)}
                    className={`px-2.5 py-1 rounded-lg text-xs font-bold transition-colors ${
                      speed === sp
                        ? 'bg-forest-700 text-white'
                        : 'bg-cream-100 text-charcoal-700 hover:bg-cream-200 border border-cream-300'
                    }`}
                  >
                    {sp}x
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Right: Voice / Text Input + Word-by-Word Queue */}
          <div className="lg:col-span-5 space-y-4">
            {/* Voice & Text Input Card */}
            <div className="signx-card p-5 bg-white space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-coral-600 font-display flex items-center gap-2">
                  <Volume2 className="w-4 h-4" />
                  <span>Speak or Type to Sign</span>
                </span>
                <span className="text-[11px] font-semibold text-charcoal-500">
                  Word-by-Word
                </span>
              </div>

              {/* Microphone Button */}
              <button
                type="button"
                onClick={toggleListening}
                className={`w-full py-3.5 px-4 rounded-2xl font-bold text-sm flex items-center justify-center gap-2.5 transition-all shadow-sm ${
                  isListening
                    ? 'bg-coral-600 text-white ring-4 ring-coral-200 animate-pulse'
                    : 'bg-forest-700 hover:bg-forest-800 text-white'
                }`}
              >
                {isListening ? <MicOff className="w-5 h-5" /> : <Mic className="w-5 h-5" />}
                <span>
                  {isListening
                    ? 'Listening... Click to Stop'
                    : speechSupported
                      ? 'Speak Now (Say "Hello", "A for Apple"...)'
                      : 'Voice Input Unavailable — Type Below'}
                </span>
              </button>

              {speechError && (
                <p className="text-xs text-coral-700 bg-coral-50 border border-coral-200 rounded-xl p-2.5" role="alert">
                  {speechError}
                </p>
              )}

              {/* Text Input Form */}
              <form onSubmit={handleSubmit} className="flex gap-2">
                <input
                  type="text"
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  placeholder="Type words e.g. Hello, A for Apple..."
                  aria-label="Words or phrase to sign"
                  className="flex-1 px-3.5 py-2.5 rounded-xl bg-cream-100 border border-cream-300 text-sm text-charcoal-900 focus:outline-none focus:ring-2 focus:ring-coral-300"
                />
                <button
                  type="submit"
                  className="px-4 py-2.5 rounded-xl bg-coral-500 hover:bg-coral-600 text-white text-xs font-bold flex items-center gap-1.5 transition-colors shadow-sm"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>Sign</span>
                </button>
              </form>

              {/* Quick Phrases */}
              <div>
                <p className="text-[11px] font-bold text-charcoal-500 uppercase tracking-wider mb-2">
                  Quick Phrases
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => triggerPhrase(q)}
                      className="px-2.5 py-1 rounded-xl bg-cream-100 hover:bg-coral-50 hover:text-coral-600 hover:border-coral-200 border border-cream-300 text-xs font-semibold text-charcoal-700 transition-colors"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Word-by-Word Timeline Breakdown Card */}
            <div className="signx-card p-5 bg-white space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-bold uppercase tracking-wider text-forest-700 font-display">
                  Word-by-Word Sign Sequence
                </h2>
                <span className="text-[11px] text-charcoal-500 font-medium">
                  {wordQueue.length} {wordQueue.length === 1 ? 'sign' : 'signs'}
                </span>
              </div>

              {wordQueue.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {wordQueue.map((item, idx) => {
                    const isActive = idx === activeIndex;
                    return (
                      <button
                        key={`${item.displayWord}-${idx}`}
                        type="button"
                        onClick={() => {
                          setActiveIndex(idx);
                          setIsPlaying(true);
                        }}
                        className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all border ${
                          isActive
                            ? 'bg-coral-500 text-white border-coral-600 shadow-sm scale-105'
                            : 'bg-cream-100 text-charcoal-800 border-cream-300 hover:border-coral-300'
                        }`}
                      >
                        {item.displayWord}
                      </button>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-charcoal-500">Enter or speak a word to generate its sign sequence.</p>
              )}

              {currentItem && (
                <div className="p-3 rounded-xl bg-cream-100 border border-cream-300 text-xs text-charcoal-700 space-y-1">
                  <div className="font-bold text-charcoal-900">
                    Active Sign: {currentItem.displayWord}
                  </div>
                  {currentItem.entry ? (
                    <div className="text-[11px] text-charcoal-600">
                      Motion extracted from <span className="font-semibold">{currentItem.entry.videoId}</span> ({currentItem.entry.filename}, {currentItem.entry.startSec}s–{currentItem.entry.endSec}s • {currentItem.entry.handMode})
                      {currentItem.isFingerspelled && ' • Fingerspelled via A–Z sign model'}
                    </div>
                  ) : (
                    <div className="text-[11px] text-charcoal-500">No video frames matched for this token.</div>
                  )}
                </div>
              )}
            </div>

            {/* Vocabulary Explorer */}
            <div className="signx-card p-4 bg-white space-y-2.5">
              <div className="text-xs font-bold text-charcoal-800">
                All Studied Words &amp; Letters ({allVocabWords.length})
              </div>
              <div className="max-h-36 overflow-y-auto flex flex-wrap gap-1.5 pr-1">
                {allVocabWords.map((w) => (
                  <button
                    key={w}
                    type="button"
                    onClick={() => triggerPhrase(w)}
                    className={`px-2 py-0.5 rounded-lg text-[11px] font-semibold border transition-colors ${
                      currentItem?.lookupWord === w
                        ? 'bg-forest-700 text-white border-forest-800'
                        : 'bg-cream-100 text-charcoal-700 border-cream-300 hover:bg-cream-200'
                    }`}
                  >
                    {w}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
