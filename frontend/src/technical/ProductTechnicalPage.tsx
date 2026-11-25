import { useMemo, useState, type ReactNode } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { i18n } from '../i18n';
import {
  Badge,
  Dropdown,
  MessageBar,
  MessageBarBody,
  Option,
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
import { AppLink, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { technicalApi } from './api';
import { DocRef, fmtLimits, qaStatusColor, qaStatusLabel } from './TechnicalCorrelationPanel';
import type { DesignComponent, KeyValueRow, LotQa, ProductTechnical } from './types';

type TabKey = 'construction' | 'specs' | 'tests' | 'lots' | 'risks' | 'docs';
const TABS: TabKey[] = ['construction', 'specs', 'tests', 'lots', 'risks', 'docs'];

const naturalItem = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });
const fmtNum = (v?: number | null) => (v == null ? '–' : String(v));

function SimpleTable({ label, cols, rows }: { label: string; cols: [string, string][]; rows: KeyValueRow[] }) {
  const { t } = useTranslation('technical');
  if (!rows.length) return <Text>{t('noEntries')}</Text>;
  return (
    <Table size="small" aria-label={label}>
      <TableHeader>
        <TableRow>
          {cols.map(([, h]) => (
            <TableHeaderCell key={h}>{h}</TableHeaderCell>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r, i) => (
          <TableRow key={i}>
            {cols.map(([k]) => (
              <TableCell key={k}>{r[k] ?? '–'}</TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** Produktliste (/products). */
export function ProductListPage() {
  const s = useUi();
  const { t } = useTranslation('technical');
  const q = useQuery({ queryKey: ['tech-products'], queryFn: technicalApi.listProducts });
  return (
    <div className={s.page}>
      <PageHeader title={t('list.title')} subtitle={t('list.subtitle')} />
      <MessageBar intent="warning" layout="multiline">
        <MessageBarBody>{t('fictive')}</MessageBarBody>
      </MessageBar>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBar error={q.error} />}
      {q.data && (
        <Section title={t('list.count', { n: q.data.length })}>
          <Table size="small" aria-label={t('list.tableLabel')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('list.colProduct')}</TableHeaderCell>
                <TableHeaderCell>{t('list.colModel')}</TableHeaderCell>
                <TableHeaderCell>{t('list.colFamily')}</TableHeaderCell>
                <TableHeaderCell>UDI-DI</TableHeaderCell>
                <TableHeaderCell>{t('list.colComponents')}</TableHeaderCell>
                <TableHeaderCell>{t('list.colDocuments')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data.map((p) => (
                <TableRow key={p.productCode}>
                  <TableCell>
                    <AppLink to={`/products/${p.productCode}`}>{p.tradeName}</AppLink>
                  </TableCell>
                  <TableCell>{p.model}</TableCell>
                  <TableCell>{p.deviceFamily}</TableCell>
                  <TableCell className={s.mono}>{p.udiDi}</TableCell>
                  <TableCell>{p.componentCount}</TableCell>
                  <TableCell>{p.documentCount}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}
    </div>
  );
}

/** Produktseite (/products/:productId) mit Tabs Aufbau / Spezifikation / Tests / Chargen-QA / Risiken / Dokumente. */
export function ProductTechnicalPage() {
  const { productId = '' } = useParams();
  const [params, setParams] = useSearchParams();
  const s = useUi();
  const { t } = useTranslation('technical');
  const lotParam = params.get('lot');
  const [tab, setTab] = useState<TabKey>((params.get('tab') as TabKey) || (lotParam ? 'lots' : 'construction'));
  const q = useQuery({ queryKey: ['tech-product', productId], queryFn: () => technicalApi.getProductTechnical(productId) });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error ?? new Error(t('product.notFound'))} />;
  const p = q.data;
  const selectTab = (k: TabKey) => {
    setTab(k);
    const next = new URLSearchParams(params);
    next.set('tab', k);
    setParams(next, { replace: true });
  };

  return (
    <div className={s.page}>
      <PageHeader
        title={`${p.tradeName} (${p.model})`}
        subtitle={
          <span className={s.row}>
            <Badge appearance="outline">{p.deviceFamily}</Badge>
            {p.riskClass && <Badge appearance="outline">{t('product.riskClass', { cls: p.riskClass })}</Badge>}
            <span className={s.mono}>UDI-DI {p.udiDi}</span>
            {p.basicUdiDi && <span className={s.mono}>Basic UDI-DI {p.basicUdiDi}</span>}
          </span>
        }
        actions={<AppLink to="/products">{t('product.back')}</AppLink>}
      />
      <MessageBar intent="warning" layout="multiline">
        <MessageBarBody>{(i18n.language?.startsWith('de') && p.disclaimer) || t('fictive')}</MessageBarBody>
      </MessageBar>
      {p.summary && <Text>{p.summary}</Text>}
      <TabList selectedValue={tab} onTabSelect={(_, d) => selectTab(d.value as TabKey)} aria-label={t('product.areas')}>
        {TABS.map((k) => (
          <Tab key={k} value={k}>
            {t(`tabs.${k}`)}
          </Tab>
        ))}
      </TabList>
      {tab === 'construction' && <Construction p={p} />}
      {tab === 'specs' && <Specs p={p} />}
      {tab === 'tests' && <Tests p={p} />}
      {tab === 'lots' && (
        <Lots
          p={p}
          lot={lotParam}
          onLot={(l) => {
            const next = new URLSearchParams(params);
            next.set('lot', l);
            next.set('tab', 'lots');
            setParams(next, { replace: true });
          }}
        />
      )}
      {tab === 'risks' && <Risks p={p} />}
      {tab === 'docs' && <Docs p={p} />}
    </div>
  );
}

function ComponentTree({ components }: { components: DesignComponent[] }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  const rows = useMemo(() => [...components].sort((a, b) => naturalItem(a.item, b.item)), [components]);
  return (
    <Table size="small" aria-label={t('bom.label')}>
      <TableHeader>
        <TableRow>
          <TableHeaderCell style={{ width: '28%' }}>{t('bom.colItem')}</TableHeaderCell>
          <TableHeaderCell>{t('bom.colMaterial')}</TableHeaderCell>
          <TableHeaderCell>{t('bom.colDimensions')}</TableHeaderCell>
          <TableHeaderCell>{t('bom.colSupplier')}</TableHeaderCell>
          <TableHeaderCell>{t('bom.colProcess')}</TableHeaderCell>
          <TableHeaderCell>{t('bom.colHazardTest')}</TableHeaderCell>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((c) => {
          const depth = c.item.split('.').length - 1;
          return (
            <TableRow key={c.componentId}>
              <TableCell>
                <span style={{ paddingLeft: `${depth * 16}px`, fontWeight: depth === 0 ? 600 : undefined }}>
                  <span className={s.mono}>{c.item}</span> {c.name}
                </span>
              </TableCell>
              <TableCell>
                {c.material ?? '–'}
                {c.standard && <Text className={s.muted}> ({c.standard})</Text>}
              </TableCell>
              <TableCell>{c.dimensions ?? '–'}</TableCell>
              <TableCell>{c.supplier ?? '–'}</TableCell>
              <TableCell>{c.process ?? '–'}</TableCell>
              <TableCell className={s.mono}>{[...(c.hazardIds ?? []), ...(c.testRefs ?? [])].join(', ') || '–'}</TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

function Construction({ p }: { p: ProductTechnical }) {
  const { t } = useTranslation('technical');
  return (
    <>
      <Section title={t('construction.bomTitle', { n: p.components.length })} actions={p.constructionRef ? <DocRef c={{ docNo: p.constructionRef, title: t('construction.constructionDoc') }} /> : undefined}>
        <ComponentTree components={p.components} />
      </Section>
      <Section title={t('construction.assemblyTitle')}>
        <SimpleTable
          label={t('construction.assemblyLabel')}
          rows={p.assembly}
          cols={[
            ['step', t('construction.colStep')],
            ['operation', t('construction.colOperation')],
            ['parameters', t('construction.colParameters')],
            ['inspection', t('construction.colInspection')],
          ]}
        />
      </Section>
      <Section title={t('construction.interfacesTitle')}>
        <SimpleTable
          label={t('construction.interfacesTitle')}
          rows={p.interfaces}
          cols={[
            ['name', t('construction.colInterface')],
            ['parts', t('construction.colParts')],
            ['spec', t('construction.colSpec')],
            ['hazard', t('construction.colHazard')],
          ]}
        />
      </Section>
      {p.variants.length > 1 && (
        <Section title={t('construction.variantsTitle')}>
          <SimpleTable
            label={t('construction.variantsTitle')}
            rows={p.variants.map((v) => ({ ...v, legacy: v.legacy ? t('construction.legacyYes') : t('construction.legacyNo') }))}
            cols={[
              ['model', t('construction.colModel')],
              ['udiDi', 'UDI-DI'],
              ['regulation', t('construction.colRegulation')],
              ['legacy', t('construction.colLegacy')],
            ]}
          />
        </Section>
      )}
    </>
  );
}

function Specs({ p }: { p: ProductTechnical }) {
  const { t } = useTranslation('technical');
  return (
    <>
      <Section title={t('specs.title')}>
        <SimpleTable
          label={t('specs.label')}
          rows={p.specs as unknown as KeyValueRow[]}
          cols={[
            ['attribute', t('specs.colAttribute')],
            ['value', t('specs.colValue')],
            ['unit', t('specs.colUnit')],
            ['tolerance', t('specs.colTolerance')],
            ['sourceDoc', t('specs.colSource')],
          ]}
        />
      </Section>
      <Section title={t('specs.clinicalTitle')}>
        <SimpleTable
          label={t('specs.clinicalLabel')}
          rows={p.clinical}
          cols={[
            ['study', t('specs.colStudy')],
            ['design', t('specs.colDesign')],
            ['n', 'n'],
            ['endpoint', t('specs.colEndpoint')],
            ['follow_up', t('specs.colFollowUp')],
            ['result', t('specs.colResult')],
          ]}
        />
      </Section>
    </>
  );
}

function Tests({ p }: { p: ProductTechnical }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  return (
    <Section title={t('tests.title', { n: p.verificationTests.length })}>
      <Table size="small" aria-label={t('tests.label')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('tests.colTest')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colStandard')}</TableHeaderCell>
            <TableHeaderCell>n</TableHeaderCell>
            <TableHeaderCell>{t('tests.colCriterion')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colMin')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colMean')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colMax')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colSd')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colResult')}</TableHeaderCell>
            <TableHeaderCell>{t('tests.colReport')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {p.verificationTests.map((vt) => (
            <TableRow key={vt.testId}>
              <TableCell>
                {vt.title}
                {vt.feature && <Text className={s.muted}> – {vt.feature}</Text>}
              </TableCell>
              <TableCell>{vt.standard ?? '–'}</TableCell>
              <TableCell>{vt.nText ?? fmtNum(vt.n)}</TableCell>
              <TableCell>{vt.criterion ?? '–'}</TableCell>
              {vt.mean != null ? (
                <>
                  <TableCell>{fmtNum(vt.min)}</TableCell>
                  <TableCell>{fmtNum(vt.mean)}</TableCell>
                  <TableCell>{fmtNum(vt.max)}</TableCell>
                  <TableCell>{fmtNum(vt.sd)}</TableCell>
                </>
              ) : (
                <TableCell colSpan={4}>{vt.measured ?? '–'}</TableCell>
              )}
              <TableCell>
                <Badge appearance="tint" color={/fail|n\.\s?i\.\s?o/i.test(vt.result ?? '') ? 'danger' : 'success'}>
                  {vt.result ?? '–'}
                </Badge>
              </TableCell>
              <TableCell>{vt.reportRef ? <DocRef c={{ docNo: vt.reportRef, title: vt.title }} /> : '–'}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
  );
}

function Lots({ p, lot, onLot }: { p: ProductTechnical; lot: string | null; onLot: (l: string) => void }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  const selected = lot && p.lots.some((l) => l.lotNumber === lot) ? lot : (p.lots.find((l) => l.anomalyCount > 0) ?? p.lots[0])?.lotNumber;
  const q = useQuery({ queryKey: ['lot-qa', selected], queryFn: () => technicalApi.getLotQa(selected!), enabled: !!selected });
  return (
    <>
      <Section title={t('lots.title', { n: p.lots.length })}>
        <Table size="small" aria-label={t('lots.label')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('lots.colLot')}</TableHeaderCell>
              <TableHeaderCell>{t('lots.colModel')}</TableHeaderCell>
              <TableHeaderCell>{t('lots.colRelease')}</TableHeaderCell>
              <TableHeaderCell>{t('lots.colQuantity')}</TableHeaderCell>
              <TableHeaderCell>{t('lots.colAnomalies')}</TableHeaderCell>
              <TableHeaderCell>{t('lots.colDeviations')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {p.lots.map((l) => (
              <TableRow key={l.lotNumber} aria-selected={l.lotNumber === selected} style={l.lotNumber === selected ? { fontWeight: 600 } : undefined}>
                <TableCell>
                  <a
                    href="#"
                    className={s.link}
                    onClick={(e) => {
                      e.preventDefault();
                      onLot(l.lotNumber);
                    }}
                  >
                    {l.lotNumber}
                  </a>
                  {l.legacy && <Badge appearance="outline" size="small"> MDD</Badge>}
                </TableCell>
                <TableCell>{l.model ?? '–'}</TableCell>
                <TableCell>{l.releaseDate ?? '–'}</TableCell>
                <TableCell>{l.quantity ?? '–'}</TableCell>
                <TableCell>
                  {l.anomalyCount > 0 ? (
                    <Badge appearance="tint" color="warning">
                      {l.anomalyCount}
                    </Badge>
                  ) : (
                    '–'
                  )}
                </TableCell>
                <TableCell>{l.deviationRefs.join(', ') || '–'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <div className={s.row}>
          <Text>{t('lots.selectLot')}</Text>
          <Dropdown aria-label={t('lots.selectLotLabel')} value={selected ?? ''} selectedOptions={selected ? [selected] : []} onOptionSelect={(_, d) => d.optionValue && onLot(d.optionValue)}>
            {p.lots.map((l) => (
              <Option key={l.lotNumber} value={l.lotNumber}>
                {l.lotNumber}
              </Option>
            ))}
          </Dropdown>
        </div>
      </Section>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBar error={q.error} />}
      {q.data && <LotQaView qa={q.data} />}
    </>
  );
}

function LotQaView({ qa }: { qa: LotQa }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  const header: [ReactNode, ReactNode][] = [
    [t('lotQa.record'), qa.recordRef ? <DocRef c={{ docNo: qa.recordRef, title: t('lotQa.recordTitle', { lot: qa.lotNumber }) }} /> : '–'],
    [t('lotQa.manufacturingRelease'), `${qa.manufacturingDate ?? '–'} / ${qa.releaseDate ?? '–'}`],
    [t('lotQa.quantity'), qa.quantity ?? '–'],
    [t('lotQa.deviations'), qa.deviationRefs.join(', ') || '–'],
  ];
  return (
    <>
      <Section title={t('lotQa.title', { lot: qa.lotNumber })}>
        <KeyValues items={header} />
        {qa.remarks.length > 0 && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              {qa.remarks.map((r, i) => (
                <div key={i}>{r}</div>
              ))}
            </MessageBarBody>
          </MessageBar>
        )}
        <Table size="small" aria-label={t('lotQa.tableLabel')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('lotQa.colTest')}</TableHeaderCell>
              <TableHeaderCell>{t('lotQa.colMethod')}</TableHeaderCell>
              <TableHeaderCell>n</TableHeaderCell>
              <TableHeaderCell>{t('lotQa.colValue')}</TableHeaderCell>
              <TableHeaderCell>{t('lotQa.colLimits')}</TableHeaderCell>
              <TableHeaderCell>{t('lotQa.colMargin')}</TableHeaderCell>
              <TableHeaderCell>{t('lotQa.colStatus')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {qa.results.map((r) => (
              <TableRow key={r.testKey} style={r.status !== 'PASS' ? { background: 'var(--colorPaletteYellowBackground1)' } : undefined}>
                <TableCell>{r.test}</TableCell>
                <TableCell>{r.method ?? '–'}</TableCell>
                <TableCell>{r.n ?? '–'}</TableCell>
                <TableCell>{r.value != null ? `${r.value} ${r.unit ?? ''}` : (r.textValue ?? '–')}</TableCell>
                <TableCell>{fmtLimits(r)}</TableCell>
                <TableCell>{r.marginPct != null ? `${r.marginPct} %` : '–'}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={qaStatusColor(r.status)}>
                    {qaStatusLabel(r.status)}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
      {qa.components.length > 0 && (
        <Section title={t('lotQa.componentLotsTitle')}>
          <SimpleTable
            label={t('lotQa.componentLotsLabel')}
            rows={qa.components as unknown as KeyValueRow[]}
            cols={[
              ['item', t('lotQa.colItem')],
              ['component', t('lotQa.colComponent')],
              ['componentLot', t('lotQa.colComponentLot')],
              ['supplier', t('lotQa.colSupplier')],
              ['entry', t('lotQa.colEntry')],
            ]}
          />
        </Section>
      )}
      <Text size={200} className={s.muted}>
        {(i18n.language?.startsWith('de') && qa.disclaimer) || t('fictive')}
      </Text>
    </>
  );
}

function Risks({ p }: { p: ProductTechnical }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  return (
    <Section title={t('risks.title', { n: p.hazards.length })}>
      <Table size="small" aria-label={t('risks.label')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('risks.colId')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colHazard')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colHarm')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colImdrf')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colSeverity')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colProbability')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colRate')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colControls')}</TableHeaderCell>
            <TableHeaderCell>{t('risks.colComponents')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {p.hazards.map((h) => (
            <TableRow key={h.hazardId}>
              <TableCell className={s.mono}>{h.hazardId}</TableCell>
              <TableCell>{h.hazard}</TableCell>
              <TableCell>{h.harm ?? '–'}</TableCell>
              <TableCell className={s.mono}>{(h.imdrfCodes ?? []).join(', ') || '–'}</TableCell>
              <TableCell>{fmtNum(h.severity)}</TableCell>
              <TableCell>
                {fmtNum(h.probabilityBefore)} → {fmtNum(h.probabilityAfter)}
              </TableCell>
              <TableCell>{fmtNum(h.ratePer1000Quarter)}</TableCell>
              <TableCell>{h.controls ?? '–'}</TableCell>
              <TableCell className={s.mono}>{(h.componentItems ?? []).join(', ') || '–'}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
  );
}

function Docs({ p }: { p: ProductTechnical }) {
  const s = useUi();
  const { t } = useTranslation('technical');
  return (
    <Section title={t('docs.title', { n: p.documents.length })}>
      <Table size="small" aria-label={t('docs.label')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('docs.colDocNo')}</TableHeaderCell>
            <TableHeaderCell>{t('docs.colType')}</TableHeaderCell>
            <TableHeaderCell>{t('docs.colTitle')}</TableHeaderCell>
            <TableHeaderCell>{t('docs.colLot')}</TableHeaderCell>
            <TableHeaderCell>{t('docs.colPath')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {p.documents.map((d) => (
            <TableRow key={d.docNo}>
              <TableCell>
                <DocRef c={d} />
              </TableCell>
              <TableCell>{d.docType}</TableCell>
              <TableCell>{d.title}</TableCell>
              <TableCell>{d.lotNumber ?? '–'}</TableCell>
              <TableCell className={s.mono}>{d.path ?? '–'}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
  );
}
