import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { CaseDetail } from '../api/types';
import { ApiError } from '../api/client';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { mockApi, resetMockStore } from '../mock/mockApi';
import { renderApp } from './renderApp';
import { fmtDiffValue } from '../labels';
import { changeFieldLabel } from '../review';
import { DissentResolutionField, ServerMessageText, sphtConflict } from '../components/Eval2Panels';

// Eval2/MDR – Backend-Vertrag v1 (docs/api-contract-eval2-mdr87.md); UI-Pflichtaktionen gegen den Mock.

async function as<T>(user: string, fn: () => Promise<T>) {
  setCurrentDemoUser(user);
  return fn();
}

async function findCase(pred: (c: CaseDetail) => boolean, user = 's.schmidt'): Promise<CaseDetail> {
  const list = await as(user, () => mockApi.listCases());
  for (const s of list) {
    const c = await as(user, () => mockApi.getCase(s.id));
    if (pred(c)) return c;
  }
  throw new Error('Demo-Fall nicht gefunden');
}

const codeOf = (e: unknown) => (e instanceof ApiError ? e.code : String(e));
const vigilance = (c: CaseDetail) => c.deadlines.find((d) => d.type === 'VIGILANCE_REPORT' && d.status === 'OPEN');
const dissentCase = () => findCase((c) => c.medicalAssessment?.dissent?.direction === 'VERIFIER_STRICTER' && c.status === 'MEDICAL_REVIEW');

describe('Eval2: gerichteter Dissens und Fristenschutz', () => {
  it('verlangt eine Dissens-Auflösung und speichert sie im Medical Review', async () => {
    const c = await dissentCase();
    expect(c.deadlineProtection?.protectiveDeadlineApplied).toBe(true);
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 'dr.mueller');
    const panel = await screen.findByLabelText('Medical Review');
    expect(within(panel).getByText('Verifier strenger')).toBeInTheDocument();
    // Rule-Namen aus dissent.primary/verifier und Schutzfrist werden lesbar angezeigt (§12.6)
    expect(screen.getAllByText(/Tod \/ unerw\. schwerw\. Verschlechterung/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION/)).toBeNull();
    expect(within(panel).getByText(/Art\. 2 Nr\. 58 MDR/)).toBeInTheDocument();
    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Re-Intervention dokumentiert.');
    const save = within(panel).getByRole('button', { name: 'Entscheidung speichern' });
    expect(save).toBeDisabled();
    await user.click(within(panel).getByRole('radio', { name: /^Verifier-Einstufung übernehmen/ }));
    expect(save).toBeEnabled();
    await user.click(save);
    await waitFor(async () => {
      const after = await as('dr.mueller', () => mockApi.getCase(c.id));
      expect(after.medicalAssessment?.dissent?.humanResolution).toBe('ADOPT_VERIFIER');
      expect(after.status).toBe('RA_REVIEW');
      expect(after.deadlineProtection?.pendingRelaxation ?? null).toBeNull();
    });
  });

  it('prüft die Vertragsfehler für Dissens-Auflösung', async () => {
    const c = await dissentCase();
    const j = 'Begründung des Reviewers.';
    expect(codeOf(await as('dr.mueller', () => mockApi.medicalReview(c.id, { action: 'ACCEPT', justification: j })).catch((e) => e))).toBe(
      'DISSENT_RESOLUTION_REQUIRED',
    );
    expect(
      codeOf(await as('dr.mueller', () => mockApi.medicalReview(c.id, { action: 'ACCEPT', justification: j, dissentResolution: 'OWN_ASSESSMENT' })).catch((e) => e)),
    ).toBe('DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED');
    expect(
      codeOf(
        await as('dr.mueller', () =>
          mockApi.medicalReview(c.id, { action: 'ACCEPT_WITH_CHANGES', justification: j, dissentResolution: 'KEEP_PRIMARY', changes: { category: 'SPHT' } }),
        ).catch((e) => e),
      ),
    ).toBe('DISSENT_RESOLUTION_CONFLICT');
  });

  it('Lockerung durch Medical Review wirkt erst nach RA-Bestätigung (Vier-Augen); 409 ohne Entscheidung', async () => {
    const c = await dissentCase();
    const before = vigilance(c)?.dueDate;
    const mr = await as('dr.mueller', () => mockApi.medicalReview(c.id, { action: 'ACCEPT', justification: 'Primäre Einstufung fachlich zutreffend.', dissentResolution: 'KEEP_PRIMARY' }));
    expect(mr.deadlineProtection?.pendingRelaxation?.status).toBe('PENDING_RA_CONFIRMATION');
    expect(mr.deadlineProtection?.pendingRelaxation?.source).toBe('DISSENT_RESOLUTION');
    expect(vigilance(mr)?.dueDate).toBe(before);

    const ra = await as('s.schmidt', () => mockApi.getCase(c.id));
    expect(ra.deadlineProtection?.pendingRelaxation?.canConfirm).toBe(true);
    const err = await as('s.schmidt', () =>
      mockApi.raReview(c.id, { decision: 'REPORTABLE', reportType: 'MIR_INITIAL', jurisdictions: [c.jurisdiction], channels: ['EUDAMED'], justification: 'Meldepflichtig.' }),
    ).catch((e) => e);
    expect(codeOf(err)).toBe('DEADLINE_CHANGE_CONFIRMATION_REQUIRED');
    expect((err as ApiError).body).toHaveProperty('deadlineImpact');

    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 's.schmidt');
    const panel = await screen.findByLabelText('RA Review');
    await user.type(within(panel).getByRole('textbox', { name: 'RA-Begründung' }), 'Meldepflichtig, strengere Frist bleibt.');
    const save = within(panel).getByRole('button', { name: 'RA-Entscheidung speichern' });
    expect(save).toBeDisabled();
    await user.click(within(panel).getByRole('radio', { name: 'Strengere Frist behalten (Lockerung ablehnen)' }));
    expect(save).toBeEnabled();
    await user.click(save);
    await waitFor(async () => {
      const after = await as('s.schmidt', () => mockApi.getCase(c.id));
      expect(after.status).not.toBe('RA_REVIEW');
      expect(after.deadlineProtection?.pendingRelaxation ?? null).toBeNull();
      expect(vigilance(after)?.dueDate).toBe(before);
    });
  });
});

describe('Eval2: SPHT-Entscheidung', () => {
  it('verlangt eine SPHT-Entscheidung; Verwerfen erzeugt nur eine vorgeschlagene Lockerung', async () => {
    const c = await findCase((x) => !!x.criticalityProposal?.sphtCheck?.decisionRequired);
    const before = vigilance(c)?.dueDate;
    expect(codeOf(await as('dr.mueller', () => mockApi.medicalReview(c.id, { action: 'ACCEPT', justification: 'Ohne SPHT.' })).catch((e) => e))).toBe(
      'SPHT_DECISION_REQUIRED',
    );
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 'dr.mueller');
    const panel = await screen.findByLabelText('Medical Review');
    await user.click(within(panel).getByRole('radio', { name: 'SPHT verwerfen' }));
    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Einzelfall, keine Häufung belegt.');
    await user.click(within(panel).getByRole('button', { name: 'Entscheidung speichern' }));
    await waitFor(async () => {
      const after = await as('dr.mueller', () => mockApi.getCase(c.id));
      expect(after.criticalityProposal?.sphtCheck?.status).toBe('REJECTED_BY_REVIEWER');
      expect(after.deadlineProtection?.pendingRelaxation?.source).toBe('SPHT_REJECTED');
      expect(vigilance(after)?.dueDate).toBe(before);
    });
  });

  it('REVIEW_REQUIRED: Kategorie ohne SPHT ist Lockerungsziel; CONFIRM setzt SPHT; sphtDecision ohne offenen Vorschlag → 422', async () => {
    const c = await findCase((x) => !!x.criticalityProposal?.sphtCheck?.decisionRequired);
    // v1.5: bei REVIEW_REQUIRED ist die Kategorie nie SPHT, proposedBy enthält Codes
    expect(c.criticalityProposal?.category).not.toBe('SPHT');
    expect(c.criticalityProposal?.sphtCheck?.proposedBy).toEqual(['RISK_AGENT']);
    const rejected = await as('dr.mueller', () =>
      mockApi.medicalReview(c.id, { action: 'ACCEPT', justification: 'Einzelfall, keine Häufung.', sphtDecision: 'REJECT' }),
    );
    const pr = rejected.deadlineProtection?.pendingRelaxation;
    expect(pr?.source).toBe('SPHT_REJECTED');
    expect(pr?.after?.[0]?.days).toBe(10);
    expect(pr?.after?.[0]?.deadlineType).toBe('DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION');
    expect(rejected.criticality).toBe('DEATH_OR_SERIOUS_DETERIORATION');
    expect(rejected.reviewDecisions.at(-1)?.sphtDecision).toBe('REJECT');
    resetMockStore();
    const c2 = await findCase((x) => !!x.criticalityProposal?.sphtCheck?.decisionRequired);
    const confirmed = await as('dr.mueller', () =>
      mockApi.medicalReview(c2.id, { action: 'ACCEPT', justification: 'Häufung im Quartal bestätigt.', sphtDecision: 'CONFIRM' }),
    );
    expect(confirmed.criticality).toBe('SPHT');
    expect(confirmed.reviewDecisions.at(-1)).toMatchObject({ action: 'ACCEPT_WITH_CHANGES', reasonCode: 'NEW_INFORMATION', sphtDecision: 'CONFIRM' });
    const other = await findCase((x) => x.status === 'MEDICAL_REVIEW' && !x.criticalityProposal?.sphtCheck?.decisionRequired, 'dr.mueller');
    expect(
      codeOf(await as('dr.mueller', () => mockApi.medicalReview(other.id, { action: 'ACCEPT', justification: 'Test.', sphtDecision: 'CONFIRM' })).catch((e) => e)),
    ).toBe('VALIDATION_ERROR');
  });
});

describe('Eval2: Kenntniszeitpunkt und fehlende Angaben', () => {
  it('zeigt Eingang/Kenntnis mit Grundlage und fordert fehlende Angaben gezielt nach – Frist läuft weiter', async () => {
    const c = await findCase((x) => x.status === 'MEDICAL_REVIEW' && (x.missingInformationItems ?? []).some((i) => i.key === 'LOT_NUMBER' && i.status === 'OPEN'));
    const before = vigilance(c)?.dueDate;
    expect(c.awareness?.basis).toBeTruthy();
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 'dr.mueller');
    expect((await screen.findAllByText('Eingangs- und Kenntniszeitpunkt')).length).toBeGreaterThan(0);
    const panel = await screen.findByLabelText('Medical Review');
    await user.click(within(panel).getByRole('radio', { name: 'Info nachfordern' }));
    await user.click(within(panel).getByRole('checkbox', { name: /Charge \/ Seriennummer/ }));
    await user.type(within(panel).getByRole('textbox', { name: 'Empfänger der Nachforderung' }), 'Melderin über Forum');
    await user.type(within(panel).getByRole('textbox', { name: /^Begründung/ }), 'Ohne Aggregatdaten nicht bewertbar.');
    await user.click(within(panel).getByRole('button', { name: 'Entscheidung speichern' }));
    await waitFor(async () => {
      const after = await as('dr.mueller', () => mockApi.getCase(c.id));
      expect(after.status).toBe('INFO_REQUESTED');
      expect(after.informationStatus).toBe('REQUESTED');
      expect(after.missingInformationItems?.find((i) => i.key === 'LOT_NUMBER')?.status).toBe('REQUESTED');
      expect(after.informationRequests?.at(-1)?.recipient).toBe('Melderin über Forum');
      expect(vigilance(after)?.dueDate).toBe(before);
    });
  });

  it('ein nachgereichtes Dokument erfüllt Angaben und führt zurück ins Medical Review', async () => {
    const c = await findCase((x) => x.status === 'MEDICAL_REVIEW' && (x.missingInformationItems ?? []).some((i) => i.key === 'LOT_NUMBER' && i.status === 'OPEN'));
    await as('dr.mueller', () => mockApi.medicalReview(c.id, { action: 'REQUEST_INFO', justification: 'Charge fehlt.', requestedItems: ['LOT_NUMBER'] }));
    const file = new File(['Charge CP-2311-044'], 'antwort.txt', { type: 'text/plain' });
    await as('dr.mueller', () => mockApi.addCaseDocument(c.id, file, { justification: 'Antwort der Melderin mit Chargennummer.', fulfillsItems: ['LOT_NUMBER'] }));
    const after = await as('dr.mueller', () => mockApi.getCase(c.id));
    expect(after.missingInformationItems?.find((i) => i.key === 'LOT_NUMBER')?.status).toBe('RECEIVED');
    expect(after.status).toBe('MEDICAL_REVIEW');
  });

  it('nimmt einen Fall mit Nachforderung per Begründung wieder auf (REACTIVATE)', async () => {
    const c = await findCase((x) => x.status === 'MEDICAL_REVIEW' && (x.missingInformationItems ?? []).some((i) => i.status === 'OPEN'));
    await as('dr.mueller', () => mockApi.medicalReview(c.id, { action: 'DEFER', justification: 'Vorerst zurückgestellt.' }));
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 'dr.mueller');
    await user.click(await screen.findByRole('button', { name: 'Wieder aufnehmen' }));
    const fields = await screen.findAllByLabelText('Begründung (Pflichtfeld)', {}, { timeout: 5000 });
    await user.type(fields.at(-1)!, 'Neue Erkenntnis, Bewertung fortsetzen.');
    await user.click(screen.getAllByRole('button', { name: 'Wieder aufnehmen' }).at(-1)!);
    await waitFor(async () => {
      const after = await as('dr.mueller', () => mockApi.getCase(c.id));
      expect(after.status).toBe('MEDICAL_REVIEW');
      expect(after.reviewDecisions.at(-1)?.action).toBe('REACTIVATE');
    });
  }, 30000);
});

describe('Eval2: RA/PRRC-Klärung vager Hinweise', () => {
  it('blockiert „nicht meldepflichtig“ bis zur Klärung; Klärung ändert weder Status noch Frist', async () => {
    const c = await findCase((x) => x.awarenessClarification?.status === 'PENDING');
    expect(c.status).toBe('RA_REVIEW');
    const before = vigilance(c)?.dueDate;
    expect(
      codeOf(await as('s.schmidt', () => mockApi.raReview(c.id, { decision: 'NOT_REPORTABLE', jurisdictions: [c.jurisdiction], channels: [], justification: 'Kein Vorkommnis.' })).catch((e) => e)),
    ).toBe('AWARENESS_CLARIFICATION_REQUIRED');
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 's.schmidt');
    const form = await screen.findByLabelText('Kenntnis klären');
    await user.click(within(form).getByRole('radio', { name: 'Im Zweifel' }));
    await user.type(within(form).getByRole('textbox', { name: 'Begründung Klärungsergebnis' }), 'Oberarzt nicht erreichbar, Ereignis nicht ausschließbar.');
    await user.click(within(form).getByRole('button', { name: 'Klärung speichern' }));
    await waitFor(async () => {
      const after = await as('s.schmidt', () => mockApi.getCase(c.id));
      expect(after.awarenessClarification?.status).toBe('RESOLVED');
      expect(after.awarenessClarification?.outcome).toBe('IN_DOUBT');
      expect(after.status).toBe('RA_REVIEW');
      expect(vigilance(after)?.dueDate).toBe(before);
    });
    expect(
      codeOf(await as('s.schmidt', () => mockApi.raReview(c.id, { decision: 'NOT_REPORTABLE', jurisdictions: [c.jurisdiction], channels: [], justification: 'Kein Vorkommnis.' })).catch((e) => e)),
    ).toBe('AWARENESS_IN_DOUBT_REPORT_REQUIRED');
  });
});

describe('Eval2: Meldungen', () => {
  it('unvollständige Erstmeldung braucht ausdrückliche Bestätigung im Vier-Augen-Weg', async () => {
    const c = await findCase((x) => x.reports.some((r) => r.status === 'DRAFT' && r.type === 'MIR_INITIAL'));
    const r = c.reports.find((x) => x.status === 'DRAFT' && x.type === 'MIR_INITIAL')!;
    const sections = r.sections.map((s) => ({ ...s, fields: s.fields.map((f) => ({ ...f })) }));
    const narrative = sections.find((s) => s.key === '4')?.fields.find((f) => f.key === 'narrative');
    expect(narrative).toBeDefined();
    narrative!.value = '';
    const upd = await as(r.author, () => mockApi.updateReport(c.id, r.id, { sections }));
    expect(upd.completeness?.complete).toBe(false);
    const err = await as('dr.weber', () => mockApi.approveReport(c.id, r.id, {})).catch((e) => e);
    expect((err as ApiError).status).toBe(422);

    const user = userEvent.setup();
    renderApp(`/cases/${c.id}/reports/${r.id}`, 'dr.weber');
    expect(await screen.findByLabelText('Unvollständige Meldung')).toBeInTheDocument();
    const approve = screen.getByRole('button', { name: /^Freigeben/ });
    expect(approve).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: /unvollständige Meldung/ }));
    await user.type(screen.getByRole('textbox', { name: 'Begründung der unvollständigen Einreichung' }), 'Fristwahrung, Explantbefund folgt.');
    expect(approve).toBeEnabled();
    await user.click(approve);
    await waitFor(async () => {
      const after = await as('dr.weber', () => mockApi.getReport(c.id, r.id));
      expect(after.status).toBe('APPROVED');
      expect(after.incompleteAcknowledged?.by).toBe('dr.weber');
    });
  });

  it('zeigt die verknüpfte Folgemeldung und verhindert eine zweite offene', async () => {
    const c = await findCase((x) => x.reports.some((r) => r.type === 'MIR_FOLLOWUP' && !!r.parentReportId));
    const fu = c.reports.find((r) => r.type === 'MIR_FOLLOWUP')!;
    expect(fu.sequence).toBe(1);
    const parent = c.reports.find((r) => r.id === fu.parentReportId)!;
    expect(parent.followUpReportIds).toContain(fu.id);
    expect(parent.canCreateFollowUp).toBe(false);
    expect(parent.followUpBlock).toBe('FOLLOW_UP_ALREADY_OPEN');
    const err = await as('s.schmidt', () => mockApi.createFollowUpReport(c.id, parent.id, { reportType: 'MIR_FINAL', reason: 'Abschlussbericht.' })).catch((e) => e);
    expect(codeOf(err)).toBe('FOLLOW_UP_ALREADY_OPEN');
    renderApp(`/cases/${c.id}/reports/${fu.id}`, 's.schmidt');
    expect(await screen.findByText('Meldungskette')).toBeInTheDocument();
    expect(screen.getByText(/Explantanalyse/)).toBeInTheDocument();
  });

  it('legt nach bestätigter Folgemeldung über die UI eine weitere verknüpfte Meldung an', async () => {
    const c0 = await findCase((x) => x.reports.some((r) => r.type === 'MIR_FOLLOWUP' && r.status === 'DRAFT'));
    const fu0 = c0.reports.find((r) => r.type === 'MIR_FOLLOWUP' && r.status === 'DRAFT')!;
    await as('dr.weber', () => mockApi.approveReport(c0.id, fu0.id, { acknowledgeIncomplete: true, incompleteJustification: 'Fristwahrung im Test.' }));
    await as('s.schmidt', () => mockApi.submitReport(c0.id, fu0.id));
    await waitFor(
      async () => {
        const x = await as('s.schmidt', () => mockApi.getCase(c0.id));
        expect(x.status).toBe('ACKNOWLEDGED');
        expect(x.deadlines.some((d) => d.type === 'FOLLOW_UP' && d.status === 'OPEN')).toBe(true);
      },
      { timeout: 10000 },
    );
    const c = await as('s.schmidt', () => mockApi.getCase(c0.id));
    const r = c.reports.find((x) => x.id === fu0.id)!;
    expect(r.canCreateFollowUp).toBe(true);
    expect(r.followUpBlock).toBeNull();
    // v1.1: Kette linear – Folgemeldung nur am neuesten Bericht
    const initial = c.reports.find((x) => x.id === r.parentReportId)!;
    expect(initial.followUpBlock).toBe('NOT_LATEST_IN_CHAIN');
    const errLatest = await as('s.schmidt', () => mockApi.createFollowUpReport(c.id, initial.id, { reportType: 'MIR_FINAL', reason: 'Abschlussbericht.' })).catch((e) => e);
    expect(codeOf(errLatest)).toBe('FOLLOW_UP_NOT_ALLOWED');
    expect((errLatest as ApiError).body?.reasonCode).toBe('NOT_LATEST_IN_CHAIN');
    // Grund ist rollenunabhängig sichtbar (Medical Reviewer darf nicht anlegen)
    const asMed = await as('dr.mueller', () => mockApi.getReport(c.id, initial.id));
    expect(asMed.followUpBlock).toBe('NOT_LATEST_IN_CHAIN');
    expect(asMed.canCreateFollowUp).toBe(false);
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}/reports/${r.id}`, 's.schmidt');
    await user.click(await screen.findByRole('button', { name: 'Folge-/Abschlussmeldung anlegen' }));
    const reason = (await screen.findAllByLabelText('Anlass der Folgemeldung')).find((e) => e.tagName === 'TEXTAREA') as HTMLTextAreaElement;
    await user.type(reason, 'Herstelleruntersuchung abgeschlossen.');
    const btns = screen.getAllByText('Anlegen').map((e) => e.closest('button')).filter(Boolean) as HTMLButtonElement[];
    await user.click(btns[btns.length - 1]);
    await waitFor(async () => {
      const after = await as('s.schmidt', () => mockApi.getCase(c.id));
      const fu = after.reports.find((x) => x.parentReportId === r.id);
      expect(fu?.followUpReason).toBe('Herstelleruntersuchung abgeschlossen.');
      expect(fu?.sequence).toBe(2);
      expect(after.status).toBe('REPORT_DRAFTED');
    });
  }, 30000);
});

describe('Eval2: Änderungsvergleich mit echten Backend-Werten', () => {
  it('übersetzt Regelwerk-Kategorien und snake_case-Feldnamen', () => {
    expect(fmtDiffValue('DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION')).not.toMatch(/_/);
    expect(fmtDiffValue('OTHER_SERIOUS_INCIDENT')).not.toMatch(/_/);
    expect(fmtDiffValue(15)).toBe('15');
    expect(changeFieldLabel('deadline_days')).toBe(changeFieldLabel('deadlineDays'));
    expect(changeFieldLabel('deadline_days')).not.toBe('deadline_days');
  });
});

describe('Eval2 R2a: Dissens-Auflösung', () => {
  const withDissent = (dissent: Record<string, unknown>) => ({ medicalAssessment: { dissent } }) as unknown as CaseDetail;

  it('zeigt die Auswahl auch bei direction NONE, wenn resolutionRequired gesetzt ist', () => {
    render(<DissentResolutionField c={withDissent({ direction: 'NONE', resolutionRequired: true, adoptVerifierCategory: 'SERIOUS_INCIDENT' })} value="" onChange={() => {}} />);
    expect(screen.getByRole('radio', { name: /^Verifier-Einstufung übernehmen/ })).toBeEnabled();
    expect(screen.getByRole('radio', { name: /Eigene/ })).toBeInTheDocument();
  });

  it('deaktiviert ADOPT_VERIFIER, wenn adoptVerifierCategory null ist', () => {
    render(<DissentResolutionField c={withDissent({ direction: 'VERIFIER_STRICTER', resolutionRequired: true, adoptVerifierCategory: null })} value="" onChange={() => {}} />);
    expect(screen.getByRole('radio', { name: /^Verifier-Einstufung übernehmen/ })).toBeDisabled();
    expect(screen.getByText(/keine Kategorie ableiten/)).toBeInTheDocument();
  });

  it('blendet die Auswahl nach erfolgter Auflösung aus', () => {
    const { container } = render(
      <DissentResolutionField c={withDissent({ direction: 'NONE', resolutionRequired: true, humanResolution: 'KEEP_PRIMARY' })} value="" onChange={() => {}} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe('Eval2 R3: SPHT-Vorprüfung und Servertexte', () => {
  const withDissent = { medicalAssessment: { dissent: { resolutionRequired: true } }, criticalityProposal: { sphtCheck: { decisionRequired: true } } } as unknown as CaseDetail;

  it('CONFIRM bei Verifier-Dissens nur mit OWN_ASSESSMENT; Widersprüche zu den Änderungen werden erkannt', () => {
    expect(sphtConflict(withDissent, 'CONFIRM', 'KEEP_PRIMARY', 'ACCEPT', {})).toBe('confirmNeedsOwn');
    expect(sphtConflict(withDissent, 'CONFIRM', 'ADOPT_VERIFIER', 'ACCEPT', {})).toBe('confirmNeedsOwn');
    expect(sphtConflict(withDissent, 'CONFIRM', 'OWN_ASSESSMENT', 'ACCEPT_WITH_CHANGES', { category: 'SPHT' })).toBeNull();
    expect(sphtConflict(withDissent, 'REJECT', 'KEEP_PRIMARY', 'ACCEPT_WITH_CHANGES', { deadlineDays: 2 })).toBe('rejectWithSpht');
    expect(sphtConflict(withDissent, 'CONFIRM', 'OWN_ASSESSMENT', 'ACCEPT_WITH_CHANGES', { spht: false })).toBe('confirmWithoutSpht');
  });

  it('übersetzt die kommagetrennten proposedBy-Codes einzeln', () => {
    render(<ServerMessageText m={{ messageCode: 'SPHT_CRITERION_OPEN_AGENT_ONLY', messageParams: { proposedBy: 'MEDICAL_AGENT,RISK_AGENT' } }} />);
    expect(screen.getByText(/SPHT nur von/).textContent).not.toMatch(/_AGENT/);
  });
});

describe('Eval2 R4: bereits gemeldet und RA-Korrekturgrund', () => {
  it('rendert eine bestätigte Dublette ohne EUDAMED-Referenz', () => {
    render(<ServerMessageText m={{ messageCode: 'ALREADY_REPORTED_DUPLICATE_LINK', messageParams: { caseNumber: 'PMS-1', eudamedReference: null } }} />);
    expect(screen.getByText(/noch keine EUDAMED-Referenz/)).toBeInTheDocument();
    expect(screen.queryByText(/null/)).toBeNull();
  });

  it('bestätigt einen möglichen Abgleich per Begründung als Dublette (DUPLICATE_OF)', async () => {
    resetMockStore();
    const c = await findCase((x) => x.alreadyReported?.status === 'POSSIBLE_MATCH');
    const target = c.alreadyReported!.matchedCaseId!;
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 's.schmidt');
    await user.click(await screen.findByRole('button', { name: 'Als Dublette bestätigen' }));
    await screen.findByText('Dublette bestätigen', {}, { timeout: 5000 });
    const boxes = await screen.findAllByLabelText('Begründung (Pflichtfeld)', {}, { timeout: 5000 });
    await user.type(boxes[boxes.length - 1], 'Gleicher Patient, gleiches Ereignis.');
    const confirms = screen.getAllByRole('button', { name: 'Als Dublette bestätigen' });
    await user.click(confirms[confirms.length - 1]);
    await waitFor(async () => {
      const after = await as('s.schmidt', () => mockApi.getCase(c.id));
      expect(after.alreadyReported?.status).toBe('CONFIRMED_DUPLICATE');
      expect(after.links?.some((l) => l.linkType === 'DUPLICATE_OF' && l.targetId === target && l.status === 'ACTIVE')).toBe(true);
      expect(after.status).toBe(c.status);
    });
  }, 30000);

  it('verlangt einen Korrekturgrund, wenn RA vom Vorschlag reportability.proposal abweicht', async () => {
    resetMockStore();
    const c = await findCase((x) => x.status === 'RA_REVIEW' && !!x.criticalityProposal?.deadlineDays && !x.awarenessClarification?.required && !x.deadlineProtection?.pendingRelaxation);
    const user = userEvent.setup();
    renderApp(`/cases/${c.id}`, 's.schmidt');
    const panel = await screen.findByLabelText('RA Review');
    expect(within(panel).getByRole('combobox', { name: 'Korrekturgrund' })).not.toBeRequired();
    await user.click(within(panel).getByRole('radio', { name: 'Nicht meldepflichtig' }));
    expect(within(panel).getByRole('combobox', { name: 'Korrekturgrund' })).toBeRequired();
  });
});