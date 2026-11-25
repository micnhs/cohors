import { describe, expect, it } from 'vitest';
import { ApiError } from '../api/client';
import { errorMessageDe } from '../api/errors';
import { fileNameFromDisposition } from '../api/http';
import type { CaseField } from '../api/types';
import { fieldChanges } from '../components/CaseFieldsCard';
import { findPassage, highlightSegments, linkTargetFor, splitPii } from '../docUtils';

describe('errorMessageDe', () => {
  it('bevorzugt detailDe des Backends', () => {
    expect(errorMessageDe(new ApiError(409, 'manual assessment required', undefined, 'Bitte manuell bewerten.'))).toBe('Bitte manuell bewerten.');
  });

  it('übersetzt bekannte englische Meldungen', () => {
    expect(errorMessageDe(new ApiError(409, 'Manual assessment required: no AI category'))).toMatch(/Keine KI-Bewertung vorhanden/);
    expect(errorMessageDe(new ApiError(403, 'Forbidden: role MedicalReviewer required'))).toMatch(/Keine Berechtigung/);
    expect(errorMessageDe(new ApiError(409, 'invalid transition: RA_REVIEW -> CLOSED'))).toMatch(/ungültiger Statusübergang/);
    expect(errorMessageDe(new ApiError(422, 'justification required'))).toBe('Begründung ist ein Pflichtfeld.');
    expect(errorMessageDe(new ApiError(409, 'four-eyes principle violated'))).toMatch(/Vier-Augen-Prinzip/);
    expect(errorMessageDe(new ApiError(404, 'Case not found'))).toMatch(/Nicht gefunden/);
  });

  it('fällt auf den Statuscode zurück und lässt deutsche Texte unverändert', () => {
    expect(errorMessageDe(new ApiError(503, 'HTTP 503'))).toBe('Dienst vorübergehend nicht erreichbar.');
    expect(errorMessageDe(new ApiError(400, 'Der Fall ist gesperrt'))).toBe('Der Fall ist gesperrt');
    expect(errorMessageDe(new TypeError('Failed to fetch'))).toMatch(/Netzwerkfehler/);
    expect(errorMessageDe(null)).toBe('');
  });
});

describe('fileNameFromDisposition', () => {
  it('liest filename* (UTF-8) vor filename', () => {
    expect(fileNameFromDisposition(`attachment; filename="x.pdf"; filename*=UTF-8''Bericht%20M%C3%BCller.pdf`)).toBe('Bericht Müller.pdf');
    expect(fileNameFromDisposition('attachment; filename="MIR_CASE-101.pdf"')).toBe('MIR_CASE-101.pdf');
    expect(fileNameFromDisposition(null, 'fallback.pdf')).toBe('fallback.pdf');
  });
});

describe('Textstellen-Markierung', () => {
  const text = 'Am 02.11.2026 Vorstellung mit Instabilität.\nIntraoperativ   Lockerung der Tibiakomponente.';

  it('findet Zitate case-insensitiv und tolerant gegenüber Leerraum', () => {
    expect(findPassage(text, 'intraoperativ lockerung')).not.toBeNull();
    expect(findPassage(text, 'gibt es nicht')).toBeNull();
    expect(findPassage(text, '')).toBeNull();
  });

  it('zerlegt den Text in markierte und unmarkierte Segmente', () => {
    const segs = highlightSegments(text, 'Instabilität');
    expect(segs.filter((s) => s.match).map((s) => s.text)).toEqual(['Instabilität']);
    expect(segs.map((s) => s.text).join('')).toBe(text);
    expect(highlightSegments(text, null)).toEqual([{ text, match: false }]);
  });
});

describe('Pseudonymisierungs-Token', () => {
  it('erkennt [PATIENT], [NAME], [DATUM]', () => {
    const segs = splitPii('Patient [PATIENT] (Name: [NAME]) am [DATUM] operiert.');
    expect(segs.filter((s) => s.pii).map((s) => s.text)).toEqual(['[PATIENT]', '[NAME]', '[DATUM]']);
    expect(segs.map((s) => s.text).join('')).toBe('Patient [PATIENT] (Name: [NAME]) am [DATUM] operiert.');
  });
});

describe('linkTargetFor', () => {
  it('bildet Suchtreffer auf Verknüpfungsziele ab', () => {
    expect(linkTargetFor({ kind: 'SIGNAL', id: 'h1', signalId: 'SIG-1' })).toEqual({ targetType: 'SIGNAL', targetId: 'SIG-1' });
    expect(linkTargetFor({ kind: 'CASE', id: 'CASE-1' })).toEqual({ targetType: 'CASE', targetId: 'CASE-1' });
    expect(linkTargetFor({ kind: 'KB', id: 'fsn-7' })).toEqual({ targetType: 'DOCUMENT', targetId: 'KB:fsn-7' });
  });
});

describe('fieldChanges (Falldaten-Editor)', () => {
  const f = (value: unknown): CaseField => ({ value, origin: 'AI', label: 'x', editable: true });
  it('liefert nur geänderte Felder, leere Werte als null, Alter numerisch', () => {
    const fields = { lotNumber: f('LRV-1'), patientAge: f(70), eventDate: f('2026-11-02'), reporter: f('Dr. A') };
    const draft = { lotNumber: 'LRV-2', patientAge: '71', eventDate: '2026-11-02', reporter: '' };
    expect(fieldChanges(fields, draft)).toEqual({ lotNumber: 'LRV-2', patientAge: 71, reporter: null });
  });
});
