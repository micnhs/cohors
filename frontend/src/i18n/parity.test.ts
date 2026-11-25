import { describe, expect, it } from 'vitest';
import { ApiError } from '../api/client';
import { errorMessage } from '../api/errors';
import { applyLanguage, currentLocale, LANGUAGES, NAMESPACES, resources } from './index';
import { fmtDate, statusLabel } from '../labels';

function keys(obj: unknown, prefix = ''): string[] {
  if (!obj || typeof obj !== 'object') return [prefix];
  return Object.entries(obj as Record<string, unknown>).flatMap(([k, v]) => keys(v, prefix ? `${prefix}.${k}` : k));
}

describe('i18n resources', () => {
  it('every namespace exists in every language', () => {
    for (const lang of LANGUAGES) expect(Object.keys(resources[lang] ?? {}).sort()).toEqual([...NAMESPACES].sort());
  });

  it.each(NAMESPACES)('namespace "%s" has identical keys in en and de', (ns) => {
    const en = keys(resources.en[ns]).sort();
    const de = keys(resources.de?.[ns]).sort();
    expect(de.filter((k) => !en.includes(k)), 'only in de').toEqual([]);
    expect(en.filter((k) => !de.includes(k)), 'only in en').toEqual([]);
  });

  it('no empty translations', () => {
    for (const lang of LANGUAGES)
      for (const ns of NAMESPACES) {
        const flat = keys(resources[lang][ns]);
        for (const k of flat) {
          const v = k.split('.').reduce<unknown>((o, p) => (o as Record<string, unknown>)?.[p], resources[lang][ns]);
          expect(typeof v === 'string' && v.trim().length > 0, `${lang}/${ns}:${k}`).toBe(true);
        }
      }
  });
});

describe('language switch', () => {
  it('switches labels, locale and error texts', () => {
    applyLanguage('en');
    expect(currentLocale()).toBe('en-GB');
    expect(errorMessage(new ApiError(422, 'justification required'))).toBe('Justification is required.');
    expect(statusLabel.CLOSED).toBe('Closed');
    applyLanguage('de');
    expect(currentLocale()).toBe('de-DE');
    expect(errorMessage(new ApiError(422, 'justification required'))).toBe('Begründung ist ein Pflichtfeld.');
    expect(statusLabel.CLOSED).toBe('Abgeschlossen');
    expect(Object.keys(statusLabel)).toContain('CLOSED');
    expect(fmtDate('2026-03-01T10:00:00Z')).toMatch(/01\.03\.2026/);
  });

  it('prefers a backend message localized for the current language', () => {
    applyLanguage('en');
    const e = new ApiError(400, 'x', undefined, 'Deutsch', 'X', { message: 'Localized EN', lang: 'en' });
    expect(errorMessage(e)).toBe('Localized EN');
    applyLanguage('de');
    expect(errorMessage(e)).toBe('Deutsch');
  });

  it('explains how to switch on the simulator admin API (EUDAMED mailbox, off by default)', () => {
    const e = new ApiError(404, 'simulator admin API disabled', 'simulator admin API disabled');
    applyLanguage('en');
    expect(errorMessage(e)).toMatch(/switched off \(default\).*SIM_ADMIN_ENABLED=true/);
    applyLanguage('de');
    expect(errorMessage(e)).toMatch(/ausgeschaltet \(Standard\).*SIM_ADMIN_ENABLED=true/);
  });
});
