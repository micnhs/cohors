import { Field, Input, Select } from '@fluentui/react-components';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { learningApi, staticReasons } from '../api/learning';
import type { ReasonCode } from '../api/learningTypes';

export interface ReasonValue {
  code: string;
  text: string;
}

export const emptyReason: ReasonValue = { code: '', text: '' };

/** true, wenn der Grund vollständig ist (OTHER verlangt Freitext). */
export function reasonComplete(r: ReasonValue): boolean {
  return !!r.code && (r.code !== 'OTHER' || r.text.trim().length >= 3);
}

/** Request-Felder für reviews/casefields (nur wenn ein Grund gewählt wurde). */
export function reasonPayload(r: ReasonValue): { reasonCode?: string; reasonText?: string } {
  if (!r.code) return {};
  return { reasonCode: r.code, reasonText: r.text.trim() || undefined };
}

export function useReasonCatalog(): ReasonCode[] {
  const q = useQuery({ queryKey: ['learning', 'reasons'], queryFn: () => learningApi.reasons(), staleTime: 3_600_000 });
  return q.data?.length ? q.data : staticReasons();
}

/** Pflicht-Korrekturgrund (Lernkreislauf): Katalog + Freitext; landet mit KI-/Menschwert im Ledger und im Feedback-Datensatz. */
export function ReasonCodeSelect({
  value,
  onChange,
  required,
  label,
}: {
  value: ReasonValue;
  onChange: (v: ReasonValue) => void;
  required: boolean;
  label?: string;
}) {
  const { t } = useTranslation('learning');
  const reasons = useReasonCatalog();
  const fieldLabel = label ?? t('reason.label');
  const missing = required && !value.code;
  const textMissing = value.code === 'OTHER' && value.text.trim().length < 3;
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(220px, 1fr) 2fr', gap: 12 }}>
      <Field
        label={fieldLabel}
        required={required}
        validationState={missing ? 'error' : 'none'}
        validationMessage={
          missing ? t('reason.requiredMissing') : required ? t('reason.feedsAnalysis') : t('reason.optional')
        }
      >
        <Select value={value.code} onChange={(_, d) => onChange({ ...value, code: d.value })} aria-label={fieldLabel}>
          <option value="">{t('reason.choose')}</option>
          {reasons.map((r) => (
            <option key={r.code} value={r.code}>
              {t(`reasons.${r.code}`, { defaultValue: r.label })}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        label={t('reason.textLabel')}
        required={value.code === 'OTHER'}
        validationState={textMissing ? 'error' : 'none'}
        validationMessage={textMissing ? t('reason.textMissing') : undefined}
      >
        <Input value={value.text} onChange={(_, d) => onChange({ ...value, text: d.value })} aria-label={t('reason.textAria')} />
      </Field>
    </div>
  );
}
