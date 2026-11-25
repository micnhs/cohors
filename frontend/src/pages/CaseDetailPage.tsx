import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Badge,
  Button,
  Card,
  MessageBar,
  MessageBarBody,
  Switch,
  Tab,
  TabList,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  makeStyles,
} from '@fluentui/react-components';
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useTranslation } from 'react-i18next';
import {
  AlreadyReportedCard,
  AwarenessCard,
  AwarenessClarificationCard,
  CorrelationThresholdNote,
  DeadlineProtectionCard,
  DissentDirectionDetail,
  MissingInfoCard,
  missingItemLabel,
  SourceAssessmentCard,
  SphtCheckDetail,
} from '../components/Eval2Panels';
import { api } from '../api';
import { currentLocale } from '../i18n';
import type { CaseDetail } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { AuditTimeline } from '../components/AuditTimeline';
import { AiStatusBanner, bannerShowsRerun } from '../components/AiStatusBanner';
import { AddFollowUpDocument } from '../components/AddFollowUpDocument';
import { ReactivateCase } from '../components/ReactivateCase';
import { AiRunHistoryCard } from '../components/AiRunHistoryCard';
import { PipelineErrorsPanel, rowsFromRuns, rowsFromSignalErrors } from '../components/PipelineErrorsPanel';
import { RerunActions } from '../components/RerunActions';
import { CaseFieldsCard } from '../components/CaseFieldsCard';
import { CaseLearningPanel } from '../components/CaseLearningPanel';
import { CaseLinksCard } from '../components/CaseLinksCard';
import { CaseSourceViewer, SignalDocumentViewer, type HighlightRequest } from '../components/DocumentViewer';
import { ProcessStepper } from '../components/ProcessStepper';
import { MedicalReviewPanel, RaReviewPanel } from '../components/ReviewPanels';
import {
  AckBadge,
  AppLink,
  ConfidenceBar,
  CriticalityBadge,
  DeadlineBadge,
  DiffTable,
  ErrorBar,
  KeyValues,
  Loading,
  PageHeader,
  ProvenanceCard,
  Section,
  StatusBadge,
  useUi,
} from '../components/ui';
import {
  causalityLabel,
  channelLabel,
  correlationKindLabel,
  criticalityLabel,
  deadlineTypeLabel,
  familyLabel,
  fmtDate,
  fmtDateTime,
  fmtValue,
  harmLabel,
  jurisdictionLabel,
  medicalActionLabel,
  reportTypeLabel,
  roleLabel,
  sourceLabel,
} from '../labels';
import { aiRationaleOf, aiRationaleSectionsOf, aiValueOf, changeFieldLabel, effectiveValueOf } from '../review';
import { Markdown } from '../components/Markdown';
import { TechnicalCorrelationPanel } from '../technical/TechnicalCorrelationPanel';
import { useUserName } from '../components/UserName';

type TabKey = 'overview' | 'sources' | 'medical' | 'correlations' | 'risk' | 'criticality' | 'learning' | 'provenance' | 'audit';

const useSplitStyles = makeStyles({
  split: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)',
    gap: '16px',
    alignItems: 'start',
    '@media (max-width: 1100px)': { gridTemplateColumns: 'minmax(0, 1fr)' },
  },
  col: { display: 'flex', flexDirection: 'column', gap: '16px', minWidth: 0 },
  aside: {
    position: 'sticky',
    top: '8px',
    maxHeight: 'calc(100vh - 16px)',
    overflowY: 'auto',
    minWidth: 0,
    '@media (max-width: 1100px)': { position: 'static', maxHeight: 'none' },
  },
});

const TABS: TabKey[] = ['overview', 'sources', 'medical', 'correlations', 'risk', 'criticality', 'learning', 'provenance', 'audit'];

export function CaseDetailPage() {
  const { id = '' } = useParams();
  const s = useUi();
  const { t } = useTranslation('case');
  const st = useSplitStyles();
  const { me } = useAuth();
  const [tab, setTab] = useState<TabKey>('overview');
  const [hl, setHl] = useState<HighlightRequest | null>(null);
  const q = useQuery({
    queryKey: ['case', id],
    queryFn: () => api.getCase(id),
    refetchInterval: (query) => (query.state.data?.status === 'SUBMITTED' ? 2000 : query.state.data?.aiStatus === 'RUNNING' ? 5000 : false),
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error ?? new Error(t('detail.notFound'))} />;
  const c = q.data;
  const showMedical = c.status === 'MEDICAL_REVIEW' && hasRole(me, 'MedicalReviewer');
  const showRa = c.status === 'RA_REVIEW' && hasRole(me, 'RAReviewer');
  const split = showMedical || showRa || (c.status === 'AI_FAILED' && (hasRole(me, 'MedicalReviewer') || hasRole(me, 'RAReviewer')));
  const onCite = (term: string) => {
    setHl({ term, nonce: Date.now() });
    if (!split) setTab('sources');
  };

  const main = (
    <>
      {showMedical && <MedicalReviewPanel key={`med-${c.updatedAt}`} c={c} />}
      {showRa && <RaReviewPanel key={`ra-${c.updatedAt}`} c={c} />}
      <ReportsCard c={c} />
      <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as TabKey)} aria-label={t('detail.tabsAria')}>
        {TABS.map((k) => (
          <Tab key={k} value={k}>
            {t(`detail.tab.${k}`)}
          </Tab>
        ))}
      </TabList>
      {tab === 'overview' && <Overview c={c} />}
      {tab === 'sources' && <Sources c={c} highlight={split ? null : hl} />}
      {tab === 'medical' && <Medical c={c} onCite={onCite} />}
      {tab === 'correlations' && <Correlations c={c} />}
      {tab === 'risk' && <Risk c={c} />}
      {tab === 'criticality' && <Criticality c={c} />}
      {tab === 'learning' && <CaseLearningPanel c={c} />}
      {tab === 'provenance' && <Provenance c={c} />}
      {tab === 'audit' && (
        <Section title={t('detail.auditTitle')}>
          <AuditTimeline caseId={c.id} />
        </Section>
      )}
    </>
  );

  return (
    <div className={s.page} style={split ? { maxWidth: 'none' } : undefined}>
      <PageHeader
        title={`${c.reference} – ${c.title}`}
        subtitle={
          <span className={s.row}>
            <StatusBadge status={c.status} />
            <CriticalityBadge category={c.criticality} />
            <DeadlineBadge deadline={c.nextDeadline} showType />
            <Text>
              {c.deviceName} · {jurisdictionLabel[c.jurisdiction]}
            </Text>
          </span>
        }
      />
      <ProcessStepper steps={c.processSteps} />
      <AiStatusBanner c={c} />
      <PipelineErrorsPanel rows={rowsFromRuns(c.pipelineRuns)} actions={bannerShowsRerun(c) ? undefined : <RerunActions c={c} compact />} />
      <AppLink to={`/literature/live?caseId=${c.id}`}>{t('detail.searchLiterature')}</AppLink>
      <ReactivateCase c={c} />
      {c.status === 'MEDICAL_REVIEW' && !showMedical && (
        <MessageBar intent="info">
          <MessageBarBody>{t('detail.waitingMedical')}</MessageBarBody>
        </MessageBar>
      )}
      {c.status === 'RA_REVIEW' && !showRa && (
        <MessageBar intent="info">
          <MessageBarBody>{t('detail.waitingRa')}</MessageBarBody>
        </MessageBar>
      )}
      {split ? (
        <div className={st.split}>
          <div className={st.col}>{main}</div>
          <aside className={st.aside} aria-label={t('detail.originalAria')}>
            <Section title={t('detail.original')}>
              <Text size={200} className={s.muted}>
                {t('detail.originalHint')}
              </Text>
              <CaseSourceViewer c={c} highlight={hl} />
            </Section>
          </aside>
        </div>
      ) : (
        main
      )}
    </div>
  );
}

function ReportsCard({ c }: { c: CaseDetail }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('case');
  if (!c.reports.length) return null;
  return (
    <Section title={t('detail.reports.title')}>
      <Table size="small" aria-label={t('detail.reports.aria')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('report.message')}</TableHeaderCell>
            <TableHeaderCell>{t('pipeline.status')}</TableHeaderCell>
            <TableHeaderCell>{t('report.channels')}</TableHeaderCell>
            <TableHeaderCell>{t('detail.reports.authorApproval')}</TableHeaderCell>
            <TableHeaderCell>{t('detail.reports.ack')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {c.reports.map((r) => {
            const last = r.submissions[r.submissions.length - 1];
            return (
              <TableRow key={r.id}>
                <TableCell>
                  <AppLink to={`/cases/${c.id}/reports/${r.id}`}>
                    {reportTypeLabel[r.type]} v{r.version}
                  </AppLink>
                  {r.sequence != null && r.sequence > 0 && (
                    <Text className={s.muted}> · {t('eval2.lineage.seqShort', { n: r.sequence, parent: r.parentReportId ?? '–' })}</Text>
                  )}
                </TableCell>
                <TableCell>
                  <Badge appearance="tint">{r.status}</Badge>
                </TableCell>
                <TableCell>{r.channels.map((ch) => channelLabel[ch]).join(', ')}</TableCell>
                <TableCell>
                  {un(r.author)}
                  {r.approvedBy && <Text className={s.muted}> / {un(r.approvedBy)}</Text>}
                </TableCell>
                <TableCell>
                  {last ? (
                    <span className={s.row}>
                      <AckBadge code={last.ackCode} />
                      {last.eudamedReference && <Text className={s.mono}>{last.eudamedReference}</Text>}
                    </span>
                  ) : (
                    '–'
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Section>
  );
}

function Overview({ c }: { c: CaseDetail }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('case');
  return (
    <div className={s.sectionGap} style={{ gap: 16 }}>
    <DeadlineProtectionCard c={c} />
    <AwarenessClarificationCard c={c} />
    <AlreadyReportedCard c={c} />
    <AwarenessCard c={c} />
    <SourceAssessmentCard c={c} />
    <CaseFieldsCard c={c} />
    <CaseLinksCard c={c} />
    <AiRunHistoryCard c={c} />
    <div className={s.grid2}>
      <Section title={t('detail.overview.title')}>
        <KeyValues
          items={[
            [t('detail.overview.reference'), c.reference],
            [t('detail.overview.product'), c.deviceName],
            [t('detail.overview.family'), familyLabel[c.deviceFamily]],
            ['UDI-DI', c.udiDi ?? '–'],
            ['Lot', c.lot ?? '–'],
            [t('detail.overview.jurisdiction'), jurisdictionLabel[c.jurisdiction]],
            [t('detail.overview.awareness'), fmtDateTime(c.awarenessDate)],
            [t('detail.overview.patient'), c.patientPseudonym ?? '–'],
            [t('detail.overview.signals'), c.signalCount],
          ]}
        />
        <Text block style={{ marginTop: 8 }}>
          {c.narrative}
        </Text>
      </Section>
      <Section title={t('detail.overview.deadlines')}>
        {c.deadlines.length === 0 && <Text className={s.muted}>{t('detail.overview.noDeadlines')}</Text>}
        {c.deadlines.map((d) => (
          <div key={d.id} className={s.row}>
            <Text>{d.label ?? deadlineTypeLabel[d.type]}</Text>
            <Text className={s.muted}>{t('detail.overview.due', { date: fmtDateTime(d.dueDate) })}</Text>
            <DeadlineBadge deadline={d} />
          </div>
        ))}
      </Section>
      <Section title={t('detail.overview.decisions')}>
        {c.reviewDecisions.length === 0 && <Text className={s.muted}>{t('detail.overview.noDecisions')}</Text>}
        {c.reviewDecisions.map((d) => (
          <div key={d.id} className={s.sectionGap}>
            <Text weight="semibold">
              {fmtDateTime(d.createdAt)} · {roleLabel[d.role]} {un(d.user)}:{' '}
              {d.type === 'AWARENESS_CLARIFICATION'
                ? `${t('eval2.clarification.title')} – ${t(`eval2.clarification.outcomes.${d.action}`, { defaultValue: d.action })}`
                : d.type === 'REPORT_FOLLOW_UP' || d.type === 'REPORT_APPROVAL'
                  ? t(`eval2.decisionType.${d.type}`, { action: d.action, report: d.reportId ?? '–' })
                  : d.action in medicalActionLabel
                  ? medicalActionLabel[d.action as keyof typeof medicalActionLabel]
                  : d.action === 'REPORTABLE'
                    ? t('detail.reportability.reportable')
                    : d.action === 'NOT_REPORTABLE'
                      ? t('detail.reportability.notReportable')
                      : d.action}
            </Text>
            <Text>„{d.justification}“</Text>
            {d.reasonCode && (
              <Text size={200} className={s.muted}>
                {t('detail.overview.reasonCode')}: {t(`learning:reasons.${d.reasonCode}`, { defaultValue: d.reasonCode })}
              </Text>
            )}
            {!!d.requestedItems?.length && (
              <Text size={200} className={s.muted}>
                {t('eval2.missing.requestItems')}:{' '}
                {d.requestedItems
                  .map((k) => {
                    const it = c.missingInformationItems?.find((x) => x.key.toUpperCase() === k.toUpperCase());
                    return missingItemLabel(t, it ?? { key: k, label: k });
                  })
                  .join(', ')}
                {d.recipient ? ` · ${t('eval2.missing.recipient')}: ${d.recipient}` : ''}
              </Text>
            )}
            {d.dissentResolution && (
              <Text size={200} className={s.muted}>
                {t('eval2.dissent.resolutionLabel')}: {t(`eval2.dissent.res.${d.dissentResolution}`)}
              </Text>
            )}
            {d.sphtDecision && (
              <Text size={200} className={s.muted}>
                {t('eval2.spht.decisionLabel')}: {t(`eval2.spht.decision.${d.sphtDecision}`)}
              </Text>
            )}
            {d.changes && <DiffTable changes={d.changes} fieldLabel={changeFieldLabel} />}
          </div>
        ))}
      </Section>
      {c.reportability?.decision && (
        <Section title={t('detail.reportability.title')}>
          <KeyValues
            items={[
              [t('detail.reportability.decision'), c.reportability.decision === 'REPORTABLE' ? t('detail.reportability.reportable') : t('detail.reportability.notReportable')],
              [t('detail.reportability.reportType'), c.reportability.reportType ? reportTypeLabel[c.reportability.reportType] : '–'],
              [t('review.jurisdictions'), c.reportability.jurisdictions.join(', ')],
              [t('report.channels'), c.reportability.channels.map((x) => channelLabel[x]).join(', ') || '–'],
              [t('detail.reportability.proposal'), t('detail.reportability.proposalValue', { category: criticalityLabel[c.reportability.proposal.category], days: c.reportability.proposal.deadlineDays ?? '–' })],
              [t('detail.reportability.decidedBy'), `${un(c.reportability.decidedBy)} · ${fmtDateTime(c.reportability.decidedAt)}`],
              [t('detail.reportability.justification'), c.reportability.justification],
            ]}
          />
        </Section>
      )}
    </div>
    </div>
  );
}

function Sources({ c, highlight }: { c: CaseDetail; highlight?: HighlightRequest | null }) {
  const s = useUi();
  const { t } = useTranslation('case');
  return (
    <div className={s.sectionGap}>
      <AddFollowUpDocument c={c} />
      {c.signals.map((sig) => (
        <Section key={sig.id} title={`${sig.id} · ${sourceLabel[sig.sourceType]} · ${sig.title}`}>
          <Text className={s.muted} block>
            {t('detail.sources.meta', { received: fmtDateTime(sig.receivedAt), awareness: fmtDateTime(sig.awarenessDate), status: sig.status })}
            {sig.duplicateOf && t('detail.sources.duplicateOf', { id: sig.duplicateOf })}
          </Text>
          {sig.linkType === 'FOLLOW_UP' && (
            <div>
              <Badge appearance="tint" color="informative">
                {t('detail.sources.followUp')}
              </Badge>
            </div>
          )}
          {(sig.processingErrors?.length ?? 0) > 0 && (
            <PipelineErrorsPanel rows={rowsFromSignalErrors(sig.processingErrors)} title={t('pipeline.processingErrors')} />
          )}
          {sig.narrative && <Text block>{sig.narrative}</Text>}
          <SignalDocumentViewer signalId={sig.id} highlight={highlight} />
        </Section>
      ))}
    </div>
  );
}

function Medical({ c, onCite }: { c: CaseDetail; onCite?: (term: string) => void }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const m = c.medicalAssessment;
  if (!m) return <Text className={s.muted}>{t('detail.medical.none')}</Text>;
  return (
    <div className={s.page}>
    <div className={s.grid2}>
      <Section title={t('detail.medical.title')}>
        <KeyValues
          items={[
            [t('detail.medical.harm'), m.harm ? t('detail.yes') : t('detail.no')],
            [t('review.field.harmSeverity'), harmLabel[m.harmSeverity]],
            [t('detail.medical.causality'), causalityLabel[m.causality]],
            [t('docs.confidence'), <ConfidenceBar key="c" value={m.confidence} />],
          ]}
        />
        <Text block>{m.summary}</Text>
        <Text block className={s.muted}>
          {t('detail.medical.causalityRationale', { text: m.causalityRationale })}
        </Text>
      </Section>
      <Section title="IMDRF-Codes">
        <Table size="small" aria-label="IMDRF-Codes">
          <TableHeader>
            <TableRow>
              <TableHeaderCell>Annex</TableHeaderCell>
              <TableHeaderCell>Code</TableHeaderCell>
              <TableHeaderCell>{t('detail.medical.term')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {m.imdrfCodes.map((x) => (
              <TableRow key={x.code}>
                <TableCell>{x.annex}</TableCell>
                <TableCell className={s.mono}>{x.code}</TableCell>
                <TableCell>{x.term}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
      {m.dissent?.direction && (
        <Section title={t('eval2.dissent.title')}>
          <DissentDirectionDetail c={c} />
        </Section>
      )}
      <Section title={t('detail.medical.missing')}>
        <MissingInfoCard c={c} />
        {c.missingInformationItems?.length ? null : m.missingInformation.length === 0 ? (
          <Text className={s.muted}>{t('detail.medical.noneMissing')}</Text>
        ) : (
          <ul>
            {m.missingInformation.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        )}
      </Section>
      {((m.sphtIndicators?.length ?? 0) > 0 || (m.sphtReviewNotes?.length ?? 0) > 0) && (
        <Section title={t('detail.medical.sphtTitle')}>
          {(m.sphtIndicators?.length ?? 0) > 0 && (
            <>
              <Text weight="semibold">{t('detail.medical.sphtPositive')}</Text>
              <ul>
                {m.sphtIndicators!.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </>
          )}
          {(m.sphtReviewNotes?.length ?? 0) > 0 && (
            <>
              <Text weight="semibold">{t('detail.medical.sphtNotes')}</Text>
              <ul data-testid="spht-review-notes">
                {m.sphtReviewNotes!.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </>
          )}
        </Section>
      )}
      {c.humanOverrides && Object.keys(c.humanOverrides).length > 0 && (
        <Section title={t('detail.medical.humanChanges')}>
          <DiffTable
            changes={Object.keys(c.humanOverrides).map((k) => ({
              field: k,
              before: aiValueOf(c, k as keyof NonNullable<CaseDetail['humanOverrides']>) ?? t('detail.medical.aiPlaceholder'),
              after: effectiveValueOf(c, k as keyof NonNullable<CaseDetail['humanOverrides']>),
            }))}
            fieldLabel={changeFieldLabel}
          />
        </Section>
      )}
    </div>
    <Rationale c={c} onCite={onCite} />
    </div>
  );
}

/** Ausführliche medizinisch-technische Begründung des Medical Assessment Agent (ggf. vom Reviewer überarbeitet). */
function Rationale({ c, onCite }: { c: CaseDetail; onCite?: (term: string) => void }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('case');
  const [showAi, setShowAi] = useState(false);
  const aiText = aiRationaleOf(c);
  const sections = aiRationaleSectionsOf(c);
  const edited = typeof c.humanOverrides?.rationale === 'string' && c.humanOverrides.rationale !== aiText;
  const reviewer = [...(c.reviewDecisions ?? [])].reverse().find((d) => d.changes?.some((x) => x.field === 'rationale'));
  if (!aiText && !edited) return null;
  const showSections = (!edited || showAi) && sections.length > 0;
  return (
    <Section title={t('detail.rationale.title')}>
      <div className={s.row}>
        {edited ? (
          <>
            <Badge appearance="tint" color="warning">
              {t('detail.rationale.edited')}{reviewer ? ` (${un(reviewer.user)}, ${fmtDateTime(reviewer.createdAt)})` : ''}
            </Badge>
            <Switch label={t('detail.rationale.showAi')} checked={showAi} onChange={(_, d) => setShowAi(!!d.checked)} />
          </>
        ) : (
          <Badge appearance="tint" color="brand">
            {t('detail.rationale.aiDraft', { version: c.medicalAssessment?.provenance.agentVersion ?? '' })}
          </Badge>
        )}
      </div>
      {showSections ? (
        sections.map((sec, i) => (
          <Card key={`${i}-${sec.title}`} appearance="subtle">
            <Text weight="semibold" size={400} as="h3">
              {i + 1}. {sec.title}
            </Text>
            <Markdown>{sec.content}</Markdown>
            {(sec.citations?.length ?? 0) > 0 && (
              <div>
                <Text size={200} weight="semibold">
                  {t('review.sources')}
                </Text>
                <ul className={s.citeList}>
                  {sec.citations!.map((ct, k) => (
                    <li key={k}>
                      <Text size={200}>
                        <b>{ct.source}</b> – {ct.url ? <a href={ct.url} target="_blank" rel="noreferrer noopener">{ct.reference}</a> : ct.reference}
                        {ct.excerpt ? <span className={s.muted}> · „{ct.excerpt}“</span> : null}
                        {onCite && (
                          <Button
                            size="small"
                            appearance="transparent"
                            icon={<span aria-hidden>🔎</span>}
                            title={t('detail.rationale.citeTitle')}
                            onClick={() => onCite(ct.excerpt || ct.reference)}
                            style={{ minWidth: 0, padding: '0 4px', verticalAlign: 'baseline' }}
                          >
                            {t('detail.rationale.showInDoc')}
                          </Button>
                        )}
                      </Text>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </Card>
        ))
      ) : (
        <Markdown>{edited && !showAi ? (c.humanOverrides!.rationale as string) : aiText}</Markdown>
      )}
    </Section>
  );
}

function Correlations({ c }: { c: CaseDetail }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const r = c.correlations;
  if (!r) return <Text className={s.muted}>{t('detail.corr.none')}</Text>;
  return (
    <>
    <CorrelationThresholdNote c={c} />
    <TechnicalCorrelationPanel tc={r.technicalCorrelation} />
    <Section title={t('detail.corr.title')}>
      <Text block>{r.summary}</Text>
      <Table size="small" aria-label={t('detail.tab.correlations')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('detail.corr.kind')}</TableHeaderCell>
            <TableHeaderCell>{t('detail.overview.reference')}</TableHeaderCell>
            <TableHeaderCell>{t('detail.corr.titleCol')}</TableHeaderCell>
            <TableHeaderCell>{t('detail.corr.date')}</TableHeaderCell>
            <TableHeaderCell>{t('detail.corr.similarity')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {r.items.map((i) => (
            <TableRow key={`${i.kind}-${i.refId}`}>
              <TableCell>
                <Badge appearance="tint">{correlationKindLabel[i.kind]}</Badge>
              </TableCell>
              <TableCell className={s.mono}>{i.refId.startsWith('CASE-') ? <AppLink to={`/cases/${i.refId}`}>{i.refId}</AppLink> : i.refId}</TableCell>
              <TableCell>
                {i.title}
                {i.summary && (
                  <Text size={200} className={s.muted} block>
                    {i.summary}
                  </Text>
                )}
              </TableCell>
              <TableCell>{fmtDate(i.date)}</TableCell>
              <TableCell>{i.similarity !== undefined ? <ConfidenceBar value={i.similarity} /> : '–'}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
    </>
  );
}

function Risk({ c }: { c: CaseDetail }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const r = c.risk;
  if (!r) return <Text className={s.muted}>{t('detail.risk.none')}</Text>;
  return (
    <div className={s.grid2}>
      <Section title={t('detail.risk.title')}>
        <KeyValues
          items={[
            [t('detail.risk.indicator'), r.indicator],
            [t('detail.risk.method'), r.method],
            [t('detail.risk.observedExposure'), t('detail.risk.observedValue', { observed: r.observedCount, exposure: r.exposure.toLocaleString(currentLocale()) })],
            [t('detail.risk.rate'), r.rate.toFixed(2)],
            [t('detail.risk.baseline'), r.baselineRate.toFixed(2)],
            ['Rate Ratio', r.rateRatio.toFixed(2)],
            [t('detail.risk.pValue'), r.pValue < 0.001 ? t('detail.risk.pSmall') : r.pValue.toFixed(3)],
            [t('detail.risk.ci'), `${r.ciLow.toFixed(2)} – ${r.ciHigh.toFixed(2)}`],
            [t('detail.risk.threshold'), r.threshold?.toFixed(2) ?? '–'],
            [t('detail.risk.thresholdExceeded'), r.thresholdExceeded ? <Badge key="b" color="danger">{t('detail.yes')}</Badge> : t('detail.no')],
            [t('detail.risk.pmsPlan'), r.pmsPlanVersion],
          ]}
        />
      </Section>
      <Section title={t('detail.risk.chartTitle')}>
        <div style={{ width: '100%', height: 280 }} data-testid="risk-chart">
          <ResponsiveContainer>
            <LineChart data={r.series}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="period" />
              <YAxis />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="rate" name="Rate" stroke="#13224A" strokeWidth={2} />
              <Line type="monotone" dataKey="baseline" name="Baseline" stroke="#8a8886" strokeDasharray="4 4" />
              {r.threshold !== undefined && <ReferenceLine y={r.threshold} stroke="#d13438" label={t('detail.risk.thresholdShort')} />}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Section>
    </div>
  );
}

function Criticality({ c }: { c: CaseDetail }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const p = c.criticalityProposal;
  if (!p) return <Text className={s.muted}>{t('detail.crit.none')}</Text>;
  return (
    <Section title={t('detail.crit.title')}>
      <KeyValues
        items={[
          [t('detail.crit.serious'), p.serious ? t('detail.yes') : t('detail.no')],
          [t('detail.crit.spht'), p.spht ? t('detail.yes') : t('detail.no')],
          [t('detail.crit.category'), p.category ? criticalityLabel[p.category] : t('detail.crit.noCategory')],
          [t('detail.crit.deadline'), p.deadlineDays ? t('detail.crit.days', { n: p.deadlineDays }) : t('detail.crit.noDeadline')],
          [t('detail.crit.trend'), p.trendRelevant ? t('detail.yes') : t('detail.no')],
          [t('detail.crit.fsca'), p.fscaRecommended ? t('detail.yes') : t('detail.no')],
          [t('detail.crit.ruleset'), p.ruleset],
        ]}
      />
      <Text block>{p.rationale}</Text>
      {p.sphtCheck && <SphtCheckDetail c={c} />}
      {c.humanOverrides && (
        <MessageBar intent="warning">
          <MessageBarBody>
            {t('detail.crit.changed', { category: criticalityLabel[effectiveValueOf(c, 'category') as keyof typeof criticalityLabel] ?? '–', days: fmtValue(effectiveValueOf(c, 'deadlineDays')) })}
          </MessageBarBody>
        </MessageBar>
      )}
    </Section>
  );
}

function Provenance({ c }: { c: CaseDetail }) {
  const s = useUi();
  return (
    <div className={s.grid2}>
      <ProvenanceCard title="Medical Assessment Agent" p={c.medicalAssessment?.provenance} />
      <ProvenanceCard title="Correlation Agent" p={c.correlations?.provenance} />
      <ProvenanceCard title="Risk Statistics Agent" p={c.risk?.provenance} />
      <ProvenanceCard title="Criticality Agent" p={c.criticalityProposal?.provenance} />
      {c.reports
        .filter((r) => r.provenance)
        .map((r) => (
          <ProvenanceCard key={r.id} title={`Report Drafting Agent (${reportTypeLabel[r.type]})`} p={r.provenance} />
        ))}
    </div>
  );
}
