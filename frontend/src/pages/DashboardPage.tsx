import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Badge, MessageBar, MessageBarBody, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from '@fluentui/react-components';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import type { CaseStatus } from '../api/types';
import { AckBadge, AppLink, CriticalityBadge, DeadlineBadge, ErrorBar, KpiCard, Loading, PageHeader, Section, StatusBadge, useUi } from '../components/ui';
import { BrandAnimation } from '../components/Brand';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { statusLabel } from '../labels';

export function DashboardPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const { me } = useAuth();
  const kpis = useQuery({ queryKey: ['kpis'], queryFn: () => api.getKpis(), refetchInterval: 30_000 });
  const alerts = useQuery({ queryKey: ['alerts'], queryFn: () => api.listAlerts(), refetchInterval: 60_000 });
  const cases = useQuery({ queryKey: ['cases', {}], queryFn: () => api.listCases({}) });

  const k = kpis.data;
  const chart = k
    ? (Object.entries(k.openCasesByStatus) as [CaseStatus, number][]).map(([st, n]) => ({ status: statusLabel[st] ?? st, n, key: st }))
    : [];

  const myStatus: CaseStatus[] = [
    ...(hasRole(me, 'MedicalReviewer') ? (['MEDICAL_REVIEW'] as CaseStatus[]) : []),
    ...(hasRole(me, 'RAReviewer') ? (['RA_REVIEW', 'REPORT_DRAFTED', 'SUBMISSION_APPROVED', 'SUBMISSION_FAILED'] as CaseStatus[]) : []),
    ...(hasRole(me, 'PRRC') ? (['REPORT_DRAFTED'] as CaseStatus[]) : []),
  ];
  const myTasks = (cases.data ?? []).filter((c) => myStatus.includes(c.status));

  return (
    <div className={s.page}>
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 20,
          flexWrap: 'wrap',
          padding: '12px 20px',
          borderRadius: 8,
          background: 'linear-gradient(90deg, #ffffff 0%, #E2E5F1 100%)',
          borderLeft: '4px solid var(--cohors-accent, #C0612E)',
          color: 'var(--cohors-navy, #13224A)',
        }}
      >
        <BrandAnimation size={112} />
        <div>
          <div style={{ fontSize: 24, fontWeight: 700 }}>{t('dashboard.welcomeTitle')}</div>
          <div style={{ fontSize: 14 }}>{t('dashboard.welcomeText')}</div>
        </div>
      </div>
      <PageHeader title={t('dashboard.title')} subtitle={t('dashboard.subtitle')} />
      <ErrorBar error={kpis.error} />
      {kpis.isLoading && <Loading />}
      {k && (
        <div className={s.grid4}>
          <KpiCard label={t('dashboard.kpiOpenCases')} value={k.openCasesTotal} hint={t('dashboard.kpiSignals30', { n: k.signalsLast30Days ?? '–' })} />
          <KpiCard
            label={t('dashboard.kpiSignalToDecision')}
            value={k.signalToDecisionHoursMedian !== null ? `${k.signalToDecisionHoursMedian} h` : '–'}
            hint={t('dashboard.kpiSignalToDecisionHint')}
          />
          <KpiCard
            label={t('dashboard.kpiDeadlinesAtRisk')}
            value={k.deadlinesAtRisk}
            intent={k.deadlinesAtRisk > 0 ? 'warning' : 'ok'}
            hint={t('dashboard.kpiBreached', { n: k.deadlinesBreached })}
          />
          <KpiCard
            label={t('dashboard.kpiOverrideRate')}
            value={k.overrideRatePct !== null ? `${k.overrideRatePct} %` : '–'}
            hint={t('dashboard.kpiOverrideHint')}
          />
          <KpiCard
            label={t('dashboard.kpiSubmissions')}
            value={k.submissionsTotal}
            hint={
              <span style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {(['SUCCESS', 'WARNING', 'ERROR'] as const).map((c) => (
                  <span key={c} style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>
                    <AckBadge code={c} /> {k.submissionsByAckCode[c] ?? 0}
                  </span>
                ))}
              </span>
            }
          />
        </div>
      )}
      <div className={s.grid2}>
        <Section title={t('dashboard.openByStatus')}>
          {chart.length === 0 ? (
            <Text className={s.muted}>{t('dashboard.noOpenCases')}</Text>
          ) : (
            <div style={{ width: '100%', height: 260 }}>
              <ResponsiveContainer>
                <BarChart data={chart} layout="vertical" margin={{ left: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="status" width={160} />
                  <Tooltip />
                  <Bar dataKey="n" name={t('dashboard.chartCases')}>
                    {chart.map((c) => (
                      <Cell key={c.key} fill={c.key === 'SUBMISSION_FAILED' ? '#c50f1f' : c.key.includes('REVIEW') ? '#13224A' : '#8a8886'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Section>
        <Section title={t('dashboard.deadlineWatchHints')}>
          {(alerts.data ?? []).length === 0 && <Text className={s.muted}>{t('dashboard.noAlerts')}</Text>}
          {(alerts.data ?? []).slice(0, 6).map((a) => (
            <MessageBar key={a.id} intent={a.level === 'CRITICAL' ? 'error' : a.level === 'WARNING' ? 'warning' : 'info'}>
              <MessageBarBody>
                {a.message} {a.caseId && <AppLink to={`/cases/${a.caseId}`}>{t('dashboard.open')}</AppLink>}
              </MessageBarBody>
            </MessageBar>
          ))}
        </Section>
      </div>
      <Section title={me ? t('dashboard.myTasksFor', { name: me.displayName }) : t('dashboard.myTasks')}>
        {myStatus.length === 0 ? (
          <Text className={s.muted}>{t('dashboard.noReviewTasks')}</Text>
        ) : myTasks.length === 0 ? (
          <Text className={s.muted}>{t('dashboard.noOpenTasks')}</Text>
        ) : (
          <Table size="small" aria-label={t('dashboard.myTasks')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('shared.case')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.title')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.status')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.criticality')}</TableHeaderCell>
                <TableHeaderCell>{t('dashboard.colDeadline')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {myTasks.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>
                    <AppLink to={`/cases/${c.id}`}>{c.reference}</AppLink>
                  </TableCell>
                  <TableCell>{c.title}</TableCell>
                  <TableCell>
                    <StatusBadge status={c.status} />
                  </TableCell>
                  <TableCell>
                    <CriticalityBadge category={c.criticality} />
                  </TableCell>
                  <TableCell>
                    <DeadlineBadge deadline={c.nextDeadline} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {me && (
          <div className={s.row}>
            <Text size={200} className={s.muted}>
              {t('dashboard.roles')}
            </Text>
            {me.roles.map((r) => (
              <Badge key={r} appearance="outline">
                {r}
              </Badge>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
