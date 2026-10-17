import api from './api';
import { RecognitionResult } from '../types/translation';

export const translatorService = {
  predictSign: async (base64Image: string): Promise<RecognitionResult> => {
    try {
      const response = await api.post('/api/translate/predict', { frame: base64Image });
      if (response.data && response.data.sign) {
        return {
          sign: response.data.sign,
          confidence: response.data.confidence ?? 0.9,
        };
      }
      return { sign: '', confidence: 0 };
    } catch (err) {
      console.warn('Backend translation failed, falling back:', err);
      return { sign: '', confidence: 0 };
    }
  },

  predictLandmarks: async (landmarks: any[]): Promise<RecognitionResult> => {
    try {
      const response = await api.post('/api/translate/predict', { landmarks });
      if (response.data && response.data.sign) {
        return {
          sign: response.data.sign,
          confidence: response.data.confidence ?? 0.9,
        };
      }
      return { sign: '', confidence: 0 };
    } catch (err) {
      return { sign: '', confidence: 0 };
    }
  }
};
