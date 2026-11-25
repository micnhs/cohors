import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Badge, Button, Field, MessageBar, MessageBarBody, Select, Text, Textarea } from '@fluentui/react-components';
import { Open20Regular } from '@fluentui/react-icons';
import { actionTypeLabel, authorityLabel, connectorsApi, fsnOutcomeLabel, fsnStatusLabel, matchClassLabel } from '../api/connectors';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { AuditList, SourceDocument } from '../components/ConnectorParts';
import { AppLink, ErrorBar, KeyValues, Loading, PageHeader, Section, useUi } from '../components/ui';
import { familyLabel, fmtDate, fmtDateTime } from '../labels';
import { matchColor } from './FsnInboxPage';

export function FsnDetailPage() {
  const { id = '' } = useParams();
  const s = useUi();
  const { t } = useTranslation('market');
  const qc = useQueryClient();
  const { me } = useAuth();
  const q = useQuery({ queryKey: ['fsn', id], queryFn: () => connectorsApi.getFsn(id) });
  const [outcome, setOutcome] = useState('');
  const [matchClass, setMatchClass] = useState('');
  const [comment, setComment] = useState('');
  const review = useMutation({
    mutationFn: () => connectorsApi.reviewFsn(id, { outcome, comment: comment || undefined, matchClass: matchClass || undefined }),
    onSuccess: () => {
      setComment('');
      void qc.invalidateQueries({ queryKey: ['fsn'] });
    },
  });
  const canReview = hasRole(me, 'RAReviewer', 'PRRC', 'Admin');
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBar error={q.error ?? t('fsnDetail.notFound')} />;
  const n = q.data;
  const fam = n.deviceFamily ? familyLabel[n.deviceFamily as keyof typeof familyLabel] ?? n.deviceFamily : '–';
  const reasons = (n.matchDetails?.reasons as string[] | undefined) ?? [];
  const needsComment = outcome !== '' && outcome !== 'FORWARD';

  return (
    <div className={s.page}>
      <PageHeader
        title={`${authorityLabel[n.authority] ?? n.authority} · ${n.authorityRef}`}
        subtitle={n.title}
        actions={
          <>
            <Badge appearance="filled" color={matchColor[n.matchClass]}>
              {matchClassLabel[n.matchClass]}
            </Badge>
            <Badge appearance="outline">{fsnStatusLabel[n.status] ?? n.status}</Badge>
            {n.url && (
              <Button size="small" icon={<Open20Regular />} as="a" href={n.url} target="_blank" rel="noreferrer">
                {t('fsnDetail.authorityPage')}
              </Button>
            )}
          </>
        }
      />
      {n.status === 'TRANSFER_REVIEW' && (
        <MessageBar intent="warning">
          <MessageBarBody>
            {t('fsnDetail.transferReview', { fam })}
          </MessageBarBody>
        </MessageBar>
      )}
      {n.signalId && (
        <MessageBar intent="success">
          <MessageBarBody>
            {t('fsnDetail.forwardedAs')} <span className={s.mono}>{n.signalId}</span> – <AppLink to="/signals">{t('common.signalInbox')}</AppLink>
          </MessageBarBody>
        </MessageBar>
      )}
      <div className={s.grid2}>
        <Section title={t('fsnDetail.normalizedTitle')}>
          <KeyValues
            items={[
              [t('fsnDetail.authorityCountry'), `${n.authority} (${n.country})`],
              [t('fsnDetail.reference'), <span className={s.mono}>{n.authorityRef}</span>],
              [t('fsnDetail.published'), fmtDate(n.publishedAt)],
              [t('fsnDetail.manufacturer'), n.manufacturer ?? '–'],
              [t('fsnDetail.productTradeName'), n.deviceName ?? '–'],
              [t('fsnDetail.deviceType'), n.deviceType ?? '–'],
              [t('fsnDetail.modelRef'), n.models.join(', ') || '–'],
              [t('fsnDetail.lotsSerials'), n.lots.join(', ') || '–'],
              ['UDI-DI', n.udiDis.join(', ') || '–'],
              [t('fsnDetail.actionType'), n.actionType ? actionTypeLabel[n.actionType] ?? n.actionType : '–'],
              [t('fsnDetail.implantable'), n.implantable == null ? '–' : n.implantable ? t('common.yes') : t('common.no')],
              [
                t('fsnDetail.implantedAffected'),
                n.implantedDevicesAffected == null ? t('common.unclear') : n.implantedDevicesAffected ? t('common.yes') : t('common.no'),
              ],
              [t('fsnDetail.responseDeadline'), fmtDate(n.responseDeadline)],
            ]}
          />
          {n.problem && (
            <div>
              <Text weight="semibold">{t('fsnDetail.problemRisk')}</Text>
              <p style={{ margin: '4px 0' }}>{n.problem}</p>
              {n.risk && <p style={{ margin: '4px 0' }}>{n.risk}</p>}
            </div>
          )}
          {n.requiredActions && (
            <div>
              <Text weight="semibold">{t('fsnDetail.requiredActions')}</Text>
              <p style={{ margin: '4px 0' }}>{n.requiredActions}</p>
            </div>
          )}
        </Section>
        <Section title={t('fsnDetail.matchTitle')}>
          <KeyValues
            items={[
              [t('fsnDetail.class'), matchClassLabel[n.matchClass]],
              [t('common.productFamily'), fam],
              [t('fsnDetail.matchedProduct'), n.matchedDeviceId ? <span className={s.mono}>{n.matchedDeviceId}</span> : '–'],
              [t('fsnDetail.extraction'), String((n.extraction as { method?: string } | null)?.method ?? '–')],
              [t('fsnDetail.sha256'), <span className={s.mono}>{n.rawSha256?.slice(0, 24) ?? '–'}…</span>],
            ]}
          />
          {reasons.length > 0 && (
            <ul className={s.citeList}>
              {reasons.map((r, i) => (
                <li key={i}>
                  <Text size={200}>{r}</Text>
                </li>
              ))}
            </ul>
          )}
          {n.duplicates.length > 0 && (
            <div>
              <Text weight="semibold">{t('fsnDetail.duplicates')}</Text>
              <ul className={s.citeList}>
                {n.duplicates.map((d) => (
                  <li key={d.fsnId}>
                    <AppLink to={`/fsn/${d.fsnId}`}>
                      {authorityLabel[d.authority] ?? d.authority} · {d.authorityRef}
                    </AppLink>{' '}
                    <Text size={200} className={s.muted}>
                      ({fmtDate(d.publishedAt)}, {fsnStatusLabel[d.status] ?? d.status})
                    </Text>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {canReview && n.status !== 'DUPLICATE' && (
            <div className={s.sectionGap}>
              <Text weight="semibold">{t('fsnDetail.assessment')}</Text>
              <Field label={t('fsnDetail.outcome')} required>
                <Select value={outcome} onChange={(_, d) => setOutcome(d.value)}>
                  <option value="">{t('fsnDetail.select')}</option>
                  {Object.entries(fsnOutcomeLabel)
                    .filter(([k]) => k !== 'FORWARD' || !n.signalId)
                    .map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                </Select>
              </Field>
              <Field label={t('fsnDetail.correctClass')}>
                <Select value={matchClass} onChange={(_, d) => setMatchClass(d.value)}>
                  <option value="">{t('common.unchanged')}</option>
                  {Object.entries(matchClassLabel).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t('common.justification')} required={needsComment}>
                <Textarea value={comment} onChange={(_, d) => setComment(d.value)} resize="vertical" />
              </Field>
              <ErrorBar error={review.error} />
              <div>
                <Button appearance="primary" disabled={!outcome || (needsComment && !comment.trim()) || review.isPending} onClick={() => review.mutate()}>
                  {t('fsnDetail.save')}
                </Button>
              </div>
            </div>
          )}
          {n.reviewOutcome && (
            <Text size={200} className={s.muted}>
              {t('fsnDetail.assessed', { outcome: fsnOutcomeLabel[n.reviewOutcome] ?? n.reviewOutcome, by: n.reviewedBy, at: fmtDateTime(n.reviewedAt) })}
              {n.reviewComment ? ` – „${n.reviewComment}“` : ''}
            </Text>
          )}
        </Section>
      </div>
      <Section title={t('fsnDetail.originalTitle')}>
        {n.hasDocument ? <SourceDocument path={`/fsn/${n.fsnId}/document`} /> : <Text className={s.muted}>{t('fsnDetail.noOriginal')}</Text>}
      </Section>
      <Section title={t('common.auditTrail')}>
        <AuditList items={n.audit} />
      </Section>
    </div>
  );
}
