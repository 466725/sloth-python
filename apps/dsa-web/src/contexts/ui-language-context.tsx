import type React from 'react';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { systemLanguageApi } from '../api/system-language';
import {
  formatUiText,
  UI_TEXT,
  type UiLanguage,
  type UiTextKey,
  type UiTextParams,
} from '../i18n/ui-text';
import {
  getRuntimeInitialLanguage,
  getUiLanguageStorage,
  persistUiLanguage,
} from '../utils/ui-language';

type UiLanguageContextValue = {
  language: UiLanguage;
  setLanguage: (language: UiLanguage) => void;
  languagePending: boolean;
  languageSyncError: boolean;
  refreshLanguage: () => void;
  t: (key: UiTextKey, params?: UiTextParams) => string;
};

const fallbackContext: UiLanguageContextValue = {
  language: 'zh',
  setLanguage: () => undefined,
  languagePending: false,
  languageSyncError: false,
  refreshLanguage: () => undefined,
  t: (key, params) => formatUiText(UI_TEXT.zh[key], params),
};

const UiLanguageContext = createContext<UiLanguageContextValue | null>(null);

export const UiLanguageProvider: React.FC<{
  children: React.ReactNode;
  syncWithServer?: boolean;
}> = ({ children, syncWithServer = false }) => {
  const [language, setLanguageState] = useState<UiLanguage>(getRuntimeInitialLanguage);
  const [languagePending, setLanguagePending] = useState(syncWithServer);
  const [languageSyncError, setLanguageSyncError] = useState(false);
  const writingRef = useRef(false);
  const sequenceRef = useRef(0);

  const applyLanguage = useCallback((nextLanguage: UiLanguage) => {
    setLanguageState(nextLanguage);
    persistUiLanguage(getUiLanguageStorage(), nextLanguage);
  }, []);

  const refreshLanguage = useCallback(() => {
    if (!syncWithServer || writingRef.current) return;
    const sequence = ++sequenceRef.current;
    void systemLanguageApi
      .get()
      .then((current) => {
        if (sequence !== sequenceRef.current) return;
        applyLanguage(current);
        setLanguageSyncError(false);
      })
      .catch(() => {
        if (sequence === sequenceRef.current) setLanguageSyncError(true);
      })
      .finally(() => {
        if (sequence === sequenceRef.current) setLanguagePending(false);
      });
  }, [applyLanguage, syncWithServer]);

  const setLanguage = useCallback(
    (nextLanguage: UiLanguage) => {
      if (!syncWithServer) {
        applyLanguage(nextLanguage);
        return;
      }
      if (writingRef.current) return;
      writingRef.current = true;
      const sequence = ++sequenceRef.current;
      setLanguagePending(true);
      setLanguageSyncError(false);
      void systemLanguageApi
        .update(nextLanguage)
        .then((current) => {
          if (sequence === sequenceRef.current) applyLanguage(current);
        })
        .catch(() => {
          if (sequence === sequenceRef.current) setLanguageSyncError(true);
        })
        .finally(() => {
          if (sequence === sequenceRef.current) {
            writingRef.current = false;
            setLanguagePending(false);
          }
        });
    },
    [applyLanguage, syncWithServer],
  );

  useEffect(() => {
    if (!syncWithServer) return undefined;
    const sequence = sequenceRef;
    const writing = writingRef;
    refreshLanguage();
    window.addEventListener('focus', refreshLanguage);
    const interval = window.setInterval(refreshLanguage, 10000);
    return () => {
      ++sequence.current;
      writing.current = false;
      window.removeEventListener('focus', refreshLanguage);
      window.clearInterval(interval);
    };
  }, [refreshLanguage, syncWithServer]);

  useEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.lang = language === 'en' ? 'en' : 'zh-CN';
    }
  }, [language]);

  const value = useMemo<UiLanguageContextValue>(
    () => ({
      language,
      setLanguage,
      languagePending,
      languageSyncError,
      refreshLanguage,
      t: (key, params) => formatUiText(UI_TEXT[language][key], params),
    }),
    [language, setLanguage, languagePending, languageSyncError, refreshLanguage],
  );

  return <UiLanguageContext.Provider value={value}>{children}</UiLanguageContext.Provider>;
};

// eslint-disable-next-line react-refresh/only-export-components -- useUiLanguage is a hook, co-located for context access
export function useUiLanguage(): UiLanguageContextValue {
  return useContext(UiLanguageContext) ?? fallbackContext;
}
