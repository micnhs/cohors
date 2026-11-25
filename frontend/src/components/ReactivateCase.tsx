import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Button, MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle } from '@fluentui/react-components';
import { ArrowUndo20Regular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import type { CaseDetail } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { JustificationDialog } from './JustificationDialog';
import { useInvalidateCase } from './RerunActions';

/** REACTIVATE (Medical Review): Fall aus INFO_REQUESTED/DEFERRED zurück in MEDICAL_REVIEW; Fristen bleiben unverändert. */
export function ReactivateCase({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const { me } = useAuth();
  const [open, setOpen] = useState(false);
  const invalidate = useInvalidateCase(c.id);
  const m = useMutation({
    mutationFn: (justification: string) => api.medicalReview(c.id, { action: 'REACTIVATE', justification }),
    onSuccess: () => {
      setOpen(false);
      invalidate();
    },
  });
  if (c.status !== 'INFO_REQUESTED' && c.status !== 'DEFERRED') return null;
  const may = hasRole(me, 'MedicalReviewer');
  return (
    <>
      <MessageBar intent="info" layout="multiline" aria-label={t('reactivate.title')}>
        <MessageBarBody>
          <MessageBarTitle>{t(c.status === 'INFO_REQUESTED' ? 'reactivate.infoRequested' : 'reactivate.deferred')}</MessageBarTitle>
          {t(may ? 'reactivate.hint' : 'reactivate.hintNoRole')}
        </MessageBarBody>
        {may && (
          <MessageBarActions>
            <Button icon={<ArrowUndo20Regular />} onClick={() => setOpen(true)}>
              {t('reactivate.action')}
            </Button>
          </MessageBarActions>
        )}
      </MessageBar>
      <JustificationDialog
        open={open}
        title={t('reactivate.action')}
        description={t('reactivate.description')}
        confirmLabel={t('reactivate.confirm')}
        busy={m.isPending}
        error={m.error}
        onClose={() => {
          setOpen(false);
          m.reset();
        }}
        onConfirm={(j) => m.mutate(j)}
      />
    </>
  );
}
