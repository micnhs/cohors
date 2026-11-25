import { i18n, tr } from './i18n';
import type { CaseDetail, CriticalityCategory, FieldChange, MedicalReviewChanges, RationaleSection } from './api/types';

export const CHANGE_FIELDS: (keyof MedicalReviewChanges)[] = [
  'harmSeverity',
  'causality',
  'imdrfCodes',
  'serious',
  'spht',
  'category',
  'deadlineDays',
  'trendRelevant',
  'summary',
  'rationale',
];

/** Abschnitte als Markdown zusammenführen (Zitate als Quellenliste je Abschnitt). */
export function sectionsToMarkdown(sections: RationaleSection[] | null | undefined): string {
  return (sections ?? [])
    .map((sec) => {
      const cites = (sec.citations ?? []).map((ct) => `- ${ct.source}: ${ct.reference}${ct.excerpt ? ` – „${ct.excerpt}“` : ''}`).join('\n');
      return `## ${sec.title}\n\n${sec.content.trim()}${cites ? `\n\n**${tr('case:review.sources')}**\n\n${cites}` : ''}`;
    })
    .join('\n\n');
}

/** Begründung des Agents: Fallebene vor Assessment, Markdown vor Abschnitten. */
export function aiRationaleOf(c: CaseDetail): string {
  const m = c.medicalAssessment;
  return c.rationale || m?.rationale || sectionsToMarkdown(c.rationaleSections ?? m?.rationaleSections) || '';
}

export function aiRationaleSectionsOf(c: CaseDetail): RationaleSection[] {
  return c.rationaleSections ?? c.medicalAssessment?.rationaleSections ?? [];
}

/** Lokalisierte Bezeichnung eines Review-Felds (unbekannte Felder unverändert). */
export function changeFieldLabel(field: string): string {
  const camel = field.replace(/_([a-z])/g, (_m, ch: string) => ch.toUpperCase());
  const key = `case:review.field.${camel}`;
  return i18n.exists(key) ? tr(key) : field;
}

/** Wert des KI-Vorschlags (vor menschlicher Änderung). */
export function aiValueOf(c: CaseDetail, field: keyof MedicalReviewChanges): unknown {
  const m = c.medicalAssessment;
  const p = c.criticalityProposal;
  switch (field) {
    case 'harmSeverity':
      return m?.harmSeverity;
    case 'causality':
      return m?.causality;
    case 'imdrfCodes':
      return m?.imdrfCodes;
    case 'summary':
      return m?.summary;
    case 'rationale':
      return aiRationaleOf(c);
    case 'serious':
      return p?.serious;
    case 'spht':
      return p?.spht;
    case 'category':
      return p?.category;
    case 'deadlineDays':
      return p?.deadlineDays ?? null;
    case 'trendRelevant':
      return p?.trendRelevant;
  }
}

/** Effektiver Wert = menschliche Änderung oder KI-Vorschlag. */
export function effectiveValueOf(c: CaseDetail, field: keyof MedicalReviewChanges): unknown {
  const o = c.humanOverrides ?? {};
  return o[field] !== undefined ? o[field] : aiValueOf(c, field);
}

/** Art. 87 MDR: SPHT 2 Tage, Tod/unerwartete schwerw. Verschlechterung 10 Tage, sonstige schwerwiegende 15 Tage. */
export function deadlineDaysFor(category: CriticalityCategory): 2 | 10 | 15 | null {
  switch (category) {
    case 'SPHT':
      return 2;
    case 'DEATH_OR_SERIOUS_DETERIORATION':
      return 10;
    case 'SERIOUS_INCIDENT':
      return 15;
    default:
      return null;
  }
}

/** Differenz zwischen Basiswerten und Änderungen (nur tatsächlich geänderte Felder). */
export function diffChanges(c: CaseDetail, changes: MedicalReviewChanges): FieldChange[] {
  const out: FieldChange[] = [];
  for (const k of CHANGE_FIELDS) {
    if (changes[k] === undefined) continue;
    const before = effectiveValueOf(c, k);
    if (JSON.stringify(before ?? null) !== JSON.stringify(changes[k] ?? null)) out.push({ field: k, before, after: changes[k] });
  }
  return out;
}
