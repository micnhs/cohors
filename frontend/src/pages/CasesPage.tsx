import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { Button, Field, Input, Select, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text } from '@fluentui/react-components';
import { api } from '../api';
import { CASE_STATUSES, CRITICALITY_CATEGORIES, DEVICE_FAMILIES, JURISDICTIONS, type CaseFilters } from '../api/types';
import { AppLink, CriticalityBadge, DeadlineBadge, ErrorBar, Loading, PageHeader, Section, StatusBadge, useUi } from '../components/ui';
import { criticalityShort, familyLabel, fmtDate, jurisdictionLabel, statusLabel } from '../labels';

const KEYS = ['status', 'jurisdiction', 'deviceFamily', 'criticality', 'deadlineWithinDays', 'q'] as const;

export function CasesPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const [params, setParams] = useSearchParams();
  const filters: CaseFilters = useMemo(() => {
    const f: Record<string, unknown> = {};
    for (const k of KEYS) {
      const v = params.get(k);
      if (v) f[k] = k === 'deadlineWithinDays' ? Number(v) : v;
    }
    return f as CaseFilters;
  }, [params]);
  const set = (k: (typeof KEYS)[number], v: string) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v);
    else p.delete(k);
    setParams(p, { replace: true });
  };
  const cases = useQuery({ queryKey: ['cases', filters], queryFn: () => api.listCases(filters) });

  return (
    <div className={s.page}>
      <PageHeader title={t('cases.title')} subtitle={t('cases.subtitle')} />
      <Section title={t('cases.filter')} actions={<Button onClick={() => setParams(new URLSearchParams(), { replace: true })}>{t('cases.reset')}</Button>}>
        <div className={s.grid4}>
          <Field label={t('shared.status')}>
            <Select value={params.get('status') ?? ''} onChange={(_, d) => set('status', d.value)}>
              <option value="">{t('shared.all')}</option>
              {CASE_STATUSES.map((x) => (
                <option key={x} value={x}>
                  {statusLabel[x]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('shared.jurisdiction')}>
            <Select value={params.get('jurisdiction') ?? ''} onChange={(_, d) => set('jurisdiction', d.value)}>
              <option value="">{t('shared.all')}</option>
              {JURISDICTIONS.map((x) => (
                <option key={x} value={x}>
                  {jurisdictionLabel[x]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('shared.productFamily')}>
            <Select value={params.get('deviceFamily') ?? ''} onChange={(_, d) => set('deviceFamily', d.value)}>
              <option value="">{t('shared.all')}</option>
              {DEVICE_FAMILIES.map((x) => (
                <option key={x} value={x}>
                  {familyLabel[x]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('shared.criticality')}>
            <Select value={params.get('criticality') ?? ''} onChange={(_, d) => set('criticality', d.value)}>
              <option value="">{t('shared.all')}</option>
              {CRITICALITY_CATEGORIES.map((x) => (
                <option key={x} value={x}>
                  {criticalityShort[x]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('cases.deadlineWithin')}>
            <Select value={params.get('deadlineWithinDays') ?? ''} onChange={(_, d) => set('deadlineWithinDays', d.value)}>
              <option value="">{t('cases.any')}</option>
              <option value="1">{t('cases.hours24')}</option>
              <option value="3">{t('cases.days3')}</option>
              <option value="7">{t('cases.days7')}</option>
              <option value="15">{t('cases.days15')}</option>
            </Select>
          </Field>
          <Field label={t('cases.search')}>
            <Input value={params.get('q') ?? ''} onChange={(_, d) => set('q', d.value)} placeholder={t('cases.searchPlaceholder')} />
          </Field>
        </div>
      </Section>
      <Section title={t('cases.casesCount', { n: cases.data?.length ?? 0 })}>
        <ErrorBar error={cases.error} />
        {cases.isLoading && <Loading />}
        {cases.data && cases.data.length === 0 && <Text className={s.muted}>{t('cases.empty')}</Text>}
        {cases.data && cases.data.length > 0 && (
          <Table size="small" aria-label={t('cases.tableAria')} style={{ minWidth: 1000 }}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell className="nowrap" style={{ width: 130 }}>
                  {t('shared.reference')}
                </TableHeaderCell>
                <TableHeaderCell style={{ width: '34%' }}>{t('shared.title')}</TableHeaderCell>
                <TableHeaderCell style={{ width: '20%' }}>{t('cases.colProduct')}</TableHeaderCell>
                <TableHeaderCell className="nowrap">{t('shared.jurAbbr')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.status')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.criticality')}</TableHeaderCell>
                <TableHeaderCell className="nowrap">{t('cases.colAwareness')}</TableHeaderCell>
                <TableHeaderCell>{t('cases.colNextDeadline')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {cases.data.map((c) => (
                <TableRow key={c.id}>
                  <TableCell className="nowrap">
                    <AppLink to={`/cases/${c.id}`}>{c.reference}</AppLink>
                  </TableCell>
                  <TableCell>
                    <div className="clamp2" title={c.title}>
                      {c.title}
                    </div>
                    {c.signalCount > 1 && (
                      <Text size={200} className={s.muted}>
                        {t('cases.signalCount', { n: c.signalCount })}
                      </Text>
                    )}
                  </TableCell>
                  <TableCell>
                    <div className="clamp2" title={[c.deviceName, c.lot].filter(Boolean).join(' · ')}>
                      {c.deviceName}
                    </div>
                    {c.lot && (
                      <Text size={200} className={s.muted} block>
                        {t('cases.lot', { lot: c.lot })}
                      </Text>
                    )}
                  </TableCell>
                  <TableCell className="nowrap">{c.jurisdiction}</TableCell>
                  <TableCell>
                    <StatusBadge status={c.status} />
                    {c.dissentResolutionPending && (
                      <Text size={200} className={s.muted} block>
                        {t('cases.flagDissent')}
                      </Text>
                    )}
                    {c.deadlineRelaxationPending && (
                      <Text size={200} className={s.muted} block>
                        {t('cases.flagRelaxation')}
                      </Text>
                    )}
                    {c.awarenessClarificationPending && (
                      <Text size={200} className={s.muted} block>
                        {t('cases.flagClarification')}
                      </Text>
                    )}
                    {c.informationStatus === 'REQUESTED' && (
                      <Text size={200} className={s.muted} block>
                        {t('cases.flagInfoRequested')}
                      </Text>
                    )}
                  </TableCell>
                  <TableCell>
                    <CriticalityBadge category={c.criticality} />
                  </TableCell>
                  <TableCell className="nowrap">{fmtDate(c.awarenessDate)}</TableCell>
                  <TableCell>
                    <DeadlineBadge deadline={c.nextDeadline} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>
    </div>
  );
}
