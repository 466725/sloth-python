import apiClient from './index';
import type { UiLanguage } from '../i18n/ui-text';

function parseLanguage(value: unknown): UiLanguage {
  if (value === 'zh' || value === 'en') return value;
  throw new Error('Invalid system language response');
}

export const systemLanguageApi = {
  async get(): Promise<UiLanguage> {
    const response = await apiClient.get<{ language: unknown }>('/api/v1/system/language');
    return parseLanguage(response.data.language);
  },

  async update(language: UiLanguage): Promise<UiLanguage> {
    const response = await apiClient.put<{ language: unknown }>('/api/v1/system/language', {
      language,
    });
    return parseLanguage(response.data.language);
  },
};
