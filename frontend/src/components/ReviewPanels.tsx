import { useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Button,
  Card,
  Checkbox,
  Field,
  MessageBar,
  MessageBarBody,
  Radio,
  RadioGroup,
  Select,
  Switch,
  Text,
  Textarea,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { Markdown } from './Markdown';
import { ReasonCodeSelect, emptyReason, reasonComplete, reasonPayload, type ReasonValue } from './ReasonCodeSelect';
import { api } from '../api';
import {
  CASE_REPORT_TYPES,
  CAUSALITIES,
  CHANNELS,
  CRITICALITY_CATEGORIES,
  HARM_SEVERITIES,
  JURISDICTIONS,
  type CaseDetail,
  type Causality,
  type Channel,
  type CriticalityCategory,
  type HarmSeverity,
  type ImdrfCode,
  type Jurisdiction,
  type MedicalReviewAction,
  type MedicalReviewChanges,
  type RaDecision,
  type ReportType,
} from '../api/types';
import {
  causalityLabel,
  channelLabel,
  criticalityLabel,
  defaultChannelFor,
  harmLabel,
  jurisdictionLabel,
  medicalActionLabel,
  reportabilityTendencyLabel,
  reportTypeLabel,
  ruleCategoryLabel,
  ruleDeadlineLabel,
} from '../labels';
import { changeFieldLabel, deadlineDaysFor, diffChanges, effectiveValueOf } from '../review';
import { DiffTable, ErrorBar, useUi } from './ui';
import {
  DeadlineImpactItems,
  DissentDirectionDetail,
  DissentResolutionField,
  Eval2ErrorHint,
  RelaxationChoiceField,
  RequestInfoFields,
  ServerMessageText,
  SphtCheckDetail,
  SphtDecisionField,
  dissentResolutionMissing,
  sphtDecisionMissing,
  sphtConflict,
  sphtImplicitReject,
} from './Eval2Panels';
import type { DissentResolution, RuleDeadlineType, SphtDecision } from '../api/eval2Types';
import { isApiError } from '../api/errors';
import type { DeadlineImpact } from '../api/types';

export const MIN_JUSTIFICATION = 5;

function useCaseInvalidation(caseId: string) {
  const qc = useQueryClient();
  return () => {
    for (const k of [['case', caseId], ['audit', caseId], ['cases'], ['kpis'], ['alerts'], ['deadlines']]) void qc.invalidateQueries({ queryKey: k });
  };
}

function codesToText(codes: ImdrfCode[] | undefined) {
  return (codes ?? []).map((c) => `${c.code} ${c.term}`).join('\n');
}

function textToCodes(text: string): ImdrfCode[] {
  return text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const [code, ...rest] = l.split(/\s+/);
      const annex = (code[0]?.toUpperCase() ?? 'A') as ImdrfCode['annex'];
      return { annex: (['A', 'B', 'C', 'D', 'E', 'F', 'G'].includes(annex) ? annex : 'A') as ImdrfCode['annex'], code, term: rest.join(' ') };
    });
}

/** dissent.primary/verifier liefern Rule-Namen (Vertrag §12.6); nur Anzeige, keine Umrechnung */
function fmtDissentValue(v: unknown, field?: string): string {
  if (v === null || v === undefined || v === '') return '–';
  if (typeof v === 'string') {
    if (field === 'category') return ruleCategoryLabel[v] ?? criticalityLabel[v as CriticalityCategory] ?? v;
    if (field === 'deadline' || field === 'deadlineType') return ruleDeadlineLabel[v as RuleDeadlineType] ?? v;
    if (field === 'reportabilityTendency') return reportabilityTendencyLabel[v] ?? v;
    if (field === 'harmSeverity') return harmLabel[v as HarmSeverity] ?? v;
    if (field === 'causality') return causalityLabel[v as Causality] ?? v;
  }
  if (Array.isArray(v)) return v.map((x) => (typeof x === 'object' && x ? (x as { code?: string }).code ?? JSON.stringify(x) : String(x))).join(', ') || '–';
  return typeof v === 'object' ? JSON.stringify(v) : String(v);
}

/** „Dissens“-Hinweis: unabhängiger Verifier (Zweitmeinung) weicht von der primären medizinischen Bewertung ab. */
export function DissentHint({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const d = c.medicalAssessment?.dissent;
  if (!d || !d.fields?.length) return null;
  return (
    <MessageBar intent="warning" aria-label={t('review.dissent')}>
      <MessageBarBody>
        <Text weight="semibold">{t('review.dissent')}: </Text>
        {t('review.dissentBody')}
        <ul>
          {d.fields.map((f) => (
            <li key={f}>
              {changeFieldLabel(f)}: {t('review.primary')} <strong>{fmtDissentValue(d.primary?.[f], f)}</strong> · Verifier{' '}
              <strong>{fmtDissentValue(d.verifier?.[f], f)}</strong>
            </li>
          ))}
        </ul>
        {!!d.verifierNotes?.length && <Text size={200}>{d.verifierNotes.join(' ')}</Text>}
        <DissentDirectionDetail c={c} />
      </MessageBarBody>
    </MessageBar>
  );
}

/** Reine IMDRF-/Schweregrad-Abweichung zwischen Primär-Agent und Verifier: Info, kein Dissens. */
export function CodeMismatchHint({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const d = c.medicalAssessment?.codeMismatch;
  if (!d || !d.fields?.length) return null;
  return (
    <MessageBar intent="info" aria-label={t('review.codeMismatch')}>
      <MessageBarBody>
        <Text weight="semibold">{t('review.codeMismatchTitle')} </Text>
        {t('review.codeMismatchBody')}
        <ul>
          {d.fields.map((f) => (
            <li key={f}>
              {changeFieldLabel(f)}: {t('review.primary')} <strong>{fmtDissentValue(d.primary?.[f], f)}</strong> · Verifier{' '}
              <strong>{fmtDissentValue(d.verifier?.[f], f)}</strong>
            </li>
          ))}
        </ul>
      </MessageBarBody>
    </MessageBar>
  );
}

/** Medical Review (Rolle MedicalReviewer): Annehmen / Ändern + Annehmen / Zurückstellen / Info nachfordern. */
export function MedicalReviewPanel({ c }: { c: CaseDetail }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const invalidate = useCaseInvalidation(c.id);
  // Fail-safe: ohne KI-Kategorie kein "Annehmen", sondern manuelle Festlegung (Ändern + Annehmen)
  const noAi = !!c.manualAssessmentRequired || c.criticalityProposal?.category == null;
  const [action, setAction] = useState<MedicalReviewAction>(noAi ? 'ACCEPT_WITH_CHANGES' : 'ACCEPT');
  const [justification, setJustification] = useState('');
  const [reason, setReason] = useState<ReasonValue>(emptyReason);
  const [dissentResolution, setDissentResolution] = useState<DissentResolution | ''>('');
  const [sphtDecision, setSphtDecision] = useState<SphtDecision | ''>('');
  const [requestedItems, setRequestedItems] = useState<string[]>([]);
  const [recipient, setRecipient] = useState('');
  const base = useMemo(
    () => ({
      harmSeverity: (effectiveValueOf(c, 'harmSeverity') as HarmSeverity | undefined) ?? 'UNKNOWN',
      causality: ((effectiveValueOf(c, 'causality') as Causality | undefined) ?? '') as Causality | '',
      category: ((effectiveValueOf(c, 'category') as CriticalityCategory | null | undefined) ?? '') as CriticalityCategory | '',
      deadlineDays: (effectiveValueOf(c, 'deadlineDays') ?? null) as 2 | 10 | 15 | null,
      serious: !!effectiveValueOf(c, 'serious'),
      spht: !!effectiveValueOf(c, 'spht'),
      trendRelevant: !!effectiveValueOf(c, 'trendRelevant'),
      summary: (effectiveValueOf(c, 'summary') as string) ?? '',
      rationale: (effectiveValueOf(c, 'rationale') as string) ?? '',
      imdrf: codesToText(effectiveValueOf(c, 'imdrfCodes') as ImdrfCode[]),
    }),
    [c],
  );
  const [edit, setEdit] = useState(base);
  const [preview, setPreview] = useState(false);
  const upd = <K extends keyof typeof edit>(k: K, v: (typeof edit)[K]) => setEdit((e) => ({ ...e, [k]: v }));

  const changes: MedicalReviewChanges = useMemo(() => {
    if (action !== 'ACCEPT_WITH_CHANGES') return {};
    const out: MedicalReviewChanges = {
      harmSeverity: edit.harmSeverity,
      causality: edit.causality || undefined,
      category: edit.category || undefined,
      deadlineDays: edit.deadlineDays,
      serious: edit.serious,
      spht: edit.spht,
      trendRelevant: edit.trendRelevant,
      summary: edit.summary === base.summary ? undefined : edit.summary,
      rationale: edit.rationale === base.rationale ? undefined : edit.rationale,
    };
    if (edit.imdrf !== base.imdrf) out.imdrfCodes = textToCodes(edit.imdrf);
    // nur geänderte Felder übertragen
    const diff = diffChanges(c, out);
    return Object.fromEntries(diff.map((d) => [d.field, d.after])) as MedicalReviewChanges;
  }, [action, edit, base, c]);
  const diff = useMemo(() => diffChanges(c, changes), [c, changes]);

  const m = useMutation({
    mutationFn: () =>
      api.medicalReview(c.id, {
        action,
        justification: justification.trim(),
        changes: action === 'ACCEPT_WITH_CHANGES' ? changes : undefined,
        ...(action === 'ACCEPT_WITH_CHANGES' ? reasonPayload(reason) : {}),
        ...((action === 'ACCEPT' || action === 'ACCEPT_WITH_CHANGES') && dissentResolution ? { dissentResolution } : {}),
        ...((action === 'ACCEPT' || action === 'ACCEPT_WITH_CHANGES') && sphtDecision ? { sphtDecision } : {}),
        ...(action === 'REQUEST_INFO' && requestedItems.length ? { requestedItems } : {}),
        ...(action === 'REQUEST_INFO' && recipient.trim() ? { recipient: recipient.trim() } : {}),
      }),
    onSuccess: invalidate,
  });
  // Korrektur eines vorhandenen KI-Werts -> Pflicht-Korrekturgrund (Lernkreislauf)
  const reasonRequired = action === 'ACCEPT_WITH_CHANGES' && diff.some((d) => d.before !== null && d.before !== undefined && d.before !== '');
  const reasonOk = reasonRequired ? reasonComplete(reason) : reason.code === '' || reasonComplete(reason);

  const justOk = justification.trim().length >= MIN_JUSTIFICATION;
  const categoryOk = !noAi || action !== 'ACCEPT_WITH_CHANGES' || !!edit.category;
  const changesOk = action !== 'ACCEPT_WITH_CHANGES' || (noAi ? categoryOk : diff.length > 0);
  const reasonHint = !reasonOk ? t('review.reasonHint') : null;
  const dissentMissing = dissentResolutionMissing(c, dissentResolution, action);
  const sphtMissing = sphtDecisionMissing(c, sphtDecision, action);
  const sphtConflictKey = sphtConflict(c, sphtDecision, dissentResolution, action, changes);
  const sphtImplicit = sphtImplicitReject(c, action, changes);

  return (
    <Card appearance="filled-alternative" aria-label="Medical Review">
      <Text weight="semibold" size={400}>
        {t('review.medTitle')}
      </Text>
      <Text size={200} className={s.muted}>
        {t('review.medIntro')}
      </Text>
      <DissentHint c={c} />
      <CodeMismatchHint c={c} />
      {noAi && (
        <MessageBar intent="warning" aria-label={t('review.noAiAria')}>
          <MessageBarBody>{t('review.noAiBody')}</MessageBarBody>
        </MessageBar>
      )}
      <RadioGroup layout="horizontal" value={action} onChange={(_, d) => setAction(d.value as MedicalReviewAction)} aria-label={t('review.decision')}>
        {(['ACCEPT', 'ACCEPT_WITH_CHANGES', 'DEFER', 'REQUEST_INFO'] as MedicalReviewAction[]).map((a) => (
          <Radio key={a} value={a} label={medicalActionLabel[a]} disabled={noAi && a === 'ACCEPT'} />
        ))}
      </RadioGroup>
      {(action === 'ACCEPT' || action === 'ACCEPT_WITH_CHANGES') && (
        <>
          <DissentResolutionField c={c} value={dissentResolution} onChange={setDissentResolution} />
          {c.criticalityProposal?.sphtCheck?.decisionRequired && <SphtCheckDetail c={c} />}
          <SphtDecisionField c={c} value={sphtDecision} onChange={setSphtDecision} />
          {sphtConflictKey && (
            <MessageBar intent="error" aria-label={t('eval2.spht.title')}>
              <MessageBarBody>{t(`eval2.spht.conflict.${sphtConflictKey}`)}</MessageBarBody>
            </MessageBar>
          )}
          {sphtImplicit && (
            <MessageBar intent="warning" aria-label={t('eval2.spht.title')}>
              <MessageBarBody>{t('eval2.spht.implicitReject')}</MessageBarBody>
            </MessageBar>
          )}
        </>
      )}
      {action === 'DEFER' && (
        <MessageBar intent="warning">
          <MessageBarBody>{t('review.deferDeadlineRunning')}</MessageBarBody>
        </MessageBar>
      )}
      {action === 'REQUEST_INFO' && (
        <RequestInfoFields c={c} items={requestedItems} onItems={setRequestedItems} recipient={recipient} onRecipient={setRecipient} />
      )}
      {action === 'ACCEPT_WITH_CHANGES' && (
        <div className={s.sectionGap}>
          <div className={s.grid4}>
            <Field label={t('review.field.harmSeverity')}>
              <Select value={edit.harmSeverity} onChange={(_, d) => upd('harmSeverity', d.value as HarmSeverity)}>
                {HARM_SEVERITIES.map((h) => (
                  <option key={h} value={h}>
                    {harmLabel[h]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('review.causalityLabel')}>
              <Select value={edit.causality} onChange={(_, d) => upd('causality', d.value as Causality)}>
                {!base.causality && <option value="">{t('review.notSet')}</option>}
                {CAUSALITIES.map((x) => (
                  <option key={x} value={x}>
                    {causalityLabel[x]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field
              label={t('review.categoryLabel')}
              required={noAi}
              validationState={noAi && !edit.category ? 'error' : 'none'}
              validationMessage={noAi && !edit.category ? t('review.categoryRequired') : undefined}
            >
              <Select
                value={edit.category}
                onChange={(_, d) => {
                  const cat = d.value as CriticalityCategory | '';
                  if (!cat) return upd('category', '');
                  setEdit((e) => ({
                    ...e,
                    category: cat,
                    deadlineDays: deadlineDaysFor(cat),
                    spht: cat === 'SPHT',
                    serious: ['SPHT', 'DEATH_OR_SERIOUS_DETERIORATION', 'SERIOUS_INCIDENT'].includes(cat),
                  }));
                }}
              >
                {(noAi || !base.category) && <option value="">{t('review.pleaseChoose')}</option>}
                {CRITICALITY_CATEGORIES.map((x) => (
                  <option key={x} value={x}>
                    {criticalityLabel[x]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('review.deadline')}>
              <Select
                value={edit.deadlineDays === null ? '' : String(edit.deadlineDays)}
                onChange={(_, d) => upd('deadlineDays', d.value ? (Number(d.value) as 2 | 10 | 15) : null)}
              >
                <option value="">{t('review.deadlineNone')}</option>
                <option value="2">{t('review.deadline2')}</option>
                <option value="10">{t('review.deadline10')}</option>
                <option value="15">{t('review.deadline15')}</option>
              </Select>
            </Field>
          </div>
          <div className={s.row}>
            <Checkbox label={t('review.field.serious')} checked={edit.serious} onChange={(_, d) => upd('serious', !!d.checked)} />
            <Checkbox label="SPHT" checked={edit.spht} onChange={(_, d) => upd('spht', !!d.checked)} />
            <Checkbox label={t('review.trendLabel')} checked={edit.trendRelevant} onChange={(_, d) => upd('trendRelevant', !!d.checked)} />
          </div>
          <Field label={t('review.imdrfLabel')}>
            <Textarea value={edit.imdrf} onChange={(_, d) => upd('imdrf', d.value)} rows={3} />
          </Field>
          <Field label={t('review.summaryLabel')}>
            <Textarea value={edit.summary} onChange={(_, d) => upd('summary', d.value)} rows={3} />
          </Field>
          <Field
            label={t('review.rationaleLabel')}
            hint={t('review.rationaleHint')}
          >
            <div className={s.row}>
              <Switch label={t('review.preview')} checked={preview} onChange={(_, d) => setPreview(!!d.checked)} />
            </div>
            {preview ? (
              <Card appearance="outline">
                <Markdown>{edit.rationale || t('review.emptyMd')}</Markdown>
              </Card>
            ) : (
              <Textarea
                value={edit.rationale}
                onChange={(_, d) => upd('rationale', d.value)}
                rows={14}
                resize="vertical"
                aria-label={t('review.rationaleLabel')}
                textarea={{ style: { fontFamily: 'Consolas, monospace', fontSize: 12 } }}
              />
            )}
          </Field>
          {diff.length > 0 ? (
            <>
              <Text weight="semibold">{t('review.diffTitle')}</Text>
              <DiffTable changes={diff} fieldLabel={changeFieldLabel} />
            </>
          ) : (
            <Text className={s.muted}>{t('review.noDiff')}</Text>
          )}
          {diff.length > 0 && <ReasonCodeSelect value={reason} onChange={setReason} required={reasonRequired} />}
        </div>
      )}
      <Field
        label={t('review.justification')}
        required
        validationState={justification && !justOk ? 'error' : 'none'}
        validationMessage={justification && !justOk ? t('justification.minChars', { n: MIN_JUSTIFICATION }) : t('fields.justificationHint')}
      >
        <Textarea value={justification} onChange={(_, d) => setJustification(d.value)} rows={3} aria-label={t('review.justification')} />
      </Field>
      <div className={s.row}>
        <Button appearance="primary" disabled={!justOk || !changesOk || !reasonOk || dissentMissing || sphtMissing || !!sphtConflictKey || m.isPending} onClick={() => m.mutate()}>
          {t('review.saveDecision')}
        </Button>
        {!changesOk && (
          <Text className={s.muted}>{noAi ? t('review.setCategory') : t('review.changeOne')}</Text>
        )}
        {changesOk && reasonHint && <Text className={s.muted}>{reasonHint}</Text>}
        {dissentMissing && <Text className={s.muted}>{t('eval2.dissent.resolutionRequired')}</Text>}
        {sphtMissing && <Text className={s.muted}>{t('eval2.spht.decisionRequired')}</Text>}
      </div>
      <Eval2ErrorHint error={m.error} />
      <ErrorBar error={m.error} />
    </Card>
  );
}

/** RA Review (Rolle RAReviewer): Meldepflicht, Meldungsart, Jurisdiktionen/Kanäle. */
export function RaReviewPanel({ c }: { c: CaseDetail }) {
  const s = useUi();
  const { t: tt } = useTranslation('case');
  const invalidate = useCaseInvalidation(c.id);
  const days = effectiveValueOf(c, 'deadlineDays') as number | null;
  const spht = !!effectiveValueOf(c, 'spht');
  const trend = !!effectiveValueOf(c, 'trendRelevant');
  const fsca = !!c.criticalityProposal?.fscaRecommended;
  // SPHT/schwerwiegend -> MIR (Art. 87); FSCA (Art. 89) nur, wenn eine Sicherheitskorrekturmaßnahme vorliegt
  const proposedType: ReportType = days || spht ? 'MIR_INITIAL' : fsca ? 'FSCA' : trend ? 'TREND' : 'MIR_INITIAL';
  const [decision, setDecision] = useState<RaDecision>(days || trend ? 'REPORTABLE' : 'NOT_REPORTABLE');
  const [reportType, setReportType] = useState<ReportType>(proposedType);
  const [jurisdictions, setJurisdictions] = useState<Jurisdiction[]>([c.jurisdiction]);
  const [channels, setChannels] = useState<Channel[]>([defaultChannelFor[c.jurisdiction]]);
  const [justification, setJustification] = useState('');
  const [reason, setReason] = useState<ReasonValue>(emptyReason);
  const [relaxChoice, setRelaxChoice] = useState<'confirm' | 'keep' | ''>('');
  const [impact, setImpact] = useState<DeadlineImpact | null>(null);
  const toggle = <T,>(list: T[], v: T, on: boolean) => (on ? [...list.filter((x) => x !== v), v] : list.filter((x) => x !== v));

  const m = useMutation({
    mutationFn: () =>
      api.raReview(c.id, {
        decision,
        reportType: decision === 'REPORTABLE' ? reportType : undefined,
        jurisdictions,
        channels: decision === 'REPORTABLE' ? channels : [],
        justification: justification.trim(),
        ...reasonPayload(reason),
        ...(decision === 'REPORTABLE' && relaxChoice ? { confirmDeadlineChange: relaxChoice === 'confirm' } : {}),
      }),
    onSuccess: () => {
      setImpact(null);
      invalidate();
    },
    onError: (err) => {
      if (isApiError(err, 409) && err.code === 'DEADLINE_CHANGE_CONFIRMATION_REQUIRED') {
        setImpact(((err.body as { deadlineImpact?: DeadlineImpact } | undefined)?.deadlineImpact ?? { shortened: false, relaxed: true }) as DeadlineImpact);
      }
    },
  });
  const justOk = justification.trim().length >= MIN_JUSTIFICATION;
  // Abweichung vom Agenten-/Regelvorschlag (Meldepflicht oder Meldungsart) -> Pflicht-Korrekturgrund.
  // Vertrag §18 Nr. 5: Maßstab ist reportability.proposal; reportable = null gilt als nicht meldepflichtig.
  const prop = c.reportability?.proposal ?? c.criticalityProposal;
  const aiReportable = prop && 'reportable' in prop ? !!prop.reportable : !!(days || trend);
  const aiReportType = prop && 'reportType' in prop ? prop.reportType ?? null : proposedType;
  const raOverride =
    (decision === 'REPORTABLE') !== !!aiReportable || (decision === 'REPORTABLE' && !!aiReportType && reportType !== aiReportType);
  const reasonOk = raOverride ? reasonComplete(reason) : reason.code === '' || reasonComplete(reason);
  const targetsOk = decision === 'NOT_REPORTABLE' || (jurisdictions.length > 0 && channels.length > 0);
  // R1: anstehende Lockerung (Server) oder 409 mit deadlineImpact -> ausdrückliche Wahl nötig
  const relaxVisible = decision === 'REPORTABLE' && (!!c.deadlineProtection?.pendingRelaxation || !!impact);
  const relaxOk = !relaxVisible || !!relaxChoice;
  const ac = c.awarenessClarification;
  const clarificationBlock =
    decision === 'NOT_REPORTABLE' && ac ? (ac.status === 'PENDING' ? 'AWARENESS_CLARIFICATION_REQUIRED' : ac.outcome === 'IN_DOUBT' ? 'AWARENESS_IN_DOUBT_REPORT_REQUIRED' : null) : null;

  return (
    <Card appearance="filled-alternative" aria-label="RA Review">
      <Text weight="semibold" size={400}>
        {tt('review.raTitle')}
      </Text>
      <MessageBar intent="info">
        <MessageBarBody>
          {tt('review.raProposal')}: {days ? tt('review.raReportableDays', { days }) : trend ? tt('review.raCheckTrend') : tt('review.raNotReportable')} · {tt('review.reportType')}{' '}
          {reportTypeLabel[proposedType]} · {tt('review.channel')} {channelLabel[defaultChannelFor[c.jurisdiction]]}
        </MessageBarBody>
      </MessageBar>
      <RadioGroup layout="horizontal" value={decision} onChange={(_, d) => setDecision(d.value as RaDecision)} aria-label={tt('review.field.reportable')}>
        <Radio value="REPORTABLE" label={tt('review.reportableYes')} />
        <Radio value="NOT_REPORTABLE" label={tt('review.notReportable')} />
      </RadioGroup>
      {clarificationBlock && (
        <MessageBar intent="error">
          <MessageBarBody>
            {tt(`eval2.errors.${clarificationBlock}`)}{' '}
            {clarificationBlock === 'AWARENESS_IN_DOUBT_REPORT_REQUIRED' && <ServerMessageText m={{ messageCode: 'AWARENESS_IN_DOUBT_HINT' }} />}
          </MessageBarBody>
        </MessageBar>
      )}
      {relaxVisible && (
        <MessageBar intent="warning" aria-label={tt('eval2.protection.pendingTitle')}>
          <MessageBarBody>
            {impact ? tt('eval2.protection.impactTitle') : <ServerMessageText m={{ messageCode: 'DEADLINE_RELAXATION_PENDING' }} />}
            <DeadlineImpactItems impact={impact} />
          </MessageBarBody>
        </MessageBar>
      )}
      {relaxVisible && <RelaxationChoiceField c={c} value={relaxChoice} onChange={setRelaxChoice} forceVisible={!!impact} />}
      {decision === 'REPORTABLE' && (
        <div className={s.sectionGap}>
          <Field label={tt('review.reportType')}>
            <Select value={reportType} onChange={(_, d) => setReportType(d.value as ReportType)}>
              {CASE_REPORT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {reportTypeLabel[t]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={tt('review.jurisdictions')}>
            <div className={s.row}>
              {JURISDICTIONS.map((j) => (
                <Checkbox
                  key={j}
                  label={jurisdictionLabel[j]}
                  checked={jurisdictions.includes(j)}
                  onChange={(_, d) => {
                    const on = !!d.checked;
                    setJurisdictions((l) => toggle(l, j, on));
                    if (on) setChannels((l) => toggle(l, defaultChannelFor[j], true));
                  }}
                />
              ))}
            </div>
          </Field>
          <Field label={tt('review.channels')}>
            <div className={s.row}>
              {CHANNELS.map((ch) => (
                <Checkbox key={ch} label={channelLabel[ch]} checked={channels.includes(ch)} onChange={(_, d) => setChannels((l) => toggle(l, ch, !!d.checked))} />
              ))}
            </div>
          </Field>
        </div>
      )}
      <Field label={tt('review.justification')} required validationMessage={tt('fields.justificationHint')} validationState="none">
        <Textarea value={justification} onChange={(_, d) => setJustification(d.value)} rows={3} aria-label={tt('review.raJustification')} />
      </Field>
      {raOverride && (
        <MessageBar intent="warning">
          <MessageBarBody>{tt('review.raOverride')}</MessageBarBody>
        </MessageBar>
      )}
      <ReasonCodeSelect value={reason} onChange={setReason} required={raOverride} />
      <div className={s.row}>
        <Button appearance="primary" disabled={!justOk || !targetsOk || !reasonOk || !relaxOk || !!clarificationBlock || m.isPending} onClick={() => m.mutate()}>
          {tt('review.raSave')}
        </Button>
        {!relaxOk && <Text className={s.muted}>{tt('eval2.protection.choiceRequired')}</Text>}
      </div>
      {!impact && <Eval2ErrorHint error={m.error} />}
      {!impact && <ErrorBar error={m.error} />}
    </Card>
  );
}
