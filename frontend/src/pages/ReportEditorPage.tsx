import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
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
  Input,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
} from '@fluentui/react-components';
import { Checkmark20Regular, Save20Regular, Send20Regular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import { CompletenessBanner, Eval2ErrorHint, IncompleteAckFields, ReportLineageCard, incompleteAckOk } from '../components/Eval2Panels';
import { api } from '../api';
import type { ReportSection, Submission } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { AckBadge, AppLink, ErrorBar, KeyValues, Loading, PageHeader, ProvenanceCard, Section, useUi } from '../components/ui';
import { PdfDownloadButton } from '../components/PdfDownloadButton';
import { ReportFields } from '../components/ReportFields';
import { channelLabel, fmtDateTime, jurisdictionLabel, reportTypeLabel } from '../labels';

export function ReportEditorPage() {
  const { id = '', reportId = '' } = useParams();
  const s = useUi();
  const { t } = useTranslation('case');
  const qc = useQueryClient();
  const { me } = useAuth();
  const q = useQuery({
    queryKey: ['report', id, reportId],
    queryFn: () => api.getReport(id, reportId),
    refetchInterval: (query) => (query.state.data?.status === 'SUBMITTED' ? 1500 : false),
  });
  const [sections, setSections] = useState<ReportSection[]>([]);
  const [dirty, setDirty] = useState(false);
  const [comment, setComment] = useState('');
  const [ackIncomplete, setAckIncomplete] = useState(false);
  const [ackJust, setAckJust] = useState('');
  const [xml, setXml] = useState<Submission | null>(null);

  useEffect(() => {
    if (q.data && !dirty) setSections(q.data.sections);
  }, [q.data, dirty]);

  const invalidate = () => {
    for (const k of [['report', id, reportId], ['case', id], ['audit', id], ['cases'], ['kpis'], ['deadlines'], ['alerts'], ['sim']]) void qc.invalidateQueries({ queryKey: k });
  };
  const save = useMutation({
    mutationFn: () => api.updateReport(id, reportId, { sections }),
    onSuccess: () => {
      setDirty(false);
      invalidate();
    },
  });
  const approve = useMutation({ mutationFn: () => api.approveReport(id, reportId, {
        comment: comment.trim() || undefined,
        ...(ackIncomplete ? { acknowledgeIncomplete: true, incompleteJustification: ackJust.trim() } : {}),
      }), onSuccess: invalidate });
  const submit = useMutation({ mutationFn: () => api.submitReport(id, reportId), onSuccess: invalidate });

  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error ?? new Error(t('report.notFound'))} />;
  const r = q.data;
  const editable = (r.status === 'DRAFT' || r.status === 'FAILED') && hasRole(me, 'RAReviewer', 'PRRC');
  const isAuthor = me?.id === r.author;
  const canApprove = r.status === 'DRAFT' && hasRole(me, 'PRRC');
  const canSubmit = r.status === 'APPROVED' && hasRole(me, 'RAReviewer', 'PRRC');

  const setField = (si: number, fi: number, value: string) => {
    setDirty(true);
    setSections((prev) => prev.map((sec, i) => (i !== si ? sec : { ...sec, fields: sec.fields.map((f, j) => (j !== fi ? f : { ...f, value })) })));
  };

  return (
    <div className={s.page}>
      <PageHeader
        title={`${reportTypeLabel[r.type]} v${r.version}`}
        actions={<PdfDownloadButton load={() => api.getCaseReportPdf(id, reportId)} />}
        subtitle={
          <span className={s.row}>
            <AppLink to={`/cases/${id}`}>{t('report.backToCase', { id: r.caseNumber ?? id })}</AppLink>
            <Badge appearance="filled" color={r.status === 'ACKNOWLEDGED' ? 'success' : r.status === 'FAILED' ? 'danger' : 'informative'}>
              {t(`report.status.${r.status}`)}
            </Badge>
          </span>
        }
      />
      <CompletenessBanner r={r} />
      <div className={s.grid2}>
        <Section title={t('report.metadata')}>
          <KeyValues
            items={[
              [t('review.jurisdictions'), r.jurisdictions.map((j) => jurisdictionLabel[j]).join(', ')],
              [t('report.channels'), r.channels.map((c) => channelLabel[c]).join(', ')],
              [t('report.author'), r.authorName ?? r.author],
              [t('report.approval'), r.approvedBy ? `${r.approvedByName ?? r.approvedBy} · ${fmtDateTime(r.approvedAt)}` : '–'],
              [t('report.createdChanged'), `${fmtDateTime(r.createdAt)} / ${fmtDateTime(r.updatedAt)}`],
            ]}
          />
        </Section>
        <Section title={t('report.fourEyesTitle')}>
          {r.status === 'DRAFT' && !hasRole(me, 'PRRC') && <Text className={s.muted}>{t('report.approvalByPrrc')}</Text>}
          {canApprove && isAuthor && (
            <MessageBar intent="warning">
              <MessageBarBody>
                <MessageBarTitle>{t('report.fourEyes')}</MessageBarTitle>
                {t('report.youAreAuthor')}
              </MessageBarBody>
            </MessageBar>
          )}
          {canApprove && (
            <>
              <Field label={t('report.approvalComment')}>
                <Input value={comment} onChange={(_, d) => setComment(d.value)} />
              </Field>
              <IncompleteAckFields r={r} ack={ackIncomplete} onAck={setAckIncomplete} just={ackJust} onJust={setAckJust} />
              <div className={s.row}>
                <Button appearance="primary" icon={<Checkmark20Regular />} disabled={isAuthor || dirty || !incompleteAckOk(r, ackIncomplete, ackJust) || approve.isPending} onClick={() => approve.mutate()}>
                  {t('report.approve')}
                </Button>
                {dirty && <Text className={s.muted}>{t('report.saveFirst')}</Text>}
              </div>
            </>
          )}
          {canSubmit && (
            <div className={s.row}>
              <Button appearance="primary" icon={<Send20Regular />} disabled={submit.isPending} onClick={() => submit.mutate()}>
                {t('report.submit')}
              </Button>
              <Text className={s.muted}>{t('report.via', { channels: r.channels.map((c) => channelLabel[c]).join(', ') })}</Text>
            </div>
          )}
          {r.status === 'SUBMITTED' && (
            <MessageBar intent="info">
              <MessageBarBody>{t('report.waitingAck')}</MessageBarBody>
            </MessageBar>
          )}
          {r.status === 'ACKNOWLEDGED' && (
            <MessageBar intent="success">
              <MessageBarBody>{t('report.acknowledged', { ref: r.submissions[r.submissions.length - 1]?.eudamedReference ?? '–' })}</MessageBarBody>
            </MessageBar>
          )}
          {r.status === 'FAILED' && (
            <MessageBar intent="error">
              <MessageBarBody>{t('report.failed')}</MessageBarBody>
            </MessageBar>
          )}
          <Eval2ErrorHint error={approve.error ?? submit.error} />
          <ErrorBar error={approve.error ?? submit.error} />
        </Section>
      </div>

      <ReportLineageCard caseId={id} r={r} />

      <Section
        title={t('report.content')}
        actions={
          editable && (
            <Button icon={<Save20Regular />} disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
              {t('report.save')}
            </Button>
          )
        }
      >
        <ErrorBar error={save.error} />
        <ReportFields sections={sections} editable={editable} onChange={setField} />
      </Section>

      <Section title={t('report.submissions')}>
        {r.submissions.length === 0 ? (
          <Text className={s.muted}>{t('report.noSubmissions')}</Text>
        ) : (
          <Table size="small" aria-label={t('report.submissions')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('review.channel')}</TableHeaderCell>
                <TableHeaderCell>{t('report.messageId')}</TableHeaderCell>
                <TableHeaderCell>{t('pipeline.status')}</TableHeaderCell>
                <TableHeaderCell>{t('report.ackCode')}</TableHeaderCell>
                <TableHeaderCell>{t('report.eudamedRef')}</TableHeaderCell>
                <TableHeaderCell>{t('report.time')}</TableHeaderCell>
                <TableHeaderCell>{t('report.evidence')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {r.submissions.map((sub) => (
                <TableRow key={sub.id}>
                  <TableCell>
                    {channelLabel[sub.channel]} ({sub.jurisdiction})
                  </TableCell>
                  <TableCell className={s.mono}>{sub.messageId}</TableCell>
                  <TableCell>{sub.status}</TableCell>
                  <TableCell>
                    <AckBadge code={sub.ackCode} />
                  </TableCell>
                  <TableCell className={s.mono}>{sub.eudamedReference ?? '–'}</TableCell>
                  <TableCell>
                    {fmtDateTime(sub.submittedAt)}
                    {sub.acknowledgedAt && ` → ${fmtDateTime(sub.acknowledgedAt)}`}
                  </TableCell>
                  <TableCell>
                    <Button size="small" onClick={() => setXml(sub)}>
                      {t('report.showXml')}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>

      {r.provenance && <ProvenanceCard title="Report Drafting Agent" p={r.provenance} />}

      <Dialog open={!!xml} onOpenChange={(_, d) => !d.open && setXml(null)}>
        <DialogSurface style={{ maxWidth: 900 }}>
          <DialogBody>
            <DialogTitle>{t('report.evidenceTitle', { id: xml?.messageId ?? '' })}</DialogTitle>
            <DialogContent>
              {xml?.processingReport && xml.processingReport.length > 0 && (
                <Table size="small" aria-label="Processing Report">
                  <TableHeader>
                    <TableRow>
                      <TableHeaderCell>{t('report.entity')}</TableHeaderCell>
                      <TableHeaderCell>{t('pipeline.status')}</TableHeaderCell>
                      <TableHeaderCell>{t('report.message')}</TableHeaderCell>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {xml.processingReport.map((p, i) => (
                      <TableRow key={i}>
                        <TableCell>{p.entity}</TableCell>
                        <TableCell>
                          <AckBadge code={p.status} />
                        </TableCell>
                        <TableCell>{p.message}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
              <pre className={s.pre}>{xml?.xmlEvidence ?? t('report.noXml')}</pre>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setXml(null)}>{t('close')}</Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
