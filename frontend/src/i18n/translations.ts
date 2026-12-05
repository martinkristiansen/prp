import { EN_TRANSLATIONS } from './en';
import { NO_TRANSLATIONS } from './no';
import type { Locale, Translations } from './types';

export type { Locale, Translations } from './types';
export { translateContainerType, translateEventType, translateItemStatus } from './labels';

export const TRANSLATIONS: Record<Locale, Translations> = {
  no: NO_TRANSLATIONS,
  en: EN_TRANSLATIONS,
};
