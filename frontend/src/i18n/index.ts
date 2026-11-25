import i18next from 'i18next';
import { initReactI18next, useTranslation } from 'react-i18next';

export type Lang = 'en' | 'de';
export const LANGUAGES: Lang[] = ['en', 'de'];
export const DEFAULT_LANG: Lang = 'en';
export const LANG_STORAGE_KEY = 'cohors.lang';

type Resources = Record<string, Record<string, Record<string, unknown>>>;

// Every JSON file under ./locales/<lang>/<namespace>.json becomes namespace <namespace> of <lang>.
// JSON cannot hold comments: the German IMDRF annex labels (A/E/F) in locales/de/labels.json are our own,
// unofficial translations; the English IMDRF term (IMDRF AET, Release 2026) is authoritative.
const modules = import.meta.glob('./locales/*/*.json', { eager: true }) as Record<string, { default: Record<string, unknown> }>;
export const resources: Resources = {};
for (const [path, mod] of Object.entries(modules)) {
  const m = /\.\/locales\/(\w+)\/([\w-]+)\.json$/.exec(path);
  if (!m) continue;
  (resources[m[1]] ??= {})[m[2]] = mod.default;
}
export const NAMESPACES = Object.keys(resources.en ?? {});

function normalize(v: string | null | undefined): Lang | null {
  if (!v) return null;
  const s = v.toLowerCase().slice(0, 2);
  return (LANGUAGES as string[]).includes(s) ? (s as Lang) : null;
}

export function storedLanguage(): Lang | null {
  try {
    return normalize(localStorage.getItem(LANG_STORAGE_KEY));
  } catch {
    return null;
  }
}

void i18next.use(initReactI18next).init({
  resources,
  lng: storedLanguage() ?? DEFAULT_LANG,
  fallbackLng: DEFAULT_LANG,
  ns: NAMESPACES,
  defaultNS: 'common',
  interpolation: { escapeValue: false },
  returnNull: false,
  initAsync: false,
});

export const i18n = i18next;

export function currentLang(): Lang {
  return normalize(i18next.language) ?? DEFAULT_LANG;
}

/** BCP-47 locale for Intl formatting of the current UI language. */
export function currentLocale(): string {
  return currentLang() === 'de' ? 'de-DE' : 'en-GB';
}

/** Switch the UI language locally (server-side persistence is done by the caller). */
export function applyLanguage(lang: string | null | undefined): Lang {
  const l = normalize(lang) ?? DEFAULT_LANG;
  try {
    localStorage.setItem(LANG_STORAGE_KEY, l);
  } catch {
    /* ignore */
  }
  if (i18next.language !== l) void i18next.changeLanguage(l);
  if (typeof document !== 'undefined') document.documentElement.lang = l;
  return l;
}

/** Non-hook translation (helpers, label maps, error mapping). */
export function tr(key: string, options?: Record<string, unknown>): string {
  return i18next.t(key, options as never) as unknown as string;
}

export function useLang(): Lang {
  const { i18n: inst } = useTranslation();
  return normalize(inst.language) ?? DEFAULT_LANG;
}

export function fmtNumber(n: number | null | undefined, opts?: Intl.NumberFormatOptions): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '–';
  return n.toLocaleString(currentLocale(), opts);
}

export function fmtPercent(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '–';
  return n.toLocaleString(currentLocale(), { style: 'percent', minimumFractionDigits: digits, maximumFractionDigits: digits });
}
