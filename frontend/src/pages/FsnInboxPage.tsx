import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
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
  type BadgeProps,
} from '@fluentui/react-components';
import { ArrowDownload20Regular, Warning16Regular } from '@fluentui/react-icons';
import {
  actionTypeLabel,
  authorityLabel,
  connectorsApi,
  fsnStatusLabel,
  matchClassLabel,
  type MatchClass,
} from '../api/connectors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { RunBadge, runStatsText } from '../components/ConnectorParts';
import { AppLink, ErrorBar, Loading, PageHeader, Section, useUi } from '../components/ui';
import { familyLabel, fmtDate } from '../labels';

export const matchColor: Record<MatchClass, BadgeProps['color']> = {
  OWN_PRODUCT: 'danger',
  COMPETITOR_SIMILAR: 'warning',
  IRRELEVANT: 'subtle',
};

export function FsnInboxPage() {
  const s = useUi();
  const { t } = useTranslation('market');
  const qc = useQueryClient();
  const { me } = useAuth();
  const [authority, setAuthority] = useState('');
  const [matchClass, setMatchClass] = useState('');
  const [status, setStatus] = useState('');
  const [includeFiltered, setIncludeFiltered] = useState(false);
  const sources = useQuery({ queryKey: ['fsn-sources'], queryFn: () => connectorsApi.fsnSources(), refetchInterval: 10_000 });
  const list = useQuery({
    queryKey: ['fsn', authority, matchClass, status, includeFiltered],
    queryFn: () => connectorsApi.listFsn({ authority, matchClass, status, includeFiltered }),
    refetchInterval: 15_000,
  });
  const fetchNow = useMutation({
    mutationFn: () => connectorsApi.fetchFsn(),
    onSuccess: () => setTimeout(() => void qc.invalidateQueries({ queryKey: ['fsn-sources'] }), 500),
  });
  const running = (sources.data ?? []).some((x) => x.running);
  const isAdmin = hasRole(me, 'Admin');
  const rows = list.data ?? [];
  const counts = {
    own: rows.filter((r) => r.matchClass === 'OWN_PRODUCT').length,
    comp: rows.filter((r) => r.matchClass === 'COMPETITOR_SIMILAR').length,
    open: rows.filter((r) => r.status === 'TRANSFER_REVIEW' || r.status === 'NEW').length,
  };

  return (
    <div className={s.page}>
      <PageHeader
        title={t('fsnInbox.title')}
        subtitle={t('fsnInbox.subtitle')}
        actions={
          isAdmin && (
            <Button appearance="primary" icon={<ArrowDownload20Regular />} disabled={running || fetchNow.isPending} onClick={() => fetchNow.mutate()}>
              {running ? t('fsnInbox.fetchRunning') : t('fsnInbox.fetchNow')}
            </Button>
          )
        }
      />
      <ErrorBar error={fetchNow.error} />
      {fetchNow.data && (
        <MessageBar intent="info">
          <MessageBarBody>{t('fsnInbox.fetchStarted')}</MessageBarBody>
        </MessageBar>
      )}
      <div className={s.grid4}>
        {(sources.data ?? []).map((src) => (
          <Card key={src.authority}>
            <Text weight="semibold">{authorityLabel[src.authority] ?? src.authority}</Text>
            <RunBadge run={src.lastRun} />
            <Text size={200} className={s.muted}>
              {runStatsText(src.lastRun) || t('fsnInbox.noNewEntries')}
            </Text>
            {src.lastRun?.error && (
              <Text size={200} style={{ color: 'var(--colorPaletteRedForeground1)' }}>
                <Warning16Regular /> {src.lastRun.error.slice(0, 160)}
              </Text>
            )}
            <Tooltip content={src.terms} relationship="description">
              <Text size={200} className={s.muted} style={{ cursor: 'help' }}>
                {t('fsnInbox.terms')}
              </Text>
            </Tooltip>
          </Card>
        ))}
      </div>
      <Section
        title={t('fsnInbox.sectionTitle', { total: rows.length, own: counts.own, comp: counts.comp, open: counts.open })}
        actions={
          <div className={s.row}>
            <Field label={t('fsnInbox.authority')} orientation="horizontal">
              <Select value={authority} onChange={(_, d) => setAuthority(d.value)}>
                <option value="">{t('common.all')}</option>
                {Object.entries(authorityLabel).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('fsnInbox.class')} orientation="horizontal">
              <Select value={matchClass} onChange={(_, d) => setMatchClass(d.value)}>
                <option value="">{t('common.all')}</option>
                {Object.entries(matchClassLabel).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('common.status')} orientation="horizontal">
              <Select value={status} onChange={(_, d) => setStatus(d.value)}>
                <option value="">{t('common.allOpen')}</option>
                {Object.entries(fsnStatusLabel).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Checkbox label={t('common.showFiltered')} checked={includeFiltered} onChange={(_, d) => setIncludeFiltered(!!d.checked)} />
          </div>
        }
      >
        <ErrorBar error={list.error} />
        {list.isLoading && <Loading />}
        <Table size="small" aria-label={t('fsnInbox.tableLabel')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('fsnInbox.colPublished')}</TableHeaderCell>
              <TableHeaderCell>{t('fsnInbox.colAuthorityRef')}</TableHeaderCell>
              <TableHeaderCell>{t('fsnInbox.colManufacturerProduct')}</TableHeaderCell>
              <TableHeaderCell>{t('fsnInbox.colAction')}</TableHeaderCell>
              <TableHeaderCell>{t('fsnInbox.colImplantsAffected')}</TableHeaderCell>
              <TableHeaderCell>{t('fsnInbox.colMatch')}</TableHeaderCell>
              <TableHeaderCell>{t('common.status')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((n) => (
              <TableRow key={n.fsnId}>
                <TableCell>{fmtDate(n.publishedAt)}</TableCell>
                <TableCell>
                  <AppLink to={`/fsn/${n.fsnId}`}>{authorityLabel[n.authority] ?? n.authority}</AppLink>
                  <div className={s.mono}>{n.authorityRef}</div>
                </TableCell>
                <TableCell>
                  <b>{n.manufacturer ?? '–'}</b> · {n.deviceName ?? n.title}
                  {n.models.length > 0 && <div className={s.muted}>{t('fsnInbox.modelRef', { models: n.models.slice(0, 3).join(', ') })}</div>}
                </TableCell>
                <TableCell>{n.actionType ? actionTypeLabel[n.actionType] ?? n.actionType : '–'}</TableCell>
                <TableCell>{n.implantedDevicesAffected == null ? '–' : n.implantedDevicesAffected ? t('common.yes') : t('common.no')}</TableCell>
                <TableCell>
                  <Badge appearance="tint" color={matchColor[n.matchClass]} style={{ height: 'auto', whiteSpace: 'normal' }}>
                    {matchClassLabel[n.matchClass]}
                  </Badge>
                  {n.deviceFamily && <div className={s.muted}>{familyLabel[n.deviceFamily as keyof typeof familyLabel] ?? n.deviceFamily}</div>}
                </TableCell>
                <TableCell>
                  <Badge appearance="outline">{fsnStatusLabel[n.status] ?? n.status}</Badge>
                  {n.duplicateOf && <div className={s.muted}>{t('fsnInbox.duplicateOther')}</div>}
                </TableCell>
              </TableRow>
            ))}
            {!list.isLoading && rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={7}>{t('fsnInbox.empty')}</TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Section>
    </div>
  );
}
