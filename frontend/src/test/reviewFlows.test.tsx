import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { mockApi } from '../mock/mockApi';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { renderApp } from './renderApp';

const CASE_MEDICAL = 'CASE-101'; // AortaValve TX – MEDICAL_REVIEW
const CASE_RA = 'CASE-102'; // Jelmoran Tod – RA_REVIEW

async function asUser<T>(id: string, fn: () => Promise<T>) {
  setCurrentDemoUser(id);
  return fn();
}

describe('Medical Review', () => {
  it('erzwingt eine Begründung und leitet bei „Annehmen“ an RA weiter', async () => {
    const user = userEvent.setup();
    renderApp(`/cases/${CASE_MEDICAL}`, 'dr.mueller');
    const panel = await screen.findByLabelText('Medical Review');
    const save = within(panel).getByRole('button', { name: 'Entscheidung speichern' });
    expect(save).toBeDisabled();

    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Plausibel, Thrombose dokumentiert.');
    expect(save).toBeEnabled();
    await user.click(save);

    await waitFor(async () => expect((await asUser('dr.mueller', () => mockApi.getCase(CASE_MEDICAL))).status).toBe('RA_REVIEW'));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Entscheidung speichern' })).not.toBeInTheDocument());
  });

  it('zeigt bei „Ändern + Annehmen“ den Diff und speichert die menschliche Änderung', async () => {
    const user = userEvent.setup();
    renderApp(`/cases/${CASE_MEDICAL}`, 'dr.mueller');
    const panel = await screen.findByLabelText('Medical Review');
    await user.click(within(panel).getByRole('radio', { name: 'Ändern + Annehmen' }));
    const save = within(panel).getByRole('button', { name: 'Entscheidung speichern' });
    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Klappenthrombose mit Lot-Häufung – SPHT prüfen.');
    // ohne Änderung nicht speicherbar
    expect(save).toBeDisabled();

    await user.selectOptions(within(panel).getByRole('combobox', { name: /Meldekategorie/ }), 'SPHT');
    expect(within(panel).getByText('Änderungen gegenüber KI-Vorschlag')).toBeInTheDocument();
    expect(within(panel).getByText('Meldekategorie')).toBeInTheDocument();
    // Lernkreislauf: Korrekturgrund ist Pflicht, wenn ein KI-Wert geändert wird
    expect(save).toBeDisabled();
    await user.selectOptions(within(panel).getByRole('combobox', { name: 'Korrekturgrund' }), 'CATEGORY_WRONG');
    expect(save).toBeEnabled();
    await user.click(save);

    await waitFor(async () => {
      const c = await asUser('dr.mueller', () => mockApi.getCase(CASE_MEDICAL));
      expect(c.status).toBe('RA_REVIEW');
      expect(c.humanOverrides?.category).toBe('SPHT');
      expect(c.humanOverrides?.deadlineDays).toBe(2);
      expect(c.reviewDecisions.at(-1)?.changes?.length).toBeGreaterThan(0);
    });
  });

  it('zeigt Nicht-Reviewern kein Entscheidungspanel', async () => {
    renderApp(`/cases/${CASE_MEDICAL}`, 's.schmidt');
    expect(await screen.findByText(/wartet auf Medical Review/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Entscheidung speichern' })).not.toBeInTheDocument();
  });
});

describe('Medizinisch-technische Begründung', () => {
  it('zeigt die strukturierte KI-Begründung mit Quellen im Tab „KI-Bewertung“', async () => {
    const user = userEvent.setup();
    renderApp(`/cases/${CASE_MEDICAL}`, 's.schmidt');
    await user.click(await screen.findByRole('tab', { name: 'KI-Bewertung' }));
    expect(await screen.findByRole('heading', { name: 'Medizinisch-technische Begründung' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Kausalitätsbewertung \(MDCG 2023-3\)/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Fazit und Empfehlung/ })).toBeInTheDocument();
    expect(screen.getAllByText(/RMF-AV H-12/).length).toBeGreaterThan(0);
    expect(screen.getByText(/KI-Entwurf/)).toBeInTheDocument();
  });

  it('lässt die Begründung unter „Ändern + Annehmen“ bearbeiten und zeigt sie im Diff', async () => {
    const user = userEvent.setup();
    renderApp(`/cases/${CASE_MEDICAL}`, 'dr.mueller');
    const panel = await screen.findByLabelText('Medical Review');
    await user.click(within(panel).getByRole('radio', { name: 'Ändern + Annehmen' }));
    const editor = within(panel).getByRole('textbox', { name: /Medizinisch-technische Begründung/ });
    const original = (editor as HTMLTextAreaElement).value;
    expect(original).toMatch(/## Kausalitätsbewertung/);

    await user.type(editor, '{Enter}Ergänzung Reviewer: Explant angefordert.');
    const diff = within(panel).getByLabelText('Textänderungen');
    expect(within(diff).getByText(/Ergänzung Reviewer: Explant angefordert\./)).toBeInTheDocument();
    expect(diff.querySelector('[data-op="+"]')).not.toBeNull();

    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Begründung um Explantbefund ergänzt.');
    await user.selectOptions(within(panel).getByRole('combobox', { name: 'Korrekturgrund' }), 'NEW_INFORMATION');
    await user.click(within(panel).getByRole('button', { name: 'Entscheidung speichern' }));

    await waitFor(async () => {
      const c = await asUser('dr.mueller', () => mockApi.getCase(CASE_MEDICAL));
      expect(c.status).toBe('RA_REVIEW');
      expect(c.humanOverrides?.rationale).toBe(`${original}\nErgänzung Reviewer: Explant angefordert.`);
      expect(c.reviewDecisions.at(-1)?.changes?.map((x) => x.field)).toContain('rationale');
    });

    await user.click(screen.getByRole('tab', { name: 'KI-Bewertung' }));
    expect(await screen.findByText(/vom Medical Reviewer überarbeitet/)).toBeInTheDocument();
  });
});

describe('RA Review, Vier-Augen-Freigabe und Übermittlung', () => {
  it('erstellt Meldungsentwurf, blockiert Selbstfreigabe und übermittelt nach PRRC-Freigabe', async () => {
    const user = userEvent.setup();
    const first = renderApp(`/cases/${CASE_RA}`, 'j.keller');
    const panel = await screen.findByLabelText('RA Review');
    expect(within(panel).getByRole('radio', { name: 'Meldepflichtig – ja' })).toBeChecked();
    await user.type(within(panel).getByRole('textbox', { name: /Begründung/ }), 'Tod, möglicher Produktzusammenhang – MIR innerhalb 10 Tagen.');
    await user.click(within(panel).getByRole('button', { name: 'RA-Entscheidung speichern' }));

    const reportLink = await screen.findByRole('link', { name: /MIR Erstmeldung v1/ });
    const c = await asUser('j.keller', () => mockApi.getCase(CASE_RA));
    expect(c.status).toBe('REPORT_DRAFTED');
    const report = c.reports[0];
    expect(report.author).toBe('j.keller');
    expect(reportLink).toHaveAttribute('href', `/cases/${CASE_RA}/reports/${report.id}`);

    // Autor (RA + PRRC) darf nicht selbst freigeben
    await user.click(reportLink);
    expect(await screen.findByText('Vier-Augen-Prinzip')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Freigeben (PRRC)' })).toBeDisabled();
    first.unmount();

    // zweite Person (PRRC) gibt frei und übermittelt
    renderApp(`/cases/${CASE_RA}/reports/${report.id}`, 'dr.weber');
    const approve = await screen.findByRole('button', { name: 'Freigeben (PRRC)' });
    expect(approve).toBeEnabled();
    await user.click(approve);
    const submit = await screen.findByRole('button', { name: 'An Behörde übermitteln' });
    await user.click(submit);

    expect(await screen.findByText(/Meldung quittiert/, {}, { timeout: 8000 })).toBeInTheDocument();
    const done = await asUser('dr.weber', () => mockApi.getReport(CASE_RA, report.id));
    expect(done.status).toBe('ACKNOWLEDGED');
    expect(done.approvedBy).toBe('dr.weber');
    expect(done.submissions[0].ackCode).toBe('SUCCESS');
    expect(done.submissions[0].eudamedReference).toBeTruthy();
  }, 45000);

  it('lehnt Selbstfreigabe auch serverseitig (Mock-Backend) mit 403 ab', async () => {
    setCurrentDemoUser('j.keller');
    await mockApi.raReview(CASE_RA, { decision: 'REPORTABLE', reportType: 'MIR_INITIAL', jurisdictions: ['EU'], channels: ['EUDAMED'], justification: 'Meldepflichtig.' });
    const c = await mockApi.getCase(CASE_RA);
    await expect(mockApi.approveReport(CASE_RA, c.reports[0].id, {})).rejects.toMatchObject({ status: 403 });
  });
});

describe('Auditor', () => {
  it('sieht keine Review-Panels und kann die Ledger-Integrität prüfen', async () => {
    const user = userEvent.setup();
    renderApp(`/cases/${CASE_MEDICAL}`, 'k.becker');
    await screen.findByText(/wartet auf Medical Review/);
    expect(screen.queryByLabelText('Medical Review')).not.toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: 'Audit-Trail' }));
    await screen.findByRole('list', { name: 'Audit-Timeline' });
    await user.click(screen.getByRole('button', { name: 'Ledger-Integrität prüfen' }));
    expect(await screen.findByText('Ledger verifiziert')).toBeInTheDocument();
  });
});
