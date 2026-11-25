import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import {
  Badge,
  Button,
  Card,
  Checkbox,
  Field,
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
  Tooltip,
} from '@fluentui/react-components';
import { Search20Regular, SearchInfo20Regular, Settings20Regular } from '@fluentui/react-icons';
import { connectorsApi, litClassLabel, litStatusLabel } from '../api/connectors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { RunBadge } from '../components/ConnectorParts';
import { AppLink, ConfidenceBar, ErrorBar, Loading, PageHeader, Section, useUi } from '../components/ui';
import { fmtDate, fmtDateTime } from '../labels';
import { hitIds, LitClassBadge } from './LiteratureHitPage';

function cadence(t: TFunction, min: number) {
  return min % 60 === 0 ? t('litInbox.cadenceHours', { n: min / 60 }) : t('litInbox.cadenceMinutes', { n: min });
}

export function LiteratureInboxPage() {
  const s = useUi();
  const { t } = useTranslation('market');
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { me } = useAuth();
  const [status, setStatus] = useState('');
  const [cls, setCls] = useState('');
  const [source, setSource] = useState('');
  const [includeFiltered, setIncludeFiltered] = useState(false);
  const st = useQuery({ queryKey: ['lit-status'], queryFn: () => connectorsApi.literatureStatus(), refetchInterval: 10_000 });
  const hits = useQuery({
    queryKey: ['lit-hits', status, cls, source, includeFiltered],
    queryFn: () => connectorsApi.listHits({ status, classification: cls, source, includeFiltered }),
    refetchInterval: 15_000,
  });
  const now = useMutation({
    mutationFn: () => connectorsApi.searchNow(),
    onSuccess: () => setTimeout(() => void qc.invalidateQueries({ queryKey: ['lit-status'] }), 500),
  });
  const running = st.data?.running;
  const rows = hits.data ?? [];
  const manual = rows.filter((h) => h.status === 'MANUAL_SCREENING').length;

  return (
    <div className={s.page}>
      <PageHeader
        title={t('litInbox.title')}
        subtitle={t('litInbox.subtitle')}
        actions={
          <>
            <Button icon={<SearchInfo20Regular />} onClick={() => navigate('/literature/live')}>
              {t('litInbox.liveSearch')}
            </Button>
            {hasRole(me, 'Admin') && (
              <>
                <Button icon={<Settings20Regular />} onClick={() => navigate('/literature/profiles')}>
                  {t('litInbox.profiles')}
                </Button>
                <Button appearance="primary" icon={<Search20Regular />} disabled={running || now.isPending} onClick={() => now.mutate()}>
                  {running ? t('litInbox.searchRunning') : t('litInbox.searchNow')}
                </Button>
              </>
            )}
          </>
        }
      />
      <ErrorBar error={now.error ?? st.error} />
      {now.data && (
        <MessageBar intent="info">
          <MessageBarBody>{t('litInbox.searchStarted')}</MessageBarBody>
        </MessageBar>
      )}
      <Section
        title={t('litInbox.backgroundTitle')}
        actions={
          <Text size={200} className={s.muted}>
            {t('litInbox.threshold', { pct: Math.round((st.data?.threshold ?? 0.75) * 100) })}
          </Text>
        }
      >
        {st.isLoading && <Loading />}
        <div className={s.grid4}>
          {(st.data?.sources ?? []).map((x) => (
            <Card key={x.source} appearance="outline">
              <div className={s.row} style={{ justifyContent: 'space-between' }}>
                <Text weight="semibold">{x.name}</Text>
                <Badge appearance="tint" color={x.enabled ? 'success' : 'subtle'}>
                  {x.enabled ? cadence(t, x.cadenceMinutes) : t('litInbox.disabled')}
                </Badge>
              </div>
              <RunBadge run={x.lastRun} label={t('litInbox.lastRun')} />
              <Text size={200}>
                {t('litInbox.stats24h', { runs: x.runs24h, hits: x.hits24h })}{' '}
                <span style={{ color: x.errors24h ? 'var(--colorPaletteRedForeground1)' : undefined, fontWeight: x.errors24h ? 600 : undefined }}>
                  {t('litInbox.errors', { n: x.errors24h })}
                </span>
              </Text>
              <Text size={200} className={s.muted}>
                {t('litInbox.totals', { total: x.hitsTotal, lastSuccess: fmtDateTime(x.lastSuccessAt), next: x.due ? t('litInbox.due') : fmtDateTime(x.nextDueAt) })}
              </Text>
              {x.lastRun?.error && (
                <Text size={200} style={{ color: 'var(--colorPaletteRedForeground1)' }}>
                  {x.lastRun.error.slice(0, 160)}
                </Text>
              )}
              <Tooltip content={x.attribution} relationship="description">
                <Text size={200} className={s.muted} style={{ cursor: 'help' }}>
                  {t('litInbox.terms')}
                </Text>
              </Tooltip>
            </Card>
          ))}
        </div>
      </Section>
      <Section
        title={t('litInbox.hitsTitle', { n: rows.length, manual })}
        actions={
          <div className={s.row}>
            <Field label={t('common.status')} orientation="horizontal" style={{ gridTemplateColumns: 'auto 1fr', columnGap: 8 }}>
              <Select value={status} onChange={(_, d) => setStatus(d.value)}>
                <option value="">{t('common.allOpen')}</option>
                {Object.entries(litStatusLabel)
                  .filter(([k]) => k !== 'LIVE_RESULT')
                  .map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
              </Select>
            </Field>
            <Field label={t('litInbox.classification')} orientation="horizontal" style={{ gridTemplateColumns: 'auto 1fr', columnGap: 8 }}>
              <Select value={cls} onChange={(_, d) => setCls(d.value)}>
                <option value="">{t('common.all')}</option>
                {Object.entries(litClassLabel).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('litInbox.source')} orientation="horizontal" style={{ gridTemplateColumns: 'auto 1fr', columnGap: 8 }}>
              <Select value={source} onChange={(_, d) => setSource(d.value)}>
                <option value="">{t('common.all')}</option>
                {(st.data?.sources ?? []).map((x) => (
                  <option key={x.source} value={x.source}>
                    {x.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Checkbox label={t('common.showFiltered')} checked={includeFiltered} onChange={(_, d) => setIncludeFiltered(!!d.checked)} />
          </div>
        }
      >
        <ErrorBar error={hits.error} />
        {hits.isLoading && <Loading />}
        <Table size="small" aria-label={t('litInbox.tableLabel')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('litInbox.colFound')}</TableHeaderCell>
              <TableHeaderCell>{t('litInbox.colHit')}</TableHeaderCell>
              <TableHeaderCell>{t('litInbox.source')}</TableHeaderCell>
              <TableHeaderCell>{t('litInbox.classification')}</TableHeaderCell>
              <TableHeaderCell>{t('litInbox.colConfidence')}</TableHeaderCell>
              <TableHeaderCell>{t('common.justification')}</TableHeaderCell>
              <TableHeaderCell>{t('common.status')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((h) => (
              <TableRow key={h.hitId}>
                <TableCell>{fmtDate(h.createdAt)}</TableCell>
                <TableCell style={{ maxWidth: 420 }}>
                  <AppLink to={`/literature/hits/${h.hitId}`}>{h.title}</AppLink>
                  <div className={s.muted}>
                    {hitIds(h)} · {fmtDate(h.publicationDate)}
                  </div>
                </TableCell>
                <TableCell>
                  {h.source}
                  {h.alsoIn.length > 0 && <div className={s.muted}>{t('litInbox.alsoIn', { list: h.alsoIn.join(', ') })}</div>}
                </TableCell>
                <TableCell>
                  <LitClassBadge c={h.classification} />
                </TableCell>
                <TableCell>{h.confidence != null ? <ConfidenceBar value={h.confidence} /> : '–'}</TableCell>
                <TableCell style={{ maxWidth: 360 }}>
                  <Text size={200}>{h.rationale ?? '–'}</Text>
                  {h.citations[0] && (
                    <div className={s.muted}>
                      <Text size={200}>„{h.citations[0].quote.slice(0, 100)}“</Text>
                    </div>
                  )}
                </TableCell>
                <TableCell>
                  <Badge appearance="outline" style={{ height: 'auto', whiteSpace: 'normal' }}>{litStatusLabel[h.status] ?? h.status}</Badge>
                  {h.signalId && <div className={s.muted}>{t('litInbox.signalCreated')}</div>}
                  {h.linkedCaseIds.length > 0 && <div className={s.muted}>{t('litInbox.casesLinked', { n: h.linkedCaseIds.length })}</div>}
                </TableCell>
              </TableRow>
            ))}
            {!hits.isLoading && rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={7}>{t('litInbox.empty')}</TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Section>
    </div>
  );
}
