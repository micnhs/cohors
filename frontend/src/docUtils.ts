import { currentLang, i18n, tr } from './i18n';
import type { BlobDownload, LinkTargetType, SearchHit } from './api/types';

export interface TextSegment {
  text: string;
  match: boolean;
}

const norm = (s: string) => s.replace(/\s+/g, ' ').trim().toLowerCase();

/** Index des ersten Treffers (Groß-/Kleinschreibung egal); bei Fehlschlag Fallback auf den Anfang des Zitats. */
export function findPassage(text: string, term: string | null | undefined): { start: number; end: number } | null {
  if (!text || !term) return null;
  const t = term.replace(/^[„"“'»«]+|[“"”'»«.…]+$/g, '').trim();
  if (t.length < 2) return null;
  const lower = text.toLowerCase();
  const candidates = [t, t.slice(0, 60), t.slice(0, 30)].map((x) => x.trim()).filter((x) => x.length >= 2);
  for (const cand of candidates) {
    const i = lower.indexOf(cand.toLowerCase());
    if (i >= 0) return { start: i, end: i + cand.length };
  }
  // Whitespace-tolerante Suche (Zeilenumbrüche im extrahierten Text)
  const target = norm(t.slice(0, 60));
  if (!target) return null;
  const map: number[] = [];
  let flat = '';
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (/\s/.test(ch)) {
      if (flat.endsWith(' ') || flat.length === 0) continue;
      flat += ' ';
    } else flat += ch.toLowerCase();
    map.push(i);
  }
  const j = flat.indexOf(target);
  if (j < 0) return null;
  return { start: map[j], end: map[Math.min(j + target.length, map.length) - 1] + 1 };
}

/** Teilt den Text in Segmente, der gesuchte Abschnitt wird als Treffer markiert (für <mark>). */
export function highlightSegments(text: string, term: string | null | undefined): TextSegment[] {
  const hit = findPassage(text, term);
  if (!hit) return [{ text, match: false }];
  const out: TextSegment[] = [];
  if (hit.start > 0) out.push({ text: text.slice(0, hit.start), match: false });
  out.push({ text: text.slice(hit.start, hit.end), match: true });
  if (hit.end < text.length) out.push({ text: text.slice(hit.end), match: false });
  return out;
}

export interface PiiSegment {
  text: string;
  pii: boolean;
}

/** Pseudonymisierungs-Token wie [PATIENT], [NAME], [DATUM] erkennen. */
export const PII_TOKEN = /\[(?:PATIENT|NAME|DATUM|DATE|ADRESSE|ADDRESS|ORT|TELEFON|PHONE|EMAIL|E-MAIL|ID|GEBURTSDATUM|ARZT|KLINIK|PERSON)(?:[_-]?\d+)?\]/g;

export function splitPii(text: string): PiiSegment[] {
  const out: PiiSegment[] = [];
  let last = 0;
  for (const m of text.matchAll(PII_TOKEN)) {
    const i = m.index ?? 0;
    if (i > last) out.push({ text: text.slice(last, i), pii: false });
    out.push({ text: m[0], pii: true });
    last = i + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), pii: false });
  return out;
}

/** Ziel einer Fall-Verknüpfung aus einem Suchtreffer ableiten. */
export function linkTargetFor(hit: Pick<SearchHit, 'kind' | 'id' | 'caseId' | 'signalId'>): { targetType: LinkTargetType; targetId: string } {
  if (hit.kind === 'SIGNAL') return { targetType: 'SIGNAL', targetId: hit.signalId ?? hit.id };
  if (hit.kind === 'CASE') return { targetType: 'CASE', targetId: hit.caseId ?? hit.id };
  return { targetType: 'DOCUMENT', targetId: `${hit.kind}:${hit.id}` };
}

/** Blob als Datei speichern (Download im Browser auslösen). */
export function saveBlob(d: BlobDownload) {
  const url = URL.createObjectURL(d.blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = d.fileName;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Lokalisierte Bezeichnung der Extraktionsmethode (unbekannte Methoden unverändert). */
export function extractionMethodName(method: string): string {
  const key = `case:docs.extractionMethod.${method}`;
  return i18n.exists(key) ? tr(key) : method;
}

export function fmtBytes(n?: number | null): string {
  if (n === null || n === undefined) return '–';
  if (n < 1024) return `${n} B`;
  const dec = (x: number) => (currentLang() === 'de' ? x.toFixed(1).replace('.', ',') : x.toFixed(1));
  if (n < 1024 * 1024) return `${dec(n / 1024)} KB`;
  return `${dec(n / 1024 / 1024)} MB`;
}
