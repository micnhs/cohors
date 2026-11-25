import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Trans, useTranslation } from 'react-i18next';
import {
  Badge,
  Button,
  Field,
  MessageBar,
  MessageBarBody,
  Select,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Textarea,
} from '@fluentui/react-components';
import { learningApi } from '../api/learning';
import type { ChangeProposal, GateRun, ProposalAction, ProposalStatus } from '../api/learningTypes';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { show } from '../components/CaseLearningPanel';
import { AppLink, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { tr } from '../i18n';
import { fmtDateTime } from '../labels';
import { agentLabel } from './LearningDashboardPage';
import { useUserName } from '../components/UserName';

const PROPOSAL_STATUSES: ProposalStatus[] = ['PROPOSED', 'UNDER_REVIEW', 'APPROVED', 'RELEASED', 'REJECTED'];
export const proposalStatusLabel = (st: ProposalStatus): string => tr(`learning:proposals.status.${st}`);
const statusColor: Record<ProposalStatus, 'informative' | 'warning' | 'success' | 'brand' | 'danger'> = {
  PROPOSED: 'informative',
  UNDER_REVIEW: 'warning',
  APPROVED: 'success',
  RELEASED: 'brand',
  REJECTED: 'danger',
};
const STEPS: ProposalStatus[] = ['PROPOSED', 'UNDER_REVIEW', 'APPROVED', 'RELEASED'];

const METRICS: [string, 'acc' | 'err' | 'rate' | 'count'][] = [
  ['reportabilityAcc', 'acc'],
  ['categoryAcc', 'acc'],
  ['deadlineAcc', 'acc'],
  ['conservativeErrors', 'err'],
  ['laxErrors', 'err'],
  ['twinPass', 'count'],
  ['anchoringRate', 'rate'],
  ['errors', 'err'],
];

const fmtMetric = (v: number | undefined, kind: string) =>
  v === undefined || v === null ? '–' : kind === 'acc' || kind === 'rate' ? `${(v * 100).toFixed(1)} %` : String(v);

function GateView({ g }: { g: GateRun }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('learning');
  const failed = new Set(g.failures.map((f) => f.metric.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase())));
  return (
    <div className={s.sectionGap}>
      <MessageBar intent={g.status === 'PASSED' ? 'success' : 'error'}>
        <MessageBarBody>
          {t('proposals.gate.summary', {
            result: g.status === 'PASSED' ? t('proposals.gate.passed') : t('proposals.gate.failed'),
            gold: g.goldSetVersion ?? '–',
            provider: g.provider ?? '–',
            n: g.metrics.evaluated ?? g.metrics.n,
            at: fmtDateTime(g.createdAt),
            by: un(g.createdBy),
          })}
        </MessageBarBody>
      </MessageBar>
      <Table size="small" aria-label={t('proposals.gate.metricsAria')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('proposals.gate.metric')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.gate.baseline')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.gate.candidate')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.gate.result')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {METRICS.map(([k, kind]) => (
            <TableRow key={k}>
              <TableCell>{t(`proposals.metrics.${k}`)}</TableCell>
              <TableCell>
                {fmtMetric(g.baselineMetrics?.[k], kind)}
                {k === 'twinPass' && g.baselineMetrics ? ` / ${g.baselineMetrics.twinTotal}` : ''}
              </TableCell>
              <TableCell>
                {fmtMetric(g.metrics[k], kind)}
                {k === 'twinPass' ? ` / ${g.metrics.twinTotal}` : ''}
              </TableCell>
              <TableCell>
                <Badge appearance="filled" color={failed.has(k) ? 'danger' : 'success'}>
                  {failed.has(k) ? t('proposals.gate.regression') : t('proposals.gate.ok')}
                </Badge>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {g.failures.length > 0 && (
        <ul>
          {g.failures.map((f, i) => (
            <li key={i}>
              <Text>
                {t('proposals.gate.failure', { metric: f.metric, reason: f.reason, baseline: show(f.baseline), candidate: show(f.candidate) })}
              </Text>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Stepper({ p }: { p: ChangeProposal }) {
  const s = useUi();
  const { t } = useTranslation('learning');
  const idx = STEPS.indexOf(p.status);
  return (
    <div className={s.row} aria-label={t('proposals.stepperAria')}>
      {STEPS.map((st, i) => (
        <Badge
          key={st}
          size="large"
          appearance={p.status === 'REJECTED' ? 'outline' : i <= idx ? 'filled' : 'outline'}
          color={p.status === 'REJECTED' ? 'subtle' : i < idx ? 'success' : i === idx ? statusColor[st] : 'subtle'}
        >
          {i + 1}. {t(`proposals.status.${st}`)}
        </Badge>
      ))}
      {p.status === 'REJECTED' && (
        <Badge size="large" appearance="filled" color="danger">
          {t('proposals.rejected')}
        </Badge>
      )}
    </div>
  );
}

function ProposalDetail({ id }: { id: string }) {
  const un = useUserName();
  const s = useUi();
  const { t } = useTranslation('learning');
  const qc = useQueryClient();
  const { me } = useAuth();
  const [note, setNote] = useState('');
  const q = useQuery({ queryKey: ['learning', 'proposal', id], queryFn: () => learningApi.proposal(id) });
  const refresh = () => qc.invalidateQueries({ queryKey: ['learning'] });
  const act = useMutation({
    mutationFn: (a: ProposalAction) => learningApi.proposalAction(id, a, note.trim()),
    onSuccess: () => {
      setNote('');
      refresh();
    },
  });
  const gate = useMutation({ mutationFn: () => learningApi.runGate(id), onSuccess: refresh });
  const shadow = useMutation({ mutationFn: (v: { on: boolean; run: boolean }) => learningApi.proposalShadow(id, v.on, v.run), onSuccess: refresh });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error} />;
  const p = q.data;
  const user = me?.id ?? '';
  const isQaRa = hasRole(me, 'QA') || hasRole(me, 'RAReviewer');
  const fourEyesBlocked = user === p.createdBy || user === p.reviewedBy;
  const noteOk = note.trim().length >= 5;
  const gatePassed = p.gate?.status === 'PASSED';
  const open = p.status !== 'RELEASED' && p.status !== 'REJECTED';

  return (
    <Section title={`${p.key} · ${p.title}`}>
      <Stepper p={p} />
      <KeyValues
        items={[
          [t('proposals.detail.kind'), p.kind === 'RULE' ? t('proposals.detail.kindRule') : t('proposals.detail.kindPrompt')],
          [t('proposals.detail.targetAgent'), agentLabel(p.targetAgent)],
          [t('proposals.detail.support'), p.support],
          [t('proposals.detail.created'), `${un(p.createdBy)} · ${fmtDateTime(p.createdAt)}`],
          [t('proposals.detail.reviewedBy'), p.reviewedBy ?? '–'],
          [t('proposals.detail.approvedBy'), p.approvedBy ? `${un(p.approvedBy)} · ${fmtDateTime(p.approvedAt)}` : '–'],
          [t('proposals.detail.released'), p.releasedBy ? `${p.releasedVersion} · ${p.releasedBy} · ${fmtDateTime(p.releasedAt)}` : '–'],
          [t('proposals.detail.lastNote'), p.decisionNote ?? '–'],
        ]}
      />
      <Text weight="semibold">{t('proposals.detail.change')}</Text>
      <pre style={{ whiteSpace: 'pre-wrap', fontSize: 12, background: '#f5f6f8', padding: 8, borderRadius: 4 }}>{JSON.stringify(p.change, null, 2)}</pre>

      <Text weight="semibold">{t('proposals.detail.evidence')}</Text>
      <Table size="small" aria-label={t('proposals.detail.evidenceAria')}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell>{t('proposals.detail.case')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.detail.aiToHuman')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.detail.reason')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.detail.justification')}</TableHeaderCell>
            <TableHeaderCell>{t('proposals.detail.rulesetPrompt')}</TableHeaderCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          {(p.evidence ?? []).map((e, i) => (
            <TableRow key={i}>
              <TableCell>
                <AppLink to={`/cases/${e.caseId}`}>{e.caseNumber ?? e.caseId.slice(0, 8)}</AppLink>
              </TableCell>
              <TableCell>
                {show(e.aiValue)} → <b>{show(e.humanValue)}</b>
              </TableCell>
              <TableCell>{e.reasonCode}</TableCell>
              <TableCell>{e.justification ?? '–'}</TableCell>
              <TableCell>
                {e.rulesetVersion ?? '–'} · {e.promptHash ?? '–'}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>

      <Text weight="semibold">{t('proposals.detail.gateTitle')}</Text>
      {p.gate ? <GateView g={p.gate} /> : <Text className={s.muted}>{t('proposals.detail.noGate')}</Text>}
      {open && isQaRa && (
        <div className={s.row}>
          <Button disabled={gate.isPending} onClick={() => gate.mutate()}>
            {gate.isPending ? t('proposals.detail.gateRunning') : t('proposals.detail.runGate')}
          </Button>
        </div>
      )}
      <ErrorBar error={gate.error} />

      <Text weight="semibold">{t('proposals.detail.shadowTitle')}</Text>
      <div className={s.row}>
        <Switch
          label={t('proposals.detail.shadowSwitch')}
          checked={p.shadow}
          disabled={!open || !isQaRa || shadow.isPending}
          onChange={(_, d) => shadow.mutate({ on: !!d.checked, run: false })}
        />
        <Button disabled={!open || !isQaRa || shadow.isPending} onClick={() => shadow.mutate({ on: true, run: true })}>
          {t('proposals.detail.shadowRun')}
        </Button>
      </div>
      <ErrorBar error={shadow.error} />
      {(p.shadowRuns ?? []).length > 0 && (
        <Table size="small" aria-label={t('proposals.detail.shadowAria')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('proposals.detail.case')}</TableHeaderCell>
              <TableHeaderCell>{t('proposals.detail.time')}</TableHeaderCell>
              <TableHeaderCell>{t('proposals.detail.delta')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(p.shadowRuns ?? []).map((r) => (
              <TableRow key={r.id}>
                <TableCell>
                  <AppLink to={`/cases/${r.caseId}`}>{r.caseNumber ?? r.caseId.slice(0, 8)}</AppLink>
                </TableCell>
                <TableCell>{fmtDateTime(r.createdAt)}</TableCell>
                <TableCell>
                  {r.delta.length ? (
                    r.delta.map((d) => (
                      <Badge key={d.field} appearance="tint" color="warning" style={{ marginRight: 4 }}>
                        {d.field}: {show(d.production)} → {show(d.candidate)}
                      </Badge>
                    ))
                  ) : (
                    <Badge appearance="tint" color="success">
                      {t('proposals.detail.noDelta')}
                    </Badge>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      {open && isQaRa && (
        <div className={s.sectionGap}>
          <Field label={t('proposals.detail.note')} required hint={t('proposals.detail.noteHint')}>
            <Textarea value={note} onChange={(_, d) => setNote(d.value)} rows={2} aria-label={t('proposals.detail.noteAria')} />
          </Field>
          <div className={s.row}>
            {p.status === 'PROPOSED' && (
              <Button appearance="primary" disabled={!noteOk || act.isPending} onClick={() => act.mutate('START_REVIEW')}>
                {t('proposals.detail.startReview')}
              </Button>
            )}
            {p.status === 'UNDER_REVIEW' && (
              <Button appearance="primary" disabled={!noteOk || fourEyesBlocked || !gatePassed || act.isPending} onClick={() => act.mutate('APPROVE')}>
                {t('proposals.detail.approve')}
              </Button>
            )}
            {p.status === 'APPROVED' && (
              <Button appearance="primary" disabled={!noteOk || !gatePassed || act.isPending} onClick={() => act.mutate('RELEASE')}>
                {t('proposals.detail.release')}
              </Button>
            )}
            <Button disabled={!noteOk || act.isPending} onClick={() => act.mutate('REJECT')}>
              {t('proposals.detail.reject')}
            </Button>
          </div>
          {p.status === 'UNDER_REVIEW' && fourEyesBlocked && (
            <Text className={s.muted}>{t('proposals.detail.fourEyes')}</Text>
          )}
          {(p.status === 'UNDER_REVIEW' || p.status === 'APPROVED') && !gatePassed && (
            <Text className={s.muted}>{t('proposals.detail.gateRequired')}</Text>
          )}
        </div>
      )}
      <ErrorBar error={act.error} />
    </Section>
  );
}

/** Änderungsvorschläge aus Korrekturmustern: vorgeschlagen → in Prüfung → freigegeben (Vier-Augen) → ausgerollt. */
export function ProposalsPage() {
  const s = useUi();
  const { t } = useTranslation('learning');
  const [status, setStatus] = useState('');
  const [sel, setSel] = useState<string | null>(null);
  const q = useQuery({ queryKey: ['learning', 'proposals', status], queryFn: () => learningApi.proposals(status || undefined) });
  const list = q.data ?? [];
  const current = sel ?? list[0]?.id ?? null;
  return (
    <div className={s.page}>
      <PageHeader
        title={t('proposals.page.title')}
        subtitle={t('proposals.page.subtitle')}
        actions={
          <Select value={status} onChange={(_, d) => setStatus(d.value)} aria-label={t('proposals.page.statusAria')}>
            <option value="">{t('proposals.page.allStatus')}</option>
            {PROPOSAL_STATUSES.map((k) => (
              <option key={k} value={k}>
                {t(`proposals.status.${k}`)}
              </option>
            ))}
          </Select>
        }
      />
      <ErrorBar error={q.error} />
      {q.isLoading ? (
        <Loading />
      ) : !list.length ? (
        <Text className={s.muted}>
          <Trans t={t} i18nKey="proposals.page.empty" components={{ link: <AppLink to="/learning/dashboard">{t('dashboard.title')}</AppLink> }} />
        </Text>
      ) : (
        <>
          <Table size="small" aria-label={t('proposals.page.listAria')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('proposals.page.key')}</TableHeaderCell>
                <TableHeaderCell>{t('proposals.page.title_col')}</TableHeaderCell>
                <TableHeaderCell>{t('proposals.page.kind')}</TableHeaderCell>
                <TableHeaderCell>{t('proposals.page.support')}</TableHeaderCell>
                <TableHeaderCell>{t('proposals.page.status')}</TableHeaderCell>
                <TableHeaderCell>{t('proposals.page.gate')}</TableHeaderCell>
                <TableHeaderCell>{t('proposals.page.shadow')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.map((p) => (
                <TableRow key={p.id} onClick={() => setSel(p.id)} style={{ cursor: 'pointer', background: p.id === current ? '#eef1f7' : undefined }}>
                  <TableCell>{p.key}</TableCell>
                  <TableCell>{p.title}</TableCell>
                  <TableCell>{p.kind === 'RULE' ? t('proposals.page.rule') : t('proposals.page.prompt')}</TableCell>
                  <TableCell>{p.support}</TableCell>
                  <TableCell>
                    <Badge appearance="tint" color={statusColor[p.status]}>
                      {t(`proposals.status.${p.status}`)}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {p.gate ? (
                      <Badge appearance="filled" color={p.gate.status === 'PASSED' ? 'success' : 'danger'}>
                        {p.gate.status === 'PASSED' ? t('proposals.page.passed') : t('proposals.page.notPassed')}
                      </Badge>
                    ) : (
                      '–'
                    )}
                  </TableCell>
                  <TableCell>{p.shadow ? t('proposals.page.active') : '–'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {current && <ProposalDetail key={current} id={current} />}
        </>
      )}
    </div>
  );
}
