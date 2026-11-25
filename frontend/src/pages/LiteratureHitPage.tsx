import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Field,
  MessageBar,
  MessageBarBody,
  Select,
  Text,
  Textarea,
  type BadgeProps,
} from '@fluentui/react-components';
import { Link20Regular, Open20Regular } from '@fluentui/react-icons';
import { api } from '../api';
import { connectorsApi, litClassLabel, litStatusLabel, type LitClass, type LitHit } from '../api/connectors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { AuditList, SourceDocument } from '../components/ConnectorParts';
import { AppLink, ConfidenceBar, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { familyLabel, fmtDate, fmtDateTime } from '../labels';
import { useUserName } from '../components/UserName';

export const litClassColor: Record<LitClass, BadgeProps['color']> = {
  CASE_REPORT_OWN_DEVICE: 'danger',
  SAFETY_SIGNAL_DEVICE_CLASS: 'warning',
  STATE_OF_THE_ART: 'informative',
  IRRELEVANT: 'subtle',
};

export function LitClassBadge({ c }: { c?: LitClass | null }) {
  const { t } = useTranslation('market');
  if (!c) return <Badge appearance="outline">{t('litHit.notClassified')}</Badge>;
  return (
    <Badge appearance="tint" color={litClassColor[c]}>
      {litClassLabel[c]}
    </Badge>
  );
}

export function hitIds(h: LitHit) {
  return [h.pmid && `PMID ${h.pmid}`, h.doi && `DOI ${h.doi}`, h.nctId, h.pmcid].filter(Boolean).join(' · ') || h.sourceId;
}

/** Entscheidung (als Signal importieren / bestätigen / verwerfen) und Fallverknüpfung – jede Aktion geht ins Ledger. */
export function HitActions({ hit, defaultCaseId, compact, onDone }: { hit: LitHit; defaultCaseId?: string; compact?: boolean; onDone?: (h: LitHit) => void }) {
  const s = useUi();
  const { t } = useTranslation('market');
  const qc = useQueryClient();
  const { me } = useAuth();
  const [reason, setReason] = useState('');
  const [cls, setCls] = useState('');
  const [caseId, setCaseId] = useState(defaultCaseId ?? '');
  const cases = useQuery({ queryKey: ['cases', 'lit-link'], queryFn: () => api.listCases({}), staleTime: 60_000 });
  const done = (updated: LitHit) => {
    setReason('');
    void qc.invalidateQueries({ queryKey: ['lit-hits'] });
    void qc.invalidateQueries({ queryKey: ['lit-hit', hit.hitId] });
    onDone?.(updated);
  };
  const decide = useMutation({
    mutationFn: (action: 'IMPORT' | 'ACCEPT' | 'DISCARD') =>
      connectorsApi.decideHit(hit.hitId, { action, reason: reason || undefined, classification: cls || undefined }),
    onSuccess: done,
  });
  const link = useMutation({ mutationFn: () => connectorsApi.linkCase(hit.hitId, caseId, reason || undefined), onSuccess: done });
  if (!hasRole(me, 'MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin')) return null;
  const closed = ['DISCARDED'].includes(hit.status);
  const linked = caseId && hit.linkedCaseIds.includes(caseId);
  return (
    <div className={s.sectionGap}>
      {!compact && (
        <Field label={t('litHit.correctClass')}>
          <Select value={cls} onChange={(_, d) => setCls(d.value)}>
            <option value="">{t('litHit.unchangedWith', { label: hit.classification ? litClassLabel[hit.classification] : '–' })}</option>
            {Object.entries(litClassLabel).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </Select>
        </Field>
      )}
      <Field label={t('litHit.reasonRequired')}>
        <Textarea value={reason} onChange={(_, d) => setReason(d.value)} rows={compact ? 1 : 2} resize="vertical" />
      </Field>
      <div className={s.row}>
        <Button appearance="primary" disabled={!!hit.signalId || closed || decide.isPending} onClick={() => decide.mutate('IMPORT')}>
          {hit.signalId ? t('litHit.importedAsSignal') : t('litHit.importAsSignal')}
        </Button>
        <Button disabled={closed || decide.isPending} onClick={() => decide.mutate('ACCEPT')}>
          {t('litHit.confirmClass')}
        </Button>
        <Button disabled={closed || !reason.trim() || decide.isPending} onClick={() => decide.mutate('DISCARD')}>
          {t('litHit.discard')}
        </Button>
      </div>
      <div className={s.row}>
        <Field label={t('litHit.linkCase')} orientation="horizontal">
          <Select value={caseId} onChange={(_, d) => setCaseId(d.value)} style={{ minWidth: 260 }}>
            <option value="">{t('litHit.selectCase')}</option>
            {(cases.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.reference} – {c.deviceName ?? c.title ?? ''}
              </option>
            ))}
          </Select>
        </Field>
        <Button icon={<Link20Regular />} disabled={!caseId || !!linked || link.isPending} onClick={() => link.mutate()}>
          {linked ? t('litHit.linked') : t('litHit.link')}
        </Button>
      </div>
      <ErrorBar error={decide.error ?? link.error} />
    </div>
  );
}

export function LiteratureHitPage() {
  const un = useUserName();
  const { id = '' } = useParams();
  const s = useUi();
  const { t } = useTranslation('market');
  const navigate = useNavigate();
  const q = useQuery({ queryKey: ['lit-hit', id], queryFn: () => connectorsApi.getHit(id) });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error ?? t('litHit.notFound')} />;
  const h = q.data;
  const scr = (h.screening ?? {}) as { provider?: string; model?: string; agentVersion?: string; promptHash?: string; hazards?: string[] };
  return (
    <div className={s.page}>
      <PageHeader
        title={h.title}
        subtitle={`${h.source} · ${hitIds(h)}${h.journal ? ` · ${h.journal}` : ''} · ${fmtDate(h.publicationDate)}`}
        actions={
          <>
            <LitClassBadge c={h.classification} />
            <Badge appearance="outline">{litStatusLabel[h.status] ?? h.status}</Badge>
            {h.url && (
              <Button size="small" icon={<Open20Regular />} as="a" href={h.url} target="_blank" rel="noreferrer">
                {t('litHit.openSource')}
              </Button>
            )}
            <Button size="small" onClick={() => navigate(-1)}>
              {t('litHit.back')}
            </Button>
          </>
        }
      />
      {h.status === 'MANUAL_SCREENING' && (
        <MessageBar intent="warning">
          <MessageBarBody>{t('litHit.manualScreening', { reason: h.manualReason ?? t('litHit.manualDefaultReason') })}</MessageBarBody>
        </MessageBar>
      )}
      {h.signalId && (
        <MessageBar intent="success">
          <MessageBarBody>
            {t('litHit.importedAs')} <span className={s.mono}>{h.signalId}</span> – <AppLink to="/signals">{t('common.signalInbox')}</AppLink>
          </MessageBarBody>
        </MessageBar>
      )}
      <div className={s.grid2}>
        <Section title={t('litHit.screeningTitle')}>
          <KeyValues
            items={[
              [t('litHit.classification'), <LitClassBadge c={h.classification} />],
              [t('litHit.confidence'), h.confidence != null ? <ConfidenceBar value={h.confidence} /> : '–'],
              [t('litHit.rationale'), h.rationale ?? '–'],
              [t('litHit.searchProfile'), `${h.profileKey ?? '–'} v${h.profileVersion ?? '–'}`],
              [t('common.productFamily'), h.deviceFamily ? familyLabel[h.deviceFamily as keyof typeof familyLabel] ?? h.deviceFamily : '–'],
              [t('litHit.matchedTerms'), h.matchedTerms.join(', ') || '–'],
              [t('litHit.alsoFoundIn'), h.alsoIn.join(', ') || '–'],
              [t('litHit.modelProvider'), `${scr.model ?? '–'} (${scr.provider ?? '–'})`],
              [t('litHit.fulltext'), h.fulltextAvailable ? t('litHit.fulltextScreened') : h.openAccess ? t('litHit.openAccess') : t('litHit.titleAbstractOnly')],
            ]}
          />
          {h.citations.length > 0 && (
            <div>
              <Text weight="semibold">{t('litHit.quotes')}</Text>
              <ul className={s.citeList}>
                {h.citations.map((c, i) => (
                  <li key={i}>
                    <Text size={200}>„{c.quote}“</Text>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Section>
        <Section title={t('litHit.decisionTitle')}>
          <HitActions hit={h} />
          {h.decidedBy && (
            <Text size={200} className={s.muted}>
              {t('litHit.decided', { by: un(h.decidedBy), at: fmtDateTime(h.decidedAt) })}
              {h.decisionReason ? ` – „${h.decisionReason}“` : ''}
            </Text>
          )}
          {h.linkedCases.length > 0 && (
            <div>
              <Text weight="semibold">{t('litHit.linkedCases')}</Text>
              <ul className={s.citeList}>
                {h.linkedCases.map((c) => (
                  <li key={c.caseId}>
                    <AppLink to={`/cases/${c.caseId}`}>{c.caseNumber}</AppLink> {c.title}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Section>
      </div>
      <Section title={t('litHit.abstract')}>
        <Text>{h.abstract || t('litHit.noAbstract')}</Text>
        {h.authors && (
          <Text size={200} className={s.muted}>
            {h.authors}
          </Text>
        )}
      </Section>
      <Section title={t('litHit.originalTitle')}>
        {h.hasDocument ? <SourceDocument path={`/literature/hits/${h.hitId}/document`} height={420} /> : <Text className={s.muted}>{t('litHit.notStored')}</Text>}
      </Section>
      <Section title={t('common.auditTrail')}>
        <AuditList items={h.audit} />
      </Section>
    </div>
  );
}
