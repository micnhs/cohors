import { useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  Badge,
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Select,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Textarea,
  Tooltip,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { currentLang, tr } from '../i18n';
import { isApiError } from '../api/errors';
import type { CaseDetail, CaseField, DeadlineImpact, DeviceRecord } from '../api/types';
import { JURISDICTIONS } from '../api/types';
import { fmtDateTime, fmtValue, jurisdictionLabel, reportEnumLabel } from '../labels';
import enLabels from '../i18n/locales/en/labels.json';

const enOutcomes: Record<string, string> = (enLabels as { reportEnum: { patientOutcome: Record<string, string> } }).reportEnum.patientOutcome;
import { ReasonCodeSelect, emptyReason, reasonComplete, reasonPayload, type ReasonValue } from './ReasonCodeSelect';
import { RerunAiButton, useInvalidateCase } from './RerunActions';
import { ConfidenceBar, ErrorBar, Section, useUi } from './ui';
import { DeadlineImpactItems } from './Eval2Panels';

export const FIELD_ORDER = [
  'udiDi',
  'lotNumber',
  'deviceName',
  'deviceFamily',
  'implantDate',
  'eventDate',
  'awarenessDate',
  'patientAge',
  'patientSex',
  'outcome',
  'jurisdiction',
  'country',
  'reporter',
];
const DATE_FIELDS = new Set(['implantDate', 'eventDate', 'awarenessDate']);
const NUMBER_FIELDS = new Set(['patientAge']);
/** Localised field label by key (server label only as fallback for unknown keys). */
const fieldLabel = (k: string, fallback?: string) => tr(`case:fields.label.${k}`, { defaultValue: fallback || k });
const sexLabel = (x: string) => (['M', 'F', 'U'].includes(x) ? tr(`case:fields.sex.${x}`) : undefined);
const MIN_JUST = 5;

/** Wert für das Formular (Datum → YYYY-MM-DD). */
export function toInputValue(key: string, v: unknown): string {
  if (v === null || v === undefined) return '';
  if (DATE_FIELDS.has(key)) return String(v).slice(0, 10);
  return String(v);
}

/** Nur geänderte Felder; leere Eingabe → null, Zahlfelder → number. */
export function fieldChanges(fields: Record<string, CaseField>, draft: Record<string, string>): Record<string, string | number | null> {
  const out: Record<string, string | number | null> = {};
  for (const [k, raw] of Object.entries(draft)) {
    const f = fields[k];
    if (!f || toInputValue(k, f.value) === raw) continue;
    const t = raw.trim();
    out[k] = t === '' ? null : NUMBER_FIELDS.has(k) && !Number.isNaN(Number(t)) ? Number(t) : t;
  }
  return out;
}

function OriginBadge({ f }: { f: CaseField }) {
  const { t } = useTranslation('case');
  if (f.origin === 'AI')
    return (
      <Badge appearance="tint" color="brand">
        {t('fields.originAi')}
      </Badge>
    );
  if (f.origin === 'MANUAL')
    return (
      <Tooltip
        relationship="description"
        content={`${t('fields.correctedBy', { by: f.correctedBy ?? '–', at: fmtDateTime(f.correctedAt) })}${f.justification ? ` – ${t('fields.justificationQuote', { text: f.justification })}` : ''}`}
      >
        <Badge appearance="tint" color="warning" tabIndex={0}>
          {t('fields.originManual')}
        </Badge>
      </Tooltip>
    );
  if (f.origin === 'SUBMITTED')
    return (
      <Badge appearance="tint" color="informative">
        {t('fields.originSubmitted')}
      </Badge>
    );
  return <Text size={200}>–</Text>;
}

function displayValue(key: string, v: unknown): string {
  if (v === null || v === undefined || v === '') return '–';
  if (key === 'jurisdiction') return jurisdictionLabel[v as keyof typeof jurisdictionLabel] ?? String(v);
  if (key === 'patientSex') return sexLabel(String(v)) ?? String(v);
  if (key === 'outcome') return reportEnumLabel('patientOutcome', String(v));
  if (DATE_FIELDS.has(key))
    return String(v)
      .slice(0, 10)
      .split('-')
      .reverse()
      .join(currentLang() === 'de' ? '.' : '/');
  return fmtValue(v);
}

const devFamily = (d: DeviceRecord & { deviceFamily?: string }) => d.family ?? d.deviceFamily;

export function CaseFieldsCard({ c }: { c: CaseDetail }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const fields = c.caseFields ?? {};
  const keys = [...FIELD_ORDER.filter((k) => k in fields), ...Object.keys(fields).filter((k) => !FIELD_ORDER.includes(k))];
  const initial = useMemo(() => Object.fromEntries(keys.map((k) => [k, toInputValue(k, fields[k]?.value)])), [c]);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>(initial);
  const [justification, setJustification] = useState('');
  const [reason, setReason] = useState<ReasonValue>(emptyReason);
  const [impact, setImpact] = useState<DeadlineImpact | null>(null);
  const [rerunHint, setRerunHint] = useState(false);
  const invalidate = useInvalidateCase(c.id);

  const devices = useQuery({
    queryKey: ['master', 'devices'],
    queryFn: () => api.listDevices(),
    enabled: editing,
  });
  const lots = useQuery({
    queryKey: ['master', 'lots', draft.udiDi ?? ''],
    queryFn: () => api.listLots(draft.udiDi || undefined),
    enabled: editing && !!draft.udiDi,
  });

  const changes = useMemo(() => fieldChanges(fields, draft), [fields, draft]);
  const nChanges = Object.keys(changes).length;
  const justOk = justification.trim().length >= MIN_JUST;

  const m = useMutation({
    mutationFn: (confirm: boolean) =>
      api.updateCaseFields(c.id, {
        changes,
        justification: justification.trim(),
        ...reasonPayload(reason),
        ...(confirm ? { confirmDeadlineChange: true } : {}),
      }),
    onSuccess: (res) => {
      setImpact(null);
      setEditing(false);
      setJustification('');
      setReason(emptyReason);
      setRerunHint(!!res.rerunRecommended);
      invalidate();
    },
    onError: (err) => {
      if (isApiError(err, 409) && err.code === 'DEADLINE_CHANGE_CONFIRMATION_REQUIRED') {
        const body = (err.body ?? {}) as { deadlineImpact?: DeadlineImpact };
        setImpact(body.deadlineImpact ?? { shortened: false });
      }
    },
  });
  const deadlineConflict = isApiError(m.error, 409) && m.error.code === 'DEADLINE_CHANGE_CONFIRMATION_REQUIRED';
  // Eval2 R1/E2: spätere Kenntnis oder Fristverlängerung wird serverseitig abgelehnt (422)
  const relaxRejected = isApiError(m.error, 422) && m.error.code === 'DEADLINE_RELAXATION_NOT_PERMITTED';
  const rejectedImpact = relaxRejected ? ((m.error as { body?: { deadlineImpact?: DeadlineImpact } }).body?.deadlineImpact ?? null) : null;

  const set = (k: string, v: string) =>
    setDraft((d) => {
      const next = { ...d, [k]: v };
      if (k === 'udiDi' && v !== d.udiDi) next.lotNumber = '';
      return next;
    });

  function editor(k: string, f: CaseField) {
    const v = draft[k] ?? '';
    const label = fieldLabel(k, f.label);
    if (!f.editable) return <Text>{displayValue(k, f.value)}</Text>;
    if (k === 'udiDi') {
      const list = devices.data ?? [];
      return (
        <Select aria-label={label} value={v} onChange={(_, d) => set(k, d.value)}>
          <option value="">{t('fields.chooseProduct')}</option>
          {v && !list.some((x) => x.udiDi === v) && <option value={v}>{v}</option>}
          {list.map((d) => (
            <option key={d.udiDi} value={d.udiDi}>
              {d.tradeName} · {d.udiDi}
              {devFamily(d) ? ` (${devFamily(d)})` : ''}
            </option>
          ))}
        </Select>
      );
    }
    if (k === 'lotNumber') {
      const list = lots.data ?? [];
      return (
        <Select aria-label={label} value={v} onChange={(_, d) => set(k, d.value)} disabled={!draft.udiDi}>
          <option value="">{draft.udiDi ? t('fields.chooseLot') : t('fields.productFirst')}</option>
          {v && !list.some((x) => x.lotNumber === v) && <option value={v}>{v}</option>}
          {list.map((l) => (
            <option key={l.lotNumber} value={l.lotNumber}>
              {l.lotNumber}
              {l.manufacturingDate ? ` · ${t('fields.manufactured', { date: String(l.manufacturingDate).slice(0, 10) })}` : ''}
            </option>
          ))}
        </Select>
      );
    }
    if (k === 'outcome') {
      const codes = Object.keys(enOutcomes);
      return (
        <Select aria-label={label} value={v} onChange={(_, d) => set(k, d.value)}>
          <option value="">–</option>
          {v && !codes.includes(v) && <option value={v}>{v}</option>}
          {codes.map((x) => (
            <option key={x} value={x}>
              {reportEnumLabel('patientOutcome', x)}
            </option>
          ))}
        </Select>
      );
    }
    if (k === 'patientSex')
      return (
        <Select aria-label={label} value={v} onChange={(_, d) => set(k, d.value)}>
          <option value="">–</option>
          {['M', 'F', 'U'].map((x) => (
            <option key={x} value={x}>
              {sexLabel(x)}
            </option>
          ))}
        </Select>
      );
    if (k === 'jurisdiction')
      return (
        <Select aria-label={label} value={v} onChange={(_, d) => set(k, d.value)}>
          {JURISDICTIONS.map((j) => (
            <option key={j} value={j}>
              {jurisdictionLabel[j]}
            </option>
          ))}
        </Select>
      );
    if (DATE_FIELDS.has(k)) return <Input type="date" aria-label={label} value={v} onChange={(_, d) => set(k, d.value)} />;
    if (NUMBER_FIELDS.has(k)) return <Input type="number" aria-label={label} value={v} min={0} max={130} onChange={(_, d) => set(k, d.value)} />;
    return <Input aria-label={label} value={v} onChange={(_, d) => set(k, d.value)} />;
  }

  const actions = c.canEditFields ? (
    editing ? (
      <Button
        size="small"
        onClick={() => {
          setEditing(false);
          setDraft(initial);
          setJustification('');
          m.reset();
        }}
      >
        {t('cancel')}
      </Button>
    ) : (
      <Button
        size="small"
        onClick={() => {
          setDraft(initial);
          setEditing(true);
          setRerunHint(false);
        }}
      >
        {t('fields.correct')}
      </Button>
    )
  ) : undefined;

  return (
    <Section title={t('fields.title')} actions={actions}>
      {rerunHint && (
        <MessageBar intent="info" layout="multiline">
          <MessageBarBody>
            <MessageBarTitle>{t('fields.correctedTitle')}</MessageBarTitle>
            {t('fields.correctedBody')}
          </MessageBarBody>
          {c.canRerunAi !== false && (
            <MessageBarActions>
              <RerunAiButton c={c} />
            </MessageBarActions>
          )}
        </MessageBar>
      )}
      {keys.length === 0 ? (
        <Text className={s.muted}>{t('fields.none')}</Text>
      ) : (
        <Table size="small" aria-label={t('fields.title')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell style={{ width: '22%' }}>{t('docs.field')}</TableHeaderCell>
              <TableHeaderCell>{t('docs.value')}</TableHeaderCell>
              <TableHeaderCell style={{ width: 140 }}>{t('fields.origin')}</TableHeaderCell>
              <TableHeaderCell style={{ width: 150 }}>{t('docs.confidence')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {keys.map((k) => {
              const f = fields[k];
              return (
                <TableRow key={k}>
                  <TableCell>{fieldLabel(k, f.label)}</TableCell>
                  <TableCell>
                    {editing ? editor(k, f) : <Text>{displayValue(k, f.value)}</Text>}
                    {f.quote && (
                      <Text block size={100} className={s.muted} style={{ fontStyle: 'italic' }}>
                        „{f.quote}“
                      </Text>
                    )}
                  </TableCell>
                  <TableCell>
                    <OriginBadge f={f} />
                  </TableCell>
                  <TableCell>{typeof f.confidence === 'number' ? <ConfidenceBar value={f.confidence} /> : '–'}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
      {editing && (
        <div className={s.sectionGap}>
          <Field
            label={t('fields.justification')}
            required
            validationState={justification && !justOk ? 'error' : 'none'}
            validationMessage={justification && !justOk ? t('justification.minChars', { n: MIN_JUST }) : t('fields.justificationHint')}
          >
            <Textarea value={justification} onChange={(_, d) => setJustification(d.value)} rows={2} aria-label={t('fields.justification')} />
          </Field>
          <ReasonCodeSelect value={reason} onChange={setReason} required={nChanges > 0} />
          <div className={s.row}>
            <Button appearance="primary" disabled={!nChanges || !justOk || !reasonComplete(reason) || m.isPending} onClick={() => m.mutate(false)}>
              {t('fields.save')}
              {nChanges ? ` (${nChanges})` : ''}
            </Button>
            {!nChanges && <Text className={s.muted}>{t('fields.noChange')}</Text>}
          </div>
          {relaxRejected && (
            <MessageBar intent="error" aria-label={t('eval2.impact.relaxationNotPermitted')}>
              <MessageBarBody>
                <MessageBarTitle>{t('eval2.impact.relaxationNotPermitted')}</MessageBarTitle>
                {t('eval2.errors.DEADLINE_RELAXATION_NOT_PERMITTED')}
                <DeadlineImpactItems impact={rejectedImpact} />
              </MessageBarBody>
            </MessageBar>
          )}
          {!deadlineConflict && !relaxRejected && <ErrorBar error={m.error} title={t('fields.saveFailed')} />}
        </div>
      )}
      <Dialog open={!!impact} onOpenChange={(_, d) => !d.open && setImpact(null)}>
        <DialogSurface aria-label={t('fields.confirmDeadline')}>
          <DialogBody>
            <DialogTitle>{t('fields.confirmDeadline')}</DialogTitle>
            <DialogContent style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <Text>{t('fields.deadlineShift')}</Text>
              <Text>
                {t('fields.before')} <b>{fmtDateTime(impact?.before)}</b> → {t('fields.after')} <b>{fmtDateTime(impact?.after)}</b>
              </Text>
              {impact?.shortened ? (
                <MessageBar intent="error">
                  <MessageBarBody>
                    <MessageBarTitle>{t('fields.shortenedTitle')}</MessageBarTitle>
                    {t('fields.shortenedBody')}
                  </MessageBarBody>
                </MessageBar>
              ) : (
                <MessageBar intent="warning">
                  <MessageBarBody>{t('fields.extended')}</MessageBarBody>
                </MessageBar>
              )}
              <DeadlineImpactItems impact={impact} />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setImpact(null)}>{t('cancel')}</Button>
              <Button appearance="primary" disabled={m.isPending} onClick={() => m.mutate(true)}>
                {t('fields.confirmAndSave')}
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </Section>
  );
}
