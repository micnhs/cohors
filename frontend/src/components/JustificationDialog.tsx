import { useEffect, useState, type ReactNode } from 'react';
import {
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Textarea,
} from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { ErrorBar } from './ui';

export const MIN_DIALOG_JUSTIFICATION = 5;

/** Bestätigungsdialog mit Pflicht-Begründung (Audit-Trail). */
export function JustificationDialog({
  open,
  title,
  description,
  confirmLabel,
  onConfirm,
  onClose,
  busy,
  error,
  children,
  extraValid = true,
}: {
  open: boolean;
  title: string;
  description?: ReactNode;
  confirmLabel: string;
  onConfirm: (justification: string) => void;
  onClose: () => void;
  busy?: boolean;
  error?: unknown;
  children?: ReactNode;
  extraValid?: boolean;
}) {
  const { t } = useTranslation('case');
  const [text, setText] = useState('');
  const ok = text.trim().length >= MIN_DIALOG_JUSTIFICATION;
  useEffect(() => {
    if (!open) setText('');
  }, [open]);
  return (
    <Dialog
      open={open}
      onOpenChange={(_, d) => {
        if (!d.open) {
          setText('');
          onClose();
        }
      }}
    >
      <DialogSurface aria-label={title}>
        <DialogBody>
          <DialogTitle>{title}</DialogTitle>
          <DialogContent style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {description}
            {children}
            <Field
              label={t('justification.label')}
              required
              validationState={text && !ok ? 'error' : 'none'}
              validationMessage={text && !ok ? t('justification.minChars', { n: MIN_DIALOG_JUSTIFICATION }) : t('justification.hint')}
            >
              <Textarea value={text} onChange={(_, d) => setText(d.value)} rows={3} aria-label={t('justification.label')} />
            </Field>
            <ErrorBar error={error} />
          </DialogContent>
          <DialogActions>
            <Button
              appearance="secondary"
              onClick={() => {
                setText('');
                onClose();
              }}
            >
              {t('cancel')}
            </Button>
            <Button appearance="primary" disabled={!ok || !extraValid || busy} onClick={() => onConfirm(text.trim())}>
              {confirmLabel}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
