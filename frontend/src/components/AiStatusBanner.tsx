import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Button, MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle, Spinner } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { i18n, tr } from '../i18n';
import type { CaseDetail } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { JustificationDialog } from './JustificationDialog';
import { RerunActions, canRerunAiOf, canUserRerun, useInvalidateCase } from './RerunActions';

export const agentLabel = (a: string) => (i18n.exists(`case:aiStatus.agent.${a}`) ? tr(`case:aiStatus.agent.${a}`) : a);

export { RerunAiButton, useInvalidateCase } from './RerunActions';

/** true, wenn das Banner selbst die Re-Run-Aktionen anzeigt (Fehlschlag / manuelle Bewertung). */
export const bannerShowsRerun = (c: CaseDetail) =>
  c.aiStatus !== 'RUNNING' && (c.aiStatus === 'FAILED' || c.status === 'AI_FAILED' || (!!c.manualAssessmentRequired && c.status === 'MEDICAL_REVIEW'));

/** Fail-safe-Banner: KI läuft / KI fehlgeschlagen / manuelle Bewertung. */
export function AiStatusBanner({ c }: { c: CaseDetail }) {
  const { me } = useAuth();
  const { t } = useTranslation('case');
  const [manualOpen, setManualOpen] = useState(false);
  const invalidate = useInvalidateCase(c.id);
  const manual = useMutation({
    mutationFn: (j: string) => api.manualAssessment(c.id, j),
    onSuccess: () => {
      setManualOpen(false);
      invalidate();
    },
  });
  const canRerun = (canRerunAiOf(c) || !!c.canRerunExtraction) && canUserRerun(me);
  const canManual = c.status === 'AI_FAILED' && hasRole(me, 'MedicalReviewer');

  if (c.aiStatus === 'RUNNING')
    return (
      <MessageBar intent="info" aria-label={t('aiStatus.aria')}>
        <MessageBarBody>
          <MessageBarTitle>{t('aiStatus.runningTitle')}</MessageBarTitle>
          <Spinner size="extra-tiny" style={{ display: 'inline-flex', marginRight: 6 }} />
          {t('aiStatus.runningBody')}
        </MessageBarBody>
      </MessageBar>
    );

  if (c.aiStatus === 'FAILED' || c.status === 'AI_FAILED') {
    const agents = (c.failedAgents ?? []).map(agentLabel).join(', ');
    const reason =
      c.failsafeReason === 'MANUAL_EXTRACTION'
        ? t('aiStatus.reasonManualExtraction')
        : t('aiStatus.reasonAgentFailed');
    return (
      <MessageBar intent="error" layout="multiline" aria-label={t('aiStatus.aria')}>
        <MessageBarBody>
          <MessageBarTitle>{t('aiStatus.failedTitle')}</MessageBarTitle>
          {reason}
          {agents && ` ${t('aiStatus.affectedAgents', { agents })}`} {t('aiStatus.failedBody')}
        </MessageBarBody>
        {(canRerun || canManual) && (
          <MessageBarActions>
            {canRerun && <RerunActions c={c} />}
            {canManual && (
              <Button appearance="secondary" onClick={() => setManualOpen(true)}>
                {t('aiStatus.manual')}
              </Button>
            )}
          </MessageBarActions>
        )}
        <JustificationDialog
          open={manualOpen}
          title={t('aiStatus.manual')}
          description={t('aiStatus.manualDescription')}
          confirmLabel={t('aiStatus.manualConfirm')}
          busy={manual.isPending}
          error={manual.error}
          onClose={() => {
            setManualOpen(false);
            manual.reset();
          }}
          onConfirm={(j) => manual.mutate(j)}
        />
      </MessageBar>
    );
  }

  if (c.manualAssessmentRequired && c.status === 'MEDICAL_REVIEW')
    return (
      <MessageBar intent="warning" aria-label={t('aiStatus.aria')}>
        <MessageBarBody>
          <MessageBarTitle>{t('aiStatus.manualTitle')}</MessageBarTitle>
          {t('aiStatus.manualBody')}
        </MessageBarBody>
        {canRerun && (
          <MessageBarActions>
            <RerunActions c={c} compact />
          </MessageBarActions>
        )}
      </MessageBar>
    );
  return null;
}
