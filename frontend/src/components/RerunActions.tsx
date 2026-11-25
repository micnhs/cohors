import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Button, Checkbox, Field, MessageBar, MessageBarBody, MessageBarTitle, Select, Text } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { currentLang, tr } from '../i18n';
import { isApiError } from '../api/errors';
import type { CaseDetail } from '../api/types';
import { useAuth } from '../auth/AuthProvider';
import { hasRole } from '../auth/demoUsers';
import { rerunFromStepLabel } from '../labels';
import { JustificationDialog } from './JustificationDialog';
import { useUi } from './ui';

export function useInvalidateCase(caseId: string) {
  const qc = useQueryClient();
  return () => {
    for (const k of [['case', caseId], ['audit', caseId], ['cases'], ['kpis'], ['alerts'], ['deadlines'], ['case-links', caseId], ['signals']])
      void qc.invalidateQueries({ queryKey: k });
  };
}

/** Deutsche Referenz des Bestätigungstexts (Tests); angezeigt wird `case:rerun.resetConfirm`. */
export const RESET_CONFIRM_LABEL = 'Ich bestätige das Zurücksetzen der Review-Entscheidung';
const RESET_CODE = 'REVIEW_RESET_CONFIRMATION_REQUIRED';

type Kind = 'ai' | 'extraction';

const textFor = (kind: Kind) => ({
  title: tr(`case:rerun.${kind}.title`),
  description: tr(`case:rerun.${kind}.description`),
  confirm: tr(`case:rerun.${kind}.title`),
});

export const canUserRerun = (me: ReturnType<typeof useAuth>['me']) =>
  hasRole(me, 'MedicalReviewer') || hasRole(me, 'RAReviewer') || hasRole(me, 'Admin');

export const canRerunAiOf = (c: CaseDetail) => !!(c.canRerunAi ?? c.canRerun);

/** Dialog für beide Re-Run-Varianten: Pflicht-Begründung, optional Startschritt, Bestätigung des Review-Resets. */
export function RerunDialog({ c, kind, open, onClose }: { c: CaseDetail; kind: Kind; open: boolean; onClose: () => void }) {
  const { t: tt } = useTranslation('case');
  const t = textFor(kind);
  const invalidate = useInvalidateCase(c.id);
  const [fromStep, setFromStep] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);
  const [conflictText, setConflictText] = useState<string | null>(null);
  const steps = (c.rerunSteps ?? []).filter((x) => x !== 'EXTRACTION');
  const m = useMutation({
    mutationFn: (j: string) =>
      kind === 'ai'
        ? api.rerunAi(c.id, j, { fromStep: fromStep || undefined, confirmResetReview: confirmReset || undefined })
        : api.rerunExtraction(c.id, j, { confirmResetReview: confirmReset || undefined }),
    onSuccess: () => {
      close();
      invalidate();
    },
    onError: (e) => {
      if (isApiError(e, 409) && e.code === RESET_CODE) {
        setConflictText((currentLang() === 'de' ? e.detailDe : undefined) || e.message || tr('case:rerun.existingDecision'));
        setConfirmReset(false);
      }
    },
  });
  const close = () => {
    setFromStep('');
    setConfirmReset(false);
    setConflictText(null);
    m.reset();
    onClose();
  };
  const warning = conflictText ?? c.reviewResetWarning ?? null;
  const needsConfirm = !!warning;
  const isResetConflict = isApiError(m.error, 409) && m.error.code === RESET_CODE;
  return (
    <JustificationDialog
      open={open}
      title={t.title}
      description={t.description}
      confirmLabel={t.confirm}
      busy={m.isPending}
      error={isResetConflict ? null : m.error}
      extraValid={!needsConfirm || confirmReset}
      onClose={close}
      onConfirm={(j) => m.mutate(j)}
    >
      {kind === 'ai' && steps.length > 0 && (
        <Field label={tt('rerun.fromStep')}>
          <Select aria-label={tt('rerun.fromStep')} value={fromStep} onChange={(_, d) => setFromStep(d.value)}>
            <option value="">{tt('rerun.complete')}</option>
            {steps.map((x) => (
              <option key={x} value={x}>
                {rerunFromStepLabel[x] ?? x}
              </option>
            ))}
          </Select>
        </Field>
      )}
      {needsConfirm && (
        <MessageBar intent="warning" layout="multiline" aria-label={tt('rerun.resetWarningAria')}>
          <MessageBarBody>
            <MessageBarTitle>{tt('rerun.resetWarningTitle')}</MessageBarTitle>
            {warning}
          </MessageBarBody>
        </MessageBar>
      )}
      {needsConfirm && (
        <Checkbox checked={confirmReset} onChange={(_, d) => setConfirmReset(!!d.checked)} label={tt('rerun.resetConfirm')} required />
      )}
    </JustificationDialog>
  );
}

/** Einzelner Button „KI-Bewertung neu starten“ (z. B. nach Felderkorrektur). */
export function RerunAiButton({ c, appearance = 'primary' }: { c: CaseDetail; appearance?: 'primary' | 'secondary' }) {
  const { t } = useTranslation('case');
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button appearance={appearance} disabled={!canRerunAiOf(c)} onClick={() => setOpen(true)}>
        {t('rerun.ai.title')}
      </Button>
      <RerunDialog c={c} kind="ai" open={open} onClose={() => setOpen(false)} />
    </>
  );
}

/** Zwei getrennte Re-Run-Aktionen mit Hinweisen; nur für berechtigte Rollen. */
export function RerunActions({ c, compact }: { c: CaseDetail; compact?: boolean }) {
  const s = useUi();
  const { t } = useTranslation('case');
  const { me } = useAuth();
  const [open, setOpen] = useState<Kind | null>(null);
  const canAi = canRerunAiOf(c);
  const canExt = !!c.canRerunExtraction;
  if (!canUserRerun(me) || (!canAi && !canExt)) return null;
  return (
    <div className={s.row} style={{ alignItems: 'flex-start' }} data-testid="rerun-actions">
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4, maxWidth: 340 }}>
        <Button appearance={compact ? 'secondary' : 'primary'} disabled={!canExt} onClick={() => setOpen('extraction')}>
          {t('rerun.extraction.title')}
        </Button>
        {c.rerunExtractionHint && (
          <Text size={200} className={s.muted}>
            {c.rerunExtractionHint}
          </Text>
        )}
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4, maxWidth: 340 }}>
        <Button appearance={compact ? 'secondary' : 'primary'} disabled={!canAi} onClick={() => setOpen('ai')}>
          {t('rerun.ai.title')}
        </Button>
        {c.rerunAiHint && (
          <Text size={200} className={s.muted}>
            {c.rerunAiHint}
          </Text>
        )}
      </div>
      <RerunDialog c={c} kind={open ?? 'ai'} open={open !== null} onClose={() => setOpen(null)} />
    </div>
  );
}
