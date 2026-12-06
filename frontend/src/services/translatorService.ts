import api from './api';
import { RecognitionResult } from '../types/translation';

export interface HandLandmarkInput {
  landmarks: Array<{ x: number; y: number; z: number }>;
  handedness?: string;
}

function mapApiResult(data: any): RecognitionResult {
  if (!data) {
    return {
      success: false,
      detected: false,
      label: null,
      confidence: 0,
      status: 'error',
      message: 'Empty response from translation API',
      sign: '',
      predictionStatus: 'error',
    };
  }
  const label = data.label ?? data.sign ?? null;
  const status = data.status || data.prediction_status || (label ? 'recognized' : 'no_detection');
  return {
    success: Boolean(data.success ?? Boolean(label)),
    detected: Boolean(data.detected ?? data.hand_detected ?? Boolean(label)),
    label,
    confidence: typeof data.confidence === 'number' ? data.confidence : 0,
    status,
    message: data.message || (typeof data.status === 'string' ? data.status : ''),
    sign: label || '',
    predictionStatus: data.prediction_status || status,
    handDetected: Boolean(data.hand_detected ?? data.detected),
    accepted: Boolean(data.accepted),
    sentence: data.sentence,
    validFrames: typeof data.valid_frames === 'number' ? data.valid_frames : undefined,
  };
}

export const translatorService = {
  predictSign: async (
    base64Image: string,
    sessionId?: string,
    confidenceThreshold?: number
  ): Promise<RecognitionResult> => {
    try {
      const response = await api.post(
        '/api/translate/predict',
        {
          frame: base64Image,
          session_id: sessionId,
          confidence_threshold: confidenceThreshold,
        },
        { timeout: 4000 }
      );
      return mapApiResult(response.data);
    } catch (err) {
      console.warn('Backend translation failed, falling back:', err);
      return {
        success: false,
        detected: false,
        label: null,
        confidence: 0,
        status: 'offline',
        message: 'Backend translation service unreachable',
        sign: '',
        predictionStatus: 'offline',
      };
    }
  },

  predictLandmarks: async (
    landmarks: any[],
    hands?: HandLandmarkInput[],
    sessionId?: string,
    confidenceThreshold?: number
  ): Promise<RecognitionResult> => {
    try {
      const payload: Record<string, unknown> = { landmarks };
      if (hands && hands.length > 0) {
        payload.hands = hands;
      }
      if (sessionId) {
        payload.session_id = sessionId;
      }
      if (typeof confidenceThreshold === 'number') {
        payload.confidence_threshold = confidenceThreshold;
      }
      const response = await api.post('/api/translate/predict', payload, { timeout: 4000 });
      return mapApiResult(response.data);
    } catch (err) {
      return {
        success: false,
        detected: false,
        label: null,
        confidence: 0,
        status: 'offline',
        message: 'Backend translation service unreachable',
        sign: '',
        predictionStatus: 'offline',
      };
    }
  },

  predictSequence: async (
    sequence: Array<{ landmarks?: any[]; hands?: HandLandmarkInput[] }>,
    sessionId?: string,
    confidenceThreshold?: number
  ): Promise<RecognitionResult> => {
    try {
      const response = await api.post(
        '/api/translate/sequence',
        {
          sequence,
          session_id: sessionId,
          confidence_threshold: confidenceThreshold,
        },
        { timeout: 5000 }
      );
      return mapApiResult(response.data);
    } catch (err) {
      return {
        success: false,
        detected: false,
        label: null,
        confidence: 0,
        status: 'offline',
        message: 'Backend sequence service unreachable',
        sign: '',
        predictionStatus: 'offline',
      };
    }
  },

  resetSession: async (sessionId?: string): Promise<void> => {
    try {
      await api.post('/api/translate/session/reset', { session_id: sessionId });
    } catch (_) {}
  },
};
