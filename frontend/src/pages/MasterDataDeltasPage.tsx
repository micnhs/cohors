import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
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
  Textarea,
} from '@fluentui/react-components';
import { ArrowSync20Regular } from '@fluentui/react-icons';
import { connectorsApi, deltaStatusLabel, type MasterdataDelta } from '../api/connectors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { RunBadge, runStatsText } from '../components/ConnectorParts';
import { ErrorBar, Loading, PageHeader, Section, useUi } from '../components/ui';
import { fmtDateTime } from '../labels';
import { useUserName } from '../components/UserName';

const ENTITIES = ['ACTOR', 'DEVICE', 'CERTIFICATE'];
const sevColor = { CRITICAL: 'danger', WARNING: 'warning', INFO: 'informative' } as const;

export function MasterDataDeltasPage() {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('market');
  const qc = useQueryClient();
  const { me } = useAuth();
  const [status, setStatus] = useState('OPEN');
  const [decide, setDecide] = useState<{ d: MasterdataDelta; accept: boolean } | null>(null);
  const [comment, setComment] = useState('');
  const q = useQuery({ queryKey: ['md-deltas', status], queryFn: () => connectorsApi.listDeltas(status), refetchInterval: 10_000 });
  const sync = useMutation({
    mutationFn: () => connectorsApi.syncEudamed(),
    onSuccess: () => setTimeout(() => void qc.invalidateQueries({ queryKey: ['md-deltas'] }), 500),
  });
  const decision = useMutation({
    mutationFn: () => connectorsApi.decideDelta(decide!.d.deltaId, { accept: decide!.accept, comment: comment || undefined }),
    onSuccess: () => {
      setDecide(null);
      setComment('');
      void qc.invalidateQueries({ queryKey: ['md-deltas'] });
    },
  });
  const canDecide = hasRole(me, 'RAReviewer', 'PRRC', 'Admin');
  const running = q.data?.running;
  const deltas = q.data?.deltas ?? [];

  return (
    <div className={s.page}>
      <PageHeader
        title={t('deltas.title')}
        subtitle={t('deltas.subtitle')}
        actions={
          hasRole(me, 'Admin') && (
            <Button appearance="primary" icon={<ArrowSync20Regular />} disabled={running || sync.isPending} onClick={() => sync.mutate()}>
              {running ? t('deltas.syncRunning') : t('deltas.syncNow')}
            </Button>
          )
        }
      />
      <ErrorBar error={sync.error} />
      <MessageBar intent="info">
        <MessageBarBody>{t('deltas.sourceInfo')}</MessageBarBody>
      </MessageBar>
      <Section
        title={t('deltas.sectionTitle', { n: deltas.length })}
        actions={
          <div className={s.row}>
            <RunBadge run={q.data?.lastRun} label={t('deltas.lastSync')} />
            <Text size={200} className={s.muted}>
              {runStatsText(q.data?.lastRun)}
            </Text>
            <Field label={t('common.status')} orientation="horizontal">
              <Select value={status} onChange={(_, d) => setStatus(d.value)}>
                {['OPEN', 'ACCEPTED', 'REJECTED', 'RESOLVED', 'ALL'].map((k) => (
                  <option key={k} value={k}>
                    {k === 'ALL' ? t('common.all') : deltaStatusLabel[k]}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        }
      >
        <ErrorBar error={q.error} />
        {q.data?.lastRun?.error && (
          <MessageBar intent="warning">
            <MessageBarBody>{q.data.lastRun.error}</MessageBarBody>
          </MessageBar>
        )}
        {q.isLoading && <Loading />}
        <Table size="small" aria-label={t('deltas.tableLabel')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('deltas.colSeverity')}</TableHeaderCell>
              <TableHeaderCell>{t('deltas.colObject')}</TableHeaderCell>
              <TableHeaderCell>{t('deltas.colField')}</TableHeaderCell>
              <TableHeaderCell>{t('deltas.colLocal')}</TableHeaderCell>
              <TableHeaderCell>EUDAMED</TableHeaderCell>
              <TableHeaderCell>{t('deltas.colNote')}</TableHeaderCell>
              <TableHeaderCell>{t('common.status')}</TableHeaderCell>
              <TableHeaderCell />
            </TableRow>
          </TableHeader>
          <TableBody>
            {deltas.map((d) => (
              <TableRow key={d.deltaId}>
                <TableCell>
                  <Badge appearance="filled" color={sevColor[d.severity] ?? 'informative'}>
                    {d.severity}
                  </Badge>
                </TableCell>
                <TableCell>
                  {ENTITIES.includes(d.entity) ? t(`entity.${d.entity}`) : d.entity}
                  <div className={s.mono}>{d.localKey}</div>
                </TableCell>
                <TableCell className={s.mono}>{d.field}</TableCell>
                <TableCell>{d.localValue ?? '–'}</TableCell>
                <TableCell>
                  <b>{d.remoteValue ?? '–'}</b>
                </TableCell>
                <TableCell>
                  {d.message}
                  {d.rule && <div className={s.muted}>{t('deltas.rule', { rule: d.rule })}</div>}
                </TableCell>
                <TableCell>
                  <Badge appearance="outline">{deltaStatusLabel[d.status] ?? d.status}</Badge>
                  {d.decidedBy && (
                    <div className={s.muted}>
                      {un(d.decidedBy)} · {fmtDateTime(d.decidedAt)}
                      {d.decisionComment ? ` – ${d.decisionComment}` : ''}
                    </div>
                  )}
                </TableCell>
                <TableCell>
                  {canDecide && d.status === 'OPEN' && (
                    <div className={s.row}>
                      <Button size="small" appearance="primary" title={d.applicable ? t('deltas.applyTitle') : t('deltas.confirmTitle')} onClick={() => setDecide({ d, accept: true })}>
                        {d.applicable ? t('deltas.apply') : t('deltas.confirm')}
                      </Button>
                      <Button size="small" onClick={() => setDecide({ d, accept: false })}>
                        {t('deltas.reject')}
                      </Button>
                    </div>
                  )}
                </TableCell>
              </TableRow>
            ))}
            {!q.isLoading && deltas.length === 0 && (
              <TableRow>
                <TableCell colSpan={8}>{t('deltas.empty')}</TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Section>
      <Dialog open={!!decide} onOpenChange={(_, d) => !d.open && setDecide(null)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>{decide?.accept ? (decide.d.applicable ? t('deltas.dialogApply') : t('deltas.dialogConfirm')) : t('deltas.dialogReject')}</DialogTitle>
            <DialogContent>
              <Text>
                {decide?.d.localKey} · {decide?.d.field}: „{decide?.d.localValue ?? '–'}“ → „{decide?.d.remoteValue ?? '–'}“
              </Text>
              <Field label={t('common.justification')} required={!decide?.accept} style={{ marginTop: 12 }}>
                <Textarea value={comment} onChange={(_, d) => setComment(d.value)} />
              </Field>
              <ErrorBar error={decision.error} />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setDecide(null)}>{t('common.cancel')}</Button>
              <Button appearance="primary" disabled={decision.isPending || (!decide?.accept && !comment.trim())} onClick={() => decision.mutate()}>
                {t('deltas.save')}
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
