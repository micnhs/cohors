import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge, Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow, Text, type BadgeProps } from '@fluentui/react-components';
import { AppLink, KeyValues, Section, useUi } from '../components/ui';
import { tr } from '../i18n';
import { technicalApi } from './api';
import type { QaResult, TechnicalAttribution, TechnicalCitation, TechnicalCorrelation } from './types';

export const attributionColor: Record<TechnicalAttribution, BadgeProps['color']> = {
  LOT: 'danger',
  DESIGN: 'warning',
  USE: 'informative',
  UNDETERMINED: 'subtle',
};

const FINDING_TYPES = ['HAZARD', 'COMPONENT', 'LOT_QA', 'LOT_REMARK', 'DEVIATION', 'DESIGN_VERIFICATION'];
const findingLabel = (type: string) => (FINDING_TYPES.includes(type) ? tr(`technical:finding.${type}`) : type);

export const qaStatusColor = (status: string): BadgeProps['color'] => (status === 'OOS' ? 'danger' : status === 'NEAR_LIMIT' ? 'warning' : 'success');
export const qaStatusLabel = (status: string) => (['OOS', 'NEAR_LIMIT', 'PASS'].includes(status) ? tr(`technical:qaStatus.${status}`) : status);

export function fmtLimits(r: Pick<QaResult, 'lower' | 'upper' | 'unit'>) {
  const u = r.unit ? ` ${r.unit}` : '';
  if (r.lower != null && r.upper != null) return `${r.lower} – ${r.upper}${u}`;
  if (r.lower != null) return `≥ ${r.lower}${u}`;
  if (r.upper != null) return `≤ ${r.upper}${u}`;
  return '–';
}

export function DocRef({ c }: { c: Pick<TechnicalCitation, 'docNo' | 'title'> }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  const [err, setErr] = useState<string | null>(null);
  if (!technicalApi.documentUrl(c.docNo))
    return (
      <span className={s.mono} title={c.title}>
        {c.docNo}
      </span>
    );
  return (
    <a
      className={`${s.link} ${s.mono}`}
      href="#"
      title={err ?? t('correlation.openPdf', { title: c.title })}
      onClick={(e) => {
        e.preventDefault();
        technicalApi.openDocument(c.docNo).catch((x: Error) => setErr(x.message));
      }}
    >
      {c.docNo}
      {err && ' ⚠'}
    </a>
  );
}

/** Abschnitt „Technische Korrelation“ im Fall (Correlation Agent × Produktdatenbank). */
export function TechnicalCorrelationPanel({ tc }: { tc?: TechnicalCorrelation | null }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  if (!tc) return null;
  return (
    <Section
      title={t('correlation.title')}
      actions={
        <Badge appearance="filled" color={attributionColor[tc.attribution]}>
          {t('correlation.plausibleCause', { label: t(`attribution.${tc.attribution}`, { defaultValue: tc.attributionLabel }) })}
        </Badge>
      }
    >
      <Text block>{tc.summary}</Text>
      {tc.llmAssessment && (
        <Text block>
          <b>{t('correlation.assessment')}</b> {tc.llmAssessment}
        </Text>
      )}
      <KeyValues
        items={[
          [t('correlation.productLot'), <AppLink key="p" to={`/products/${tc.productCode}${tc.lotNumber ? `?lot=${encodeURIComponent(tc.lotNumber)}` : ''}`}>{`${tc.tradeName} · ${tc.lotNumber ?? '–'}`}</AppLink>],
          [t('correlation.attributionBasis'), tc.attributionBasis ?? '–'],
          [t('correlation.hazards'), tc.hazards.map((h) => `${h.hazardId} ${h.hazard}`).join(' · ') || '–'],
          [t('correlation.components'), tc.components.map((c) => `${t('correlation.componentEntry', { item: c.item, name: c.name })}${c.componentLot ? t('correlation.componentLot', { lot: c.componentLot, supplier: c.supplier ?? '' }) : ''}`).join(' · ') || '–'],
          [t('correlation.deviations'), tc.deviationRefs.join(', ') || '–'],
        ]}
      />
      {tc.findings.length > 0 && (
        <ul className={s.citeList} aria-label={t('correlation.findings')}>
          {tc.findings.map((f, i) => (
            <li key={i}>
              <Badge appearance="outline" size="small">
                {findingLabel(f.type)}
              </Badge>{' '}
              <Text>{f.text}</Text>
              {f.docNo && (
                <>
                  {' '}
                  <Text className={s.muted}>[</Text>
                  <DocRef c={{ docNo: f.docNo, title: f.docNo }} />
                  <Text className={s.muted}>]</Text>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {tc.lotAnomalies.length > 0 && (
        <Table size="small" aria-label={t('correlation.anomaliesLabel')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('correlation.colLotTest')}</TableHeaderCell>
              <TableHeaderCell>{t('correlation.colValue')}</TableHeaderCell>
              <TableHeaderCell>{t('correlation.colLimits')}</TableHeaderCell>
              <TableHeaderCell>{t('correlation.colMargin')}</TableHeaderCell>
              <TableHeaderCell>{t('correlation.colStatus')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {tc.lotAnomalies.map((r) => (
              <TableRow key={r.testKey}>
                <TableCell>{r.test}</TableCell>
                <TableCell>{r.value != null ? `${r.value} ${r.unit ?? ''}` : r.textValue}</TableCell>
                <TableCell>{fmtLimits(r)}</TableCell>
                <TableCell>{r.marginPct != null ? t('correlation.marginOfBand', { pct: r.marginPct }) : '–'}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={qaStatusColor(r.status)}>
                    {qaStatusLabel(r.status)}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <div>
        <Text weight="semibold">{t('correlation.sources')}</Text>
        {tc.citations.map((c, i) => (
          <span key={c.docNo}>
            {i > 0 && ' · '}
            <DocRef c={c} /> <Text className={s.muted}>{c.title}</Text>
          </span>
        ))}
      </div>
      {tc.disclaimer && (
        <Text size={200} className={s.muted}>
          {tc.disclaimer}
        </Text>
      )}
    </Section>
  );
}
