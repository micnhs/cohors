/**
 * Deterministische Mock-Agenten (entspricht AGENT_PROVIDER=mock im Backend, Konzept Abschnitt 4).
 * Regelbasiert und reproduzierbar – nur für Demo/Tests im Frontend-Mock-Modus.
 */
import type {
  AgentProvenance,
  Causality,
  CorrelationItem,
  CorrelationResult,
  CriticalityProposal,
  DeviceFamily,
  DeviceRecord,
  ExtractedField,
  HarmSeverity,
  ImdrfCode,
  Jurisdiction,
  MedicalAssessment,
  RiskAssessment,
  SignalCreate,
} from '../api/types';
import { SEED_DEVICES } from './masterData';
import { buildRationale } from './mockRationale';
import { mockTechnicalCorrelation } from '../technical/api';

export function hashString(s: string): string {
  // FNV-1a 64 Bit (zwei 32-Bit-Hälften) – Hash-Chain-Emulation im Mock
  let h1 = 0x811c9dc5;
  let h2 = 0x01000193 ^ s.length;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 0x01000193) >>> 0;
    h2 = Math.imul(h2 ^ (c + i), 0x5bd1e995) >>> 0;
  }
  return (h1.toString(16).padStart(8, '0') + h2.toString(16).padStart(8, '0')).repeat(4);
}

let traceCounter = 0;
export function newTraceId(seed: string): string {
  traceCounter++;
  return hashString(`${seed}-${traceCounter}`).slice(0, 32);
}

export function provenance(
  agentName: string,
  seed: string,
  runAt: string,
  extra: Partial<AgentProvenance> = {},
): AgentProvenance {
  return {
    agentName,
    agentVersion: '0.9.0',
    model: 'gpt-4.1 (Mock-Provider)',
    modelVersion: '2025-04-14',
    promptHash: 'sha256:' + hashString(`prompt-${agentName}`).slice(0, 24),
    kbSnapshot: 'kb-regulatory-2026-11-01',
    traceId: newTraceId(seed + agentName),
    runAt,
    ...extra,
  };
}

const RULE_PACK: Record<Jurisdiction, string> = {
  EU: 'RP-EU-MDR-2026.10',
  IE: 'RP-IE-HPRA-2026.10',
  GB: 'RP-GB-UKMDR4A-2026.09',
  NI: 'RP-NI-EUMDR-MORE-2026.09',
};

export interface Features {
  death: boolean;
  thrombosis: boolean;
  battery: boolean;
  fracture: boolean;
  loosening: boolean;
  pain: boolean;
  migration: boolean;
  dissection: boolean;
  revision: boolean;
  social: boolean;
  literature: boolean;
  authority: boolean;
  qsTest: boolean;
  patient: boolean;
}

export function extractFeatures(input: Pick<SignalCreate, 'title' | 'narrative' | 'sourceType'>): Features {
  const t = `${input.title} ${input.narrative}`.toLowerCase();
  const has = (...w: string[]) => w.some((x) => t.includes(x));
  return {
    death: has('verstorben', 'tod ', 'tod,', 'tod.', 'todesfall', 'death', 'died') || /\btod\b/.test(t),
    thrombosis: has('thrombos'),
    battery: has('batterie', 'battery') || /\beri\b/.test(t),
    fracture: has('bruch', 'fracture'),
    loosening: has('lockerung'),
    pain: has('schmerz', 'pain'),
    migration: has('migration', 'migrierte'),
    dissection: has('dissektion', 'dissection'),
    revision: has('re-operation', 'revision', 'wechsel', 'notfall-op', 'bypass', 'valve-in-valve'),
    social: input.sourceType === 'SOCIAL_MEDIA',
    literature: input.sourceType === 'LITERATURE',
    authority: input.sourceType === 'AUTHORITY' && !has('weiterleitung', 'leitet'),
    qsTest: input.sourceType === 'QUALITY_TEST',
    patient: input.sourceType === 'PATIENT',
  };
}

const FAMILY_KEYWORDS: [DeviceFamily, string[]][] = [
  ['HEART_VALVE', ['aortavalve', 'herzklappe', 'tavi', 'klappe']],
  ['STENT', ['jelmoran', 'stent']],
  ['ICD', ['dunvoral', 'icd', 'defibrillator']],
  ['HIP', ['gelvaro', 'hüft']],
  ['KNEE', ['lorvinta', 'knie']],
  ['SPINE', ['spinadisc', 'bandscheibe', 'wirbel']],
];

export function detectDevice(input: SignalCreate): DeviceRecord | undefined {
  if (input.device?.udiDi) {
    const d = SEED_DEVICES.find((x) => x.udiDi === input.device?.udiDi);
    if (d) return d;
  }
  const t = `${input.device?.tradeName ?? ''} ${input.title} ${input.narrative}`.toLowerCase();
  for (const d of SEED_DEVICES) if (t.includes(d.tradeName.toLowerCase())) return d;
  for (const [fam, words] of FAMILY_KEYWORDS) {
    if (words.some((w) => t.includes(w))) return SEED_DEVICES.find((d) => d.family === fam);
  }
  return undefined;
}

export function runIntake(input: SignalCreate, device: DeviceRecord | undefined): ExtractedField[] {
  const f: ExtractedField[] = [];
  const conf = input.sourceType === 'SOCIAL_MEDIA' ? 0.35 : input.sourceType === 'PATIENT' ? 0.62 : 0.93;
  f.push({ name: 'tradeName', label: 'Handelsname', value: device?.tradeName ?? null, confidence: device ? conf : 0.2 });
  f.push({ name: 'udiDi', label: 'UDI-DI', value: input.device?.udiDi ?? device?.udiDi ?? null, confidence: input.device?.udiDi ? 0.99 : device ? 0.71 : 0.1 });
  f.push({ name: 'lot', label: 'Lot/Serie', value: input.device?.lot ?? null, confidence: input.device?.lot ? 0.97 : 0.15 });
  f.push({ name: 'eventDate', label: 'Ereignisdatum', value: input.eventDate ?? null, confidence: input.eventDate ? 0.95 : 0.2 });
  f.push({ name: 'outcome', label: 'Outcome', value: input.outcome ?? null, confidence: input.outcome ? 0.88 : 0.3 });
  f.push({ name: 'patientAge', label: 'Patientenalter', value: input.patient?.ageYears ?? null, confidence: input.patient?.ageYears ? 0.96 : 0.1 });
  f.push({ name: 'patientSex', label: 'Geschlecht', value: input.patient?.sex ?? null, confidence: input.patient?.sex ? 0.94 : 0.1 });
  f.push({ name: 'reporter', label: 'Melder', value: input.reporter ?? null, confidence: input.reporter ? 0.9 : 0.2 });
  return f;
}

// Die deutschen Bezeichnungen sind eigene, inoffizielle Übersetzungen; maßgeblich ist der englische
// IMDRF-Begriff aus Release 2026 (IMDRF AET, Annex A/E/F).
const IMDRF: Record<string, ImdrfCode> = {
  A0401: { annex: 'A', code: 'A0401', term: 'Bruch (Break)' },
  A070504: { annex: 'A', code: 'A070504', term: 'Vorzeitige Batterieerschöpfung (Premature Discharge of Battery)' },
  A010101: { annex: 'A', code: 'A010101', term: 'Material-/Blutkompatibilität: Thrombose am Produkt' },
  A010402: { annex: 'A', code: 'A010402', term: 'Migration / Positionsverlust des Produkts' },
  A0412: { annex: 'A', code: 'A0412', term: 'Ballonruptur bei Freisetzung' },
  A0103: { annex: 'A', code: 'A0103', term: 'Lockerung (Loosening of Implant not Related to Bone-Ingrowth)' },
  A26: { annex: 'A', code: 'A26', term: 'Unzureichende Information zum Produktproblem' },
  E0514: { annex: 'E', code: 'E0514', term: 'Thrombose (Thrombosis/Thrombus)' },
  E0717: { annex: 'E', code: 'E0717', term: 'Dyspnoe' },
  E2330: { annex: 'E', code: 'E2330', term: 'Schmerz' },
  E061202: { annex: 'E', code: 'E061202', term: 'Myokardinfarkt' },
  E0515: { annex: 'E', code: 'E0515', term: 'Gefäßdissektion' },
  F02: { annex: 'F', code: 'F02', term: 'Tod' },
  F1905: { annex: 'F', code: 'F1905', term: 'Re-Operation / Revision' },
  F23: { annex: 'F', code: 'F23', term: 'Ungeplanter Eingriff zur Schadensverhütung' },
  F26: { annex: 'F', code: 'F26', term: 'Kein Gesundheitsschaden' },
  F24: { annex: 'F', code: 'F24', term: 'Unzureichende Information' },
};

export interface MedicalCtx {
  clusterSize: number;
  seed: string;
  runAt: string;
  jurisdiction: Jurisdiction;
}

export function runMedical(input: SignalCreate, device: DeviceRecord | undefined, ctx: MedicalCtx): MedicalAssessment {
  const f = extractFeatures(input);
  let harmSeverity: HarmSeverity = 'UNKNOWN';
  let causality: Causality = 'POSSIBLE';
  let codes: ImdrfCode[] = [];
  const missing: string[] = [];
  let summary = '';
  let rationale = '';

  if (f.social) {
    harmSeverity = 'UNKNOWN';
    causality = 'NOT_RELATED';
    codes = [IMDRF.A26, IMDRF.F24];
    missing.push('Produkt/UDI', 'Lot', 'Patient/Ereignisdatum', 'Verifizierbare Quelle');
    summary = 'Unverifiziertes Gerücht ohne Produkt-, Patienten- oder Ereignisbezug. Kein meldefähiges Vorkommnis erkennbar.';
    rationale = 'Kein konkretes Ereignis, kein identifizierbares Produkt – Kausalität nicht bewertbar (MDCG 2023-3: Mindestangaben fehlen).';
  } else if (f.authority) {
    harmSeverity = 'NONE';
    causality = 'NOT_RELATED';
    codes = [IMDRF.A0401, IMDRF.F26];
    summary = 'Behörden-Notice zu Wettbewerberprodukt; kein eigenes Vorkommnis, aber relevanter Kontext für Korrelation (Material/Lieferant).';
    rationale = 'Kein eigenes Produkt betroffen; Prüfung gemeinsamer Lieferkette empfohlen.';
  } else if (f.literature) {
    harmSeverity = 'NON_SERIOUS';
    causality = 'POSSIBLE';
    codes = [IMDRF.A0103, IMDRF.F1905];
    summary = 'Literatur zeigt erhöhte Revisionsrate einer Bauform auf Populationsebene; keine individuelle Fallmeldung.';
    rationale = 'Populationsbezogene Evidenz; Eingang in Trendanalyse/PSUR (Art. 86, 88).';
  } else if (f.qsTest) {
    harmSeverity = 'NONE';
    causality = 'POSSIBLE';
    codes = [IMDRF.A0401, IMDRF.F26];
    summary = 'Labortest zeigt Ermüdungsbruch unterhalb der Spezifikation. Kein Patientenschaden, aber potenzieller systematischer Fehler (Lot).';
    rationale = 'Produktfehler nachgewiesen; Feldkorrelation für Lot prüfen, ggf. FSCA.';
  } else if (f.death) {
    harmSeverity = 'DEATH';
    causality = 'PROBABLE';
    codes = [IMDRF.A010101, IMDRF.E0514, IMDRF.E061202, IMDRF.F02];
    summary = 'Tod nach akuter Stent-Thrombose kurz nach Implantation. Zeitlicher Zusammenhang plausibel, Compliance laut Angaben gegeben.';
    rationale = 'Zeitlicher Zusammenhang (9 Tage) und bekannter Schadensmechanismus; alternative Ursachen nicht ausgeschlossen (kein Explant).';
    missing.push('Explant-/Autopsiebefund', 'Angiographie-Bilder', 'Medikationsnachweis DAPT');
  } else if (f.battery) {
    harmSeverity = 'INTERVENTION_REQUIRED';
    causality = 'CAUSAL_RELATIONSHIP';
    codes = [IMDRF.A070504, IMDRF.F23];
    summary = `Vorzeitige Batterieerschöpfung des ICD mit ungeplantem Aggregatwechsel${ctx.clusterSize > 1 ? ` – ${ctx.clusterSize} Ereignisse im gleichen Lot` : ''}.`;
    rationale = 'Produktmangel direkt ursächlich für den Eingriff; Therapieausfall bei Hochrisikopatienten möglich.';
    missing.push('Auslesedaten (Batteriespannung, Ladezeiten)', 'Rücksendung Aggregat');
  } else if (f.fracture) {
    harmSeverity = 'SERIOUS_DETERIORATION';
    causality = 'CAUSAL_RELATIONSHIP';
    codes = [IMDRF.A0401, IMDRF.F1905];
    summary = 'Schaftbruch ohne Trauma mit Revision. Korrelation zu QS-Befund (Ermüdungsbruch gleiches Lot) wahrscheinlich.';
    rationale = 'Produktversagen ohne äußere Ursache; Laborbefund stützt Kausalität.';
    missing.push('Explantanalyse', 'Röntgenbilder');
  } else if (f.thrombosis) {
    harmSeverity = 'SERIOUS_DETERIORATION';
    causality = 'PROBABLE';
    codes = [IMDRF.A010101, IMDRF.E0514, IMDRF.E0717, IMDRF.F1905];
    summary = 'Klappenthrombose 6 Monate nach TAVI mit Re-Operation – schwerwiegende Verschlechterung des Gesundheitszustands.';
    rationale = 'Bekanntes Risiko laut Risikomanagementakte (RMF-AV H-12); Häufigkeit gegen Baseline prüfen.';
    missing.push('Antikoagulationsschema', 'Explantbefund');
  } else if (f.dissection || f.migration) {
    const spine = device?.family === 'SPINE';
    harmSeverity = spine ? 'UNKNOWN' : f.dissection ? 'SERIOUS_DETERIORATION' : 'INTERVENTION_REQUIRED';
    causality = spine ? 'POSSIBLE' : 'PROBABLE';
    codes = f.dissection ? [IMDRF.A0412, IMDRF.E0515, IMDRF.F23] : [IMDRF.A010402, spine ? IMDRF.F24 : IMDRF.F23];
    summary = spine
      ? 'Implantatmigration im Kontroll-CT; klinische Folgen unklar.'
      : f.dissection
        ? 'Ballonruptur mit Koronardissektion und Notfall-Bypass.'
        : 'Klappenmigration während Prozedur mit Valve-in-Valve-Intervention.';
    rationale = spine
      ? 'Fehlende Angaben schließen Kausalität nicht aus (Rechtliche Bewertung A10) – konservativ als schwerwiegend vorschlagen.'
      : 'Unmittelbarer Zusammenhang mit Produktanwendung.';
    if (spine) missing.push('Neurologischer Status', 'Geplante Therapie / Revision', 'Implantationsdatum');
  } else if (f.loosening || f.pain || f.patient) {
    harmSeverity = 'NON_SERIOUS';
    causality = 'POSSIBLE';
    codes = f.loosening ? [IMDRF.A0103, IMDRF.F26] : [IMDRF.A26, IMDRF.E2330];
    summary = f.loosening
      ? 'Radiologische Lockerungssäume ohne klinische Symptomatik – nicht schwerwiegend, aber Häufung.'
      : 'Unspezifische, leichte Schmerzen ohne Behandlung – nicht schwerwiegend.';
    rationale = 'Kein schwerwiegender Verlauf; Trend-Input (Art. 88).';
    if (f.pain) missing.push('Ärztliche Diagnose', 'Bildgebung');
  } else {
    summary = 'Ereignis ohne eindeutige Klassifikation – manuelle Bewertung erforderlich.';
    rationale = 'Regelwerk ohne Treffer.';
    codes = [IMDRF.A26, IMDRF.F24];
    missing.push('Ereignisbeschreibung', 'Produktangaben');
  }

  const harm = !['NONE', 'UNKNOWN'].includes(harmSeverity);
  const confidence = f.social ? 0.41 : missing.length > 2 ? 0.66 : 0.87;
  const full = buildRationale({
    input,
    device,
    f,
    harmSeverity,
    causality,
    causalityRationale: rationale,
    codes,
    missing,
    summary,
    confidence,
    clusterSize: ctx.clusterSize,
  });
  return {
    ...full,
    harm,
    harmSeverity,
    summary,
    imdrfCodes: codes,
    causality,
    causalityRationale: rationale,
    missingInformation: missing,
    confidence,
    provenance: provenance('medical-assessment', ctx.seed, ctx.runAt, {
      citations: [
        { source: 'EU MDR 2017/745', reference: 'Art. 2 Nr. 65 (schwerwiegendes Vorkommnis), Art. 87' },
        { source: 'MDCG 2023-3 rev.2', reference: 'Q7–Q12 Kausalitätskategorien' },
        device
          ? { source: `IFU ${device.tradeName}`, reference: 'Abschnitt 7 Warnhinweise / Nebenwirkungen', excerpt: 'Bekannte Risiken inkl. Häufigkeitsangaben' }
          : { source: 'IMDRF AET', reference: 'Annex A/E/F Terminologie (Pilotauszug)' },
      ],
    }),
  };
}

const HISTORICAL: Record<DeviceFamily, CorrelationItem[]> = {
  HEART_VALVE: [
    { kind: 'SIMILAR_CASE', refId: 'HIST-2025-0412', title: 'Subklinische Klappenthrombose (HALT) 4 Mon. post-TAVI', date: '2025-08-12', similarity: 0.86, summary: 'AortaValve TX 23 mm, unter OAK rückläufig' },
    { kind: 'SIMILAR_CASE', refId: 'HIST-2024-1130', title: 'Klappenthrombose mit Gradientenanstieg', date: '2024-12-03', similarity: 0.81 },
    { kind: 'LITERATURE', refId: 'LIT-0091', title: 'Leaflet thrombosis after TAVR – meta-analysis (fiktiv)', date: '2025-03-01', source: 'Foundry IQ · Produktwissen', summary: 'Inzidenz klinischer Klappenthrombose 0,5–1,2 %' },
  ],
  STENT: [
    { kind: 'SIMILAR_CASE', refId: 'HIST-2025-0217', title: 'Subakute Stent-Thrombose Tag 6, nicht tödlich', date: '2025-04-17', similarity: 0.79 },
    { kind: 'AUTHORITY_NOTICE', refId: 'FSN-BfArM-2026-118', title: 'BfArM: FSN Wettbewerber-DES Polymerablösung (fiktiv)', date: '2026-06-20', source: 'BfArM', summary: 'Kein gleiches Polymer' },
  ],
  ICD: [
    { kind: 'SIMILAR_CASE', refId: 'HIST-2023-0904', title: 'Batterie-Frühentladung Vorgängermodell, Einzelfall', date: '2023-09-04', similarity: 0.74 },
    { kind: 'AUTHORITY_NOTICE', refId: 'FSN-MHRA-2025-077', title: 'MHRA: Lithium-Batteriezellen Lieferant X – Frühentladung (fiktiv)', date: '2025-11-02', source: 'MHRA', summary: 'Gleicher Zellenlieferant möglich' },
  ],
  HIP: [
    { kind: 'SIMILAR_CASE', refId: 'HIST-2025-0730', title: 'Schaftbruch Gelvaro Pro nach Sturz (trauma-assoziiert)', date: '2025-07-30', similarity: 0.68 },
    { kind: 'AUTHORITY_NOTICE', refId: 'FSN-MHRA-2026-201', title: 'MHRA FSN: CoCrMo-Hüftschaft Ermüdungsbrüche (Wettbewerber, fiktiv)', date: '2026-11-01', source: 'MHRA', summary: 'Wärmebehandlung beim gemeinsamen Lieferanten' },
  ],
  KNEE: [
    { kind: 'SIMILAR_CASE', refId: 'HIST-2026-0115', title: 'Aseptische Lockerung Lorvinta PS 3 J. post-OP', date: '2026-01-15', similarity: 0.72 },
    { kind: 'LITERATURE', refId: 'LIT-0112', title: 'Registerdaten PS-Design Revision (fiktiv)', date: '2026-09-01', source: 'Foundry IQ · Literatur' },
  ],
  SPINE: [{ kind: 'SIMILAR_CASE', refId: 'HIST-2024-0602', title: 'Migration Bandscheibenprothese 2 mm, konservativ', date: '2024-06-02', similarity: 0.7 }],
};

export interface CorrelationCtx {
  seed: string;
  runAt: string;
  related: { caseId: string; reference: string; title: string; lot?: string; date: string; sameLot: boolean }[];
  lot?: string;
  sourceType?: string;
}

export function runCorrelation(device: DeviceRecord | undefined, ctx: CorrelationCtx): CorrelationResult {
  const items: CorrelationItem[] = [];
  for (const r of ctx.related) {
    items.push({
      kind: r.sameLot ? 'SAME_LOT' : 'SIMILAR_CASE',
      refId: r.reference,
      title: r.title,
      date: r.date,
      similarity: r.sameLot ? 0.95 : 0.77,
      summary: r.sameLot ? `Gleiches Lot ${r.lot}` : 'Gleiche Produktfamilie, offener Fall',
    });
  }
  if (device) items.push(...HISTORICAL[device.family]);
  const sameLot = ctx.related.filter((r) => r.sameLot).length;
  return {
    summary: device
      ? `${items.length} Korrelationen gefunden${sameLot ? `, davon ${sameLot} mit gleichem Lot` : ''}. Historische Vergleichsfälle aus Vektorindex „historische Signale".`
      : 'Kein Produktbezug – Korrelation nur eingeschränkt möglich.',
    items,
    technicalCorrelation: device ? mockTechnicalCorrelation(ctx.lot, ctx.sourceType) : null,
    provenance: provenance('correlation-signal-detection', ctx.seed, ctx.runAt, {
      citations: [
        { source: 'AI Search', reference: 'Index hist-signals (Hybrid/Vector)' },
        { source: 'Fabric Data Agent', reference: 'Ontology: Device → Lot → Signal' },
      ],
    }),
  };
}

const FAMILY_RISK: Record<DeviceFamily, { indicator: string; exposure: number; baseline: number; current: number }> = {
  HEART_VALVE: { indicator: 'Klappenthrombose je 1.000 Implantate/Quartal', exposure: 4200, baseline: 0.48, current: 3 },
  STENT: { indicator: 'Stent-Thrombose je 1.000 Implantate/Quartal', exposure: 18500, baseline: 0.32, current: 7 },
  ICD: { indicator: 'Batterie-Frühentladung je 1.000 Implantate/Quartal', exposure: 2600, baseline: 0.15, current: 0 },
  HIP: { indicator: 'Schaftbruch/Lockerung je 1.000 Implantate/Quartal', exposure: 9800, baseline: 0.71, current: 9 },
  KNEE: { indicator: 'Revision je 1.000 Implantate/Quartal', exposure: 7600, baseline: 1.2, current: 10 },
  SPINE: { indicator: 'Migration je 1.000 Implantate/Quartal', exposure: 1300, baseline: 0.77, current: 0 },
};

function poissonSf(k: number, lambda: number): number {
  // P(X >= k)
  if (k <= 0) return 1;
  let term = Math.exp(-lambda);
  let cdf = term;
  for (let i = 1; i < k; i++) {
    term *= lambda / i;
    cdf += term;
  }
  return Math.max(0, Math.min(1, 1 - cdf));
}

function garwood(k: number): [number, number] {
  // Byar-Approximation des exakten Poisson-KI (95 %)
  const z = 1.96;
  const lo = k === 0 ? 0 : k * Math.pow(1 - 1 / (9 * k) - z / (3 * Math.sqrt(k)), 3);
  const k1 = k + 1;
  const hi = k1 * Math.pow(1 - 1 / (9 * k1) + z / (3 * Math.sqrt(k1)), 3);
  return [lo, hi];
}

const QUARTERS = ['Q4/24', 'Q1/25', 'Q2/25', 'Q3/25', 'Q4/25', 'Q1/26', 'Q2/26', 'Q3/26', 'Q4/26'];

export function runRisk(device: DeviceRecord | undefined, ctx: { clusterSize: number; seed: string; runAt: string; trend: boolean }): RiskAssessment | null {
  if (!device) return null;
  const p = FAMILY_RISK[device.family];
  const count = p.current + Math.max(1, ctx.clusterSize) + (ctx.trend ? 0 : 0);
  const rate = (count / p.exposure) * 1000;
  const expected = (p.baseline * p.exposure) / 1000;
  const pValue = poissonSf(count, expected);
  const [lo, hi] = garwood(count);
  const threshold = +(p.baseline * 2).toFixed(3);
  const r = (n: number, d = 3) => +n.toFixed(d);
  const series = QUARTERS.map((q, i) => {
    const jitter = ((i * 37 + device.family.length * 11) % 9) / 30 - 0.15;
    const isCurrent = i === QUARTERS.length - 1;
    return { period: q, rate: r(isCurrent ? rate : Math.max(0, p.baseline * (1 + jitter))), baseline: p.baseline, threshold };
  });
  return {
    indicator: p.indicator,
    method: 'POISSON_EXACT',
    observedCount: count,
    exposure: p.exposure,
    rate: r(rate),
    baselineRate: p.baseline,
    rateRatio: r(rate / p.baseline, 2),
    pValue: +pValue.toPrecision(3),
    ciLow: r((lo / p.exposure) * 1000),
    ciHigh: r((hi / p.exposure) * 1000),
    threshold,
    thresholdExceeded: rate > threshold || pValue < 0.01,
    pmsPlanVersion: 'PMS-PLAN-2026.2',
    series,
    provenance: provenance('risk-criticality', ctx.seed, ctx.runAt, {
      model: 'deterministisch (Python stats, Mock)',
      modelVersion: 'scipy-1.14 / pms-stats 0.9',
      citations: [{ source: 'PMS-Plan 2026.2', reference: 'Indikatoren & Schwellen, Baseline 8 Quartale' }],
    }),
  };
}

export function runCriticality(
  input: SignalCreate,
  med: MedicalAssessment,
  risk: RiskAssessment | null,
  ctx: { clusterSize: number; seed: string; runAt: string; jurisdiction: Jurisdiction },
): CriticalityProposal {
  const f = extractFeatures(input);
  const sev = med.harmSeverity;
  let category: CriticalityProposal['category'];
  let rationale: string;
  const spht = f.battery && ctx.clusterSize >= 3;
  if (spht) {
    category = 'SPHT';
    rationale = `Häufung (${ctx.clusterSize}) gleichartiger Ereignisse im selben Lot mit möglichem Therapieausfall bei Hochrisikopatienten → mögliche schwerwiegende Gefahr für die öffentliche Gesundheit (Art. 2 Nr. 66, Art. 87(4)).`;
  } else if (sev === 'DEATH') {
    category = 'DEATH_OR_SERIOUS_DETERIORATION';
    rationale = 'Tod mit möglichem Produktzusammenhang → Meldung spätestens 10 Tage nach Kenntnis (Art. 87(5)).';
  } else if (sev === 'SERIOUS_DETERIORATION' || sev === 'INTERVENTION_REQUIRED' || (sev === 'UNKNOWN' && !f.social && med.missingInformation.length > 0)) {
    category = 'SERIOUS_INCIDENT';
    rationale =
      sev === 'UNKNOWN'
        ? 'Angaben unvollständig; fehlende Informationen schließen Schwere nicht aus → konservativ 15 Tage (Art. 87(3)).'
        : 'Schwerwiegende Verschlechterung / Eingriff erforderlich → schwerwiegendes Vorkommnis, 15 Tage (Art. 87(3)).';
  } else if (sev === 'NON_SERIOUS') {
    category = 'NON_SERIOUS';
    rationale = 'Nicht schwerwiegend – keine Einzelmeldung, aber Erfassung für Trendmeldung (Art. 88).';
  } else {
    category = 'NOT_AN_INCIDENT';
    rationale = f.qsTest
      ? 'Kein Patientenereignis; Laborbefund als Korrelations-Input und ggf. FSCA-Prüfung.'
      : 'Kein meldefähiges Vorkommnis erkennbar.';
  }
  const deadlineDays = category === 'SPHT' ? 2 : category === 'DEATH_OR_SERIOUS_DETERIORATION' ? 10 : category === 'SERIOUS_INCIDENT' ? 15 : null;
  return {
    serious: deadlineDays !== null,
    spht,
    category,
    deadlineDays,
    trendRelevant: category === 'NON_SERIOUS' || !!risk?.thresholdExceeded || f.literature,
    fscaRecommended: spht || (f.fracture && !!input.device?.lot),
    rationale,
    ruleset: RULE_PACK[ctx.jurisdiction],
    provenance: provenance('risk-criticality', ctx.seed + 'crit', ctx.runAt, {
      rulesetVersion: RULE_PACK[ctx.jurisdiction],
      citations: [
        { source: 'EU MDR 2017/745', reference: 'Art. 87(3)–(5) Meldefristen 2/10/15 Tage' },
        { source: 'MDCG 2023-3 rev.2', reference: 'Q15 awareness date = Tag 0' },
        ...(ctx.jurisdiction === 'GB' ? [{ source: 'UK MDR 2002 Part 4A', reference: 'Reg. 44ZM (Vigilance)' }] : []),
      ],
    }),
  };
}
