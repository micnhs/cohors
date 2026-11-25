import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { CaseDetail, ProcessStep } from '../api/types';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { AiStatusBanner } from '../components/AiStatusBanner';
import { SignalDocumentViewer } from '../components/DocumentViewer';
import { ProcessStepper } from '../components/ProcessStepper';
import { MedicalReviewPanel } from '../components/ReviewPanels';
import { mockApi } from '../mock/mockApi';
import { Providers, createQueryClient } from '../providers';
import { renderApp } from './renderApp';

function makeCase(over: Partial<CaseDetail> = {}): CaseDetail {
  return {
    id: 'CASE-T2',
    jurisdiction: 'EU',
    status: 'MEDICAL_REVIEW',
    reviewDecisions: [],
    reports: [],
    deadlines: [],
    signals: [],
    narrative: '',
    ...over,
  } as unknown as CaseDetail;
}

function renderAs(user: string, node: React.ReactNode) {
  setCurrentDemoUser(user);
  return render(<Providers client={createQueryClient()}>{node}</Providers>);
}

describe('Prozess-Stepper', () => {
  it('zeigt erledigte, aktive, offene, fehlerhafte und übersprungene Schritte', () => {
    const steps: ProcessStep[] = [
      { key: 'RECEIVED', label: 'Eingang', status: 'done', at: '2026-11-02T08:00:00Z', actor: 'system' },
      { key: 'AI', label: 'KI-Analyse', status: 'error' },
      { key: 'MEDICAL', label: 'Medizinische Prüfung', status: 'active' },
      { key: 'RA', label: 'Regulatorische Prüfung', status: 'open' },
      { key: 'FSCA', label: 'FSCA', status: 'skipped' },
    ];
    renderAs('dr.mueller', <ProcessStepper steps={steps} />);
    const items = within(screen.getByRole('list', { name: 'Prozessschritte' })).getAllByRole('listitem');
    expect(items.map((li) => li.getAttribute('data-status'))).toEqual(['done', 'error', 'active', 'open', 'skipped']);
    expect(items[0]).toHaveTextContent('✓');
    expect(items[0]).toHaveTextContent('system');
    expect(items[2]).toHaveAttribute('aria-current', 'step');
  });

  it('rendert nichts ohne Schritte', () => {
    const { container } = renderAs('dr.mueller', <ProcessStepper steps={[]} />);
    expect(container.querySelector('ol')).toBeNull();
  });
});

describe('Medical Review ohne KI-Bewertung (fail-safe)', () => {
  it('sperrt „Annehmen“, wählt „Ändern + Annehmen“ und verlangt eine Kategorie', async () => {
    const c = makeCase({ manualAssessmentRequired: true, criticalityProposal: { category: null } as never });
    renderAs('dr.mueller', <MedicalReviewPanel c={c} />);
    const panel = screen.getByLabelText('Medical Review');
    expect(within(panel).getByLabelText('Keine KI-Bewertung')).toHaveTextContent(
      'Keine KI-Bewertung vorhanden – bitte Kategorie manuell festlegen (Ändern + Annehmen)',
    );
    expect(within(panel).getByRole('radio', { name: 'Annehmen' })).toBeDisabled();
    expect(within(panel).getByRole('radio', { name: 'Ändern + Annehmen' })).toBeChecked();

    const user = userEvent.setup();
    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Manuelle Bewertung nach Durchsicht des Faxes.');
    const save = within(panel).getByRole('button', { name: 'Entscheidung speichern' });
    expect(save).toBeDisabled();
    await user.selectOptions(within(panel).getByRole('combobox', { name: /Meldekategorie/ }), 'SERIOUS_INCIDENT');
    expect(save).toBeEnabled();
  });

  it('lässt „Annehmen“ mit KI-Kategorie zu', () => {
    const c = makeCase({ criticalityProposal: { category: 'SERIOUS_INCIDENT', serious: true, spht: false, deadlineDays: 15 } as never });
    renderAs('dr.mueller', <MedicalReviewPanel c={c} />);
    expect(screen.getByRole('radio', { name: 'Annehmen' })).toBeEnabled();
    expect(screen.queryByLabelText('Keine KI-Bewertung')).not.toBeInTheDocument();
  });
});

describe('KI-Status-Banner', () => {
  it('zeigt Fehlschlag mit Agenten und Aktionen für Medical Reviewer', () => {
    const c = makeCase({ status: 'AI_FAILED', aiStatus: 'FAILED', failedAgents: ['MEDICAL_ASSESSMENT'], canRerunAi: true });
    renderAs('dr.mueller', <AiStatusBanner c={c} />);
    const bar = screen.getByLabelText('KI-Status');
    expect(bar).toHaveTextContent('KI-Analyse fehlgeschlagen');
    expect(within(bar).getByRole('button', { name: 'KI-Bewertung neu starten' })).toBeEnabled();
    expect(within(bar).getByRole('button', { name: 'Extraktion neu starten' })).toBeDisabled();
    expect(within(bar).getByRole('button', { name: 'Manuell bewerten' })).toBeInTheDocument();
  });

  it('zeigt für Auditoren keine Aktionen', () => {
    const c = makeCase({ status: 'AI_FAILED', aiStatus: 'FAILED', failedAgents: [], canRerunAi: true });
    renderAs('k.becker', <AiStatusBanner c={c} />);
    expect(screen.getByLabelText('KI-Status')).toHaveTextContent('KI-Analyse fehlgeschlagen');
    expect(screen.queryByRole('button', { name: 'Manuell bewerten' })).not.toBeInTheDocument();
  });

  it('zeigt laufende Analyse', () => {
    renderAs('dr.mueller', <AiStatusBanner c={makeCase({ status: 'TRIAGED', aiStatus: 'RUNNING' })} />);
    expect(screen.getByLabelText('KI-Status')).toHaveTextContent('KI-Analyse läuft');
  });
});

describe('Originaldokument-Viewer', () => {
  it('zeigt extrahierten Text und markiert die Belegstelle eines Feldes', async () => {
    setCurrentDemoUser('dr.mueller');
    const failed = (await mockApi.listCases()).find((c) => c.status === 'AI_FAILED')!;
    const signalId = (await mockApi.getCase(failed.id)).signals[0].id;
    renderAs('dr.mueller', <SignalDocumentViewer signalId={signalId} />);
    const user = userEvent.setup();
    expect(await screen.findByText(/^Extraktion:/)).toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: /Extrahierter Text/ }));
    const quote = (await screen.findAllByTitle('Im extrahierten Text hervorheben'))[0];
    const term = quote.textContent!.replace(/^„|“$/g, '');
    await user.click(quote);
    const mark = screen.getByTestId('extracted-text').querySelector('mark');
    expect(mark).not.toBeNull();
    expect(mark!.textContent!.toLowerCase()).toBe(term.toLowerCase());
  });
});

describe('Fail-safe-Fall im Fall-Detail (Mock)', () => {
  it('führt vom KI-Fehlschlag in die manuelle Bewertung mit Originaldokument daneben', async () => {
    setCurrentDemoUser('dr.mueller');
    const failed = (await mockApi.listCases()).find((c) => c.status === 'AI_FAILED');
    expect(failed).toBeDefined();
    renderApp(`/cases/${failed!.id}`, 'dr.mueller');
    const bar = await screen.findByLabelText('KI-Status');
    expect(bar).toHaveTextContent('KI-Analyse fehlgeschlagen');
    expect(await screen.findByRole('heading', { name: 'Originaldokument' })).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(within(screen.getByLabelText('KI-Status')).getByRole('button', { name: 'Manuell bewerten' }));
    // Fluent/Tabster markiert die Dialogfläche in jsdom zeitabhängig als aria-hidden → Abfrage über Label/Text.
    await user.type(await screen.findByLabelText('Begründung (Pflichtfeld)', {}, { timeout: 4000 }), 'KI-Agent ausgefallen, Bewertung manuell.');
    await user.click(screen.getByText('Manuelle Bewertung starten').closest('button')!);

    const panel = await screen.findByLabelText('Medical Review', {}, { timeout: 4000 });
    await waitFor(() => expect(within(panel).getByRole('radio', { name: 'Annehmen' })).toBeDisabled());
    expect(within(panel).getByRole('radio', { name: 'Ändern + Annehmen' })).toBeChecked();
  });
});
