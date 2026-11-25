import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { CaseDetail } from '../api/types';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { CodeMismatchHint, DissentHint, RaReviewPanel } from '../components/ReviewPanels';
import { Providers, createQueryClient } from '../providers';

function makeCase(over: Partial<CaseDetail> = {}): CaseDetail {
  return {
    id: 'CASE-T1',
    jurisdiction: 'IE',
    status: 'RA_REVIEW',
    reviewDecisions: [],
    reports: [],
    deadlines: [],
    signals: [],
    narrative: '',
    ...over,
  } as unknown as CaseDetail;
}

function renderWith(node: React.ReactNode) {
  setCurrentDemoUser('s.schmidt');
  return render(<Providers client={createQueryClient()}>{node}</Providers>);
}

const crit = (o: Record<string, unknown>) =>
  ({ serious: true, spht: false, category: 'SERIOUS_INCIDENT', deadlineDays: 15, trendRelevant: false, fscaRecommended: false, ...o }) as never;

describe('RA-Panel Vorschlag Meldungsart', () => {
  it('schlägt bei SPHT MIR_INITIAL vor, nicht FSCA', () => {
    renderWith(<RaReviewPanel c={makeCase({ criticalityProposal: crit({ spht: true, category: 'SPHT', deadlineDays: 2, fscaRecommended: true }) })} />);
    expect((screen.getByRole('combobox', { name: /Meldungsart/ }) as HTMLSelectElement).value).toBe('MIR_INITIAL');
  });

  it('schlägt FSCA nur bei Sicherheitskorrekturmaßnahme ohne Einzelmeldefrist vor', () => {
    renderWith(<RaReviewPanel c={makeCase({ criticalityProposal: crit({ serious: false, category: 'NON_SERIOUS', deadlineDays: null, trendRelevant: true, fscaRecommended: true }) })} />);
    expect((screen.getByRole('combobox', { name: /Meldungsart/ }) as HTMLSelectElement).value).toBe('FSCA');
  });
});

describe('Dissens-Hinweis', () => {
  it('zeigt abweichende Felder von Agent 2 und Verifier', () => {
    const c = makeCase({
      medicalAssessment: { dissent: { fields: ['causality'], primary: { causality: 'PROBABLE' }, verifier: { causality: 'POSSIBLE' } } } as never,
    });
    renderWith(<DissentHint c={c} />);
    expect(screen.getByLabelText('Dissens')).toHaveTextContent(/Kausalität: primär Wahrscheinlich · Verifier Möglich/);
  });

  it('zeigt nichts ohne Dissens', () => {
    renderWith(<DissentHint c={makeCase()} />);
    expect(screen.queryByLabelText('Dissens')).not.toBeInTheDocument();
  });

  it('zeigt reine IMDRF-Abweichung als Info statt Dissens', () => {
    const c = makeCase({
      medicalAssessment: {
        dissent: null,
        codeMismatch: { fields: ['imdrfCodes'], primary: { imdrfCodes: ['A24'] }, verifier: { imdrfCodes: ['A04'] }, severity: 'LOW' },
      } as never,
    });
    renderWith(<><DissentHint c={c} /><CodeMismatchHint c={c} /></>);
    expect(screen.queryByLabelText('Dissens')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Code-Abweichung')).toHaveTextContent(/IMDRF-Codes: primär A24 · Verifier A04/);
  });
});
