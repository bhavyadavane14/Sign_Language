import { SupportedLanguage } from '../context/AppContext';

// Comprehensive dictionary for ISL gestures into Indian languages
const SIGN_TRANSLATIONS: Record<string, Record<SupportedLanguage, string>> = {
  'HELLO': {
    English: 'Hello',
    Hindi: 'नमस्ते',
    Marathi: 'नमस्कार',
    Bengali: 'নমস্কার',
    Tamil: 'வணக்கம்',
    Telugu: 'నమస్కారం'
  },
  'THANK YOU': {
    English: 'Thank you',
    Hindi: 'धन्यवाद',
    Marathi: 'धन्यवाद',
    Bengali: 'ধন্যবাদ',
    Tamil: 'நன்றி',
    Telugu: 'ధన్యవాదాలు'
  },
  'PLEASE': {
    English: 'Please',
    Hindi: 'कृपया',
    Marathi: 'कृपया',
    Bengali: 'দয়া করে',
    Tamil: 'தயவுசெய்து',
    Telugu: 'దయచేసి'
  },
  'YES': {
    English: 'Yes',
    Hindi: 'हाँ',
    Marathi: 'हो',
    Bengali: 'হ্যাঁ',
    Tamil: 'ஆம்',
    Telugu: 'అవును'
  },
  'NO': {
    English: 'No',
    Hindi: 'नहीं',
    Marathi: 'नाही',
    Bengali: 'না',
    Tamil: 'இல்லை',
    Telugu: 'కాదు'
  },
  'HELP': {
    English: 'Help',
    Hindi: 'मदद',
    Marathi: 'मदत',
    Bengali: 'সাহায্য',
    Tamil: 'உதவி',
    Telugu: 'సహాయం'
  },
  'WATER': {
    English: 'Water',
    Hindi: 'पानी',
    Marathi: 'पाणी',
    Bengali: 'জল',
    Tamil: 'தண்ணீர்',
    Telugu: 'నీరు'
  },
  'FOOD': {
    English: 'Food',
    Hindi: 'खाना',
    Marathi: 'अन्न',
    Bengali: 'খাবার',
    Tamil: 'உணவு',
    Telugu: 'ఆహారం'
  },
  'GOOD': {
    English: 'Good',
    Hindi: 'अच्छा',
    Marathi: 'छान',
    Bengali: 'ভালো',
    Tamil: 'நல்லது',
    Telugu: 'మంచిది'
  },
  'BAD': {
    English: 'Bad',
    Hindi: 'बुरा',
    Marathi: 'वाईट',
    Bengali: 'খারাপ',
    Tamil: 'மோசமானது',
    Telugu: 'చెడ్డది'
  },
  'FRIEND': {
    English: 'Friend',
    Hindi: 'दोस्त',
    Marathi: 'मित्र',
    Bengali: 'বন্ধু',
    Tamil: 'நண்பர்',
    Telugu: 'స్నేహితుడు'
  },
  'FAMILY': {
    English: 'Family',
    Hindi: 'परिवार',
    Marathi: 'कुटुंब',
    Bengali: 'পরিবার',
    Tamil: 'குடும்பம்',
    Telugu: 'కుటుంబం'
  },
  'LOVE': {
    English: 'Love',
    Hindi: 'प्यार',
    Marathi: 'प्रेम',
    Bengali: 'ভালোবাসা',
    Tamil: 'அன்பு',
    Telugu: 'ప్రేమ'
  },
  'HOME': {
    English: 'Home',
    Hindi: 'घर',
    Marathi: 'घर',
    Bengali: 'বাড়ি',
    Tamil: 'வீடு',
    Telugu: 'ఇల్లు'
  },
  'SCHOOL': {
    English: 'School',
    Hindi: 'विद्यालय',
    Marathi: 'शाळा',
    Bengali: 'বিদ্যালয়',
    Tamil: 'பள்ளி',
    Telugu: 'పాఠశాల'
  },
  'INDIA': {
    English: 'India',
    Hindi: 'भारत',
    Marathi: 'भारत',
    Bengali: 'ভারত',
    Tamil: 'இந்தியா',
    Telugu: 'భారతదేశం'
  },
  'PEACE': {
    English: 'Peace',
    Hindi: 'शांति',
    Marathi: 'शांतता',
    Bengali: 'শান্তি',
    Tamil: 'அமைதி',
    Telugu: 'శాంతి'
  },
  'NICE': {
    English: 'Nice',
    Hindi: 'अच्छा',
    Marathi: 'छान',
    Bengali: 'সুন্দর',
    Tamil: 'நல்லது',
    Telugu: 'బాగుంది'
  },
  'MEET': {
    English: 'To meet you',
    Hindi: 'मिलकर',
    Marathi: 'भेटून',
    Bengali: 'দেখা করে',
    Tamil: 'சந்திப்பதில்',
    Telugu: 'కలవడం'
  },
  'I AM': {
    English: 'I am',
    Hindi: 'मैं',
    Marathi: 'मी',
    Bengali: 'আমি',
    Tamil: 'நான்',
    Telugu: 'నేను'
  },
  'LEARNING': {
    English: 'Learning',
    Hindi: 'सीख रहा हूँ',
    Marathi: 'शिकत आहे',
    Bengali: 'শিখছি',
    Tamil: 'கற்கிறேன்',
    Telugu: 'నేర్చుకుంటున్నాను'
  },
  'SIGN': {
    English: 'Sign',
    Hindi: 'सांकेतिक',
    Marathi: 'सांकेतिक',
    Bengali: 'ইঙ্গিত',
    Tamil: 'சைகை',
    Telugu: 'సంకేత'
  },
  'LANGUAGE': {
    English: 'Language',
    Hindi: 'भाषा',
    Marathi: 'भाषा',
    Bengali: 'ভাষা',
    Tamil: 'மொழி',
    Telugu: 'భాష'
  },
  'A': {
    English: 'A (Apple)',
    Hindi: 'ए (एप्पल)',
    Marathi: 'ए (सफरचंद)',
    Bengali: 'এ (আপেল)',
    Tamil: 'ஏ (ஆப்பிள்)',
    Telugu: 'ఎ (ఆపిల్)'
  },
  'B': {
    English: 'B (Ball)',
    Hindi: 'बी (बॉल)',
    Marathi: 'बी (चेंडू)',
    Bengali: 'বি (বল)',
    Tamil: 'பி (பந்து)',
    Telugu: 'బి (బంతి)'
  },
  'C': {
    English: 'C (Cat)',
    Hindi: 'सी (कैट)',
    Marathi: 'सी (मांजर)',
    Bengali: 'সি (বিড়াল)',
    Tamil: 'சி (பூனை)',
    Telugu: 'సి (పిల్లి)'
  },
  'APPLE': {
    English: 'Apple',
    Hindi: 'सेब',
    Marathi: 'सफरचंद',
    Bengali: 'আপেল',
    Tamil: 'ஆப்பிள்',
    Telugu: 'ఆపిల్'
  },
  'BALL': {
    English: 'Ball',
    Hindi: 'गेंद',
    Marathi: 'चेंडू',
    Bengali: 'বল',
    Tamil: 'பந்து',
    Telugu: 'బంతి'
  },
  'D': {
    English: 'D (Dog)',
    Hindi: 'डी (डॉग)',
    Marathi: 'डी (कुत्रा)',
    Bengali: 'ডি (কুকুর)',
    Tamil: 'டி (நாய்)',
    Telugu: 'డి (కుక్క)'
  },
  'YOU': {
    English: 'You',
    Hindi: 'आप',
    Marathi: 'तुम्ही',
    Bengali: 'আপনি',
    Tamil: 'நீங்கள்',
    Telugu: 'మీరు'
  },
  'BEAUTIFUL': {
    English: 'Beautiful',
    Hindi: 'सुंदर',
    Marathi: 'सुंदर',
    Bengali: 'সুন্দর',
    Tamil: 'அழகான',
    Telugu: 'అందమైన'
  },
  'WAIT': {
    English: 'Wait',
    Hindi: 'रुको / प्रतीक्षा करें',
    Marathi: 'थांबा / वाट पहा',
    Bengali: 'অপেক্ষা করুন',
    Tamil: 'காத்திருங்கள்',
    Telugu: 'వేచి ఉండండి'
  },
  'STRONG': {
    English: 'Strong',
    Hindi: 'मजबूत / बलवान',
    Marathi: 'मजबूत / सामर्थ्यवान',
    Bengali: 'শক্তিশালী',
    Tamil: 'வலிமையான',
    Telugu: 'బలమైన'
  },
  'DINNER': {
    English: 'Dinner',
    Hindi: 'रात का खाना',
    Marathi: 'रात्रीचे जेवण',
    Bengali: 'রাতের খাবার',
    Tamil: 'இரவு உணவு',
    Telugu: 'రాత్రి భోజనం'
  },
  'E': {
    English: 'E (Elephant)',
    Hindi: 'ई (हाथी)',
    Marathi: 'ई (हत्ती)',
    Bengali: 'ই (হাতি)',
    Tamil: 'ஈ (யானை)',
    Telugu: 'ఈ (ఏనుగు)'
  },
  'ELEPHANT': {
    English: 'Elephant',
    Hindi: 'हाथी',
    Marathi: 'हत्ती',
    Bengali: 'হাতি',
    Tamil: 'யானை',
    Telugu: 'ఏనుగు'
  },
  'F': {
    English: 'F (Fox)',
    Hindi: 'एफ़ (लोमड़ी)',
    Marathi: 'एफ़ (कोल्हा)',
    Bengali: 'এফ (শেয়াল)',
    Tamil: 'எஃப் (நரி)',
    Telugu: 'ఎఫ్ (నక్క)'
  },
  'FOX': {
    English: 'Fox',
    Hindi: 'लोमड़ी',
    Marathi: 'कोल्हा',
    Bengali: 'শেয়াল',
    Tamil: 'நரி',
    Telugu: 'నక్క'
  },
  'G': {
    English: 'G (Gift)',
    Hindi: 'जी (उपहार)',
    Marathi: 'जी (भेटवस्तू)',
    Bengali: 'জি (উপহার)',
    Tamil: 'ஜி (பரிசு)',
    Telugu: 'జి (బహుమతి)'
  },
  'GIFT': {
    English: 'Gift',
    Hindi: 'उपहार',
    Marathi: 'भेटवस्तू',
    Bengali: 'উপহার',
    Tamil: 'பரிசு',
    Telugu: 'బహుమతి'
  },
  'H': {
    English: 'H (Happy)',
    Hindi: 'एच (खुश)',
    Marathi: 'एच (आनंदी)',
    Bengali: 'এইচ (খুশি)',
    Tamil: 'ஹெச் (மகிழ்ச்சி)',
    Telugu: 'హెచ్ (సంతోషం)'
  },
  'HAPPY': {
    English: 'Happy',
    Hindi: 'खुश / प्रसन्न',
    Marathi: 'आनंदी / खुश',
    Bengali: 'আনন্দিত',
    Tamil: 'மகிழ்ச்சி',
    Telugu: 'సంతోషం'
  },
  'M': {
    English: 'M (Mango)',
    Hindi: 'एम (आम)',
    Marathi: 'एम (आंबा)',
    Bengali: 'এম (আম)',
    Tamil: 'எம் (மாம்பழம்)',
    Telugu: 'ఎమ్ (మామిడి)'
  },
  'MANGO': {
    English: 'Mango',
    Hindi: 'आम',
    Marathi: 'आंबा',
    Bengali: 'আম',
    Tamil: 'மாம்பழம்',
    Telugu: 'మామిడి'
  },
  'N': {
    English: 'N (Nose)',
    Hindi: 'एन (नाक)',
    Marathi: 'एन (नाक)',
    Bengali: 'এন (নাক)',
    Tamil: 'என் (மூக்கு)',
    Telugu: 'ఎన్ (ముక్కు)'
  },
  'NOSE': {
    English: 'Nose',
    Hindi: 'नाक',
    Marathi: 'नाक',
    Bengali: 'নাক',
    Tamil: 'மூக்கு',
    Telugu: 'ముక్కు'
  },
  'O': {
    English: 'O (Orange)',
    Hindi: 'ओ (संतरा)',
    Marathi: 'ओ (संत्रे)',
    Bengali: 'ও (কমলালেবু)',
    Tamil: 'ஓ (ஆரஞ்சு)',
    Telugu: 'ఓ (నారింజ)'
  },
  'ORANGE': {
    English: 'Orange',
    Hindi: 'संतरा',
    Marathi: 'संत्रे',
    Bengali: 'কমলালেবু',
    Tamil: 'ஆரஞ்சு',
    Telugu: 'నారింజ'
  },
  'P': {
    English: 'P (Pen)',
    Hindi: 'पी (कलम)',
    Marathi: 'पी (पेन/लेखणी)',
    Bengali: 'পি (কলম)',
    Tamil: 'பி (பேனா)',
    Telugu: 'పి (కలం)'
  },
  'PEN': {
    English: 'Pen',
    Hindi: 'कलम / पेन',
    Marathi: 'पेन / लेखणी',
    Bengali: 'কলম',
    Tamil: 'பேனா',
    Telugu: 'కలం'
  },
  'MATTER': {
    English: 'You matter',
    Hindi: 'आप महत्वपूर्ण हैं',
    Marathi: 'तुम्ही महत्त्वाचे आहात',
    Bengali: 'আপনি গুরুত্বপূর্ণ',
    Tamil: 'நீங்கள் முக்கியமானவர்',
    Telugu: 'మీరు ముఖ్యమైనవారు'
  }
};

const LANG_CODE_MAP: Record<SupportedLanguage, { bcp47: string; gtts: string }> = {
  English: { bcp47: 'en-IN', gtts: 'en' },
  Hindi: { bcp47: 'hi-IN', gtts: 'hi' },
  Marathi: { bcp47: 'mr-IN', gtts: 'mr' },
  Bengali: { bcp47: 'bn-IN', gtts: 'bn' },
  Tamil: { bcp47: 'ta-IN', gtts: 'ta' },
  Telugu: { bcp47: 'te-IN', gtts: 'te' }
};

let activeAudio: HTMLAudioElement | null = null;

export interface SynthesizedSentence {
  englishText: string;
  translatedText: string;
  tokens: string[];
}

/**
 * Helper to deduplicate repeated tokens and remove jitter/alternating noise.
 */
export function cleanAndDeduplicateTokens(tokens: string[]): string[] {
  if (!tokens || tokens.length === 0) return [];
  const result: string[] = [];
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i].trim().toUpperCase();
    if (!t) continue;
    // Suppress immediate adjacent duplicates (e.g. HELLO, HELLO)
    if (result.length > 0 && result[result.length - 1] === t) {
      continue;
    }
    // Suppress rapid 2-token oscillation (e.g. MEET -> LANGUAGE -> MEET -> LANGUAGE)
    if (result.length >= 2 && result[result.length - 2] === t) {
      continue;
    }
    result.push(t);
  }
  return result;
}

export function synthesizeSentence(tokens: string[], targetLanguage: SupportedLanguage = 'English'): SynthesizedSentence {
  if (!tokens || tokens.length === 0) {
    return { englishText: '', translatedText: '', tokens: [] };
  }

  // 1. Clean and deduplicate tokens
  const cleanTokens = cleanAndDeduplicateTokens(tokens);
  if (cleanTokens.length === 0) {
    return { englishText: '', translatedText: '', tokens: [] };
  }

  const tokenSet = new Set(cleanTokens);
  const seq = cleanTokens.join(' ');

  // 2. High-Level AI Contextual Pattern Matching

  // [A] "YOU ARE BEAUTIFUL" (from Clip 2)
  if (tokenSet.has('BEAUTIFUL') || (tokenSet.has('YOU') && tokenSet.has('BEAUTIFUL'))) {
    const map: Record<SupportedLanguage, string> = {
      English: 'You are beautiful!',
      Hindi: 'आप बहुत सुंदर हैं!',
      Marathi: 'तुम्ही खूप सुंदर आहात!',
      Bengali: 'আপনি খুব সুন্দর!',
      Tamil: 'நீங்கள் அழகாக இருக்கிறீர்கள்!',
      Telugu: 'మీరు చాలా అందంగా ఉన్నారు!'
    };
    return {
      englishText: 'You are beautiful!',
      translatedText: map[targetLanguage] || map.English,
      tokens: cleanTokens
    };
  }

  // [B] Alphabets (from Clip 2)
  if (cleanTokens.length === 1 || tokenSet.size === 1) {
    if (tokenSet.has('A')) {
      const map: Record<SupportedLanguage, string> = {
        English: 'A for Apple.',
        Hindi: 'ए फॉर एप्पल (सेब)।',
        Marathi: 'ए फॉर एप्पल (सफरचंद).',
        Bengali: 'এ ফর অ্যাপেল।',
        Tamil: 'ஏ ஃபார் ஆப்பிள்.',
        Telugu: 'ఎ ఫర్ ఆపిల్.'
      };
      return { englishText: 'A for Apple.', translatedText: map[targetLanguage] || map.English, tokens: cleanTokens };
    }
    if (tokenSet.has('B')) {
      const map: Record<SupportedLanguage, string> = {
        English: 'B for Ball.',
        Hindi: 'बी फॉर बॉल (गेंद)।',
        Marathi: 'बी फॉर बॉल (चेंडू).',
        Bengali: 'বি ফর বল।',
        Tamil: 'பி ஃபார் பால்.',
        Telugu: 'బి ఫర్ బంతి.'
      };
      return { englishText: 'B for Ball.', translatedText: map[targetLanguage] || map.English, tokens: cleanTokens };
    }
    if (tokenSet.has('C')) {
      const map: Record<SupportedLanguage, string> = {
        English: 'C for Cat.',
        Hindi: 'सी फॉर कैट (बिल्ली)।',
        Marathi: 'सी फॉर मांजर.',
        Bengali: 'সি ফর বিড়াল।',
        Tamil: 'சி ஃபார் பூனை.',
        Telugu: 'సి ఫర్ పిల్లి.'
      };
      return { englishText: 'C for Cat.', translatedText: map[targetLanguage] || map.English, tokens: cleanTokens };
    }
  }

  // [C] "I AM LEARNING SIGN LANGUAGE"
  const hasLearningSeq = tokenSet.has('LEARNING') && (tokenSet.has('LANGUAGE') || tokenSet.has('SIGN'));
  if (hasLearningSeq || seq.includes('I AM LEARNING')) {
    const hasHello = tokenSet.has('HELLO');
    const map: Record<SupportedLanguage, string> = {
      English: hasHello ? 'Hello, I am learning sign language.' : 'I am learning sign language.',
      Hindi: hasHello ? 'नमस्ते, मैं सांकेतिक भाषा सीख रहा हूँ।' : 'मैं सांकेतिक भाषा सीख रहा हूँ।',
      Marathi: hasHello ? 'नमस्कार, मी सांकेतिक भाषा शिकत आहे.' : 'मी सांकेतिक भाषा शिकत आहे.',
      Bengali: hasHello ? 'নমস্কার, আমি সাংকেতিক ভাষা শিখছি।' : 'আমি সাংকেতিক ভাষা শিখছি।',
      Tamil: hasHello ? 'வணக்கம், நான் சைகை மொழியைக் கற்கிறேன்.' : 'நான் சைகை மொழியைக் கற்கிறேன்.',
      Telugu: hasHello ? 'నమస్కారం, నేను సంకేత భాష నేర్చుకుంటున్నాను.' : 'నేను సంకేత భాష నేర్చుకుంటున్నాను.'
    };
    return {
      englishText: map.English,
      translatedText: map[targetLanguage] || map.English,
      tokens: cleanTokens
    };
  }

  // [D] "NICE TO MEET YOU"
  const hasMeetSeq = (tokenSet.has('MEET') && tokenSet.has('NICE')) || (tokenSet.has('MEET') && tokenSet.has('YOU'));
  if (hasMeetSeq) {
    const hasHello = tokenSet.has('HELLO');
    const map: Record<SupportedLanguage, string> = {
      English: hasHello ? 'Hello! Nice to meet you.' : 'Nice to meet you!',
      Hindi: hasHello ? 'नमस्ते! आपसे मिलकर अच्छा लगा।' : 'आपसे मिलकर अच्छा लगा!',
      Marathi: hasHello ? 'नमस्कार! तुम्हाला भेटून आनंद झाला.' : 'तुम्हाला भेटून आनंद झाला!',
      Bengali: hasHello ? 'নমস্কার! আপনার সাথে দেখা হয়ে ভালো লাগলো।' : 'আপনার সাথে দেখা হয়ে ভালো লাগলো!',
      Tamil: hasHello ? 'வணக்கம்! உங்களை சந்தித்ததில் மகிழ்ச்சி.' : 'உங்களை சந்தித்ததில் மகிழ்ச்சி!',
      Telugu: hasHello ? 'నమస్కారం! మిమ్మల్ని కలవడం సంతోషంగా ఉంది.' : 'మిమ్మల్ని కలవడం సంతోషంగా ఉంది!'
    };
    return {
      englishText: map.English,
      translatedText: map[targetLanguage] || map.English,
      tokens: cleanTokens
    };
  }

  // [E] "HELLO, THANK YOU"
  if (tokenSet.has('HELLO') && tokenSet.has('THANK YOU')) {
    const map: Record<SupportedLanguage, string> = {
      English: 'Hello, thank you!',
      Hindi: 'नमस्ते, धन्यवाद!',
      Marathi: 'नमस्कार, धन्यवाद!',
      Bengali: 'নমস্কার, ধন্যবাদ!',
      Tamil: 'வணக்கம், நன்றி!',
      Telugu: 'నమస్కారం, ధన్యవాదాలు!'
    };
    return { englishText: map.English, translatedText: map[targetLanguage] || map.English, tokens: cleanTokens };
  }

  // [F] Single common greetings
  if (tokenSet.size === 1) {
    if (tokenSet.has('HELLO')) {
      const map: Record<SupportedLanguage, string> = {
        English: 'Hello!', Hindi: 'नमस्ते!', Marathi: 'नमस्कार!', Bengali: 'নমস্কার!', Tamil: 'வணக்கம்!', Telugu: 'నమస్కారం!'
      };
      return { englishText: 'Hello!', translatedText: map[targetLanguage] || 'Hello!', tokens: cleanTokens };
    }
    if (tokenSet.has('THANK YOU')) {
      const map: Record<SupportedLanguage, string> = {
        English: 'Thank you!', Hindi: 'धन्यवाद!', Marathi: 'धन्यवाद!', Bengali: 'ধন্যবাদ!', Tamil: 'நன்றி!', Telugu: 'ధన్యవాదాలు!'
      };
      return { englishText: 'Thank you!', translatedText: map[targetLanguage] || 'Thank you!', tokens: cleanTokens };
    }
  }

  // [G] General AI Language Synthesis for concatenated unique tokens
  const uniqueOrderedTokens = Array.from(new Set(cleanTokens));
  const englishWords = uniqueOrderedTokens.map(t => {
    const clean = t.toLowerCase();
    return clean.charAt(0).toUpperCase() + clean.slice(1);
  });
  const engSentence = englishWords.join(' ') + '.';

  const translatedWords = uniqueOrderedTokens.map(t => ttsService.translateSign(t, targetLanguage));
  const fullTrans = translatedWords.join(' ') + (targetLanguage === 'Hindi' ? '।' : '.');

  return {
    englishText: engSentence,
    translatedText: fullTrans,
    tokens: cleanTokens
  };
}

export const ttsService = {
  /**
   * Translates a recognized sign into the active interface language.
   */
  translateSign(sign: string, targetLanguage: SupportedLanguage): string {
    if (!sign) return '';
    const cleanKey = sign.trim().toUpperCase();
    if (SIGN_TRANSLATIONS[cleanKey] && SIGN_TRANSLATIONS[cleanKey][targetLanguage]) {
      return SIGN_TRANSLATIONS[cleanKey][targetLanguage];
    }
    return sign;
  },

  /**
   * Speaks the text aloud using browser Web Speech API, with automatic fallback
   * to backend gTTS service if regional voice is not found in the browser.
   */
  async speak(
    text: string,
    targetLanguage: SupportedLanguage = 'English',
    options?: {
      rate?: number;
      onStart?: () => void;
      onEnd?: () => void;
      onError?: (err: any) => void;
    }
  ): Promise<void> {
    if (!text || !text.trim()) return;

    // Stop any currently playing audio or speech
    this.stop();

    const { bcp47, gtts } = LANG_CODE_MAP[targetLanguage] || { bcp47: 'en-IN', gtts: 'en' };
    const translatedText = this.translateSign(text, targetLanguage);
    const rate = options?.rate || 0.95;

    // 1. Try Browser Web Speech API if supported
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        const voices = window.speechSynthesis.getVoices();
        // Check if there is a matching voice for this language prefix
        const langPrefix = bcp47.split('-')[0].toLowerCase();
        const hasMatchingVoice = voices.some(v => v.lang.toLowerCase().startsWith(langPrefix));

        // If English or voice exists in browser, speak natively
        if (targetLanguage === 'English' || hasMatchingVoice) {
          const utterance = new SpeechSynthesisUtterance(translatedText);
          utterance.lang = bcp47;
          utterance.rate = rate;
          utterance.pitch = 1.0;

          if (hasMatchingVoice) {
            const voice = voices.find(v => v.lang.toLowerCase().startsWith(langPrefix));
            if (voice) utterance.voice = voice;
          }

          utterance.onstart = () => {
            options?.onStart?.();
          };
          utterance.onend = () => {
            options?.onEnd?.();
          };
          utterance.onerror = (e) => {
            if (e.error !== 'interrupted') {
              // Try backend fallback if browser speech errored
              this.speakViaBackend(translatedText, gtts, options);
            } else {
              options?.onEnd?.();
            }
          };

          window.speechSynthesis.speak(utterance);
          return;
        }
      } catch (e) {
        // Fall through to backend
      }
    }

    // 2. Fallback to Backend gTTS Audio
    await this.speakViaBackend(translatedText, gtts, options);
  },

  async speakViaBackend(
    text: string,
    gttsLang: string,
    options?: { onStart?: () => void; onEnd?: () => void; onError?: (err: any) => void; }
  ) {
    try {
      options?.onStart?.();
      const isLocal = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
      const apiUrl = import.meta.env.VITE_API_URL || (isLocal ? 'http://localhost:8000' : '');
      if (!apiUrl) {
        options?.onEnd?.();
        return;
      }
      const response = await fetch(`${apiUrl}/api/text-to-speech`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, language: gttsLang, slow: false }),
      });

      if (!response.ok) {
        throw new Error('TTS server response failed');
      }

      const data = await response.json();
      if (data.audio_base64) {
        const audioSrc = `data:audio/mp3;base64,${data.audio_base64}`;
        activeAudio = new Audio(audioSrc);
        activeAudio.onended = () => {
          options?.onEnd?.();
          activeAudio = null;
        };
        activeAudio.onerror = (err) => {
          options?.onError?.(err);
          options?.onEnd?.();
          activeAudio = null;
        };
        await activeAudio.play();
      } else {
        options?.onEnd?.();
      }
    } catch (err) {
      console.warn('Backend TTS fallback unavailable, attempting speech synthesis:', err);
      // Final attempt: simple speech synthesis
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        const fallbackUtterance = new SpeechSynthesisUtterance(text);
        fallbackUtterance.onstart = () => options?.onStart?.();
        fallbackUtterance.onend = () => options?.onEnd?.();
        fallbackUtterance.onerror = () => options?.onEnd?.();
        window.speechSynthesis.speak(fallbackUtterance);
      } else {
        options?.onEnd?.();
      }
    }
  },

  /**
   * Stop any current speech playback.
   */
  stop() {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch (_) {}
    }
    if (activeAudio) {
      try {
        activeAudio.pause();
        activeAudio.currentTime = 0;
      } catch (_) {}
      activeAudio = null;
    }
  }
};
