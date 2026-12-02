import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  Locale,
  TRANSLATIONS,
  Translations,
  translateContainerType,
  translateEventType,
  translateItemStatus,
} from './translations';

const LOCALE_STORAGE_KEY = 'prp-locale';

interface I18nContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  t: Translations;
  formatItemStatus: (status: string) => string;
  formatContainerType: (type: string) => string;
  formatEventLabel: (eventType: string) => string | null;
}

const I18nContext = createContext<I18nContextValue | null>(null);

function readInitialLocale(): Locale {
  if (typeof window !== 'undefined') {
    const saved = localStorage.getItem(LOCALE_STORAGE_KEY);
    if (saved === 'en' || saved === 'no') {
      return saved;
    }
  }
  return 'no';
}

export const I18nProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [locale, setLocaleState] = useState<Locale>(readInitialLocale);

  useEffect(() => {
    if (typeof window !== 'undefined') {
      localStorage.setItem(LOCALE_STORAGE_KEY, locale);
      document.documentElement.lang = locale === 'no' ? 'nb' : 'en';
    }
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
  }, []);

  const formatItemStatus = useCallback(
    (status: string) => translateItemStatus(locale, status),
    [locale]
  );

  const formatContainerType = useCallback(
    (type: string) => translateContainerType(locale, type),
    [locale]
  );

  const formatEventLabel = useCallback(
    (eventType: string) => translateEventType(locale, eventType),
    [locale]
  );

  const value = useMemo<I18nContextValue>(
    () => ({
      locale,
      setLocale,
      t: TRANSLATIONS[locale],
      formatItemStatus,
      formatContainerType,
      formatEventLabel,
    }),
    [locale, setLocale, formatItemStatus, formatContainerType, formatEventLabel]
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
};

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    return {
      locale: 'no',
      setLocale: () => {},
      t: TRANSLATIONS.no,
      formatItemStatus: (s: string) => translateItemStatus('no', s),
      formatContainerType: (tp: string) => translateContainerType('no', tp),
      formatEventLabel: (ev: string) => translateEventType('no', ev),
    };
  }
  return ctx;
}
