import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Field,
  Input,
  Select,
  Tab,
  TabList,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
} from '@fluentui/react-components';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api';
import { DEVICE_FAMILIES, type DeviceFamily, type PeriodicReport, type PeriodicReportType } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { PdfDownloadButton } from '../components/PdfDownloadButton';
import { familyLabel, fmtDate, fmtDateTime } from '../labels';

const REPORT_TYPES: PeriodicReportType[] = ['TREND', 'PSR', 'PSUR'];

export function PmsReportsPage() {
  const s = useUi();
  const { t } = useTranslation('pages');
  const qc = useQueryClient();
  const { me } = useAuth();
  const [type, setType] = useState<PeriodicReportType>('TREND');
  const [family, setFamily] = useState<DeviceFamily>('HIP');
  const year = new Date().getFullYear();
  const [from, setFrom] = useState(`${year - 1}-01-01`);
  const [to, setTo] = useState(`${year - 1}-12-31`);
  const list = useQuery({ queryKey: ['periodic', type], queryFn: () => api.listPeriodicReports(type) });
  const gen = useMutation({
    mutationFn: () => api.generatePeriodicReport(type, { deviceFamily: family, periodFrom: from, periodTo: to }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['periodic', type] }),
  });
  const canGenerate = hasRole(me, 'RAReviewer', 'PRRC', 'Admin');

  return (
    <div className={s.page}>
      <PageHeader title={t('pmsReports.title')} subtitle={t('pmsReports.subtitle')} />
      <TabList selectedValue={type} onTabSelect={(_, d) => setType(d.value as PeriodicReportType)}>
        {REPORT_TYPES.map((rt) => (
          <Tab key={rt} value={rt}>
            {t(`pmsReports.types.${rt}.title`)}
          </Tab>
        ))}
      </TabList>
      <Section title={t('pmsReports.generateSection')}>
        <Text className={s.muted} block>
          {t(`pmsReports.types.${type}.hint`)}
        </Text>
        <div className={s.grid4}>
          <Field label={t('shared.productFamily')}>
            <Select value={family} onChange={(_, d) => setFamily(d.value as DeviceFamily)}>
              {DEVICE_FAMILIES.map((f) => (
                <option key={f} value={f}>
                  {familyLabel[f]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('pmsReports.periodFrom')}>
            <Input type="date" value={from} onChange={(_, d) => setFrom(d.value)} />
          </Field>
          <Field label={t('pmsReports.periodTo')}>
            <Input type="date" value={to} onChange={(_, d) => setTo(d.value)} />
          </Field>
          <Field label=" ">
            <Button appearance="primary" disabled={!canGenerate || gen.isPending} onClick={() => gen.mutate()}>
              {t('pmsReports.generate')}
            </Button>
          </Field>
        </div>
        {!canGenerate && <Text className={s.muted}>{t('pmsReports.generateRestricted')}</Text>}
        <ErrorBar error={gen.error} />
      </Section>
      <ErrorBar error={list.error} />
      {list.isLoading && <Loading />}
      {list.data?.length === 0 && <Text className={s.muted}>{t('pmsReports.noReports')}</Text>}
      {list.data && list.data.length > 0 && (
        <Section title={t('pmsReports.overview')}>
          <Table size="small" aria-label={t('pmsReports.overview')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('shared.productFamily')}</TableHeaderCell>
                <TableHeaderCell>{t('pmsReports.colPeriod')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.status')}</TableHeaderCell>
                <TableHeaderCell>{t('shared.created')}</TableHeaderCell>
                <TableHeaderCell>PDF</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...list.data]
                .sort((a, b) => b.generatedAt.localeCompare(a.generatedAt))
                .map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>{familyLabel[r.deviceFamily]}</TableCell>
                    <TableCell>
                      {fmtDate(r.periodFrom)} – {fmtDate(r.periodTo)}
                    </TableCell>
                    <TableCell>{r.status}</TableCell>
                    <TableCell>{fmtDateTime(r.generatedAt)}</TableCell>
                    <TableCell>
                      <PdfDownloadButton size="small" appearance="subtle" label="PDF" load={() => api.getPeriodicReportPdf(r.type, r.id)} />
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        </Section>
      )}
      {[...(list.data ?? [])]
        .sort((a, b) => b.generatedAt.localeCompare(a.generatedAt))
        .map((r) => (
          <PeriodicReportView key={r.id} r={r} />
        ))}
    </div>
  );
}

function PeriodicReportView({ r }: { r: PeriodicReport }) {
  const s = useUi();
  const { t } = useTranslation('pages');
  return (
    <Section
      actions={<PdfDownloadButton load={() => api.getPeriodicReportPdf(r.type, r.id)} />}
      title={
        <span className={s.row}>
          {r.type} · {familyLabel[r.deviceFamily]} · {fmtDate(r.periodFrom)} – {fmtDate(r.periodTo)}
          {r.breach !== undefined && (
            <Badge color={r.breach ? 'danger' : 'success'} appearance="filled">
              {r.breach ? t('pmsReports.breach') : t('pmsReports.underThreshold')}
            </Badge>
          )}
        </span>
      }
    >
      <KeyValues
        items={[
          [t('shared.status'), r.status],
          [t('shared.created'), fmtDateTime(r.generatedAt)],
          [t('pmsReports.pmsPlan'), r.pmsPlanVersion],
          [t('pmsReports.lineage'), <span key="l" className={s.mono}>{r.lineageTag}</span>],
          ...(r.indicator ? ([[t('pmsReports.indicator'), r.indicator]] as [string, string][]) : []),
          ...(r.method ? ([[t('pmsReports.method'), r.method]] as [string, string][]) : []),
        ]}
      />
      <Text block>{r.summary}</Text>
      {r.series && r.series.length > 0 && (
        <div style={{ width: '100%', height: 280 }}>
          <ResponsiveContainer>
            <LineChart data={r.series}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="period" />
              <YAxis />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="value" name={t('pmsReports.observed')} stroke="#13224A" strokeWidth={2} />
              <Line type="monotone" dataKey="baseline" name={t('pmsReports.baseline')} stroke="#8a8886" strokeDasharray="4 4" />
              <Line type="stepAfter" dataKey="threshold" name={t('pmsReports.threshold')} stroke="#d13438" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {r.tables?.map((tbl) => (
        <div key={tbl.title} className={s.sectionGap}>
          <Text weight="semibold">{tbl.title}</Text>
          <Table size="small" aria-label={tbl.title}>
            <TableHeader>
              <TableRow>
                {tbl.columns.map((c) => (
                  <TableHeaderCell key={c}>{c}</TableHeaderCell>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {tbl.rows.map((row, i) => (
                <TableRow key={i}>
                  {row.map((v, j) => (
                    <TableCell key={j}>{v}</TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ))}
      {r.sections?.map((sec) => (
        <div key={sec.title} className={s.sectionGap}>
          <Text weight="semibold">{sec.title}</Text>
          <Text block>{sec.content}</Text>
        </div>
      ))}
    </Section>
  );
}
