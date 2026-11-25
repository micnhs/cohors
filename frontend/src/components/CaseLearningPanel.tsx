import { useState, type CSSProperties } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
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
  MessageBar,
  MessageBarBody,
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
import { learningApi } from '../api/learning';
import type { Precedent, PrecedentReconciliation, ReconciliationChange } from '../api/learningTypes';
import type { CaseDetail } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { tr } from '../i18n';
import { criticalityLabel, fmtDateTime } from '../labels';
import { ErrorBar, KeyValues, Section, useUi } from './ui';
import { useUserName } from './UserName';

const DIFF_KEYS = ['outcome', 'product', 'failureMechanism', 'lot', 'jurisdiction'];

const FIELD_KEYS = ['causality', 'severity', 'imdrfA', 'imdrfE', 'imdrfF', 'category', 'deadlineDays', 'reportable'];

export function show(v: unknown): string {
  if (v === null || v === undefined || v === '') return '–';
  if (typeof v === 'boolean') return v ? tr('learning:common.yes') : tr('learning:common.no');
  if (Array.isArray(v)) return v.map(show).join(', ');
  if (typeof v === 'object') {
    return Object.entries(v as Record<string, unknown>)
      .filter(([, x]) => x !== null && x !== undefined && !(Array.isArray(x) && !x.length))
      .map(([k, x]) => `${k}: ${show(x)}`)
      .join(' · ');
  }
  const s = String(v);
  return (criticalityLabel as Record<string, string>)[s] ?? s;
}

function PrecedentSummary({ p }: { p: Precedent }) {
  const un = useUserName();
  const { t } = useTranslation('learning');
  return (
    <KeyValues
      items={[
        [t('case.summary.productLot'), `${p.productName ?? '–'} · ${p.lotNumber ?? '–'}`],
        [t('case.summary.jurisdiction'), p.jurisdiction ?? '–'],
        [t('case.summary.outcome'), show(p.outcomes?.length ? p.outcomes : p.outcome)],
        [t('case.summary.finalCategory'), show(p.finalCategory)],
        [t('case.summary.reportableDeadline'), `${show(p.reportable)} · ${p.deadlineDays ? t('case.summary.days', { count: p.deadlineDays }) : '–'}`],
        [t('case.summary.causality'), show(p.causality)],
        [t('case.summary.rulesetReview'), `${p.rulesetVersion ?? '–'} · ${p.reviewDue ?? '–'}${p.expired ? ` ${t('case.summary.expired')}` : ''}`],
        [t('case.summary.approved'), p.approvedBy ? `${un(p.approvedBy)} · ${fmtDateTime(p.approvedAt)}` : '–'],
      ]}
    />
  );
}

const TABLE_WRAP: CSSProperties = { overflowX: 'auto', maxWidth: '100%' };
const TABLE_MIN: CSSProperties = { minWidth: 760, wordBreak: 'break-word' };

function ChangeTable({ rows, applied }: { rows: ReconciliationChange[]; applied: boolean }) {
  const { t } = useTranslation('learning');
  if (!rows.length) return null;
  return (
    <div style={TABLE_WRAP}><Table style={TABLE_MIN} size="small" aria-label={applied ? t('case.change.appliedAria') : t('case.change.rejectedAria')}>
      <TableHeader>
        <TableRow>
          <TableHeaderCell>{t('case.change.field')}</TableHeaderCell>
          <TableHeaderCell>{t('case.change.stage1')}</TableHeaderCell>
          <TableHeaderCell>{t('case.change.stage2Proposal')}</TableHeaderCell>
          <TableHeaderCell>{t('case.change.precedent')}</TableHeaderCell>
          <TableHeaderCell>{applied ? t('case.change.justification') : t('case.change.rejectionReason')}</TableHeaderCell>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r, i) => (
          <TableRow key={`${r.field}-${i}`}>
            <TableCell>{FIELD_KEYS.includes(r.field) ? t(`case.field.${r.field}`) : r.field}</TableCell>
            <TableCell>{show(r.from ?? r.stage1)}</TableCell>
            <TableCell>{show(r.value ?? r.proposed)}</TableCell>
            <TableCell>{r.precedent ?? '–'}</TableCell>
            <TableCell>{(applied ? r.justification : r.reason ?? r.justification) ?? '–'}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table></div>
  );
}

/** Stufe-2-Abgleich: verwendete Präzedenzfälle, Differenzanalyse, Stufe 1 vs. Endergebnis, Anchoring-Kennzahlen. */
export function ReconciliationView({ r }: { r: PrecedentReconciliation }) {
  const s = useUi();
  const { t } = useTranslation('learning');
  const byKey = new Map(r.precedentsUsed.map((p) => [p.key, p]));
  return (
    <div className={s.sectionGap}>
      <MessageBar intent={r.changed ? 'warning' : 'success'}>
        <MessageBarBody>
          {r.changed
            ? t('case.recon.changed', { n: r.appliedChanges.length })
            : t('case.recon.unchanged')}{' '}
          {r.summary ? `(${r.summary})` : ''}
        </MessageBarBody>
      </MessageBar>
      <div className={s.row}>
        <Badge appearance="tint" color="informative">
          {t('case.recon.retrieval', { backend: r.retrieval?.backend ?? '–', n: r.retrieval?.candidates ?? 0 })}
        </Badge>
        <Tooltip relationship="description" content={t('case.recon.mixTooltip')}>
          <Badge appearance="tint" color={r.retrieval?.mixed ? 'success' : 'warning'}>
            {r.retrieval?.mixed ? t('case.recon.mixYes') : t('case.recon.mixNo')}
          </Badge>
        </Tooltip>
        <Badge appearance="tint" color={(r.anchoring?.blocked ?? 0) > 0 ? 'warning' : 'informative'}>
          {t('case.recon.anchoring', { attempts: r.anchoring?.attempts ?? 0, adoptions: r.anchoring?.adoptions ?? 0, blocked: r.anchoring?.blocked ?? 0 })}
        </Badge>
        <Badge appearance="outline">{t('case.recon.model', { model: r.model ?? '–' })}</Badge>
        {r.createdAt && <Text className={s.muted}>{fmtDateTime(r.createdAt)}</Text>}
      </div>

      <Text weight="semibold">{t('case.recon.diffTitle')}</Text>
      <div style={TABLE_WRAP}><Table style={TABLE_MIN} size="small" aria-label={t('case.recon.diffAria')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('case.recon.precedent')}</TableHeaderCell>
            {DIFF_KEYS.map((k) => (
              <TableHeaderCell key={k}>{t(`case.diff.${k}`)}</TableHeaderCell>
            ))}
            <TableHeaderCell>{t('case.recon.changesResult')}</TableHeaderCell>
            <TableHeaderCell>{t('case.recon.reviewerDecision')}</TableHeaderCell>
            <TableHeaderCell>{t('case.recon.agentNote')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {r.analysis.map((a) => {
            const p = byKey.get(a.precedentId);
            return (
              <TableRow key={a.precedentId}>
                <TableCell>
                  <Tooltip relationship="description" content={p?.summary ?? ''}>
                    <Text weight="semibold">{a.precedentId}</Text>
                  </Tooltip>
                  <Text block size={200} className={s.muted}>
                    {p?.productName ?? ''} {p?.jurisdiction ? `· ${p.jurisdiction}` : ''}
                  </Text>
                </TableCell>
                {DIFF_KEYS.map((k) => {
                  const d = a.differences?.[k];
                  return (
                    <TableCell key={k}>
                      <Badge appearance="tint" color={d?.differs ? 'warning' : 'subtle'}>
                        {d?.differs ? t('case.recon.differs') : t('case.recon.same')}
                      </Badge>
                      {d?.detail && (
                        <Text block size={200} className={s.muted}>
                          {d.detail}
                        </Text>
                      )}
                    </TableCell>
                  );
                })}
                <TableCell>
                  <Badge appearance="filled" color={a.changesResult ? 'warning' : 'success'}>
                    {a.changesResult ? t('common.yes') : t('common.no')}
                  </Badge>
                </TableCell>
                <TableCell>{show(a.reviewerFinal ? { ...a.reviewerFinal, rationale: undefined } : null)}</TableCell>
                <TableCell>{a.note ?? '–'}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table></div>

      <Text weight="semibold">{t('case.recon.stageTitle')}</Text>
      <div style={TABLE_WRAP}><Table style={TABLE_MIN} size="small" aria-label={t('case.recon.stageAria')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('case.recon.field')}</TableHeaderCell>
            <TableHeaderCell>{t('case.recon.stage1')}</TableHeaderCell>
            <TableHeaderCell>{t('case.recon.final')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {['causality', 'severity', 'imdrf', 'impliedCategory'].map((f) => {
            const a = r.stage1?.[f];
            const b = r.final?.[f];
            const changed = JSON.stringify(a) !== JSON.stringify(b);
            return (
              <TableRow key={f}>
                <TableCell>{t(`case.final.${f}`)}</TableCell>
                <TableCell>{show(a)}</TableCell>
                <TableCell>
                  {show(b)} {changed && <Badge color="warning">{t('case.recon.changed_badge')}</Badge>}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table></div>
      {r.appliedChanges.length > 0 && <Text weight="semibold">{t('case.recon.appliedTitle')}</Text>}
      <ChangeTable rows={r.appliedChanges} applied />
      {r.rejectedChanges.length > 0 && <Text weight="semibold">{t('case.recon.rejectedTitle')}</Text>}
      <ChangeTable rows={r.rejectedChanges} applied={false} />

      <Text weight="semibold">{t('case.recon.usedTitle')}</Text>
      <div className={s.grid2}>
        {r.precedentsUsed.map((p) => (
          <Section key={p.key} title={`${p.key} · ${p.deviceFamily ?? ''}`}>
            <PrecedentSummary p={p} />
            <Text size={200} className={s.muted}>
              {p.summary}
            </Text>
          </Section>
        ))}
      </div>
    </div>
  );
}

function JustifyDialog({
  title,
  hint,
  onSubmit,
  pending,
  error,
  trigger,
}: {
  title: string;
  hint: string;
  onSubmit: (j: string) => void;
  pending: boolean;
  error: unknown;
  trigger: (open: () => void) => React.ReactNode;
}) {
  const { t } = useTranslation('learning');
  const [open, setOpen] = useState(false);
  const [j, setJ] = useState('');
  return (
    <>
      {trigger(() => setOpen(true))}
      <Dialog open={open} onOpenChange={(_, d) => setOpen(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>{title}</DialogTitle>
            <DialogContent>
              <Text block>{hint}</Text>
              <Field label={t('case.dialog.justification')} required>
                <Textarea value={j} onChange={(_, d) => setJ(d.value)} rows={3} aria-label={t('case.dialog.justification')} />
              </Field>
              <ErrorBar error={error} />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setOpen(false)}>{t('case.dialog.cancel')}</Button>
              <Button
                appearance="primary"
                disabled={j.trim().length < 10 || pending}
                onClick={() => {
                  onSubmit(j.trim());
                  setOpen(false);
                }}
              >
                {t('case.dialog.submit')}
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}

/** Tab „Lernen“: Präzedenzabgleich, strukturierte Korrekturen, Aufnahme als Präzedenzfall / Gold-Kandidat. */
export function CaseLearningPanel({ c }: { c: CaseDetail }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('learning');
  const qc = useQueryClient();
  const { me } = useAuth();
  const closed = ['CLOSED', 'CLOSED_NOT_REPORTABLE', 'ACKNOWLEDGED'].includes(c.status);
  const canCurate = hasRole(me, 'QA') || hasRole(me, 'MedicalReviewer') || hasRole(me, 'RAReviewer') || hasRole(me, 'Admin');
  const done = () => qc.invalidateQueries({ queryKey: ['case', c.id] });
  const prec = useMutation({ mutationFn: (j: string) => learningApi.proposePrecedent(c.id, j), onSuccess: done });
  const gold = useMutation({ mutationFn: (j: string) => learningApi.promoteGold(c.id, j), onSuccess: done });
  const r = c.precedentReconciliation;
  const corr = c.corrections ?? [];

  return (
    <div className={s.page}>
      <Section title={t('case.panel.reconTitle')}>
        {r ? (
          <ReconciliationView r={r} />
        ) : (
          <Text className={s.muted}>{t('case.panel.noRecon')}</Text>
        )}
      </Section>

      <Section title={t('case.panel.correctionsTitle', { n: corr.length })}>
        {corr.length ? (
          <div style={TABLE_WRAP}><Table style={TABLE_MIN} size="small" aria-label={t('case.panel.correctionsAria')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('case.panel.time')}</TableHeaderCell>
                <TableHeaderCell>{t('case.panel.source')}</TableHeaderCell>
                <TableHeaderCell>{t('case.panel.field')}</TableHeaderCell>
                <TableHeaderCell>{t('case.panel.aiValue')}</TableHeaderCell>
                <TableHeaderCell>{t('case.panel.humanValue')}</TableHeaderCell>
                <TableHeaderCell>{t('case.panel.reason')}</TableHeaderCell>
                <TableHeaderCell>{t('case.panel.version')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {corr.map((x) => (
                <TableRow key={x.id}>
                  <TableCell>{fmtDateTime(x.createdAt)}</TableCell>
                  <TableCell>
                    {x.source} · {un(x.user)}
                  </TableCell>
                  <TableCell>{x.fieldLabel ?? x.field}</TableCell>
                  <TableCell>{show(x.aiValue)}</TableCell>
                  <TableCell>{show(x.humanValue)}</TableCell>
                  <TableCell>
                    <Badge appearance="tint" color={x.isAiError ? 'warning' : 'informative'}>
                      {t(`reasons.${x.reasonCode}`, { defaultValue: x.reasonLabel ?? x.reasonCode })}
                    </Badge>
                    {x.reasonText && (
                      <Text block size={200}>
                        {x.reasonText}
                      </Text>
                    )}
                  </TableCell>
                  <TableCell>
                    <Text size={200}>
                      {x.agentVersion ?? '–'} · {x.promptHash ? x.promptHash.slice(0, 10) : '–'} · {x.rulesetVersion ?? '–'}
                    </Text>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table></div>
        ) : (
          <Text className={s.muted}>{t('case.panel.noCorrections')}</Text>
        )}
      </Section>

      <Section title={t('case.panel.loopTitle')}>
        {c.precedent ? (
          <MessageBar intent="info">
            <MessageBarBody>
              {c.precedent.approvedBy
                ? t('case.panel.precedentApproved', { key: c.precedent.key, status: c.precedent.status, user: un(c.precedent.approvedBy) })
                : t('case.panel.precedentPending', { key: c.precedent.key, status: c.precedent.status })}
            </MessageBarBody>
          </MessageBar>
        ) : (
          <Text className={s.muted}>{t('case.panel.onlyClosed')}</Text>
        )}
        <div className={s.row}>
          {canCurate && (
            <JustifyDialog
              title={t('case.panel.proposePrecedent')}
              hint={t('case.panel.proposePrecedentHint')}
              onSubmit={(j) => prec.mutate(j)}
              pending={prec.isPending}
              error={prec.error}
              trigger={(open) => (
                <Button disabled={!closed || !!c.precedent || prec.isPending} onClick={open}>
                  {t('case.panel.proposePrecedent')}
                </Button>
              )}
            />
          )}
          {canCurate && (
            <JustifyDialog
              title={t('case.panel.promoteGold')}
              hint={t('case.panel.promoteGoldHint')}
              onSubmit={(j) => gold.mutate(j)}
              pending={gold.isPending}
              error={gold.error}
              trigger={(open) => (
                <Button disabled={!closed || gold.isPending} onClick={open}>
                  {t('case.panel.promoteGold')}
                </Button>
              )}
            />
          )}
          {!closed && <Text className={s.muted}>{t('case.panel.closedOnly')}</Text>}
        </div>
        <ErrorBar error={prec.error ?? gold.error} />
        {gold.isSuccess && (
          <MessageBar intent="success">
            <MessageBarBody>{t('case.panel.goldCreated', { key: gold.data.key })}</MessageBarBody>
          </MessageBar>
        )}
      </Section>
    </div>
  );
}
