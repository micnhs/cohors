import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Card,
  Checkbox,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Select,
  Spinner,
  Text,
} from '@fluentui/react-components';
import { Search20Regular } from '@fluentui/react-icons';
import { api } from '../api';
import { connectorsApi, litStatusLabel, type LitHit } from '../api/connectors';
import { AppLink, ConfidenceBar, ErrorBar, PageHeader, Section, useUi } from '../components/ui';
import { fmtDate } from '../labels';
import { HitActions, hitIds, LitClassBadge } from './LiteratureHitPage';

const ALL = ['PUBMED', 'EUROPEPMC', 'CTGOV', 'OPENFDA', 'CROSSREF'];
const NAMES: Record<string, string> = {
  PUBMED: 'PubMed',
  EUROPEPMC: 'Europe PMC',
  CTGOV: 'ClinicalTrials.gov',
  OPENFDA: 'openFDA (MAUDE/Recalls)',
  CROSSREF: 'Crossref',
};

/** Optionale interaktive Online-Recherche (z. B. aus einem Fall) – ergänzt den kontinuierlichen Hintergrundlauf. */
export function LiteratureLiveSearchPage() {
  const s = useUi();
  const { t } = useTranslation('market');
  const [params] = useSearchParams();
  const [query, setQuery] = useState(params.get('q') ?? '');
  const [caseId, setCaseId] = useState(params.get('caseId') ?? '');
  const [sources, setSources] = useState<string[]>(['PUBMED', 'EUROPEPMC', 'CTGOV', 'OPENFDA']);
  const [years, setYears] = useState('5');
  const [updated, setUpdated] = useState<Record<string, LitHit>>({});
  const cases = useQuery({ queryKey: ['cases', 'lit-link'], queryFn: () => api.listCases({}), staleTime: 60_000 });
  const search = useMutation({
    mutationFn: () =>
      connectorsApi.liveSearch({
        query: query.trim() || undefined,
        caseId: caseId || undefined,
        sources,
        sinceDays: Number(years) * 365,
        maxResults: 10,
      }),
    onMutate: () => setUpdated({}),
  });
  const res = search.data;
  const caseRef = (cases.data ?? []).find((c) => c.id === caseId);

  return (
    <div className={s.page}>
      <PageHeader
        title={t('litLive.title')}
        subtitle={t('litLive.subtitle')}
      />
      <Section title={t('litLive.searchTitle')}>
        <div className={s.row} style={{ alignItems: 'flex-end' }}>
          <Field label={t('litLive.query')} style={{ minWidth: 340 }}>
            <Input value={query} onChange={(_, d) => setQuery(d.value)} placeholder={t('litLive.queryPlaceholder')} onKeyDown={(e) => e.key === 'Enter' && search.mutate()} />
          </Field>
          <Field label={t('litLive.fromCase')}>
            <Select value={caseId} onChange={(_, d) => setCaseId(d.value)} style={{ minWidth: 300 }}>
              <option value="">{t('litLive.noCase')}</option>
              {(cases.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.reference} – {c.deviceName}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('litLive.period')}>
            <Select value={years} onChange={(_, d) => setYears(d.value)}>
              {['1', '3', '5', '10'].map((y) => (
                <option key={y} value={y}>
                  {t('litLive.lastYears', { n: y })}
                </option>
              ))}
            </Select>
          </Field>
          <Button appearance="primary" icon={<Search20Regular />} disabled={search.isPending || (!query.trim() && !caseId) || !sources.length} onClick={() => search.mutate()}>
            {t('litLive.searchOnline')}
          </Button>
        </div>
        <div className={s.row}>
          {ALL.map((c) => (
            <Checkbox
              key={c}
              label={NAMES[c]}
              checked={sources.includes(c)}
              onChange={(_, d) => setSources((prev) => (d.checked ? [...prev, c] : prev.filter((x) => x !== c)))}
            />
          ))}
        </div>
        {search.isPending && <Spinner size="small" label={t('litLive.searching')} />}
        <ErrorBar error={search.error} />
      </Section>
      {res && (
        <Section
          title={`${t('litLive.results', { n: res.hits.length })}${res.case ? t('litLive.forCase', { ref: res.case.caseNumber }) : ''}`}
          actions={
            <Text size={200} className={s.muted}>
              {t('litLive.stats', { requests: String(res.run.stats.requests ?? '–'), found: String(res.run.stats.found ?? 0), existing: String(res.run.stats.existing ?? 0) })}
            </Text>
          }
        >
          {res.errors.length > 0 && (
            <MessageBar intent="warning">
              <MessageBarBody>
                {t('litLive.partialFailure', { errors: res.errors.join(' | ').slice(0, 400) })}
              </MessageBarBody>
            </MessageBar>
          )}
          <Text size={200} className={s.muted}>
            {t('litLive.profileTerms', { name: String(res.profile.name ?? '') })}{' '}
            {[...((res.profile.tradeNames as string[]) ?? []), ...((res.profile.deviceTerms as string[]) ?? []), ...((res.profile.hazardTerms as string[]) ?? [])].join(', ')}
          </Text>
          {res.hits.length === 0 && <Text>{t('litLive.noHits')}</Text>}
          {res.hits.map((orig) => {
            const h = updated[orig.hitId] ?? orig;
            return (
            <Card key={h.hitId} appearance="outline">
              <div className={s.row} style={{ justifyContent: 'space-between' }}>
                <AppLink to={`/literature/hits/${h.hitId}`}>
                  <b>{h.title}</b>
                </AppLink>
                <div className={s.row}>
                  <LitClassBadge c={h.classification} />
                  {h.confidence != null && <ConfidenceBar value={h.confidence} />}
                  <Badge appearance="outline">{litStatusLabel[h.status] ?? h.status}</Badge>
                </div>
              </div>
              <Text size={200} className={s.muted}>
                {h.source} · {hitIds(h)} · {h.journal ?? ''} {fmtDate(h.publicationDate)}
                {h.alsoIn.length ? t('litLive.alsoIn', { list: h.alsoIn.join(', ') }) : ''}
                {h.url && (
                  <>
                    {' · '}
                    <a href={h.url} target="_blank" rel="noreferrer">
                      {t('litLive.source')}
                    </a>
                  </>
                )}
              </Text>
              <Text size={300}>{h.rationale}</Text>
              {h.citations.length > 0 && (
                <ul className={s.citeList}>
                  {h.citations.map((c, i) => (
                    <li key={i}>
                      <Text size={200}>„{c.quote}“</Text>
                    </li>
                  ))}
                </ul>
              )}
              <HitActions hit={h} compact defaultCaseId={caseRef?.id} onDone={(u) => setUpdated((p) => ({ ...p, [u.hitId]: { ...h, ...u } }))} />
            </Card>
            );
          })}
        </Section>
      )}
    </div>
  );
}
