import { render } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import type { ReportSection } from '../api/types';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { CaseFieldsCard } from '../components/CaseFieldsCard';
import { ReportFields } from '../components/ReportFields';
import { applyLanguage } from '../i18n';
import { mockApi } from '../mock/mockApi';
import { Providers, createQueryClient } from '../providers';
import mir from './fixtures_mirSections.json';

/** Raw identifiers that must never appear as visible label text: camelCase field names and SCREAMING_CASE enum codes. */
const CAMEL = /\b[a-z]+[A-Z][A-Za-z]*\b/g;
const SCREAMING = /\b[A-Z]{2,}(?:_[A-Z0-9]+)+\b/g;
/** Allowed tokens (product/brand names, regulatory codes that stay unchanged). */
const ALLOW = new Set(['iOS', 'eIFU', 'mL', 'mmHg']);

function rawTokens(el: HTMLElement): string[] {
  const labels = Array.from(el.querySelectorAll('label, th, h1, h2, h3, h4, h5, legend, [data-label]')).map((n) => n.textContent ?? '');
  const values = Array.from(el.querySelectorAll('[data-value], .fui-Text, td')).map((n) => n.textContent ?? '');
  return [...labels, ...values]
    .flatMap((s) => [...(s.match(CAMEL) ?? []), ...(s.match(SCREAMING) ?? [])])
    .filter((x) => !ALLOW.has(x));
}

describe.each(['en', 'de'])('Label hygiene (%s)', (lang) => {
  beforeEach(() => {
    applyLanguage(lang);
  });

  it('MIR editor shows readable labels, localised enums and no raw JSON', () => {
    const { container } = render(
      <Providers client={createQueryClient()}>
        <ReportFields sections={mir as unknown as ReportSection[]} editable={false} onChange={() => {}} />
      </Providers>,
    );
    expect(rawTokens(container)).toEqual([]);
    const text = container.textContent ?? '';
    expect(text).not.toMatch(/[{[]\s*"/);
    if (lang === 'en') {
      expect(text).toContain('Date of manufacturer awareness');
      expect(text).toContain('Single Registration Number (SRN)');
      expect(text).not.toMatch(/Vorkommnis|Hersteller\b/);
    } else {
      expect(text).toContain('Vorkommnis');
    }
  });

  it('case data shows readable labels and localised values', async () => {
    setCurrentDemoUser('dr.mueller');
    const c = await mockApi.getCase((await mockApi.listCases())[0].id);
    const { container } = render(
      <Providers client={createQueryClient()}>
        <CaseFieldsCard c={c} />
      </Providers>,
    );
    expect(rawTokens(container)).toEqual([]);
    if (lang === 'en') expect(container.textContent ?? '').not.toMatch(/Produkt|Implantationsdatum|Jurisdiktion/);
  });
});
