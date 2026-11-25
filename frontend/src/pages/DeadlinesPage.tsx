import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Badge, MessageBar, MessageBarBody, MessageBarTitle, ProgressBar, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from '@fluentui/react-components';
import { api } from '../api';
import { AppLink, DeadlineBadge, ErrorBar, Loading, PageHeader, Section, deadlineConsumedPct, escalationFor, useNow, useUi } from '../components/ui';
import { deadlineTypeLabel, fmtDateTime } from '../labels';

const escalationKey = [null, 'deadlines.esc1', 'deadlines.esc2', 'deadlines.esc3'] as const;
const escalationColor = ['informative', 'warning', 'severe', 'danger'] as const;

export function DeadlinesPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const now = useNow(30_000);
  const deadlines = useQuery({ queryKey: ['deadlines'], queryFn: () => api.listDeadlines(), refetchInterval: 30_000 });
  const alerts = useQuery({ queryKey: ['alerts'], queryFn: () => api.listAlerts(), refetchInterval: 30_000 });
  const rows = [...(deadlines.data ?? [])].sort((a, b) => a.dueDate.localeCompare(b.dueDate));

  return (
    <div className={s.page}>
      <PageHeader title={t('deadlines.title')} subtitle={t('deadlines.subtitle')} />
      <MessageBar intent="info">
        <MessageBarBody>
          <MessageBarTitle>{t('deadlines.rulesTitle')}</MessageBarTitle>
          {t('deadlines.rulesText')}
        </MessageBarBody>
      </MessageBar>
      <Section title={t('deadlines.alarms', { n: alerts.data?.length ?? 0 })}>
        <ErrorBar error={alerts.error} />
        {alerts.isLoading && <Loading />}
        {(alerts.data ?? []).map((a) => (
          <MessageBar key={a.id} intent={a.level === 'CRITICAL' ? 'error' : a.level === 'WARNING' ? 'warning' : 'info'}>
            <MessageBarBody>
              <MessageBarTitle>{a.level}</MessageBarTitle>
              {a.message} · {fmtDateTime(a.createdAt)}
              {a.agent && ` · ${a.agent}`}
              {a.caseId && (
                <>
                  {' · '}
                  <AppLink to={`/cases/${a.caseId}`}>{t('deadlines.openCase')}</AppLink>
                </>
              )}
            </MessageBarBody>
          </MessageBar>
        ))}
        {alerts.data?.length === 0 && <Text className={s.muted}>{t('deadlines.noAlarms')}</Text>}
      </Section>
      <Section title={t('deadlines.deadlinesCount', { n: rows.length })}>
        <ErrorBar error={deadlines.error} />
        {deadlines.isLoading && <Loading />}
        {rows.length > 0 && (
          <Table size="small" aria-label={t('deadlines.tableAria')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('shared.case')}</TableHeaderCell>
                <TableHeaderCell>{t('deadlines.colType')}</TableHeaderCell>
                <TableHeaderCell>{t('deadlines.colStart')}</TableHeaderCell>
                <TableHeaderCell>{t('deadlines.colDue')}</TableHeaderCell>
                <TableHeaderCell>{t('deadlines.colConsumed')}</TableHeaderCell>
                <TableHeaderCell>{t('deadlines.colEscalation')}</TableHeaderCell>
                <TableHeaderCell>{t('deadlines.colRemaining')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((d) => {
                const pct = d.status === 'OPEN' ? deadlineConsumedPct(d, now) : d.consumedPct ?? 0;
                const lvl = d.status === 'OPEN' ? escalationFor(pct) : 0;
                return (
                  <TableRow key={d.id}>
                    <TableCell>{d.caseId ? <AppLink to={`/cases/${d.caseId}`}>{d.caseReference ?? d.caseId}</AppLink> : '–'}</TableCell>
                    <TableCell>{d.label ?? deadlineTypeLabel[d.type]}</TableCell>
                    <TableCell>{fmtDateTime(d.startDate)}</TableCell>
                    <TableCell>{fmtDateTime(d.dueDate)}</TableCell>
                    <TableCell style={{ minWidth: 140 }}>
                      <ProgressBar value={Math.min(1, pct / 100)} color={lvl >= 3 ? 'error' : lvl >= 2 ? 'warning' : 'brand'} />
                      <Text size={200}>{Math.round(pct)} %</Text>
                    </TableCell>
                    <TableCell>
                      {d.status === 'OPEN' ? (
                        <Badge appearance="tint" color={escalationColor[lvl]}>
                          {escalationKey[lvl] ? t(escalationKey[lvl]) : '–'}
                        </Badge>
                      ) : (
                        <Badge appearance="tint" color={d.status === 'MET' ? 'success' : 'danger'}>
                          {d.status === 'MET' ? t('deadlines.met') : t('deadlines.breached')}
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell>{d.status === 'OPEN' ? <DeadlineBadge deadline={d} /> : '–'}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </Section>
    </div>
  );
}
