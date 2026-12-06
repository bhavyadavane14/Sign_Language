export interface RecognitionResult {
  success: boolean;
  detected: boolean;
  label: string | null;
  confidence: number;
  status: string;
  message: string;
  // Backwards-compatible aliases preserved
  sign: string;
  predictionStatus?: string;
  handDetected?: boolean;
  accepted?: boolean;
  sentence?: string;
  validFrames?: number;
}

export interface Translation {
  originalText: string;
  translatedText: string;
  sourceLanguage: string;
  targetLanguage: string;
}

export interface TranslationHistory {
  id: string;
  timestamp: string;
  signText: string;
  translatedText: string;
  language: string;
}
