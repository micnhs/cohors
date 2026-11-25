import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { CaseDetail } from '../api/types';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { AddFollowUpDocument } from '../components/AddFollowUpDocument';
import { AiRunHistoryCard } from '../components/AiRunHistoryCard';
import { PipelineErrorsPanel, rowsFromRuns, rowsFromSignalErrors } from '../components/PipelineErrorsPanel';
import { RESET_CONFIRM_LABEL, RerunActions } from '../components/RerunActions';
import { mockApi } from '../mock/mockApi';
import { Providers, createQueryClient } from '../providers';

function renderAs(user: string, node: React.ReactNode) {
  setCurrentDemoUser(user);
  return render(<Providers client={createQueryClient()}>{node}</Providers>);
}

async function faxCase(): Promise<CaseDetail> {
  setCurrentDemoUser('dr.mueller');
  const failed = (await mockApi.listCases()).find((c) => c.status === 'AI_FAILED')!;
  return mockApi.getCase(failed.id);
}

/** Button per Text finden (Fluent-Dialoge sind in jsdom aria-hidden); letzter Treffer = Dialog-Bestätigung. */
const lastButton = (text: string) => {
  const btns = screen.getAllByText(text).map((e) => e.closest('button')).filter(Boolean) as HTMLButtonElement[];
  return btns[btns.length - 1];
};

describe('Fehlerdetails (PipelineErrorsPanel)', () => {
  it('zeigt Fehler, Empfehlung und technische Details aus pipelineRuns', async () => {
    const c = await faxCase();
    renderAs('dr.mueller', <PipelineErrorsPanel rows={rowsFromRuns(c.pipelineRuns)} />);
    const panel = screen.getByRole('region', { name: 'Fehlerdetails' });
    expect(panel).toHaveAttribute('data-has-error', 'true');
    const errors = within(panel).getAllByTestId('pipeline-error');
    expect(errors).toHaveLength(2);
    const medical = errors.find((e) => e.textContent?.includes('Schema-Validierung'))!;
    expect(medical).toHaveTextContent('Fehlendes Feld: dedup_key');
    expect(medical).toHaveTextContent('Empfehlung: „KI-Bewertung neu starten“');
    const details = within(medical).getByText('Technische Details').closest('details')!;
    expect(details).not.toHaveAttribute('open');
    expect(details).toHaveTextContent('ValidationError');
    expect(within(panel).getAllByText('Manuell').length).toBeGreaterThan(0);
    expect(within(panel).getAllByText('Fehlgeschlagen').length).toBeGreaterThan(0);
  });

  it('zeigt Verarbeitungsfehler am Signal und bleibt bei Erfolg kompakt', async () => {
    const c = await faxCase();
    const sig = c.signals.find((s) => s.processingErrors?.length)!;
    const { unmount } = renderAs('dr.mueller', <PipelineErrorsPanel rows={rowsFromSignalErrors(sig.processingErrors)} title="Verarbeitungsfehler" />);
    expect(screen.getByRole('region', { name: 'Verarbeitungsfehler' })).toHaveTextContent('Kein Textlayer');
    unmount();
    renderAs('dr.mueller', <PipelineErrorsPanel rows={rowsFromRuns([{ step: 'MEDICAL', status: 'OK' }])} />);
    const ok = screen.getByRole('region', { name: 'Fehlerdetails' });
    expect(ok).toHaveAttribute('data-has-error', 'false');
    expect(within(ok).queryByTestId('pipeline-error')).not.toBeInTheDocument();
  });
});

describe('Re-Run-Dialog', () => {
  it('verlangt Begründung und Bestätigung des Review-Resets', async () => {
    setCurrentDemoUser('dr.mueller');
    const c = await mockApi.getCase('CASE-101');
    expect(c.reviewResetWarning).toBeTruthy();
    renderAs('dr.mueller', <RerunActions c={c} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'KI-Bewertung neu starten' }));
    const confirm = lastButton('KI-Bewertung neu starten');
    expect(confirm).toBeDisabled();
    await user.type(await screen.findByLabelText('Begründung (Pflichtfeld)'), 'Neue Echo-Daten liegen vor.');
    expect(screen.getByText(c.reviewResetWarning!)).toBeInTheDocument();
    expect(confirm).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: new RegExp(RESET_CONFIRM_LABEL) }));
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(async () => {
      const after = await mockApi.getCase('CASE-101');
      expect(after.aiStatus).toBe('RUNNING');
      expect(after.aiRunHistory!.at(-1)).toMatchObject({ kind: 'AI_RERUN', reviewReset: true, current: true });
    });
  });

  it('zeigt bei 409 REVIEW_RESET_CONFIRMATION_REQUIRED die Warnung und sendet confirmResetReview', async () => {
    setCurrentDemoUser('dr.mueller');
    const c = { ...(await mockApi.getCase('CASE-101')), reviewResetWarning: null };
    renderAs('dr.mueller', <RerunActions c={c} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Extraktion neu starten' }));
    await user.type(await screen.findByLabelText('Begründung (Pflichtfeld)'), 'Fax-Seite 2 erneut einlesen.');
    const confirm = lastButton('Extraktion neu starten');
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    expect(await screen.findByLabelText('Review-Reset-Warnung')).toHaveTextContent('setzt die Review-Entscheidung zurück');
    expect(lastButton('Extraktion neu starten')).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: new RegExp(RESET_CONFIRM_LABEL) }));
    await user.click(lastButton('Extraktion neu starten'));
    await waitFor(async () => {
      const after = await mockApi.getCase('CASE-101');
      expect(after.aiRunHistory!.at(-1)).toMatchObject({ kind: 'EXTRACTION_RERUN', reviewReset: true });
    });
  });
});

describe('KI-Läufe (Versionen)', () => {
  it('listet Versionen, markiert die aktuelle und zeigt den Diff', async () => {
    setCurrentDemoUser('dr.mueller');
    const c = await mockApi.getCase('CASE-101');
    renderAs('dr.mueller', <AiRunHistoryCard c={c} />);
    const v2 = screen.getByLabelText('KI-Lauf Version 2');
    expect(v2).toHaveAttribute('data-current', 'true');
    expect(v2).toHaveTextContent('KI-Neubewertung');
    expect(v2).toHaveTextContent('aktuell');
    expect(v2).toHaveTextContent('manuell maßgeblich:');
    expect(screen.getByLabelText('KI-Lauf Version 1')).toHaveTextContent('Erstlauf');
    const diff = within(v2).getByLabelText('Änderungen Version 2');
    expect(diff).toHaveTextContent(/Kritikalität: NON_SERIOUS → \S+/);
  });
});

describe('Folgedokument hinzufügen', () => {
  it('lädt ein Folgedokument mit Begründung hoch und empfiehlt Neu-Extraktion', async () => {
    const c = await faxCase();
    expect(c.canAddDocument).toBe(true);
    renderAs('dr.mueller', <AddFollowUpDocument c={c} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Folgedokument hinzufügen' }));
    await user.type(await screen.findByLabelText('Begründung (Pflichtfeld)'), 'Arztbrief der Klinik nachgereicht.');
    expect(lastButton('Hochladen')).toBeDisabled();
    await user.upload(screen.getByLabelText('Folgedokument auswählen'), new File(['Arztbrief'], 'Arztbrief.txt', { type: 'text/plain' }));
    await user.click(lastButton('Hochladen'));
    expect(await screen.findByLabelText('Folgedokument hinzugefügt')).toHaveTextContent('„Extraktion neu starten“ wird empfohlen');
    const after = await mockApi.getCase(c.id);
    expect(after.signals.at(-1)).toMatchObject({ linkType: 'FOLLOW_UP', title: 'Folgedokument: Arztbrief.txt' });
    expect(after.rerunExtractionHint).toContain('Extraktion neu starten');
  });
});
