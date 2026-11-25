import type {
  CaseStatus,
  Causality,
  Channel,
  CorrelationKind,
  CriticalityCategory,
  DeadlineType,
  DeviceFamily,
  HarmSeverity,
  Jurisdiction,
  MedicalReviewAction,
  ReportType,
  Role,
  SourceType,
} from './api/types';
import type { RuleDeadlineType } from './api/eval2Types';

import { currentLocale, i18n, resources, tr } from './i18n';

/**
 * Label map backed by the i18n namespace `labels` (key = map name). Behaves like a plain Record
 * (property access, Object.keys/entries) but always returns the text of the current UI language.
 */
function labelMap<K extends string>(name: string): Record<K, string> {
  const keys = () => Object.keys((resources.en?.labels as Record<string, Record<string, string>> | undefined)?.[name] ?? {});
  return new Proxy({} as Record<K, string>, {
    get: (_t, prop) => {
      if (typeof prop !== 'string') return undefined;
      const key = `labels:${name}.${prop}`;
      return i18n.exists(key) ? tr(key) : undefined;
    },
    has: (_t, prop) => typeof prop === 'string' && keys().includes(prop),
    ownKeys: () => keys(),
    getOwnPropertyDescriptor: (_t, prop) =>
      typeof prop === 'string' && keys().includes(prop)
        ? { enumerable: true, configurable: true, value: tr(`labels:${name}.${prop}`) }
        : undefined,
  });
}


export const statusLabel = labelMap<CaseStatus>('statusLabel');

export const sourceLabel = labelMap<SourceType>('sourceLabel');

export const jurisdictionLabel = labelMap<Jurisdiction>('jurisdictionLabel');

export const familyLabel = labelMap<DeviceFamily>('familyLabel');

export const criticalityLabel = labelMap<CriticalityCategory>('criticalityLabel');

export const criticalityShort = labelMap<CriticalityCategory>('criticalityShort');

export const harmLabel = labelMap<HarmSeverity>('harmLabel');

export const causalityLabel = labelMap<Causality>('causalityLabel');

export const reportTypeLabel = labelMap<ReportType>('reportTypeLabel');

export const channelLabel = labelMap<Channel>('channelLabel');

export const roleLabel = labelMap<Role>('roleLabel');

export const medicalActionLabel = labelMap<MedicalReviewAction>('medicalActionLabel');

export const deadlineTypeLabel = labelMap<DeadlineType>('deadlineTypeLabel');

/** Rule-Fristschlüssel der Eval2-Felder (Vertrag §12.6) */
export const ruleDeadlineLabel = labelMap<RuleDeadlineType>('ruleDeadlineLabel');

/** Rule-Kategorien (z. B. dissent.primary/verifier.category, ruleCategory) */
export const ruleCategoryLabel = labelMap<string>('ruleCategoryLabel');

export const reportabilityTendencyLabel = labelMap<string>('reportabilityTendencyLabel');

export const correlationKindLabel = labelMap<CorrelationKind>('correlationKindLabel');

/** Channel routing by jurisdiction (concept section 7.4) */
export const defaultChannelFor: Record<Jurisdiction, Channel> = {
  EU: 'EUDAMED',
  IE: 'HPRA',
  GB: 'MHRA_MORE',
  NI: 'MHRA_MORE',
};

export function label<T extends string>(map: Record<T, string>, v: T | null | undefined): string {
  if (!v) return '–';
  return map[v] ?? v;
}

export function fmtDate(iso?: string | null): string {
  if (!iso) return '–';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(currentLocale(), { day: '2-digit', month: '2-digit', year: 'numeric' });
}

export function fmtDateTime(iso?: string | null): string {
  if (!iso) return '–';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(currentLocale(), { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export function fmtValue(v: unknown): string {
  if (v === null || v === undefined || v === '') return '–';
  if (typeof v === 'boolean') return v ? tr('common:yes') : tr('common:no');
  if (Array.isArray(v))
    return v
      .map((x) => (x && typeof x === 'object' && 'code' in x ? `${(x as { code: string }).code}` : fmtValue(x)))
      .join(', ');
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

/** Wie fmtValue, übersetzt aber Kategorie-Enums (Regelwerk- oder UI-Name) für Änderungsvergleiche. */
export function fmtDiffValue(v: unknown): string {
  if (typeof v === 'string') return ruleCategoryLabel[v] ?? criticalityLabel[v as CriticalityCategory] ?? v;
  return fmtValue(v);
}

// ---------- §9 Paket K ----------
export const pipelineStepLabel = labelMap<string>('pipelineStepLabel');

export const pipelineStatusLabel = labelMap<string>('pipelineStatusLabel');

export const pipelineErrorTypeLabel = labelMap<string>('pipelineErrorTypeLabel');

export const extractionMethodLabel = labelMap<string>('extractionMethodLabel');

export const aiRunKindLabel = labelMap<string>('aiRunKindLabel');

export const aiRunStatusLabel = labelMap<string>('aiRunStatusLabel');

export const rerunFromStepLabel = labelMap<string>('rerunFromStepLabel');

export const signalLinkTypeLabel = labelMap<string>('signalLinkTypeLabel');


// ---------- regulatory report fields (MIR/FSCA/trend; keys synced from backend app/reporting/labels.py) ----------
const leafOf = (key: string) => key.split('.').filter((p) => !/^\d+$/.test(p)).pop() ?? key;

/** Readable label of a report payload field (dotted path); falls back to the server-provided label. */
export function reportFieldLabel(key: string, fallback?: string): string {
  const k = `labels:reportField.${leafOf(key)}`;
  return i18n.exists(k) ? tr(k) : (fallback ?? key);
}

export function reportSectionTitle(key: string, fallback?: string): string {
  const k = `labels:reportSection.${key}`;
  return i18n.exists(k) ? tr(k) : (fallback ?? key);
}

/** Localised enum value (e.g. causality CAUSAL_RELATIONSHIP); the stored code stays unchanged. */
export function reportEnumLabel(enumName: string | undefined, code: string): string {
  if (!enumName || !code) return code;
  const k = `labels:reportEnum.${enumName}.${code}`;
  return i18n.exists(k) ? tr(k) : code;
}
