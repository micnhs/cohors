/**
 * Eval2/MDR-Bausteine gemäß Backend-Vertrag v1 (docs/api-contract-eval2-mdr87.md, Typen in api/eval2Types.ts).
 * Die Bausteine rendern nur, wenn das Backend die Felder liefert. Fachregeln (Dissens-Richtung, Schutzfristen,
 * Pflichtangaben, Vollständigkeit) rechnet ausschließlich das Backend; Pflicht und Aktionen kommen aus Backend-Flags.
 * Grundsatz: Fehlende Angaben halten die Meldefrist weder an noch verschieben sie sie.
 */
import { useState, type ReactNode } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Badge,
  Body1Strong,
  Button,
  Card,
  Checkbox,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Radio,
  RadioGroup,
  Select,
  Text,
  Textarea,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import type { CaseDetail, DeadlineImpact, RegulatoryReport } from '../api/types';
import {
  AWARENESS_CLARIFICATION_OUTCOMES,
  DISSENT_RESOLUTIONS,
  MISSING_INFO_KEYS,
  type AwarenessClarificationOutcome,
  type DeadlineRef,
  type DissentResolution,
  type FollowUpReportType,
  type MissingInformationItem,
  type ServerMessage,
  type SphtDecision,
} from '../api/eval2Types';
import { criticalityLabel, fmtDateTime, reportTypeLabel, ruleDeadlineLabel, sourceLabel } from '../labels';
import { changeFieldLabel } from '../review';
import { AppLink, ErrorBar, KeyValues, Section, useUi } from './ui';
import { Markdown } from './Markdown';
import { isApiError } from '../api/errors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { JustificationDialog } from './JustificationDialog';

const MIN = 5;

function useInvalidateCase(caseId: string) {
  const qc = useQueryClient();
  return () => {
    for (const k of [['case', caseId], ['audit', caseId], ['cases'], ['kpis'], ['alerts'], ['deadlines'], ['report']]) void qc.invalidateQueries({ queryKey: k });
  };
}

// ---------------- Servertexte ----------------

/** Rendert einen regelbasierten Servertext (messageCode + Parameter) über i18n `case:eval2.msg.*`. */
export function ServerMessageText({ m }: { m: ServerMessage }) {
  const { t } = useTranslation('case');
  const params = { ...(m.messageParams ?? {}) } as Record<string, unknown>;
  // v1.6: bestätigte Dublette ohne übermittelte EUDAMED-Referenz → Text ohne Referenz
  const code = m.messageCode === 'ALREADY_REPORTED_DUPLICATE_LINK' && !params.eudamedReference ? 'ALREADY_REPORTED_DUPLICATE_LINK_NO_REF' : m.messageCode;
  for (const [k, v] of Object.entries(params)) {
    if (Array.isArray(v)) params[k] = v.join(', ');
    else if (v === null || v === undefined) params[k] = '–';
  }
  if (typeof params.source === 'string') params.source = t(`eval2.blockedSource.${params.source}`, { defaultValue: params.source });
  if (typeof params.sourceType === 'string') params.sourceType = sourceLabel[params.sourceType as never] ?? params.sourceType;
  // v1.5: proposedBy = kommagetrennte Codes (MEDICAL_AGENT,RISK_AGENT,…)
  if (typeof params.proposedBy === 'string')
    params.proposedBy = params.proposedBy
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean)
      .map((x) => t(`eval2.spht.proposer.${x}`, { defaultValue: x }))
      .join(', ');
  return <>{t(`eval2.msg.${code}`, { ...params, defaultValue: m.messageCode })}</>;
}

function MessageList({ items }: { items?: ServerMessage[] | null }) {
  if (!items?.length) return null;
  return (
    <ul>
      {items.map((m, i) => (
        <li key={`${m.messageCode}-${i}`}>
          <ServerMessageText m={m} />
        </li>
      ))}
    </ul>
  );
}

function refText(r: DeadlineRef) {
  return `${r.jurisdiction} · ${ruleDeadlineLabel[r.deadlineType] ?? r.deadlineType}${r.days != null ? ` (${r.days} d)` : ''}${r.dueDate ? ` – ${fmtDateTime(r.dueDate)}` : ''}`;
}

function RefList({ refs, emptyText }: { refs: DeadlineRef[]; emptyText: string }) {
  if (!refs.length) return <Text>{emptyText}</Text>;
  return (
    <ul>
      {refs.map((r, i) => (
        <li key={`${r.jurisdiction}-${r.deadlineType}-${i}`}>{refText(r)}</li>
      ))}
    </ul>
  );
}

/** Übersetzt bekannte Eval2-Fehlercodes (§10) in einen lokalisierten Hinweis; zusätzlich zur ErrorBar. */
export function Eval2ErrorHint({ error }: { error: unknown }) {
  const { t } = useTranslation('case');
  if (!isApiError(error) || !error.code) return null;
  const key = `eval2.errors.${error.code}`;
  const body = (error.body ?? {}) as Record<string, unknown>;
  const reason = typeof body.reasonCode === 'string' ? t(`eval2.followUpReason.${body.reasonCode}`, { defaultValue: body.reasonCode }) : '';
  const text = t(key, { reason, defaultValue: '' });
  if (!text) return null;
  const missing = Array.isArray(body.missingFields)
    ? (body.missingFields as unknown[]).map((f) => (typeof f === 'string' ? f : String((f as { label?: string; key?: string })?.label ?? (f as { key?: string })?.key ?? '')))
    : [];
  return (
    <MessageBar intent="error" aria-label={t('eval2.errorTitle')}>
      <MessageBarBody>
        {text}
        {missing.length > 0 && ` (${missing.join(', ')})`}
      </MessageBarBody>
    </MessageBar>
  );
}

// ---------------- R1 Fristenschutz ----------------

export function DeadlineProtectionCard({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const p = c.deadlineProtection;
  if (!p) return null;
  const pr = p.pendingRelaxation;
  const lc = p.lastConfirmedRelaxation;
  const blocked = p.blockedRelaxations ?? [];
  if (!p.protectiveDeadlineApplied && !pr && !lc && !blocked.length && !p.reasons?.length) return null;
  return (
    <Section title={t('eval2.protection.title')}>
      <div className={s.sectionGap} aria-label={t('eval2.protection.title')}>
        {p.protectiveDeadlineApplied && (
          <MessageBar intent="warning">
            <MessageBarBody>
              {t('eval2.protection.applied', {
                type: p.protectiveDeadlineType ? (ruleDeadlineLabel[p.protectiveDeadlineType] ?? p.protectiveDeadlineType) : '–',
                days: p.protectiveDeadlineDays ?? '–',
                proposal: p.proposalDeadlineType ? (ruleDeadlineLabel[p.proposalDeadlineType] ?? p.proposalDeadlineType) : t('eval2.protection.noDeadline'),
              })}
            </MessageBarBody>
          </MessageBar>
        )}
        <MessageList items={p.reasons} />
        {pr && (
          <Card appearance="outline" aria-label={t('eval2.protection.pendingTitle')}>
            <Text weight="semibold">{t('eval2.protection.pendingTitle')}</Text>
            <Text size={200}>
              <ServerMessageText m={{ messageCode: 'DEADLINE_RELAXATION_PENDING' }} />
            </Text>
            <Text size={200}>
              {t('eval2.protection.proposed', {
                source: t(`eval2.protection.source.${pr.source}`, { defaultValue: pr.source }),
                by: pr.proposedByName ?? pr.proposedBy,
                at: fmtDateTime(pr.proposedAt),
              })}
            </Text>
            {pr.justification && <Text size={200}>{pr.justification}</Text>}
            <div className={s.grid2}>
              <div>
                <Body1Strong>{t('eval2.protection.before')}</Body1Strong>
                <RefList refs={pr.before} emptyText="–" />
              </div>
              <div>
                <Body1Strong>{t('eval2.protection.after')}</Body1Strong>
                <RefList refs={pr.after} emptyText={t('eval2.protection.noDeadline')} />
              </div>
            </div>
          </Card>
        )}
        {lc && (
          <Text size={200}>
            {t('eval2.protection.lastConfirmed', { by: lc.confirmedByName ?? lc.confirmedBy, at: fmtDateTime(lc.confirmedAt) })}: {lc.justification}
          </Text>
        )}
        {!!blocked.length && (
          <div>
            <Body1Strong>{t('eval2.protection.blocked')}</Body1Strong>
            <ul>
              {blocked.map((b, i) => (
                <li key={`${b.at}-${i}`}>
                  {fmtDateTime(b.at)} – <ServerMessageText m={{ messageCode: 'DEADLINE_RELAXATION_BLOCKED', messageParams: { source: b.source } }} />{' '}
                  ({b.before.map(refText).join('; ') || '–'} → {b.after.map(refText).join('; ') || t('eval2.protection.noDeadline')})
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Section>
  );
}

/** RA Review: ausdrückliche Wahl bei anstehender Fristlockerung (true = bestätigen, false = strengere Frist behalten). */
export function RelaxationChoiceField({
  c,
  value,
  onChange,
  forceVisible,
}: {
  c: CaseDetail;
  value: 'confirm' | 'keep' | '';
  onChange: (v: 'confirm' | 'keep' | '') => void;
  forceVisible?: boolean;
}) {
  const { t } = useTranslation('case');
  const pr = c.deadlineProtection?.pendingRelaxation;
  if (!pr && !forceVisible) return null;
  const canConfirm = pr ? pr.canConfirm : true;
  return (
    <Field
      label={t('eval2.protection.choiceLabel')}
      required
      validationState={!value ? 'warning' : 'none'}
      validationMessage={!value ? t('eval2.protection.choiceRequired') : !canConfirm ? t('eval2.protection.cannotConfirm') : undefined}
    >
      <RadioGroup value={value} onChange={(_, d) => onChange(d.value as 'confirm' | 'keep')} aria-label={t('eval2.protection.choiceLabel')}>
        <Radio value="keep" label={t('eval2.protection.keep')} />
        <Radio value="confirm" label={t('eval2.protection.confirm')} disabled={!canConfirm} />
      </RadioGroup>
    </Field>
  );
}

/** Tabelle der Fristwirkung aus deadlineImpact.items (409/422-Antworten). */
export function DeadlineImpactItems({ impact }: { impact?: DeadlineImpact | null }) {
  const { t } = useTranslation('case');
  if (!impact?.items?.length) return null;
  return (
    <ul aria-label={t('eval2.impact.title')}>
      {impact.items.map((it, i) => (
        <li key={`${it.jurisdiction}-${it.deadlineType}-${i}`}>
          <Badge appearance="tint" color={it.effect === 'RELAXED' || it.effect === 'REMOVED' ? 'danger' : it.effect === 'SHORTENED' ? 'warning' : 'informative'}>
            {t(`eval2.impact.effect.${it.effect}`)}
          </Badge>{' '}
          {it.previousJurisdiction ? `${it.previousJurisdiction} → ` : ''}
          {it.jurisdiction} · {ruleDeadlineLabel[it.deadlineType] ?? it.deadlineType}
          {it.targetDeadlineType && it.targetDeadlineType !== it.deadlineType ? ` → ${ruleDeadlineLabel[it.targetDeadlineType] ?? it.targetDeadlineType}` : ''}:{' '}
          {it.before ? fmtDateTime(it.before) : '–'} → {it.after ? fmtDateTime(it.after) : t('eval2.protection.noDeadline')}
        </li>
      ))}
    </ul>
  );
}

// ---------------- M1 Gerichteter Verifier-Dissens ----------------

export function DissentDirectionDetail({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const d = c.medicalAssessment?.dissent;
  if (!d || (!d.direction && !d.primaryRationale && !d.verifierRationale)) return null;
  const dirIntent = d.direction === 'VERIFIER_STRICTER' ? 'danger' : d.direction === 'VERIFIER_LAXER' ? 'warning' : 'informative';
  return (
    <div className={s.sectionGap} aria-label={t('eval2.dissent.title')}>
      {d.direction && (
        <div className={s.row}>
          <Text weight="semibold">{t('eval2.dissent.direction')}:</Text>
          <Badge appearance="filled" color={dirIntent}>
            {t(`eval2.dissent.dir.${d.direction}`)}
          </Badge>
          {Object.entries(d.fieldDirections ?? {}).map(([f, dir]) => (
            <Badge key={f} appearance="outline">
              {changeFieldLabel(f)}: {t(`eval2.dissent.fieldDir.${dir}`)}
            </Badge>
          ))}
          {d.underReportingRisk && (
            <Badge appearance="filled" color="danger">
              {t('eval2.dissent.underReportingRisk')}
            </Badge>
          )}
        </div>
      )}
      {d.resolutionRequired && !d.humanResolution && (
        <MessageBar intent="warning">
          <MessageBarBody>{t('eval2.dissent.resolutionRequired')}</MessageBarBody>
        </MessageBar>
      )}
      {d.protectiveDeadlineApplied && (
        <MessageBar intent="warning">
          <MessageBarBody>
            <ServerMessageText m={{ messageCode: 'DEADLINE_PROTECTION_VERIFIER_STRICTER', messageParams: { days: d.protectiveDeadlineDays } }} />
          </MessageBarBody>
        </MessageBar>
      )}
      <div className={s.grid2}>
        <Card appearance="outline">
          <Text weight="semibold">{t('eval2.dissent.primaryRationale')}</Text>
          <Markdown>{d.primaryRationale || '–'}</Markdown>
        </Card>
        <Card appearance="outline">
          <Text weight="semibold">{t('eval2.dissent.verifierRationale')}</Text>
          <Markdown>{d.verifierRationale || '–'}</Markdown>
        </Card>
      </div>
      {d.humanResolution && (
        <Text size={200}>
          {t('eval2.dissent.resolved', {
            resolution: t(`eval2.dissent.res.${d.humanResolution}`),
            by: d.resolvedByName ?? d.resolvedBy ?? '–',
            at: fmtDateTime(d.resolvedAt),
          })}
          {d.resolutionJustification ? `: ${d.resolutionJustification}` : ''}
        </Text>
      )}
    </div>
  );
}

/** Auswahl der Dissens-Auflösung im Medical Review; Pflicht, wenn das Backend resolutionRequired setzt. */
export function DissentResolutionField({
  c,
  value,
  onChange,
}: {
  c: CaseDetail;
  value: DissentResolution | '';
  onChange: (v: DissentResolution | '') => void;
}) {
  const { t } = useTranslation('case');
  const d = c.medicalAssessment?.dissent;
  if (!d || d.humanResolution) return null;
  const required = !!d.resolutionRequired;
  // Auch bei direction NONE (Dissens nur in DIFFERENT-Feldern) anzeigen, sonst blockiert dissentResolutionMissing ohne Auswahl.
  if (!required && (!d.direction || d.direction === 'NONE')) return null;
  const adoptDisabled = d.adoptVerifierCategory === null;
  return (
    <Field
      label={t('eval2.dissent.resolutionLabel')}
      required={required}
      validationState={required && !value ? 'warning' : 'none'}
      validationMessage={required && !value ? t('eval2.dissent.resolutionRequired') : value === 'OWN_ASSESSMENT' ? t('eval2.dissent.ownHint') : undefined}
    >
      <RadioGroup value={value} onChange={(_, x) => onChange(x.value as DissentResolution)} aria-label={t('eval2.dissent.resolutionLabel')}>
        {DISSENT_RESOLUTIONS.map((r) => (
          <Radio
            key={r}
            value={r}
            disabled={r === 'ADOPT_VERIFIER' && adoptDisabled}
            label={
              r === 'ADOPT_VERIFIER' && d.adoptVerifierCategory
                ? `${t(`eval2.dissent.res.${r}`)} (${criticalityLabel[d.adoptVerifierCategory]})`
                : t(`eval2.dissent.res.${r}`)
            }
          />
        ))}
      </RadioGroup>
      {adoptDisabled && <Text size={200}>{t('eval2.errors.DISSENT_ADOPT_NOT_DERIVABLE')}</Text>}
    </Field>
  );
}

const ACCEPTING = new Set(['ACCEPT', 'ACCEPT_WITH_CHANGES']);

export function dissentResolutionMissing(c: CaseDetail, value: DissentResolution | '', action: string) {
  const d = c.medicalAssessment?.dissent;
  return !!d?.resolutionRequired && !d.humanResolution && !value && ACCEPTING.has(action);
}

// ---------------- M4 SPHT ----------------

export function SphtCheckDetail({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const sc = c.criticalityProposal?.sphtCheck;
  if (!sc || (!sc.proposed && sc.status === 'NOT_PROPOSED')) return null;
  const sb = sc.statisticsBasis;
  return (
    <div className={s.sectionGap} aria-label={t('eval2.spht.title')}>
      <div className={s.row}>
        <Text weight="semibold">{t('eval2.spht.title')}:</Text>
        <Badge appearance="filled" color={sc.status === 'REVIEW_REQUIRED' ? 'warning' : sc.status === 'REJECTED_BY_REVIEWER' ? 'informative' : 'danger'}>
          {t(`eval2.spht.status.${sc.status}`)}
        </Badge>
        {(sc.proposedBy ?? []).map((p) => (
          <Badge key={p} appearance="outline">
            {t(`eval2.spht.proposer.${p}`)}
          </Badge>
        ))}
      </div>
      {!!sc.criteriaMet?.length && (
        <div>
          <Body1Strong>{t('eval2.spht.criteriaMet')}</Body1Strong>
          <MessageList items={sc.criteriaMet} />
        </div>
      )}
      {!!sc.criteriaOpen?.length && (
        <div>
          <Body1Strong>{t('eval2.spht.criteriaOpen')}</Body1Strong>
          <MessageList items={sc.criteriaOpen} />
        </div>
      )}
      {sb && (
        <Text size={200}>
          {t('eval2.spht.stats', {
            cluster: sb.sameLotClusterSize ?? '–',
            window: sb.clusterWindowDays ?? '–',
            rate: sb.ratePer1000 ?? '–',
            baseline: sb.baselineRatePer1000 ?? '–',
            p: sb.pValue ?? '–',
          })}
          {sb.source ? ` · ${t('eval2.spht.source', { source: sb.source === 'FABRIC' ? 'Microsoft Fabric' : 'Azure SQL' })}` : ''}
        </Text>
      )}
      {sc.decision && (
        <Text size={200}>
          {t('eval2.spht.decided', { decision: t(`eval2.spht.decision.${sc.decision}`), by: sc.decidedByName ?? sc.decidedBy ?? '–', at: fmtDateTime(sc.decidedAt) })}
          {sc.justification ? `: ${sc.justification}` : ''}
        </Text>
      )}
    </div>
  );
}

export function SphtDecisionField({ c, value, onChange }: { c: CaseDetail; value: SphtDecision | ''; onChange: (v: SphtDecision | '') => void }) {
  const { t } = useTranslation('case');
  const sc = c.criticalityProposal?.sphtCheck;
  if (!sc?.decisionRequired) return null;
  return (
    <Field
      label={t('eval2.spht.decisionLabel')}
      required
      validationState={!value ? 'warning' : 'none'}
      validationMessage={!value ? t('eval2.spht.decisionRequired') : value === 'REJECT' ? t('eval2.spht.rejectHint') : undefined}
    >
      <RadioGroup value={value} onChange={(_, d) => onChange(d.value as SphtDecision)} aria-label={t('eval2.spht.decisionLabel')}>
        {(['CONFIRM', 'REJECT'] as const).map((x) => (
          <Radio key={x} value={x} label={t(`eval2.spht.decision.${x}`)} />
        ))}
      </RadioGroup>
    </Field>
  );
}

export function sphtDecisionMissing(c: CaseDetail, value: SphtDecision | '', action: string) {
  return !!c.criticalityProposal?.sphtCheck?.decisionRequired && !value && ACCEPTING.has(action);
}

/**
 * v1.5 §4/§17: lokale Vorprüfung der Widersprüche, die der Server mit 422 ablehnt.
 * Liefert einen i18n-Schlüssel unter `case:eval2.spht.conflict.*` oder null.
 */
export function sphtConflict(
  c: CaseDetail,
  value: SphtDecision | '',
  dissentResolution: DissentResolution | '',
  action: string,
  changes: { spht?: boolean; serious?: boolean; category?: string | null; deadlineDays?: number | null },
): string | null {
  if (!value || !ACCEPTING.has(action)) return null;
  const d = c.medicalAssessment?.dissent;
  const dissentOpen = !!d?.resolutionRequired && !d.humanResolution;
  if (value === 'CONFIRM' && dissentOpen && (dissentResolution === 'KEEP_PRIMARY' || dissentResolution === 'ADOPT_VERIFIER')) return 'confirmNeedsOwn';
  if (action !== 'ACCEPT_WITH_CHANGES') return null;
  if (value === 'REJECT' && (changes.spht === true || changes.category === 'SPHT' || changes.deadlineDays === 2)) return 'rejectWithSpht';
  if (
    value === 'CONFIRM' &&
    (changes.spht === false || changes.serious === false || (changes.category != null && changes.category !== 'SPHT') || (changes.deadlineDays != null && changes.deadlineDays !== 2))
  )
    return 'confirmWithoutSpht';
  return null;
}

/** v1.5 §4: Wer eine regelbestätigte SPHT abwählt, lehnt implizit ab (pendingRelaxation SPHT_REJECTED). */
export function sphtImplicitReject(c: CaseDetail, action: string, changes: { spht?: boolean; category?: string | null }) {
  const sc = c.criticalityProposal?.sphtCheck;
  if (action !== 'ACCEPT_WITH_CHANGES' || !sc || sc.decisionRequired) return false;
  if (sc.status !== 'CONFIRMED_BY_RULE' && sc.status !== 'CONFIRMED_BY_REVIEWER') return false;
  return changes.spht === false || (changes.category != null && changes.category !== 'SPHT');
}

// ---------------- 3.1 Eingangs-/Kenntniszeitpunkt ----------------

/** Nur Anzeige. Korrektur (nur früheres Datum) erfolgt über die Felder-Korrektur (PATCH /fields). */
export function AwarenessCard({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const a = c.awareness;
  if (!a) return null;
  return (
    <Section title={t('eval2.awareness.title')}>
      <KeyValues
        items={[
          [t('eval2.awareness.receivedAt'), fmtDateTime(a.receivedAt)],
          [t('eval2.awareness.awarenessDate'), fmtDateTime(a.awarenessDate)],
          [t('eval2.awareness.basis'), t(`eval2.awareness.bases.${a.basis}`, { defaultValue: a.basis })],
          [t('eval2.awareness.basisNote'), a.basisNote ? <ServerMessageText m={a.basisNote} /> : '–'],
          [t('eval2.awareness.setBy'), a.determinedBy ? `${a.determinedByName ?? (a.determinedBy === 'signal_intake' ? t('eval2.awareness.signalIntake') : a.determinedBy)} · ${fmtDateTime(a.determinedAt)}` : '–'],
        ]}
      />
      <Text size={200}>{t('eval2.awareness.correctionHint')}</Text>
      {!!a.history?.length && (
        <div>
          <Body1Strong>{t('eval2.awareness.history')}</Body1Strong>
          <ul>
            {a.history.map((h, i) => (
              <li key={`${h.determinedAt}-${i}`}>
                {fmtDateTime(h.awarenessDate)} – {t(`eval2.awareness.bases.${h.basis}`, { defaultValue: h.basis })} · {h.determinedBy === 'signal_intake' ? t('eval2.awareness.signalIntake') : h.determinedBy} · {fmtDateTime(h.determinedAt)}
                {h.justification ? `: ${h.justification}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  );
}

// ---------------- 3.2 Fehlende Angaben / Nachforderung ----------------

export function missingItemLabel(t: TFunction<'case'>, it: Pick<MissingInformationItem, 'key' | 'label'>) {
  if ((MISSING_INFO_KEYS as readonly string[]).includes(it.key)) return t(`eval2.missing.keys.${it.key}`);
  return it.label || it.key;
}

export function MissingInfoCard({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const items = c.missingInformationItems ?? [];
  const reqs = c.informationRequests ?? [];
  if (!items.length && !c.informationStatus && !reqs.length) return null;
  const byKey = new Map(items.map((i) => [i.key, i]));
  return (
    <div className={s.sectionGap} aria-label={t('eval2.missing.title')}>
      {c.informationStatus && (
        <div className={s.row}>
          <Text weight="semibold">{t('eval2.missing.status')}:</Text>
          <Badge appearance="filled" color={c.informationStatus === 'COMPLETE' ? 'success' : c.informationStatus === 'REQUESTED' ? 'informative' : 'warning'}>
            {t(`eval2.missing.infoStatus.${c.informationStatus}`)}
          </Badge>
        </div>
      )}
      {c.informationStatus && c.informationStatus !== 'COMPLETE' && (
        <MessageBar intent="info">
          <MessageBarBody>
            <ServerMessageText m={{ messageCode: 'INFO_REQUEST_DEADLINE_RUNNING' }} />
          </MessageBarBody>
        </MessageBar>
      )}
      {!!items.length && (
        <ul>
          {items.map((it) => (
            <li key={it.key}>
              {missingItemLabel(t, it)} <Text size={200}>({t(`eval2.missing.group.${it.group}`)} · {it.source === 'AI' ? t('eval2.missing.sourceAi') : t('eval2.missing.sourceRule')})</Text> –{' '}
              <Badge appearance="tint" color={it.status === 'RECEIVED' ? 'success' : it.status === 'REQUESTED' ? 'informative' : 'warning'}>
                {t(`eval2.missing.itemStatus.${it.status}`)}
              </Badge>
              {it.status === 'REQUESTED' && it.requestedAt ? ` · ${fmtDateTime(it.requestedAt)}` : ''}
              {it.status === 'RECEIVED' && it.receivedAt ? ` · ${fmtDateTime(it.receivedAt)}` : ''}
            </li>
          ))}
        </ul>
      )}
      {!!reqs.length && (
        <div>
          <Body1Strong>{t('eval2.missing.requests')}</Body1Strong>
          <ul>
            {reqs.map((r) => (
              <li key={r.id}>
                {fmtDateTime(r.requestedAt)} · {r.requestedByName ?? r.requestedBy}
                {r.recipient ? ` → ${r.recipient}` : ''}: {r.items.map((k) => missingItemLabel(t, byKey.get(k) ?? { key: k, label: null })).join(', ')}
                {r.note ? ` – ${r.note}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** Auswahl offener Angaben (Checkbox-Gruppe); genutzt bei REQUEST_INFO und beim Folgedokument (fulfillsItems). */
export function MissingItemsPicker({
  c,
  items,
  onItems,
  label,
  statuses,
}: {
  c: CaseDetail;
  items: string[];
  onItems: (v: string[]) => void;
  label: string;
  statuses: MissingInformationItem['status'][];
}) {
  const { t } = useTranslation('case');
  const open = (c.missingInformationItems ?? []).filter((i) => statuses.includes(i.status));
  if (!open.length) return null;
  return (
    <div role="group" aria-label={label}>
      <Body1Strong>{label}</Body1Strong>
      <div>
        {open.map((i) => (
          <Checkbox
            key={i.key}
            label={missingItemLabel(t, i)}
            checked={items.includes(i.key)}
            onChange={(_, d) => onItems(d.checked ? [...items.filter((x) => x !== i.key), i.key] : items.filter((x) => x !== i.key))}
          />
        ))}
      </div>
    </div>
  );
}

/** REQUEST_INFO: Auswahl der nachzufordernden Angaben und Empfänger; Hinweis, dass die Frist weiterläuft. */
export function RequestInfoFields({
  c,
  items,
  onItems,
  recipient,
  onRecipient,
}: {
  c: CaseDetail;
  items: string[];
  onItems: (v: string[]) => void;
  recipient: string;
  onRecipient: (v: string) => void;
}) {
  const { t } = useTranslation('case');
  const s = useUi();
  return (
    <div className={s.sectionGap}>
      <MessageBar intent="warning">
        <MessageBarBody>
          <ServerMessageText m={{ messageCode: 'INFO_REQUEST_DEADLINE_RUNNING' }} />
        </MessageBarBody>
      </MessageBar>
      <MissingItemsPicker c={c} items={items} onItems={onItems} label={t('eval2.missing.requestItems')} statuses={['OPEN', 'REQUESTED']} />
      <Field label={t('eval2.missing.recipient')}>
        <Input value={recipient} onChange={(_, d) => onRecipient(d.value)} aria-label={t('eval2.missing.recipient')} />
      </Field>
    </div>
  );
}

// ---------------- 3.3 Quellenbewertung ----------------

export function SourceAssessmentCard({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const sa = c.sourceAssessment;
  if (!sa) return null;
  const color = sa.reliability === 'CONFIRMED' ? 'success' : sa.reliability === 'CREDIBLE' ? 'informative' : sa.reliability === 'VAGUE' ? 'danger' : 'warning';
  return (
    <Section title={t('eval2.source.title')}>
      <div className={s.sectionGap} aria-label={t('eval2.source.title')}>
        <div className={s.row}>
          <Badge appearance="filled" color={color}>
            {t(`eval2.source.reliability.${sa.reliability}`)}
          </Badge>
          <Text size={200}>
            {sourceLabel[sa.sourceType as never] ?? sa.sourceType} · {t('eval2.source.origin')}: {t(`eval2.source.originValue.${sa.origin}`, { defaultValue: sa.origin })} · {t('eval2.provisionalRule', { id: 'E6' })}
          </Text>
        </div>
        {sa.rationale && <Text>{sa.rationale}</Text>}
        <div className={s.grid2}>
          <div>
            <Body1Strong>{t('eval2.source.documentedFacts')}</Body1Strong>
            {sa.documentedFacts.length ? (
              <ul>
                {sa.documentedFacts.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
            ) : (
              <Text> –</Text>
            )}
          </div>
          <div>
            <Body1Strong>{t('eval2.source.claims')}</Body1Strong>
            {sa.claims.length ? (
              <ul>
                {sa.claims.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
            ) : (
              <Text> –</Text>
            )}
          </div>
        </div>
      </div>
    </Section>
  );
}

// ---------------- 3.4 Kenntnis-Klärung RA/PRRC ----------------

export function AwarenessClarificationCard({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const ac = c.awarenessClarification;
  const [outcome, setOutcome] = useState<AwarenessClarificationOutcome | ''>('');
  const [just, setJust] = useState('');
  const invalidate = useInvalidateCase(c.id);
  const m = useMutation({
    mutationFn: () => api.resolveAwarenessClarification(c.id, { outcome: outcome as AwarenessClarificationOutcome, justification: just.trim() }),
    onSuccess: () => {
      invalidate();
      setJust('');
      setOutcome('');
    },
  });
  if (!ac || (!ac.required && ac.status === 'NOT_REQUIRED' && !ac.history?.length)) return null;
  return (
    <Section title={t('eval2.clarification.title')}>
      <div className={s.sectionGap} aria-label={t('eval2.clarification.title')}>
        <div className={s.row}>
          <Badge appearance="filled" color={ac.status === 'PENDING' ? 'warning' : ac.status === 'RESOLVED' ? 'success' : 'informative'}>
            {t(`eval2.clarification.status.${ac.status}`)}
          </Badge>
          {ac.outcome && (
            <Badge appearance="tint" color={ac.outcome === 'IN_DOUBT' ? 'warning' : 'informative'}>
              {t(`eval2.clarification.outcomes.${ac.outcome}`)}
            </Badge>
          )}
        </div>
        <MessageList items={ac.reasons} />
        <Text size={200}>{t('eval2.clarification.noDeadlineEffect')}</Text>
        {ac.outcome === 'IN_DOUBT' && (
          <MessageBar intent="warning">
            <MessageBarBody>
              <ServerMessageText m={{ messageCode: 'AWARENESS_IN_DOUBT_HINT' }} />
            </MessageBarBody>
          </MessageBar>
        )}
        {ac.outcome === 'NOT_AWARE' && (
          <Text size={200}>
            {t('eval2.clarification.notAwareHint')} {t('eval2.provisionalRule', { id: 'E3' })}
          </Text>
        )}
        {ac.decidedAt && (
          <Text size={200}>
            {t('eval2.clarification.decided', { by: ac.decidedByName ?? ac.decidedBy ?? '–', at: fmtDateTime(ac.decidedAt) })}
            {ac.justification ? `: ${ac.justification}` : ''}
          </Text>
        )}
        {!!ac.history && ac.history.length > 1 && (
          <ul aria-label={t('eval2.clarification.history')}>
            {ac.history.map((h, i) => (
              <li key={`${h.decidedAt}-${i}`}>
                {fmtDateTime(h.decidedAt)} · {h.decidedBy}: {t(`eval2.clarification.outcomes.${h.outcome}`, { defaultValue: h.outcome })} – {h.justification}
              </li>
            ))}
          </ul>
        )}
        {c.canResolveAwarenessClarification && (
          <Card appearance="filled-alternative" aria-label={t('eval2.clarification.resolve')}>
            <Text weight="semibold">{t('eval2.clarification.resolve')}</Text>
            <RadioGroup value={outcome} onChange={(_, d) => setOutcome(d.value as AwarenessClarificationOutcome)} aria-label={t('eval2.clarification.outcome')}>
              {AWARENESS_CLARIFICATION_OUTCOMES.map((o) => (
                <Radio key={o} value={o} label={t(`eval2.clarification.outcomes.${o}`)} />
              ))}
            </RadioGroup>
            <Field label={t('review.justification')} required>
              <Textarea value={just} onChange={(_, d) => setJust(d.value)} aria-label={t('eval2.clarification.justification')} />
            </Field>
            <div className={s.row}>
              <Button appearance="primary" disabled={!outcome || just.trim().length < MIN || m.isPending} onClick={() => m.mutate()}>
                {t('eval2.clarification.save')}
              </Button>
            </div>
            <Eval2ErrorHint error={m.error} />
            <ErrorBar error={m.error} />
          </Card>
        )}
      </div>
    </Section>
  );
}

// ---------------- M2 Literatur-Einzelfall ----------------

export function AlreadyReportedCard({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const { me } = useAuth();
  const invalidate = useInvalidateCase(c.id);
  const [mode, setMode] = useState<'DUPLICATE_OF' | 'RELATED' | null>(null);
  const ar = c.alreadyReported;
  const link = useMutation({
    mutationFn: (justification: string) =>
      api.createCaseLink(c.id, { targetType: 'CASE', targetId: ar!.matchedCaseId!, linkType: mode!, justification }),
    onSuccess: () => {
      setMode(null);
      invalidate();
    },
  });
  if (!ar) return null;
  // §18 Nr. 2: Bestätigen = DUPLICATE_OF, Verwerfen = RELATED zum ähnlichsten Kandidaten (Rollen wie Fallverknüpfungen)
  const canDecide =
    ar.status === 'POSSIBLE_MATCH' &&
    !!ar.matchedCaseId &&
    (hasRole(me, 'MedicalReviewer') || hasRole(me, 'RAReviewer') || hasRole(me, 'PRRC') || hasRole(me, 'Admin'));
  const target = ar.matchedCaseNumber ?? ar.matchedCaseId ?? '';
  return (
    <Section title={t('eval2.alreadyReported.title')}>
      <div className={s.sectionGap} aria-label={t('eval2.alreadyReported.title')}>
        <div className={s.row}>
          <Badge appearance="filled" color={ar.status === 'CONFIRMED_DUPLICATE' ? 'success' : ar.status === 'POSSIBLE_MATCH' ? 'warning' : 'informative'}>
            {t(`eval2.alreadyReported.status.${ar.status}`)}
          </Badge>
          {ar.matchedCaseId && <AppLink to={`/cases/${ar.matchedCaseId}`}>{ar.matchedCaseNumber ?? ar.matchedCaseId}</AppLink>}
          {ar.eudamedReference && <Text size={200}>EUDAMED {ar.eudamedReference}</Text>}
        </div>
        <MessageList items={ar.basis} />
        {ar.publicationClaim && (
          <Text size={200}>
            {t('eval2.alreadyReported.claim')}: „{ar.publicationClaim}“
          </Text>
        )}
        {ar.followUpCheckRequired && (
          <MessageBar intent="warning">
            <MessageBarBody>{t('eval2.alreadyReported.followUpCheck')}</MessageBarBody>
          </MessageBar>
        )}
        {canDecide && (
          <div className={s.row}>
            <Button appearance="primary" onClick={() => setMode('DUPLICATE_OF')}>
              {t('eval2.alreadyReported.confirm')}
            </Button>
            <Button onClick={() => setMode('RELATED')}>{t('eval2.alreadyReported.reject')}</Button>
          </div>
        )}
        <JustificationDialog
          open={!!mode}
          title={mode === 'DUPLICATE_OF' ? t('eval2.alreadyReported.confirmTitle') : t('eval2.alreadyReported.rejectTitle')}
          description={t(mode === 'DUPLICATE_OF' ? 'eval2.alreadyReported.confirmDescription' : 'eval2.alreadyReported.rejectDescription', { caseNumber: target })}
          confirmLabel={mode === 'DUPLICATE_OF' ? t('eval2.alreadyReported.confirm') : t('eval2.alreadyReported.reject')}
          busy={link.isPending}
          error={link.error}
          onClose={() => {
            setMode(null);
            link.reset();
          }}
          onConfirm={(j) => link.mutate(j)}
        />
      </div>
    </Section>
  );
}

/** M5: Schwellwert der Ähnlichkeitssuche (nur SIMILAR_CASE) und Anzahl gefilterter schwacher Verknüpfungen. */
export function CorrelationThresholdNote({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const cr = c.correlations;
  if (cr?.similarityThreshold == null) return null;
  return (
    <Text size={200}>
      {t('eval2.correlation.threshold', { threshold: cr.similarityThreshold, filtered: cr.weakLinksFiltered ?? 0 })}
    </Text>
  );
}

// ---------------- 3.5 Unvollständige Meldung ----------------

export function CompletenessBanner({ r }: { r: RegulatoryReport }) {
  const { t } = useTranslation('case');
  const comp = r.completeness;
  if (!comp) return null;
  if (comp.complete) {
    return (
      <MessageBar intent="success">
        <MessageBarBody>{t('eval2.report.complete')}</MessageBarBody>
      </MessageBar>
    );
  }
  return (
    <MessageBar intent={r.type === 'MIR_FINAL' ? 'error' : 'warning'} aria-label={t('eval2.report.incompleteTitle')}>
      <MessageBarBody>
        <Text weight="semibold">{t('eval2.report.incompleteTitle')}: </Text>
        {r.type === 'MIR_FINAL' && (
          <Text weight="semibold">
            <ServerMessageText m={{ messageCode: 'REPORT_FINAL_INCOMPLETE_WARNING' }} />{' '}
          </Text>
        )}
        <ServerMessageText m={{ messageCode: 'REPORT_INCOMPLETE_HINT', messageParams: { count: comp.missingFields.length } }} />
        <ul>
          {comp.missingFields.map((f) => (
            <li key={`${f.section}:${f.key}`}>
              {(f.sectionTitle ?? f.section) ? `${f.sectionTitle ?? f.section} – ` : ''}
              {f.label}
            </li>
          ))}
        </ul>
        {r.incompleteAcknowledged && (
          <Text size={200}>
            {t('eval2.report.acknowledged', { by: r.incompleteAcknowledged.byName ?? r.incompleteAcknowledged.by, at: fmtDateTime(r.incompleteAcknowledged.at) })}:{' '}
            {r.incompleteAcknowledged.justification}
          </Text>
        )}
      </MessageBarBody>
    </MessageBar>
  );
}

export function IncompleteAckFields({
  r,
  ack,
  onAck,
  just,
  onJust,
}: {
  r: RegulatoryReport;
  ack: boolean;
  onAck: (v: boolean) => void;
  just: string;
  onJust: (v: string) => void;
}) {
  const { t } = useTranslation('case');
  if (!r.completeness || r.completeness.complete) return null;
  return (
    <>
      <Checkbox checked={ack} onChange={(_, d) => onAck(!!d.checked)} label={t('eval2.report.ackLabel')} />
      {ack && (
        <Field label={t('eval2.report.ackJustification')} required>
          <Textarea value={just} onChange={(_, d) => onJust(d.value)} aria-label={t('eval2.report.ackJustification')} />
        </Field>
      )}
    </>
  );
}

export function incompleteAckOk(r: RegulatoryReport, ack: boolean, just: string) {
  return !r.completeness || r.completeness.complete || (ack && just.trim().length >= MIN);
}

// ---------------- 3.6 Verknüpfte Folgemeldung ----------------

export function ReportLineageCard({ caseId, r, all }: { caseId: string; r: RegulatoryReport; all?: RegulatoryReport[] }) {
  const { t } = useTranslation('case');
  const s = useUi();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const [type, setType] = useState<FollowUpReportType>('MIR_FOLLOWUP');
  const [reason, setReason] = useState('');
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => api.createFollowUpReport(caseId, r.id, { reportType: type, reason: reason.trim() }),
    onSuccess: (nr) => {
      for (const k of [['case', caseId], ['audit', caseId], ['report'], ['cases'], ['deadlines']]) void qc.invalidateQueries({ queryKey: k });
      setOpen(false);
      nav(`/cases/${caseId}/reports/${nr.id}`);
    },
  });
  const hasLineage = !!(r.parentReportId || r.initialReportId || r.followUpReportIds?.length || (r.sequence ?? 0) > 0);
  if (!hasLineage && !r.canCreateFollowUp) return null;
  const link = (id?: string | null): ReactNode => {
    if (!id) return '–';
    const rep = all?.find((x) => x.id === id);
    return <AppLink to={`/cases/${caseId}/reports/${id}`}>{rep ? `${reportTypeLabel[rep.type]} (${id})` : id}</AppLink>;
  };
  return (
    <Section
      title={t('eval2.lineage.title')}
      actions={
        r.canCreateFollowUp ? (
          <Button size="small" appearance="primary" onClick={() => setOpen(true)}>
            {t('eval2.lineage.create')}
          </Button>
        ) : undefined
      }
    >
      {hasLineage && (
        <KeyValues
          items={[
            [t('eval2.lineage.sequence'), (r.sequence ?? 0) === 0 ? t('eval2.lineage.initialShort') : t('eval2.lineage.followUpN', { n: r.sequence })],
            [t('eval2.lineage.parent'), link(r.parentReportId)],
            [t('eval2.lineage.initial'), link(r.initialReportId)],
            [t('eval2.lineage.initialRef'), r.initialEudamedReference || '–'],
            [t('eval2.lineage.reason'), r.followUpReason || '–'],
            [
              t('eval2.lineage.followUps'),
              r.followUpReportIds?.length ? (
                <span>
                  {r.followUpReportIds.map((id, i) => (
                    <span key={id}>
                      {i > 0 && ', '}
                      {link(id)}
                    </span>
                  ))}
                </span>
              ) : (
                '–'
              ),
            ],
          ]}
        />
      )}
      {!r.canCreateFollowUp && r.followUpBlock && r.followUpBlock !== 'NOT_MIR' && (
        <Text size={200}>
          {t('eval2.errors.FOLLOW_UP_NOT_ALLOWED', { reason: t(`eval2.followUpReason.${r.followUpBlock}`, { defaultValue: r.followUpBlock }) })}
        </Text>
      )}
      <Dialog open={open} onOpenChange={(_, d) => setOpen(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>{t('eval2.lineage.create')}</DialogTitle>
            <DialogContent className={s.sectionGap}>
              <Text size={200}>{t('eval2.lineage.createHint', { ref: r.initialEudamedReference ?? r.submissions?.find((x) => x.eudamedReference)?.eudamedReference ?? r.id })}</Text>
              <Field label={t('review.reportType')}>
                <Select value={type} onChange={(_, d) => setType(d.value as FollowUpReportType)} aria-label={t('review.reportType')}>
                  {(['MIR_FOLLOWUP', 'MIR_FINAL'] as const).map((x) => (
                    <option key={x} value={x}>
                      {reportTypeLabel[x]}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t('eval2.lineage.reason')} required>
                <Textarea value={reason} onChange={(_, d) => setReason(d.value)} aria-label={t('eval2.lineage.reason')} />
              </Field>
              <Eval2ErrorHint error={m.error} />
              <ErrorBar error={m.error} />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setOpen(false)}>{t('eval2.cancel')}</Button>
              <Button appearance="primary" disabled={reason.trim().length < MIN || m.isPending} onClick={() => m.mutate()}>
                {t('eval2.lineage.createConfirm')}
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </Section>
  );
}
