import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Button, Field, MessageBar, MessageBarBody, MessageBarTitle, Select } from '@fluentui/react-components';
import { DocumentAdd20Regular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import { api } from '../api';
import { SOURCE_TYPES, type CaseDetail, type Signal } from '../api/types';
import { sourceLabel } from '../labels';
import { JustificationDialog } from './JustificationDialog';
import { useInvalidateCase } from './RerunActions';
import { MissingItemsPicker } from './Eval2Panels';

/** „Folgedokument hinzufügen“: Folgeinformation (neues Signal, linkType FOLLOW_UP) mit Pflicht-Begründung. */
export function AddFollowUpDocument({ c }: { c: CaseDetail }) {
  const { t } = useTranslation('case');
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [sourceType, setSourceType] = useState('');
  const [fulfills, setFulfills] = useState<string[]>([]);
  const [added, setAdded] = useState<Signal | null>(null);
  const invalidate = useInvalidateCase(c.id);
  const m = useMutation({
    mutationFn: (justification: string) => api.addCaseDocument(c.id, file!, { justification, sourceType: sourceType || undefined, ...(fulfills.length ? { fulfillsItems: fulfills } : {}) }),
    onSuccess: (res) => {
      setAdded(res?.signal ?? ({ id: '' } as Signal));
      close();
      invalidate();
    },
  });
  const close = () => {
    setOpen(false);
    setFile(null);
    setSourceType('');
    setFulfills([]);
    m.reset();
  };
  if (!c.canAddDocument) return null;
  return (
    <>
      {added && (
        <MessageBar intent="success" layout="multiline" aria-label={t('followUp.added')}>
          <MessageBarBody>
            <MessageBarTitle>{t('followUp.added')}{added.id ? ` (${added.id})` : ''}</MessageBarTitle>
            {t('followUp.addedBody')}
          </MessageBarBody>
        </MessageBar>
      )}
      <div>
        <Button icon={<DocumentAdd20Regular />} onClick={() => setOpen(true)}>
          {t('followUp.add')}
        </Button>
      </div>
      <JustificationDialog
        open={open}
        title={t('followUp.add')}
        description={t('followUp.description')}
        confirmLabel={t('followUp.upload')}
        busy={m.isPending}
        error={m.error}
        extraValid={!!file}
        onClose={close}
        onConfirm={(j) => m.mutate(j)}
      >
        <Field label={t('followUp.file')} required hint={t('followUp.fileHint')}>
          <input
            type="file"
            aria-label={t('followUp.choose')}
            accept=".pdf,.txt,.eml,.png,.jpg,.jpeg,.tif,.tiff,application/pdf,text/plain,message/rfc822,image/png,image/jpeg,image/tiff"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </Field>
        <Field label={t('followUp.sourceType')}>
          <Select aria-label={t('followUp.sourceType')} value={sourceType} onChange={(_, d) => setSourceType(d.value)}>
            <option value="">{t('followUp.sameAsInitial')}</option>
            {SOURCE_TYPES.map((t) => (
              <option key={t} value={t}>
                {sourceLabel[t]}
              </option>
            ))}
          </Select>
        </Field>
        <MissingItemsPicker c={c} items={fulfills} onItems={setFulfills} label={t('eval2.missing.fulfills')} statuses={['OPEN', 'REQUESTED']} />
      </JustificationDialog>
    </>
  );
}
