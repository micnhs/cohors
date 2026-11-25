import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  MessageBar,
  MessageBarBody,
  Select,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
} from '@fluentui/react-components';
import { Bar, BarChart, CartesianGrid, Legend, Line, ComposedChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { learningApi } from '../api/learning';
import type { RateRow } from '../api/learningTypes';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { show } from '../components/CaseLearningPanel';
import { AppLink, ErrorBar, KpiCard, Loading, PageHeader, Section, useUi } from '../components/ui';
import { saveBlob } from '../docUtils';
import { tr } from '../i18n';

export const agentLabel = (k?: string | null) => (k ? tr(`learning:agents.${k}`, { defaultValue: k }) : '–');

const pct = (x: number | null | undefined) => (x === null || x === undefined ? '–' : `${(x * 100).toFixed(1)} %`);

function RateTable({ title, rows, label }: { title: string; rows: RateRow[]; label?: (k: string) => string }) {
  const s = useUi();
  const { t } = useTranslation('learning');
  return (
    <Section title={title}>
      {rows.length ? (
        <Table size="small" aria-label={title}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('dashboard.rate.key')}</TableHeaderCell>
              <TableHeaderCell>{t('dashboard.rate.corrections')}</TableHeaderCell>
              <TableHeaderCell>{t('dashboard.rate.cases')}</TableHeaderCell>
              <TableHeaderCell>{t('dashboard.rate.rate')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.key}>
                <TableCell>{label ? label(r.key) : r.key}</TableCell>
                <TableCell>{r.corrections}</TableCell>
                <TableCell>{r.cases}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={r.rate >= 0.3 ? 'danger' : r.rate >= 0.15 ? 'warning' : 'success'}>
                    {pct(r.rate)}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <Text className={s.muted}>{t('dashboard.rate.noData')}</Text>
      )}
    </Section>
  );
}

/** Abweichungsanalyse: wie oft und wo korrigieren Menschen die Agenten – Basis für Regel-/Prompt-Änderungsvorschläge. */
export function LearningDashboardPage() {
  const s = useUi();
  const { t } = useTranslation('learning');
  const qc = useQueryClient();
  const { me } = useAuth();
  const [days, setDays] = useState(365);
  const q = useQuery({ queryKey: ['learning', 'dashboard', days], queryFn: () => learningApi.dashboard(days) });
  const run = useMutation({
    mutationFn: () => learningApi.runPatterns(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['learning'] });
    },
  });
  const dl = useMutation({ mutationFn: (f: 'csv' | 'jsonl') => learningApi.feedbackDownload(f), onSuccess: saveBlob });
  const canRun = hasRole(me, 'QA') || hasRole(me, 'RAReviewer') || hasRole(me, 'Admin');

  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error ?? new Error(t('dashboard.noData'))} />;
  const d = q.data;
  const rateName = t('dashboard.chart.rate');
  const reasons = d.reasons.map((r) => ({ ...r, label: t(`reasons.${r.code}`, { defaultValue: r.label }) }));

  return (
    <div className={s.page}>
      <PageHeader
        title={t('dashboard.title')}
        subtitle={t('dashboard.subtitle')}
        actions={
          <div className={s.row}>
            <Select value={String(days)} onChange={(_, x) => setDays(Number(x.value))} aria-label={t('dashboard.periodAria')}>
              <option value="30">{t('dashboard.days30')}</option>
              <option value="90">{t('dashboard.days90')}</option>
              <option value="365">{t('dashboard.months12')}</option>
              <option value="1825">{t('dashboard.years5')}</option>
            </Select>
            <Button onClick={() => dl.mutate('csv')}>{t('dashboard.feedbackCsv')}</Button>
            <Button onClick={() => dl.mutate('jsonl')}>{t('dashboard.jsonl')}</Button>
            {canRun && (
              <Button appearance="primary" disabled={run.isPending} onClick={() => run.mutate()}>
                {run.isPending ? t('dashboard.patternsRunning') : t('dashboard.runPatterns')}
              </Button>
            )}
          </div>
        }
      />
      <ErrorBar error={run.error ?? dl.error} />
      {run.isSuccess && (
        <MessageBar intent="success">
          <MessageBarBody>
            {t('dashboard.patternsResult', { patterns: run.data.patterns, created: run.data.created.length })}{' '}
            <AppLink to="/learning/proposals">{t('dashboard.toProposals')}</AppLink>
          </MessageBarBody>
        </MessageBar>
      )}
      <div className={s.grid4}>
        <KpiCard label={t('dashboard.kpi.reviewed')} value={d.casesReviewed} />
        <KpiCard label={t('dashboard.kpi.corrected')} value={d.casesCorrected} hint={pct(d.correctionRate)} intent={d.correctionRate > 0.3 ? 'danger' : d.correctionRate > 0.15 ? 'warning' : 'ok'} />
        <KpiCard label={t('dashboard.kpi.total')} value={d.corrections} />
        <KpiCard
          label={t('dashboard.kpi.direction')}
          value={`${d.direction.stricter} / ${d.direction.laxer}`}
          hint={t('dashboard.kpi.directionHint')}
          intent={d.direction.stricter > d.direction.laxer ? 'warning' : 'ok'}
        />
      </div>
      <div className={s.grid2}>
        <Section title={t('dashboard.chart.timelineTitle')}>
          <ResponsiveContainer width="100%" height={240}>
            <ComposedChart data={d.timeline}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="month" />
              <YAxis yAxisId="l" allowDecimals={false} />
              <YAxis yAxisId="r" orientation="right" tickFormatter={(v) => `${Math.round(v * 100)}%`} />
              <Tooltip formatter={(v: number, n: string) => (n === rateName ? pct(v) : v)} />
              <Legend />
              <Bar yAxisId="l" dataKey="corrections" name={t('dashboard.chart.corrections')} fill="#13224A" />
              <Bar yAxisId="l" dataKey="aiErrors" name={t('dashboard.chart.aiErrors')} fill="#C0612E" />
              <Line yAxisId="r" dataKey="rate" name={rateName} stroke="#2a8c82" strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </Section>
        <Section title={t('dashboard.chart.reasonsTitle')}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={reasons} layout="vertical" margin={{ left: 120 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis type="number" allowDecimals={false} />
              <YAxis type="category" dataKey="label" width={200} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="count" name={t('dashboard.chart.count')} fill="#13224A" />
            </BarChart>
          </ResponsiveContainer>
        </Section>
      </div>
      <div className={s.grid2}>
        <RateTable title={t('dashboard.byAgent')} rows={d.byAgent} label={agentLabel} />
        <RateTable title={t('dashboard.byField')} rows={d.byField} />
        <RateTable title={t('dashboard.byProduct')} rows={d.byProduct} />
        <RateTable title={t('dashboard.byJurisdiction')} rows={d.byJurisdiction} />
      </div>
      <Section title={t('dashboard.patterns.title')}>
        {d.topPatterns.length ? (
          <Table size="small" aria-label={t('dashboard.patterns.aria')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('dashboard.patterns.agentField')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.patterns.aiToHuman')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.patterns.productFamily')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.patterns.direction')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.patterns.support')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.patterns.reasons')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.topPatterns.map((p) => (
                <TableRow key={p.signature}>
                  <TableCell>
                    {agentLabel(p.agent)} · {p.field}
                  </TableCell>
                  <TableCell>
                    {show(p.aiValue)} → <b>{show(p.humanValue)}</b>
                  </TableCell>
                  <TableCell>{p.deviceFamily ?? t('dashboard.patterns.all')}</TableCell>
                  <TableCell>
                    <Badge appearance="tint" color={p.direction === 'stricter' ? 'warning' : p.direction === 'laxer' ? 'informative' : 'subtle'}>
                      {p.direction === 'stricter' ? t('dashboard.patterns.stricter') : p.direction === 'laxer' ? t('dashboard.patterns.laxer') : t('dashboard.patterns.neutral')}
                    </Badge>
                  </TableCell>
                  <TableCell>{p.support}</TableCell>
                  <TableCell>{show(p.reasons)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <Text className={s.muted}>{t('dashboard.patterns.none')}</Text>
        )}
      </Section>
      <Section title={t('dashboard.shadow.title')}>
        {d.shadow.length ? (
          <Table size="small" aria-label={t('dashboard.shadow.aria')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('dashboard.shadow.candidate')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.shadow.runs')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.shadow.withDelta')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.shadow.deltaRate')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.shadow.fields')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.shadow.map((x) => (
                <TableRow key={x.candidate}>
                  <TableCell>{x.candidate}</TableCell>
                  <TableCell>{x.runs}</TableCell>
                  <TableCell>{x.deltas}</TableCell>
                  <TableCell>{pct(x.deltaRate)}</TableCell>
                  <TableCell>{show(x.fields)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <Text className={s.muted}>{t('dashboard.shadow.none')}</Text>
        )}
        {d.overlay && (
          <Text size={200} className={s.muted}>
            {t('dashboard.shadow.overlay', { label: d.overlay.label, version: d.overlay.version, n: d.overlay.keys.length })}
          </Text>
        )}
      </Section>
    </div>
  );
}
