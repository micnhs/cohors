import { useEffect } from 'react';
import i18next from 'i18next';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Select } from '@fluentui/react-components';
import { config } from '../config';
import { request } from '../api/http';
import { useAuth } from '../auth/AuthProvider';
import { applyLanguage, LANGUAGES, storedLanguage, useLang, type Lang } from './index';

interface Preferences {
  language?: string | null;
}

async function loadPreferences(): Promise<Preferences | null> {
  if (config.useMock) return null;
  try {
    return await request<Preferences>(config.apiBaseUrl, '/me/preferences');
  } catch {
    return null;
  }
}

async function savePreferences(p: Preferences): Promise<void> {
  if (config.useMock) return;
  try {
    await request(config.apiBaseUrl, '/me/preferences', { method: 'PUT', body: JSON.stringify(p) });
  } catch {
    /* localStorage remains the fallback */
  }
}

/** Loads the per-user language preference from the server once the user is known (localStorage = fallback). */
export function useUserLanguageSync() {
  const auth = useAuth();
  const userId = auth.me?.id;
  const queryClient = useQueryClient();
  // Server-generated texts (alerts, hints, pre-checks) are localised via Accept-Language -> refetch on switch.
  useEffect(() => {
    const onChange = () => void queryClient.invalidateQueries();
    i18next.on('languageChanged', onChange);
    return () => i18next.off('languageChanged', onChange);
  }, [queryClient]);
  useEffect(() => {
    if (!userId) return;
    let cancelled = false;
    void loadPreferences().then((p) => {
      if (cancelled) return;
      if (p?.language) applyLanguage(p.language);
      else if (!storedLanguage()) applyLanguage(null);
    });
    return () => {
      cancelled = true;
    };
  }, [userId]);
}

export function setUserLanguage(lang: Lang) {
  applyLanguage(lang);
  void savePreferences({ language: lang });
}

export function LanguageSwitch({ className }: { className?: string }) {
  const { t } = useTranslation('common');
  const lang = useLang();
  return (
    <Select
      className={className}
      size="small"
      aria-label={t('language.label')}
      title={t('language.label')}
      value={lang}
      onChange={(_, d) => setUserLanguage(d.value as Lang)}
    >
      {LANGUAGES.map((l) => (
        <option key={l} value={l}>
          {t(`language.${l}`)}
        </option>
      ))}
    </Select>
  );
}
