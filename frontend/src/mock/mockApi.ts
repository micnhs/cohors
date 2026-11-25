/**
 * In-Memory-Mock des PMS-Backends und des EUDAMED-Gateways/Simulators (VITE_USE_MOCK=true).
 * Bildet die Zustandsmaschine aus Konzept 4.1, Rollenprüfungen, Vier-Augen-Prinzip,
 * Fristberechnung (Art. 87) und eine Hash-Chain-Emulation des Ledgers nach.
 */
import { ApiError, type PmsApi } from '../api/client';
import type {
  ActorRecord,
  AddCaseDocumentMeta,
  AddCaseDocumentResponse,
  AiRunResult,
  AiRunVersion,
  PipelineError,
  PipelineRun,
  PipelineStep,
  RerunAiOptions,
  RerunExtractionOptions,
  SignalProcessingError,
  Alert,
  AuditEvent,
  BlobDownload,
  CaseDetail,
  CaseField,
  CaseFieldsUpdateRequest,
  CaseFieldsUpdateResponse,
  CaseFilters,
  CaseLink,
  CaseLinkCreate,
  CaseStatus,
  CaseSummary,
  CertificateRecord,
  Channel,
  CriticalityCategory,
  DashboardKpis,
  Deadline,
  DeadlineType,
  DeviceRecord,
  FailsafeReason,
  FieldChange,
  Jurisdiction,
  KnowledgeItem,
  LinkTargetType,
  LotRecord,
  Me,
  MedicalReviewChanges,
  MedicalReviewRequest,
  PeriodicReport,
  PeriodicReportRequest,
  PeriodicReportType,
  ProcessStep,
  RaReviewRequest,
  RegulatoryReport,
  ReportSection,
  ReportType,
  Role,
  SearchHit,
  SearchKind,
  SearchParams,
  SearchResult,
  Signal,
  SignalCreate,
  SignalSource,
  SignalUploadMeta,
  SimFaults,
  SimMessage,
  Submission,
  DeadlineImpact,
} from '../api/types';
import type {
  ApproveReportRequest,
  AwarenessClarificationRequest,
  BlockedRelaxationSource,
  CaseAwareness,
  DeadlineImpactItem,
  DeadlineRef,
  RuleDeadlineType,
  FollowUpReportCreate,
  FollowUpBlock,
  InformationStatus,
  MissingInformationItem,
  RelaxationSource,
  ReportCompleteness,
  ReportMissingField,
} from '../api/eval2Types';
import { DEMO_USERS, getCurrentDemoUser, demoUserName } from '../auth/demoUsers';
import { SEED_ACTORS, SEED_CERTIFICATES, SEED_DEVICES, MANUFACTURER_SRN } from './masterData';
import {
  detectDevice,
  extractFeatures,
  hashString,
  provenance,
  runCorrelation,
  runCriticality,
  runIntake,
  runMedical,
  runRisk,
} from './mockAgents';
import { SAMPLE_SIGNALS } from './sampleSignals';
import { aiValueOf, deadlineDaysFor, diffChanges } from '../review';
import { makePdfBlob } from './mockPdf';

// ---------------------------------------------------------------- Infrastruktur
let mockDelayMs = 180;
export function setMockDelay(ms: number) {
  mockDelayMs = ms;
}
/** Test-/Demo-Helfer: Simulator-Fehler ohne Rollenprüfung setzen. */
export function setMockSimFaults(p: Partial<SimFaults>) {
  state.simFaults = { ...state.simFaults, ...p };
}

let clockOverride: number | null = null;
const now = () => clockOverride ?? Date.now();
const iso = (t: number = now()) => new Date(t).toISOString();
const DAY = 86_400_000;

function clone<T>(v: T): T {
  return v === undefined ? v : (JSON.parse(JSON.stringify(v)) as T);
}

async function respond<T>(fn: () => T): Promise<T> {
  if (mockDelayMs > 0) await new Promise((r) => setTimeout(r, mockDelayMs));
  return clone(fn());
}

function uuid(seed: string): string {
  const h = hashString(seed + Math.random());
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-a${h.slice(17, 20)}-${h.slice(20, 32)}`;
}

let seedUser: string | null = null;
function currentUserForMock(): Me {
  if (seedUser) return DEMO_USERS.find((u) => u.id === seedUser)!;
  return getCurrentDemoUser();
}

function requireRole(...roles: Role[]): Me {
  const me = currentUserForMock();
  if (!roles.some((r) => me.roles.includes(r))) {
    throw new ApiError(403, `Rolle ${roles.join(' oder ')} erforderlich (aktueller Benutzer: ${me.displayName}).`);
  }
  return me;
}

// ---------------------------------------------------------------- Zustand
interface InternalCase extends CaseDetail {
  _input: SignalCreate;
  _clusterKey?: string;
  _firstDecisionAt?: string;
  /** Metadaten manueller Feldkorrekturen (PATCH /fields) */
  _fieldMeta?: Record<string, { by: string; at: string; justification: string }>;
  /** §9 Paket K: aktuelle Laufversion, Schritt-Overrides, Lauf-Historie, Hinweise */
  _runVersion?: number;
  _runOverrides?: Partial<Record<PipelineStep, Partial<PipelineRun>>>;
  _history?: AiRunVersion[];
  _resetWarning?: string | null;
  _extractionHint?: string | null;
  /** Eval2 R1: Zielfrist (Tage) der vorgeschlagenen Lockerung, angewendet erst nach RA-Bestätigung */
  _pendingDays?: number | null;
}

interface State {
  signals: Signal[];
  cases: InternalCase[];
  audit: AuditEvent[];
  extraDeadlines: Deadline[];
  periodic: PeriodicReport[];
  actors: ActorRecord[];
  devices: DeviceRecord[];
  certificates: CertificateRecord[];
  simMessages: SimMessage[];
  simFaults: SimFaults;
  counters: { signal: number; case: number; report: number; sub: number; ref: number; periodic: number };
}

let state: State;
/** Originaldateien hochgeladener/gesäter Signale (Blob, nicht JSON-klonbar → außerhalb des Zustands). */
let docBlobs = new Map<string, Blob>();

function freshState(): State {
  return {
    signals: [],
    cases: [],
    audit: [],
    extraDeadlines: [],
    periodic: [],
    actors: clone(SEED_ACTORS),
    devices: clone(SEED_DEVICES),
    certificates: clone(SEED_CERTIFICATES),
    simMessages: [],
    simFaults: { latencyMs: 1500, reject: false, timeout: false, tokenExpired: false, deviceNotRegistered: false },
    counters: { signal: 0, case: 100, report: 0, sub: 0, ref: 122, periodic: 0 },
  };
}

// ---------------------------------------------------------------- Audit / Ledger
function canonical(ev: Omit<AuditEvent, 'id' | 'payloadHash' | 'prevHash'>): string {
  const rec = ev as unknown as Record<string, unknown>;
  const keys = Object.keys(rec)
    .filter((k) => !['id', 'payloadHash', 'prevHash'].includes(k) && rec[k] !== undefined)
    .sort();
  return JSON.stringify(keys.map((k) => [k, rec[k]]));
}

function audit(e: Omit<AuditEvent, 'id' | 'seq' | 'timestamp' | 'payloadHash' | 'prevHash'>) {
  const prev = state.audit[state.audit.length - 1];
  const seq = (prev?.seq ?? 0) + 1;
  const prevHash = prev?.payloadHash ?? '0'.repeat(64);
  const base = clone({ ...e, seq, timestamp: iso() });
  const ev: AuditEvent = {
    ...base,
    id: `AE-${seq.toString().padStart(6, '0')}`,
    prevHash,
    payloadHash: hashString(prevHash + canonical(base)),
  };
  state.audit.push(ev);
  return ev;
}

function verifyChain(): { ok: boolean; brokenAt?: number } {
  let prevHash = '0'.repeat(64);
  for (const ev of state.audit) {
    if (ev.prevHash !== prevHash || ev.payloadHash !== hashString(prevHash + canonical(ev))) return { ok: false, brokenAt: ev.seq };
    prevHash = ev.payloadHash;
  }
  return { ok: true };
}

// ---------------------------------------------------------------- Fristen
function decorateDeadline(d: Deadline): Deadline {
  const start = new Date(d.startDate).getTime();
  const due = new Date(d.dueDate).getTime();
  const pct = Math.max(0, Math.round(((now() - start) / Math.max(1, due - start)) * 100));
  let status = d.status;
  if (status === 'OPEN' && now() > due) status = 'BREACHED';
  const escalationLevel: Deadline['escalationLevel'] =
    status !== 'OPEN' && status !== 'BREACHED' ? 0 : pct >= 90 ? 3 : pct >= 75 ? 2 : pct >= 50 ? 1 : 0;
  return { ...d, status, consumedPct: pct, escalationLevel };
}

function currentVigilanceDays(c: InternalCase): number | null {
  const d = c.deadlines.find((x) => x.type === 'VIGILANCE_REPORT' && x.status === 'OPEN');
  return d ? Math.round((new Date(d.dueDate).getTime() - new Date(d.startDate).getTime()) / DAY) : null;
}

/** Rule-Fristschlüssel (Vertrag §12.6) zur Meldefrist in Tagen */
function ruleDeadlineFor(days: number | null | undefined): RuleDeadlineType {
  return days === 2 ? 'SPHT' : days === 10 ? 'DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION' : 'OTHER_SERIOUS_INCIDENT';
}

function deadlineRefs(c: InternalCase, days: number | null | undefined): DeadlineRef[] {
  if (!days) return [];
  return [{ deadlineType: ruleDeadlineFor(days), jurisdiction: c.jurisdiction, days, dueDate: iso(new Date(c.awarenessDate).getTime() + days * DAY) }];
}

function isRelaxation(c: InternalCase, days: number | null | undefined): boolean {
  const cur = currentVigilanceDays(c);
  return cur !== null && (!days || days > cur);
}

/**
 * Eval2 R1: Automatische Pfade (KI-Lauf, Fail-safe, System) lockern eine offene Meldefrist nie; die verhinderte
 * Lockerung wird protokolliert. Nur `force` (RA-Bestätigung bzw. menschliche Verschärfung) ändert frei.
 */
function setVigilanceDeadline(c: InternalCase, days: number | null | undefined, opts: { force?: boolean; source?: BlockedRelaxationSource } = {}) {
  if (!opts.force && isRelaxation(c, days)) {
    const cur = currentVigilanceDays(c);
    c.deadlineProtection = {
      ...(c.deadlineProtection ?? { protectiveDeadlineApplied: false }),
      blockedRelaxations: [
        ...(c.deadlineProtection?.blockedRelaxations ?? []),
        { at: iso(), source: opts.source ?? 'AI_RUN', before: deadlineRefs(c, cur), after: deadlineRefs(c, days) },
      ],
    };
    audit({
      eventType: 'DEADLINE_RELAXATION_BLOCKED',
      actor: 'deadline-watch',
      actorType: 'AGENT',
      objectType: 'Case',
      objectId: c.id,
      summary: `Automatische Fristlockerung verhindert (${opts.source ?? 'AI_RUN'}): ${cur} → ${days ?? 'keine'} Tage`,
    });
    return;
  }
  const existing = c.deadlines.find((d) => d.type === 'VIGILANCE_REPORT' && d.status === 'OPEN');
  if (!days) {
    if (existing) c.deadlines = c.deadlines.filter((d) => d !== existing);
    return;
  }
  const start = new Date(c.awarenessDate).getTime();
  const due = iso(start + days * DAY);
  if (existing) {
    existing.dueDate = due;
    existing.deadlineType = ruleDeadlineFor(days);
    existing.days = days;
    existing.label = `Meldefrist ${days} Tage (Art. 87)`;
  } else {
    c.deadlines.push({
      id: `DL-${c.reference}-VIG`,
      caseId: c.id,
      caseReference: c.reference,
      type: 'VIGILANCE_REPORT',
      deadlineType: ruleDeadlineFor(days),
      days,
      label: `Meldefrist ${days} Tage (Art. 87)`,
      startDate: c.awarenessDate,
      dueDate: due,
      status: 'OPEN',
      escalationLevel: 0,
    });
  }
  audit({
    eventType: 'DEADLINE_SET',
    actor: 'deadline-watch',
    actorType: 'AGENT',
    objectType: 'Deadline',
    objectId: `DL-${c.reference}-VIG`,
    summary: `Frist ${days} Tage ab Kenntnisdatum ${c.awarenessDate.slice(0, 10)} festgeschrieben`,
  });
}

function closeDeadlines(c: InternalCase, types: DeadlineType[] = ['VIGILANCE_REPORT']) {
  for (const d of c.deadlines) if (types.includes(d.type) && d.status === 'OPEN') d.status = 'MET';
}

function nextDeadline(c: InternalCase): Deadline | null {
  const open = c.deadlines.map(decorateDeadline).filter((d) => d.status === 'OPEN' || d.status === 'BREACHED');
  open.sort((a, b) => a.dueDate.localeCompare(b.dueDate));
  return open[0] ?? null;
}

// ---------------------------------------------------------------- Status
function setStatus(c: InternalCase, to: CaseStatus, actor: string, actorType: AuditEvent['actorType'] = 'HUMAN') {
  const from = c.status;
  c.status = to;
  c.updatedAt = iso();
  audit({
    eventType: 'STATUS_CHANGED',
    actor,
    actorType,
    objectType: 'Case',
    objectId: c.id,
    summary: `${from} → ${to}`,
    payload: { from, to },
  });
}

// ---------------------------------------------------------------- Intake-Pipeline
/** dissent.primary/verifier enthalten Rule-Namen (§12.6); Abbildung wie backend/app/schemas.py RULE_TO_UI */
const RULE_TO_UI: Record<string, CriticalityCategory> = {
  SPHT: 'SPHT',
  DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION: 'DEATH_OR_SERIOUS_DETERIORATION',
  OTHER_SERIOUS_INCIDENT: 'SERIOUS_INCIDENT',
  NON_SERIOUS_INCIDENT: 'NON_SERIOUS',
  EXPECTED_SIDE_EFFECT: 'NON_SERIOUS',
  TREND: 'NON_SERIOUS',
  INSUFFICIENT_INFORMATION: 'NON_SERIOUS',
  NOT_DEVICE_RELATED: 'NOT_AN_INCIDENT',
  NO_INDIVIDUAL_INCIDENT: 'NOT_AN_INCIDENT',
};
function uiCategory(v: unknown): CriticalityCategory | undefined {
  if (typeof v !== 'string' || !v) return undefined;
  return RULE_TO_UI[v] ?? (v as CriticalityCategory);
}

function effectiveCriticality(c: InternalCase): { category: CriticalityCategory | null; serious: boolean; deadlineDays: number | null } {
  const o = c.humanOverrides ?? {};
  const p = c.criticalityProposal;
  return {
    category: o.category ?? p?.category ?? null,
    serious: o.serious ?? p?.serious ?? false,
    deadlineDays: o.deadlineDays !== undefined ? o.deadlineDays : (p?.deadlineDays ?? null),
  };
}

function relatedFor(device: DeviceRecord | undefined, lot: string | undefined, excludeId?: string) {
  if (!device) return [];
  return state.cases
    .filter((c) => c.id !== excludeId && c.deviceFamily === device.family)
    .slice(-5)
    .map((c) => ({
      caseId: c.id,
      reference: c.reference,
      title: c.title,
      lot: c.lot,
      date: c.awarenessDate,
      sameLot: !!lot && c.lot === lot,
    }));
}

function assess(c: InternalCase, input: SignalCreate, device: DeviceRecord | undefined, clusterSize: number) {
  const seed = c.id + clusterSize;
  const runAt = iso();
  const f = extractFeatures(input);
  c.medicalAssessment = runMedical(input, device, { clusterSize, seed, runAt, jurisdiction: c.jurisdiction });
  c.rationale = c.medicalAssessment.rationale ?? null;
  c.rationaleSections = c.medicalAssessment.rationaleSections ?? null;
  audit({
    eventType: 'AGENT_RUN',
    actor: 'medical-assessment',
    actorType: 'AGENT',
    objectType: 'AgentAssessment',
    objectId: c.id,
    summary: `Medizinische Bewertung: ${c.medicalAssessment.harmSeverity}, Kausalität ${c.medicalAssessment.causality}`,
    payload: { provenance: c.medicalAssessment.provenance, rationaleHash: hashString(c.rationale ?? '').slice(0, 64) },
  });
  c.correlations = runCorrelation(device, { seed, runAt, related: relatedFor(device, c.lot, c.id), lot: c.lot ?? undefined, sourceType: input.sourceType });
  audit({
    eventType: 'AGENT_RUN',
    actor: 'correlation-signal-detection',
    actorType: 'AGENT',
    objectType: 'AgentAssessment',
    objectId: c.id,
    summary: c.correlations.summary,
    payload: { provenance: c.correlations.provenance },
  });
  c.risk = runRisk(device, { clusterSize, seed, runAt, trend: f.loosening });
  c.criticalityProposal = runCriticality(input, c.medicalAssessment, c.risk ?? null, {
    clusterSize,
    seed,
    runAt,
    jurisdiction: c.jurisdiction,
  });
  audit({
    eventType: 'AGENT_RUN',
    actor: 'risk-criticality',
    actorType: 'AGENT',
    objectType: 'RiskAssessment',
    objectId: c.id,
    summary: `Kritikalität: ${c.criticalityProposal.category}${c.criticalityProposal.deadlineDays ? `, Frist ${c.criticalityProposal.deadlineDays} Tage` : ''}${c.risk ? `, p=${c.risk.pValue}` : ''}`,
    payload: { provenance: c.criticalityProposal.provenance },
  });
  const eff = effectiveCriticality(c);
  c.criticality = eff.category;
  c.serious = eff.serious;
  setVigilanceDeadline(c, eff.deadlineDays);
}

function ingest(
  input: SignalCreate,
  doc?: { fileName: string; contentType: string; sizeBytes: number; text?: string; blob?: Blob },
  opts?: { aiFail?: FailsafeReason },
): Signal {
  state.counters.signal++;
  const sigId = `SIG-${state.counters.signal.toString().padStart(4, '0')}`;
  const receivedAt = iso();
  const device = detectDevice(input);
  const extracted = runIntake(input, device);
  const lot = input.device?.lot;
  const signal: Signal = {
    id: sigId,
    sourceType: input.sourceType,
    title: input.title,
    narrative: input.narrative,
    jurisdiction: input.jurisdiction,
    awarenessDate: input.awarenessDate,
    receivedAt,
    status: 'PROCESSED',
    caseId: null,
    extractedFields: extracted,
    deviceUdiDi: device?.udiDi,
    lot,
    documents: doc
      ? [{ id: `${sigId}-DOC1`, fileName: doc.fileName, contentType: doc.contentType, sizeBytes: doc.sizeBytes, textPreview: doc.text?.slice(0, 2000) }]
      : [
          {
            id: `${sigId}-DOC1`,
            fileName: `${sigId}.json`,
            contentType: 'application/json',
            textPreview: JSON.stringify(input, null, 2),
          },
        ],
  };
  state.signals.push(signal);
  if (doc?.blob) docBlobs.set(sigId, doc.blob);
  audit({
    eventType: 'SIGNAL_RECEIVED',
    actor: 'intake-api',
    actorType: 'SYSTEM',
    objectType: 'Signal',
    objectId: sigId,
    summary: `${input.sourceType}: ${input.title}`,
  });
  audit({
    eventType: 'AGENT_RUN',
    actor: 'signal-intake-triage',
    actorType: 'AGENT',
    objectType: 'Signal',
    objectId: sigId,
    summary: `Extraktion ${extracted.filter((x) => x.value !== null).length} Felder, Gerät ${device?.tradeName ?? 'nicht zugeordnet'}, PII redigiert`,
    payload: { provenance: provenance('signal-intake-triage', sigId, receivedAt, { model: 'Content Understanding (Mock)' }) },
  });

  // Dublettenerkennung: gleiches Gerät + Lot + Ereignisdatum
  const dup = state.signals.find(
    (s) =>
      s.id !== sigId &&
      s.status !== 'DUPLICATE' &&
      s.caseId &&
      lot &&
      s.lot === lot &&
      input.eventDate &&
      state.cases.find((c) => c.id === s.caseId)?._input.eventDate === input.eventDate,
  );
  if (dup && dup.caseId) {
    signal.status = 'DUPLICATE';
    signal.duplicateOf = dup.id;
    signal.caseId = dup.caseId;
    const c = state.cases.find((x) => x.id === dup.caseId)!;
    c.signals.push(signal);
    c.signalCount = c.signals.length;
    audit({
      eventType: 'DUPLICATE_DETECTED',
      actor: 'signal-intake-triage',
      actorType: 'AGENT',
      objectType: 'Signal',
      objectId: sigId,
      summary: `Duplikat zu ${dup.id} (Fall ${c.reference}) – Kenntnisdatum bleibt ${c.awarenessDate.slice(0, 10)}`,
    });
    return signal;
  }

  // Häufung (Cluster) gleiches Lot + gleiches Problem → bestehenden Fall erweitern
  const f = extractFeatures(input);
  const clusterKey = lot && f.battery ? `${lot}:battery` : lot && f.fracture ? `${lot}:fracture` : undefined;
  const clusterCase = clusterKey
    ? state.cases.find((c) => c._clusterKey === clusterKey && !['CLOSED', 'CLOSED_NOT_REPORTABLE', 'ACKNOWLEDGED'].includes(c.status))
    : undefined;
  if (clusterCase) {
    signal.caseId = clusterCase.id;
    clusterCase.signals.push(signal);
    clusterCase.signalCount = clusterCase.signals.length;
    const sev = (fx: SignalCreate) => (extractFeatures(fx).qsTest ? 0 : 1);
    // Feldmeldung ersetzt QS-Befund als führendes Signal
    if (sev(input) > sev(clusterCase._input)) {
      clusterCase._input = input;
      clusterCase.title = input.title;
      clusterCase.narrative = input.narrative;
    }
    audit({
      eventType: 'SIGNAL_LINKED',
      actor: 'correlation-signal-detection',
      actorType: 'AGENT',
      objectType: 'Case',
      objectId: clusterCase.id,
      summary: `Signal ${sigId} verknüpft (Häufung ${clusterKey}, n=${clusterCase.signals.length})`,
    });
    const clusterSize = clusterCase.signals.filter((s) => s.status !== 'DUPLICATE' && s.sourceType !== 'QUALITY_TEST').length;
    assess(clusterCase, clusterCase._input, device, clusterSize);
    syncAiMissingItems(clusterCase);
    if (!['MEDICAL_REVIEW', 'INFO_REQUESTED', 'DEFERRED'].includes(clusterCase.status)) {
      // neue Erkenntnis → erneute medizinische Prüfung
    } else if (clusterCase.status !== 'MEDICAL_REVIEW') {
      setStatus(clusterCase, 'MEDICAL_REVIEW', 'workflow', 'SYSTEM');
    }
    return signal;
  }

  // Neuer Fall
  state.counters.case++;
  const year = new Date(now()).getFullYear();
  const reference = `PMS-${year}-${state.counters.case.toString().padStart(4, '0')}`;
  const c: InternalCase = {
    id: `CASE-${state.counters.case}`,
    reference,
    title: input.title,
    status: 'RECEIVED',
    jurisdiction: input.jurisdiction,
    deviceFamily: device?.family ?? 'HEART_VALVE',
    deviceName: device?.tradeName ?? 'Nicht zugeordnet',
    udiDi: device?.udiDi,
    lot,
    criticality: null,
    serious: false,
    awarenessDate: input.awarenessDate,
    nextDeadline: null,
    signalCount: 1,
    createdAt: receivedAt,
    updatedAt: receivedAt,
    narrative: input.narrative,
    patientPseudonym: (input.narrative.match(/PAT-[0-9A-F]{4}/) ?? [undefined])[0],
    signals: [signal],
    reviewDecisions: [],
    reports: [],
    deadlines: [],
    aiStatus: 'COMPLETED',
    failedAgents: [],
    failsafeReason: null,
    manualAssessmentRequired: false,
    links: [],
    _input: input,
    _clusterKey: clusterKey,
  };
  signal.caseId = c.id;
  c.missingInformationItems = ruleMissingItems(input, device);
  state.cases.push(c);
  audit({ eventType: 'CASE_CREATED', actor: 'workflow', actorType: 'SYSTEM', objectType: 'Case', objectId: c.id, summary: `Fall ${reference} angelegt` });
  setStatus(c, 'TRIAGED', 'signal-intake-triage', 'AGENT');
  if (opts?.aiFail) {
    markAiFailed(c, opts.aiFail);
    return signal;
  }
  assess(c, input, device, 1);
  syncAiMissingItems(c);
  setStatus(c, 'AI_ASSESSED', 'workflow', 'SYSTEM');
  setStatus(c, 'MEDICAL_REVIEW', 'workflow', 'SYSTEM');
  return signal;
}

// ---------------------------------------------------------------- Reviews
function doMedicalReview(id: string, body: MedicalReviewRequest): CaseDetail {
  const me = requireRole('MedicalReviewer');
  const c = getInternal(id);
  if (body.action === 'REACTIVATE') {
    if (c.status !== 'DEFERRED' && c.status !== 'INFO_REQUESTED') throw new ApiError(409, `case is ${c.status}; only DEFERRED/INFO_REQUESTED can be reactivated`);
    if (!body.justification || body.justification.trim().length < 5) throw new ApiError(422, 'Begründung ist Pflicht (mind. 5 Zeichen).');
    const d = { id: `RD-${c.reviewDecisions.length + 1}-${c.id}`, role: 'MedicalReviewer' as Role, user: me.id, action: 'REACTIVATE' as const, justification: body.justification.trim(), createdAt: iso() };
    c.reviewDecisions.push(d);
    audit({ eventType: 'MEDICAL_REVIEW', actor: me.id, actorType: 'HUMAN', role: 'MedicalReviewer', objectType: 'ReviewDecision', objectId: d.id, summary: `REACTIVATE: ${d.justification}` });
    setStatus(c, 'MEDICAL_REVIEW', me.id);
    return publicCase(c);
  }
  if (c.status !== 'MEDICAL_REVIEW') throw new ApiError(409, `Medical Review nur im Status MEDICAL_REVIEW möglich (aktuell ${c.status}).`);
  if (!body.justification || body.justification.trim().length < 5) throw new ApiError(422, 'Begründung ist Pflicht (mind. 5 Zeichen).');
  const accepting = body.action === 'ACCEPT' || body.action === 'ACCEPT_WITH_CHANGES';
  const dis = c.medicalAssessment?.dissent;
  const resolution = accepting && dis?.resolutionRequired && !dis.humanResolution ? body.dissentResolution : undefined;
  if (accepting && dis?.resolutionRequired && !dis.humanResolution && !body.dissentResolution) {
    throw new ApiError(
      422,
      'dissent resolution required',
      undefined,
      'Gerichteter Dissens: Bitte ausdrücklich entscheiden (Verifier übernehmen, Erstbewertung beibehalten oder eigene Bewertung).',
      'DISSENT_RESOLUTION_REQUIRED',
    );
  }
  const spht = c.criticalityProposal?.sphtCheck;
  if (body.sphtDecision && !spht?.decisionRequired) {
    throw new ApiError(422, 'sphtDecision only allowed when decisionRequired', undefined, 'SPHT-Entscheidung ist nur bei offenem SPHT-Vorschlag zulässig.', 'VALIDATION_ERROR');
  }
  if (accepting && spht?.decisionRequired && !body.sphtDecision) {
    throw new ApiError(422, 'spht decision required', undefined, 'SPHT-Vorschlag: Bitte bestätigen oder verwerfen.', 'SPHT_DECISION_REQUIRED');
  }
  if (body.action === 'ACCEPT' && (c.manualAssessmentRequired || !c.criticalityProposal?.category)) {
    throw new ApiError(
      422,
      'manual assessment required: no AI assessment available, use ACCEPT_WITH_CHANGES with category',
      undefined,
      'Keine KI-Bewertung vorhanden – bitte Kategorie manuell festlegen (Ändern + Annehmen).',
      'MANUAL_ASSESSMENT_REQUIRED',
    );
  }
  if (body.action === 'ACCEPT_WITH_CHANGES' && (c.manualAssessmentRequired || !c.criticalityProposal?.category) && !body.changes?.category) {
    throw new ApiError(422, 'manual assessment required: category is mandatory', undefined, 'Bei manueller Bewertung ist die Meldekategorie Pflicht.');
  }
  const ch = body.action === 'ACCEPT_WITH_CHANGES' ? (body.changes ?? {}) : {};
  if (resolution && dis) {
    const verifierCat = uiCategory(dis.verifier?.category);
    const primaryCat = uiCategory(dis.primary?.category);
    if (resolution === 'ADOPT_VERIFIER' && ch.category && ch.category !== verifierCat) {
      throw new ApiError(422, 'dissent resolution conflict', undefined, '„Verifier übernehmen“ verträgt keine abweichende Kategorieänderung.', 'DISSENT_RESOLUTION_CONFLICT');
    }
    if (resolution === 'ADOPT_VERIFIER' && (dis.adoptVerifierCategory === null || (!verifierCat && !dis.verifier?.deadlineDays))) {
      throw new ApiError(422, 'verifier not derivable', undefined, 'Aus der Verifier-Bewertung ist keine Kategorie ableitbar – bitte eigene Bewertung.', 'DISSENT_ADOPT_NOT_DERIVABLE');
    }
    if (resolution === 'KEEP_PRIMARY' && ch.category && ch.category !== primaryCat) {
      throw new ApiError(422, 'dissent resolution conflict', undefined, '„Erstbewertung beibehalten“ verträgt keine abweichende Kategorieänderung.', 'DISSENT_RESOLUTION_CONFLICT');
    }
    if (resolution === 'OWN_ASSESSMENT' && (body.action !== 'ACCEPT_WITH_CHANGES' || (ch.category === undefined && ch.deadlineDays === undefined && ch.serious === undefined && ch.spht === undefined))) {
      throw new ApiError(422, 'own assessment requires changes', undefined, 'Eigene Bewertung erfordert „Ändern + Annehmen“ mit Kategorie, Frist oder Schweregrad/SPHT.', 'DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED');
    }
  }
  if (accepting && body.sphtDecision === 'CONFIRM' && resolution && resolution !== 'OWN_ASSESSMENT' && dis?.resolutionRequired) {
    throw new ApiError(422, 'dissent resolution conflict', undefined, 'SPHT bestätigen ist bei Verifier-Dissens nur mit „Eigene Bewertung“ möglich.', 'DISSENT_RESOLUTION_CONFLICT');
  }
  let diff: FieldChange[] = [];
  const daysBefore = currentVigilanceDays(c);
  if (accepting) {
    const changes: MedicalReviewChanges = { ...ch };
    if (resolution === 'ADOPT_VERIFIER' && dis) {
      const vc = uiCategory(dis.verifier?.category);
      if (vc) changes.category ??= vc;
      const vd = (dis.verifier?.deadlineDays as MedicalReviewChanges['deadlineDays']) ?? (vc ? (deadlineDaysFor(vc) as MedicalReviewChanges['deadlineDays']) : undefined);
      if (vd !== undefined) changes.deadlineDays ??= vd;
    }
    if (resolution === 'KEEP_PRIMARY' && dis) {
      const pc = uiCategory(dis.primary?.category);
      if (pc) changes.category ??= pc;
      const pd = dis.primary?.deadlineDays as MedicalReviewChanges['deadlineDays'];
      if (pd !== undefined) changes.deadlineDays ??= pd;
    }
    let sphtRejectFallback = false;
    if (body.sphtDecision === 'CONFIRM' && spht?.decisionRequired) {
      // v1.5 §4: CONFIRM setzt die Kategorie SPHT (eigene Kategorieänderung)
      changes.category = 'SPHT';
      changes.deadlineDays = 2;
      changes.spht = true;
      changes.serious = true;
    }
    if (body.sphtDecision === 'REJECT' && spht?.decisionRequired) {
      // v1.1 §4/§12.6: Fristziel = eigene Kategorie > Kategorie ohne SPHT > konservativ 10 Tage (vorläufig); Fallkategorie bleibt
      changes.spht = false;
      if (changes.deadlineDays === undefined) {
        const own = changes.category && changes.category !== 'SPHT' ? changes.category : undefined;
        const base = own ?? (c.humanOverrides?.category ?? c.criticalityProposal?.category);
        const days = base && base !== 'SPHT' ? deadlineDaysFor(base) : null;
        if (days) changes.deadlineDays = days as MedicalReviewChanges['deadlineDays'];
        else {
          changes.deadlineDays = 10;
          sphtRejectFallback = true;
        }
      }
    }
    if (changes.category && !c.criticalityProposal?.category) {
      // manuelle Bewertung ohne KI: Frist und Schweregrad aus der Kategorie ableiten
      if (changes.deadlineDays === undefined) changes.deadlineDays = deadlineDaysFor(changes.category);
      if (changes.serious === undefined) changes.serious = ['SPHT', 'DEATH_OR_SERIOUS_DETERIORATION', 'SERIOUS_INCIDENT'].includes(changes.category);
    }
    diff = diffChanges(c, changes);
    if (body.action === 'ACCEPT_WITH_CHANGES' && diffChanges(c, ch).length === 0 && diff.length === 0) throw new ApiError(422, 'Ändern + Annehmen erfordert mindestens eine Änderung.');
    if (diff.length) c.humanOverrides = { ...(c.humanOverrides ?? {}), ...changes };
    {
      const eff = effectiveCriticality(c);
      c.criticality = eff.category;
      c.serious = eff.serious;
      if (isRelaxation(c, eff.deadlineDays)) {
        // R1: menschliche Lockerung wird erst nach RA-Bestätigung (Vier-Augen) wirksam
        const source: RelaxationSource = body.sphtDecision === 'REJECT' ? 'SPHT_REJECTED' : resolution ? 'DISSENT_RESOLUTION' : 'MEDICAL_REVIEW';
        c._pendingDays = eff.deadlineDays;
        c.deadlineProtection = {
          ...(c.deadlineProtection ?? { protectiveDeadlineApplied: false }),
          pendingRelaxation: {
            status: 'PENDING_RA_CONFIRMATION',
            source,
            proposedBy: me.id,
            proposedByName: demoUserName(me.id),
            proposedAt: iso(),
            justification: body.justification.trim(),
            before: deadlineRefs(c, daysBefore),
            after: deadlineRefs(c, eff.deadlineDays),
            canConfirm: false,
          },
          ...(sphtRejectFallback
            ? { reasons: [...(c.deadlineProtection?.reasons ?? []).filter((x) => x.messageCode !== 'DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK'), { messageCode: 'DEADLINE_RELAXATION_SPHT_REJECT_FALLBACK' }] }
            : {}),
        };
      } else if (diff.length) {
        setVigilanceDeadline(c, eff.deadlineDays, { force: true });
      }
    }
  }
  const sphtConfirmed = body.sphtDecision === 'CONFIRM' && !!spht?.decisionRequired && diff.some((d) => d.field === 'category');
  const decision = {
    id: `RD-${c.reviewDecisions.length + 1}-${c.id}`,
    role: 'MedicalReviewer' as Role,
    user: me.id,
    // R2a: ACCEPT + ADOPT_VERIFIER mit Kategorieänderung wird als ACCEPT_WITH_CHANGES/CATEGORY_WRONG gespeichert
    action:
      (body.action === 'ACCEPT' && resolution === 'ADOPT_VERIFIER' && diff.some((d) => d.field === 'category')) || (body.action === 'ACCEPT' && sphtConfirmed)
        ? ('ACCEPT_WITH_CHANGES' as const)
        : body.action,
    ...(body.action === 'ACCEPT' && resolution === 'ADOPT_VERIFIER' && diff.some((d) => d.field === 'category') ? { reasonCode: 'CATEGORY_WRONG' } : {}),
    ...(sphtConfirmed && !body.reasonCode ? { reasonCode: 'NEW_INFORMATION' } : {}),
    ...(accepting && spht?.decisionRequired && body.sphtDecision ? { sphtDecision: body.sphtDecision } : {}),
    ...(resolution ? { dissentResolution: resolution } : {}),
    justification: body.justification.trim(),
    changes: diff.length ? diff : undefined,
    createdAt: iso(),
  };
  c.reviewDecisions.push(decision);
  c._firstDecisionAt ??= decision.createdAt;
  if (dis && resolution) {
    dis.humanResolution = resolution;
    dis.resolvedBy = me.id;
    dis.resolvedByName = demoUserName(me.id);
    dis.resolvedAt = decision.createdAt;
    dis.resolutionJustification = body.justification.trim();
  }
  if (spht?.decisionRequired && body.sphtDecision && c.criticalityProposal) {
    c.criticalityProposal.sphtCheck = {
      ...spht,
      decisionRequired: false,
      decision: body.sphtDecision,
      status: body.sphtDecision === 'CONFIRM' ? 'CONFIRMED_BY_REVIEWER' : 'REJECTED_BY_REVIEWER',
      decidedBy: me.id,
      decidedByName: demoUserName(me.id),
      decidedAt: decision.createdAt,
      justification: body.justification.trim(),
    };
  }
  const requested: string[] = [];
  if (body.action === 'REQUEST_INFO') {
    const reqId = `IR-${(c.informationRequests?.length ?? 0) + 1}-${c.id}`;
    for (const it of c.missingInformationItems ?? []) {
      if ((body.requestedItems ?? []).includes(it.key) && it.status !== 'RECEIVED') {
        it.status = 'REQUESTED';
        it.requestedAt = decision.createdAt;
        it.requestId = reqId;
        requested.push(it.key);
      }
    }
    c.informationRequests = [
      ...(c.informationRequests ?? []),
      { id: reqId, requestedAt: decision.createdAt, requestedBy: me.id, requestedByName: demoUserName(me.id), recipient: body.recipient ?? null, items: requested, note: body.justification.trim() },
    ];
  }
  audit({
    eventType: 'MEDICAL_REVIEW',
    actor: me.id,
    actorType: 'HUMAN',
    role: 'MedicalReviewer',
    objectType: 'ReviewDecision',
    objectId: decision.id,
    summary: `${body.action}: ${body.justification.trim()}`,
    payload:
      resolution || requested.length || body.sphtDecision
        ? { dissentResolution: resolution, sphtDecision: body.sphtDecision, requestedItems: requested.length ? requested : undefined, recipient: body.recipient }
        : undefined,
    diff: diff.length ? diff : undefined,
    aiVsHuman: diff.length ? diff.map((d) => ({ field: d.field, ai: aiValueOf(c, d.field as keyof MedicalReviewChanges), human: d.after })) : undefined,
  });
  const next: Record<MedicalReviewRequest['action'], CaseStatus> = {
    ACCEPT: 'RA_REVIEW',
    ACCEPT_WITH_CHANGES: 'RA_REVIEW',
    DEFER: 'DEFERRED',
    REQUEST_INFO: 'INFO_REQUESTED',
    REACTIVATE: 'MEDICAL_REVIEW',
  };
  setStatus(c, next[body.action], me.id);
  return publicCase(c);
}

const SECTION = (key: string, title: string, fields: [string, string, string, boolean?][]): ReportSection => ({
  key,
  title,
  fields: fields.map(([k, l, v, m]) => ({ key: k, label: l, value: v, multiline: m })),
});

function draftSections(c: InternalCase, type: ReportType, jurisdictions: Jurisdiction[]): ReportSection[] {
  const dev = state.devices.find((d) => d.udiDi === c.udiDi);
  const m = c.medicalAssessment;
  const eff = effectiveCriticality(c);
  const codes = (c.humanOverrides?.imdrfCodes ?? m?.imdrfCodes ?? []).map((x) => `${x.code} ${x.term}`).join('\n');
  const formNote = jurisdictions.includes('GB') ? 'GB MIR 7.2.1 (MHRA MORE)' : jurisdictions.includes('NI') ? 'EU MIR 7.3.1 via MHRA MORE (NI)' : 'EU MIR 7.3.1';
  if (type === 'FSCA') {
    return [
      SECTION('1', '1 Administrative Angaben', [
        ['fscaRef', 'FSCA-Referenz', `FSCA-${c.reference}`],
        ['manufacturerSrn', 'Hersteller-SRN', MANUFACTURER_SRN],
        ['type', 'Art der Maßnahme', 'Rückruf / Aggregatwechsel-Empfehlung'],
      ]),
      SECTION('2', '2 Betroffene Produkte', [
        ['device', 'Produkt', `${dev?.tradeName ?? c.deviceName} (UDI-DI ${c.udiDi ?? '–'})`],
        ['lots', 'Betroffene Lots', c.lot ?? '–'],
        ['markets', 'Märkte', jurisdictions.join(', ')],
      ]),
      SECTION('3', '3 Begründung & Risiko', [
        ['reason', 'Problembeschreibung', m?.summary ?? '', true],
        ['risk', 'Risikobewertung', c.risk ? `Rate ${c.risk.rate}/1.000 vs. Baseline ${c.risk.baselineRate} (p=${c.risk.pValue})` : '–', true],
      ]),
      SECTION('4', '4 Field Safety Notice (Entwurf)', [
        ['fsn', 'FSN-Text', `Dringende Sicherheitsinformation: ${dev?.tradeName ?? c.deviceName}, Lot ${c.lot ?? '–'}. Bitte Patienten identifizieren und Batteriestatus prüfen …`, true],
      ]),
    ];
  }
  return [
    SECTION('1', '1 Administrative Angaben', [
      ['reportType', 'Meldungsart', type],
      ['form', 'Formular', formNote],
      ['caseRef', 'Hersteller-Referenz', c.reference],
      ['awareness', 'Kenntnisdatum (Tag 0)', c.awarenessDate.slice(0, 10)],
      ['category', 'Meldekategorie', `${eff.category ?? '–'} (${eff.deadlineDays ?? '–'} Tage)`],
    ]),
    SECTION('2', '2 Angaben zum Hersteller', [
      ['srn', 'SRN', MANUFACTURER_SRN],
      ['name', 'Name', 'Example Implant Devices Ltd. (fiktiv)'],
      ['prrc', 'PRRC', 'Dr. Petra Weber'],
    ]),
    SECTION('3', '3 Angaben zum Medizinprodukt', [
      ['tradeName', 'Handelsname', dev?.tradeName ?? c.deviceName],
      ['basicUdiDi', 'Basic UDI-DI', dev?.basicUdiDi ?? '–'],
      ['udiDi', 'UDI-DI', c.udiDi ?? '–'],
      ['lot', 'Lot/Serie', c.lot ?? '–'],
      ['class', 'Klasse', dev?.riskClass ?? 'III'],
      ['emdn', 'EMDN', dev?.emdn ?? '–'],
    ]),
    SECTION('4', '4 Angaben zum Vorkommnis', [
      ['narrative', 'Beschreibung', c.narrative, true],
      ['imdrf', 'IMDRF-Codes (Annex A/E/F)', codes, true],
      ['outcome', 'Gesundheitsfolgen', c.humanOverrides?.harmSeverity ?? m?.harmSeverity ?? '–'],
      ['patient', 'Patient (Pseudonym)', c.patientPseudonym ?? '–'],
    ]),
    SECTION('5', '5 Untersuchung des Herstellers (vorläufig)', [
      ['causality', 'Kausalität (MDCG 2023-3)', c.humanOverrides?.causality ?? m?.causality ?? '–'],
      ['analysis', 'Vorläufige Analyse', m?.causalityRationale ?? '', true],
      ['rationale', 'Medizinisch-technische Begründung (geprüft)', c.humanOverrides?.rationale ?? c.rationale ?? '', true],
      ['similar', 'Ähnliche Vorkommnisse', c.correlations?.summary ?? '–', true],
    ]),
    SECTION('6', '6 Maßnahmen & Ergebnisse', [
      ['actions', 'Geplante Maßnahmen', c.criticalityProposal?.fscaRecommended ? 'FSCA in Vorbereitung' : 'Untersuchung läuft, Folgemeldung angekündigt', true],
      ['followUp', 'Folgemeldung erwartet bis', iso(now() + 30 * DAY).slice(0, 10)],
    ]),
  ];
}

function doRaReview(id: string, body: RaReviewRequest): CaseDetail {
  const me = requireRole('RAReviewer');
  const c = getInternal(id);
  if (c.status !== 'RA_REVIEW') throw new ApiError(409, `RA Review nur im Status RA_REVIEW möglich (aktuell ${c.status}).`);
  if (!body.justification || body.justification.trim().length < 5) throw new ApiError(422, 'Begründung ist Pflicht (mind. 5 Zeichen).');
  const lastMedical = [...c.reviewDecisions].reverse().find((d) => d.role === 'MedicalReviewer');
  if (body.decision === 'NOT_REPORTABLE') {
    const cl = c.awarenessClarification;
    if (cl?.status === 'PENDING') {
      throw new ApiError(422, 'awareness clarification required', undefined, 'Kenntnis-Klärung (RA/PRRC) ist offen – „nicht meldepflichtig“ ist erst nach der Klärung möglich.', 'AWARENESS_CLARIFICATION_REQUIRED');
    }
    if (cl?.status === 'RESOLVED' && cl.outcome === 'IN_DOUBT') {
      throw new ApiError(422, 'in doubt: report required', undefined, 'Kenntnis-Klärung „im Zweifel“: Es ist fristgerecht zu melden (ggf. unvollständige Erstmeldung).', 'AWARENESS_IN_DOUBT_REPORT_REQUIRED');
    }
    if (lastMedical?.user === me.id) throw new ApiError(403, 'four eyes', undefined, 'Vier-Augen-Prinzip: Die medizinische Entscheiderin/der Entscheider darf nicht abschließend „nicht meldepflichtig“ entscheiden.', 'FOUR_EYES_VIOLATION');
  }
  const pending = c.deadlineProtection?.pendingRelaxation;
  if (body.decision === 'REPORTABLE') {
    if (!body.reportType) throw new ApiError(422, 'Meldungsart ist bei meldepflichtigen Fällen Pflicht.');
    if (!body.jurisdictions.length || !body.channels.length) throw new ApiError(422, 'Mindestens eine Jurisdiktion und ein Kanal erforderlich.');
  }
  if (body.decision === 'REPORTABLE' && pending) {
    const open = c.deadlines.find((d) => d.type === 'VIGILANCE_REPORT' && d.status === 'OPEN');
    const afterDue = pending.after[0]?.dueDate ?? null;
    const deadlineImpact: DeadlineImpact = {
      before: open?.dueDate ?? null,
      after: afterDue,
      shortened: false,
      relaxed: true,
      deadlineType: ruleDeadlineFor(currentVigilanceDays(c)),
      items: [
        {
          jurisdiction: c.jurisdiction,
          deadlineType: ruleDeadlineFor(currentVigilanceDays(c)),
          targetDeadlineType: pending.after[0]?.deadlineType ?? null,
          before: open?.dueDate ?? null,
          after: afterDue,
          effect: afterDue ? 'RELAXED' : 'REMOVED',
        },
      ],
    };
    if (body.confirmDeadlineChange === undefined || body.confirmDeadlineChange === null) {
      throw new ApiError(
        409,
        'deadline change confirmation required',
        undefined,
        'Die Entscheidung lockert eine offene Meldefrist. Bitte ausdrücklich bestätigen oder die strengere Frist beibehalten.',
        'DEADLINE_CHANGE_CONFIRMATION_REQUIRED',
        { code: 'DEADLINE_CHANGE_CONFIRMATION_REQUIRED', deadlineImpact },
      );
    }
    if (body.confirmDeadlineChange) {
      if (pending.proposedBy === me.id || lastMedical?.user === me.id) {
        throw new ApiError(403, 'four eyes', undefined, 'Vier-Augen-Prinzip: Die Fristlockerung muss von einer anderen Person bestätigt werden.', 'FOUR_EYES_VIOLATION');
      }
      setVigilanceDeadline(c, c._pendingDays, { force: true });
      c.deadlineProtection = {
        ...c.deadlineProtection!,
        pendingRelaxation: null,
        lastConfirmedRelaxation: {
          confirmedBy: me.id,
          confirmedByName: demoUserName(me.id),
          confirmedAt: iso(),
          justification: body.justification.trim(),
          before: pending.before,
          after: pending.after,
        },
      };
      audit({ eventType: 'DEADLINE_RELAXATION_CONFIRMED', actor: me.id, actorType: 'HUMAN', role: 'RAReviewer', objectType: 'Case', objectId: c.id, summary: `Fristlockerung bestätigt (${pending.source}): ${body.justification.trim()}` });
    } else {
      c.deadlineProtection = { ...c.deadlineProtection!, pendingRelaxation: null };
      audit({ eventType: 'DEADLINE_RELAXATION_REJECTED', actor: me.id, actorType: 'HUMAN', role: 'RAReviewer', objectType: 'Case', objectId: c.id, summary: `Fristlockerung abgelehnt – strengere Frist bleibt: ${body.justification.trim()}` });
    }
    c._pendingDays = undefined;
  }
  const eff = effectiveCriticality(c);
  c.reportability = {
    proposal: {
      category: eff.category ?? 'NOT_AN_INCIDENT',
      deadlineDays: eff.deadlineDays,
      reportType: c.criticalityProposal?.spht ? 'FSCA' : eff.deadlineDays ? 'MIR_INITIAL' : c.criticalityProposal?.trendRelevant ? 'TREND' : undefined,
    },
    decision: body.decision,
    reportType: body.reportType,
    jurisdictions: body.jurisdictions,
    channels: body.channels,
    justification: body.justification.trim(),
    decidedBy: me.id,
    decidedAt: iso(),
  };
  const decision = {
    id: `RD-${c.reviewDecisions.length + 1}-${c.id}`,
    role: 'RAReviewer' as Role,
    user: me.id,
    action: body.decision,
    justification: body.justification.trim(),
    createdAt: iso(),
  };
  c.reviewDecisions.push(decision);
  const aiSaysReportable = !!eff.deadlineDays;
  audit({
    eventType: 'RA_REVIEW',
    actor: me.id,
    actorType: 'HUMAN',
    role: 'RAReviewer',
    objectType: 'ReportabilityDecision',
    objectId: decision.id,
    summary: `${body.decision}${body.reportType ? ` (${body.reportType})` : ''}: ${body.justification.trim()}`,
    payload: { jurisdictions: body.jurisdictions, channels: body.channels },
    aiVsHuman: [{ field: 'reportable', ai: aiSaysReportable, human: body.decision === 'REPORTABLE' }],
  });
  if (body.decision === 'NOT_REPORTABLE') {
    closeDeadlines(c);
    if (c.deadlineProtection?.pendingRelaxation) c.deadlineProtection = { ...c.deadlineProtection, pendingRelaxation: null };
    setStatus(c, 'CLOSED_NOT_REPORTABLE', me.id);
    return publicCase(c);
  }
  if (!body.reportType) throw new ApiError(422, 'Meldungsart ist bei meldepflichtigen Fällen Pflicht.');
  state.counters.report++;
  const t = iso();
  const report: RegulatoryReport = {
    id: `RPT-${state.counters.report.toString().padStart(4, '0')}`,
    caseId: c.id,
    type: body.reportType,
    version: 1,
    status: 'DRAFT',
    jurisdictions: body.jurisdictions,
    channels: body.channels,
    sections: draftSections(c, body.reportType, body.jurisdictions),
    author: me.id,
    approvedBy: null,
    approvedAt: null,
    createdAt: t,
    updatedAt: t,
    submissions: [],
    provenance: provenance('regulatory-reporting', c.id + 'rpt', t, { citations: [{ source: 'MDCG', reference: 'MIR-Formular 7.3.1 + Helptext' }] }),
  };
  c.reports.push(report);
  audit({
    eventType: 'REPORT_DRAFTED',
    actor: 'regulatory-reporting',
    actorType: 'AGENT',
    objectType: 'RegulatoryReport',
    objectId: report.id,
    summary: `Entwurf ${body.reportType} für ${body.jurisdictions.join(', ')} (Kanäle ${body.channels.join(', ')}) – verantwortlich ${demoUserName(me.id)}`,
    payload: { provenance: report.provenance },
  });
  setStatus(c, 'REPORT_DRAFTED', me.id);
  return publicCase(c);
}

// ---------------------------------------------------------------- Eval2/MDR (Backend-Vertrag v1)
const CLARIFICATION_STATUSES: CaseStatus[] = ['AI_FAILED', 'MEDICAL_REVIEW', 'INFO_REQUESTED', 'DEFERRED', 'RA_REVIEW'];

/** Regelbasierte fehlende Angaben (9 feste Schlüssel, Vertrag v1.1 §3.2) aus der Signalerfassung. */
function ruleMissingItems(input: SignalCreate, device?: { udiDi?: string; tradeName?: string } | null): MissingInformationItem[] {
  const items: MissingInformationItem[] = [];
  const add = (key: string, group: MissingInformationItem['group']) => items.push({ key, group, source: 'RULE', status: 'OPEN' });
  if (!input.reporter) add('REPORTER', 'REPORTER');
  if (!input.patient) add('PATIENT_IDENTIFIER', 'PATIENT');
  if (!device) add('DEVICE_IDENTIFICATION', 'DEVICE');
  if (!input.device?.udiDi) add('UDI_DI', 'DEVICE');
  if (!input.device?.lot) add('LOT_NUMBER', 'DEVICE');
  if (!input.eventDate) add('EVENT_DATE', 'EVENT');
  if (!input.implantDate) add('IMPLANT_DATE', 'EVENT');
  if (!input.outcome) add('PATIENT_OUTCOME', 'PATIENT');
  if (input.sourceType !== 'HOSPITAL') add('CLINICAL_DOCUMENTATION', 'CLINICAL');
  return items;
}

/** Fester Schlüssel, den ein KI-Freitext bereits abdeckt (dann kein AI_n-Eintrag). */
const AI_TEXT_TO_KEY: [RegExp, string][] = [
  [/\blos|charge|lot\b/i, 'LOT_NUMBER'],
  [/udi/i, 'UDI_DI'],
  [/melder|reporter/i, 'REPORTER'],
  [/implant(ations)?datum|implantation date/i, 'IMPLANT_DATE'],
  [/ereignisdatum|event date/i, 'EVENT_DATE'],
  [/outcome|verlauf|ausgang/i, 'PATIENT_OUTCOME'],
  [/produktangabe|produktidentifikation|device identification/i, 'DEVICE_IDENTIFICATION'],
  [/arztbrief|klinikbericht|entlassbrief/i, 'CLINICAL_DOCUMENTATION'],
];

/** Ergänzt KI-Freitexte aus medicalAssessment.missingInformation als AI_n (group CLINICAL, source AI). */
function syncAiMissingItems(c: InternalCase) {
  const texts = c.medicalAssessment?.missingInformation ?? [];
  const items = (c.missingInformationItems ??= []);
  for (const text of texts) {
    if (AI_TEXT_TO_KEY.some(([re]) => re.test(text))) continue;
    if (items.some((i) => i.source === 'AI' && i.label === text)) continue;
    const n = items.filter((i) => i.key.startsWith('AI_')).length + 1;
    items.push({ key: `AI_${n}`, label: text, group: 'CLINICAL', source: 'AI', status: 'OPEN' });
  }
}

function informationStatusOf(c: InternalCase): InformationStatus {
  const items = c.missingInformationItems ?? [];
  if (items.some((i) => i.status === 'REQUESTED')) return 'REQUESTED';
  if (items.some((i) => i.status === 'OPEN')) return 'OPEN';
  return 'COMPLETE';
}

function awarenessOf(c: InternalCase): CaseAwareness {
  const received = c.signals.map((s) => s.receivedAt).sort()[0] ?? c.createdAt;
  if (c.awareness) return { ...c.awareness, awarenessDate: c.awarenessDate };
  const fromSignal = !!c._input.awarenessDate;
  return {
    receivedAt: received,
    awarenessDate: c.awarenessDate,
    basis: fromSignal ? 'SIGNAL_AWARENESS_DATE' : 'SIGNAL_RECEIPT',
    basisNote: { messageCode: fromSignal ? 'AWARENESS_BASIS_SIGNAL_DATE' : 'AWARENESS_BASIS_RECEIPT' },
    determinedBy: 'signal-intake-triage',
    determinedAt: received,
    history: [],
  };
}

function publicProtection(c: InternalCase, me: Me): CaseDetail['deadlineProtection'] {
  const p = c.deadlineProtection;
  if (!p) return null;
  const lastMedical = [...c.reviewDecisions].reverse().find((d) => d.role === 'MedicalReviewer');
  return {
    ...p,
    pendingRelaxation: p.pendingRelaxation
      ? {
          ...p.pendingRelaxation,
          canConfirm:
            c.status === 'RA_REVIEW' && me.roles.includes('RAReviewer') && me.id !== p.pendingRelaxation.proposedBy && me.id !== lastMedical?.user,
        }
      : null,
  };
}

function doResolveAwarenessClarification(id: string, body: AwarenessClarificationRequest): CaseDetail {
  const me = requireRole('RAReviewer', 'PRRC');
  const c = getInternal(id);
  if (!CLARIFICATION_STATUSES.includes(c.status)) {
    throw new ApiError(409, `clarification not allowed in status ${c.status}`, undefined, `Kenntnis-Klärung ist im Status ${c.status} nicht möglich.`, 'INVALID_STATUS_FOR_CLARIFICATION');
  }
  if (!body.justification || body.justification.trim().length < 5) throw new ApiError(422, 'Begründung ist Pflicht (mind. 5 Zeichen).');
  if (!['AWARE', 'IN_DOUBT', 'NOT_AWARE'].includes(body.outcome)) throw new ApiError(422, 'Ungültiges Klärungsergebnis.');
  const t = iso();
  const prev = c.awarenessClarification ?? { required: false, status: 'NOT_REQUIRED' as const };
  c.awarenessClarification = {
    ...prev,
    status: 'RESOLVED',
    outcome: body.outcome,
    justification: body.justification.trim(),
    decidedBy: me.id,
    decidedByName: demoUserName(me.id),
    decidedAt: t,
    history: [...(prev.history ?? []), { outcome: body.outcome, justification: body.justification.trim(), decidedBy: me.id, decidedAt: t }],
  };
  audit({
    eventType: 'AWARENESS_CLARIFIED',
    actor: me.id,
    actorType: 'HUMAN',
    role: me.roles.includes('RAReviewer') ? 'RAReviewer' : 'PRRC',
    objectType: 'Case',
    objectId: c.id,
    summary: `Kenntnis-Klärung ${body.outcome}: ${body.justification.trim()}`,
  });
  c.updatedAt = t;
  return publicCase(c);
}

/** Pflichtfelder der MIR-Meldung, deren Fehlen eine unvollständige Meldung kennzeichnet (Mock-Regel). */
const MIR_REQUIRED: Record<string, string[]> = {
  '1': ['awareness', 'category'],
  '3': ['udiDi', 'lot'],
  '4': ['narrative', 'imdrf', 'outcome', 'patient'],
  '5': ['causality', 'analysis'],
};

function reportCompleteness(r: RegulatoryReport): ReportCompleteness {
  if (!r.type.startsWith('MIR')) return { complete: true, missingFields: [] };
  const missingFields: ReportMissingField[] = [];
  for (const s of r.sections) {
    for (const f of s.fields) {
      if (!MIR_REQUIRED[s.key]?.includes(f.key)) continue;
      const v = f.value.trim();
      if (!v) missingFields.push({ key: `${s.key}.${f.key}`, label: f.label, section: s.title });
    }
  }
  return { complete: missingFields.length === 0, missingFields };
}

function followUpBlock(c: InternalCase, parent: RegulatoryReport): { code: string; reasonCode: FollowUpBlock } | null {
  // v1.1 §3.6: feste Reihenfolge, rollenunabhängig
  if (!['MIR_INITIAL', 'MIR_FOLLOWUP', 'MIR_FINAL'].includes(parent.type)) return { code: 'FOLLOW_UP_NOT_ALLOWED', reasonCode: 'NOT_MIR' };
  const initialId = parent.initialReportId ?? parent.id;
  const chain = c.reports.filter((x) => (x.initialReportId ?? x.id) === initialId);
  const finalAcked = chain.some((x) => x.type === 'MIR_FINAL' && x.status === 'ACKNOWLEDGED');
  if (c.status === 'CLOSED' || c.status === 'CLOSED_NOT_REPORTABLE' || finalAcked) return { code: 'FOLLOW_UP_NOT_ALLOWED', reasonCode: 'CASE_CLOSED' };
  if (chain.some((x) => x.id !== parent.id && x.parentReportId && x.status !== 'ACKNOWLEDGED')) {
    return { code: 'FOLLOW_UP_ALREADY_OPEN', reasonCode: 'FOLLOW_UP_ALREADY_OPEN' };
  }
  const maxSeq = Math.max(...chain.map((x) => x.sequence ?? 0));
  if ((parent.sequence ?? 0) < maxSeq) return { code: 'FOLLOW_UP_NOT_ALLOWED', reasonCode: 'NOT_LATEST_IN_CHAIN' };
  if (parent.status !== 'ACKNOWLEDGED') return { code: 'FOLLOW_UP_NOT_ALLOWED', reasonCode: 'PARENT_NOT_ACKNOWLEDGED' };
  if (c.status !== 'ACKNOWLEDGED') return { code: 'FOLLOW_UP_NOT_ALLOWED', reasonCode: 'CASE_NOT_ACKNOWLEDGED' };
  return null;
}

function publicReport(r: RegulatoryReport): RegulatoryReport {
  const me = currentUserForMock();
  const c = state.cases.find((x) => x.id === r.caseId);
  const block = c ? followUpBlock(c, r) : null;
  return {
    ...r,
    sequence: r.sequence ?? 0,
    completeness: reportCompleteness(r),
    followUpBlock: block?.reasonCode ?? null,
    canCreateFollowUp: !!c && me.roles.some((x) => x === 'RAReviewer' || x === 'PRRC') && !block,
  };
}

function doCreateFollowUp(caseId: string, reportId: string, body: FollowUpReportCreate): RegulatoryReport {
  const me = requireRole('RAReviewer', 'PRRC');
  const { c, r: parent } = findReport(caseId, reportId);
  if (body.reportType !== 'MIR_FOLLOWUP' && body.reportType !== 'MIR_FINAL') throw new ApiError(422, 'Meldungsart MIR_FOLLOWUP oder MIR_FINAL erforderlich.');
  if (!body.reason || body.reason.trim().length < 5) throw new ApiError(422, 'Begründung ist Pflicht (mind. 5 Zeichen).');
  const block = followUpBlock(c, parent);
  if (block) {
    throw new ApiError(
      409,
      block.code === 'FOLLOW_UP_ALREADY_OPEN' ? 'follow-up already open' : `follow-up not allowed: ${block.reasonCode}`,
      undefined,
      block.code === 'FOLLOW_UP_ALREADY_OPEN' ? 'Es gibt bereits eine offene Folgemeldung zu dieser Erstmeldung.' : `Folgemeldung nicht möglich (${block.reasonCode}).`,
      block.code,
      { code: block.code, ...(block.reasonCode ? { reasonCode: block.reasonCode } : {}) },
    );
  }
  const initialId = parent.initialReportId ?? parent.id;
  const initial = c.reports.find((x) => x.id === initialId) ?? parent;
  state.counters.report++;
  const t = iso();
  const sections = clone(parent.sections).map((s) =>
    s.key !== '1' ? s : { ...s, fields: s.fields.map((f) => (f.key === 'reportType' ? { ...f, value: body.reportType } : f)) },
  );
  const report: RegulatoryReport = {
    id: `RPT-${state.counters.report.toString().padStart(4, '0')}`,
    caseId: c.id,
    type: body.reportType,
    version: 1,
    status: 'DRAFT',
    jurisdictions: [...parent.jurisdictions],
    channels: [...parent.channels],
    sections,
    author: me.id,
    approvedBy: null,
    approvedAt: null,
    createdAt: t,
    updatedAt: t,
    submissions: [],
    parentReportId: parent.id,
    initialReportId: initialId,
    sequence: (parent.sequence ?? 0) + 1,
    initialEudamedReference: initial.submissions.find((s) => s.eudamedReference)?.eudamedReference ?? null,
    followUpReason: body.reason.trim(),
    provenance: provenance('regulatory-reporting', `${c.id}fu${state.counters.report}`, t),
  };
  parent.followUpReportIds = [...(parent.followUpReportIds ?? []), report.id];
  c.reports.push(report);
  audit({
    eventType: 'REPORT_DRAFTED',
    actor: me.id,
    actorType: 'HUMAN',
    role: me.roles.includes('RAReviewer') ? 'RAReviewer' : 'PRRC',
    objectType: 'RegulatoryReport',
    objectId: report.id,
    summary: `${body.reportType} zu ${parent.id} (Erstmeldung ${initialId}): ${body.reason.trim()}`,
    payload: { parentReportId: parent.id, initialReportId: initialId },
  });
  setStatus(c, 'REPORT_DRAFTED', me.id);
  return publicReport(report);
}

function findReport(caseId: string, reportId: string) {
  const c = getInternal(caseId);
  const r = c.reports.find((x) => x.id === reportId);
  if (!r) throw new ApiError(404, `Report ${reportId} nicht gefunden.`);
  return { c, r };
}

function doUpdateReport(caseId: string, reportId: string, sections: ReportSection[]): RegulatoryReport {
  const me = requireRole('RAReviewer', 'PRRC');
  const { c, r } = findReport(caseId, reportId);
  if (r.status !== 'DRAFT' && r.status !== 'FAILED') throw new ApiError(409, 'Nur Entwürfe oder fehlgeschlagene Meldungen sind bearbeitbar.');
  const diff: FieldChange[] = [];
  for (const s of sections) {
    const old = r.sections.find((x) => x.key === s.key);
    for (const f of s.fields) {
      const of = old?.fields.find((x) => x.key === f.key);
      if (of && of.value !== f.value) diff.push({ field: `${s.key}.${f.key}`, before: of.value, after: f.value });
    }
  }
  r.sections = sections;
  r.updatedAt = iso();
  if (r.status === 'FAILED') {
    r.status = 'DRAFT';
    r.version++;
    r.approvedBy = null;
    r.approvedAt = null;
    setStatus(c, 'REPORT_DRAFTED', me.id);
  }
  audit({
    eventType: 'REPORT_UPDATED',
    actor: me.id,
    actorType: 'HUMAN',
    objectType: 'RegulatoryReport',
    objectId: r.id,
    summary: `${diff.length} Feld(er) geändert`,
    diff,
  });
  return r;
}

function doApprove(caseId: string, reportId: string, comment?: string, ack: Omit<ApproveReportRequest, 'comment'> = {}): RegulatoryReport {
  const me = requireRole('PRRC');
  const { c, r } = findReport(caseId, reportId);
  if (r.status !== 'DRAFT') throw new ApiError(409, `Freigabe nur für Entwürfe möglich (aktuell ${r.status}).`);
  if (r.author === me.id) throw new ApiError(403, 'Vier-Augen-Prinzip: Freigebender darf nicht Ersteller sein.');
  const completeness = reportCompleteness(r);
  if (!completeness.complete) {
    const just = ack.incompleteJustification?.trim() ?? '';
    if (!ack.acknowledgeIncomplete || just.length < 5) {
      throw new ApiError(
        422,
        'incomplete report requires acknowledgement',
        undefined,
        'Die Meldung ist unvollständig. Freigabe nur mit ausdrücklicher Bestätigung und Begründung (Nachmeldung der fehlenden Angaben).',
        'REPORT_INCOMPLETE_ACK_REQUIRED',
        { code: 'REPORT_INCOMPLETE_ACK_REQUIRED', missingFields: completeness.missingFields },
      );
    }
    r.incompleteAcknowledged = { by: me.id, byName: demoUserName(me.id), at: iso(), justification: just };
  }
  r.status = 'APPROVED';
  r.approvedBy = me.id;
  r.approvedAt = iso();
  c.reviewDecisions.push({
    id: `RD-${c.reviewDecisions.length + 1}-${c.id}`,
    role: 'PRRC',
    user: me.id,
    action: 'APPROVE',
    justification: comment || 'Freigabe nach Vier-Augen-Prüfung',
    createdAt: r.approvedAt,
  });
  audit({
    eventType: 'REPORT_APPROVED',
    actor: me.id,
    actorType: 'HUMAN',
    role: 'PRRC',
    objectType: 'RegulatoryReport',
    objectId: r.id,
    summary: `Vier-Augen-Freigabe (Ersteller ${demoUserName(r.author)}, Freigabe ${demoUserName(me.id)})${comment ? `: ${comment}` : ''}`,
  });
  setStatus(c, 'SUBMISSION_APPROVED', me.id);
  return r;
}

function b64(s: string) {
  return btoa(unescape(encodeURIComponent(s)));
}

function buildXml(r: RegulatoryReport, sub: Submission): string {
  const inner = `<?xml version="1.0" encoding="UTF-8"?>\n<vigilanceReport xmlns="urn:pms-pilot-v0" type="${r.type}" version="${r.version}">\n  <manufacturer srn="${MANUFACTURER_SRN}"/>\n${r.sections
    .map((s) => `  <section key="${s.key}">\n${s.fields.map((f) => `    <${f.key}>${f.value.replace(/[<&>]/g, ' ').slice(0, 200)}</${f.key}>`).join('\n')}\n  </section>`)
    .join('\n')}\n</vigilanceReport>`;
  return `<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" xmlns:eb="http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/">
  <soap:Header>
    <eb:Messaging>
      <eb:UserMessage>
        <eb:MessageInfo>
          <eb:MessageId>${sub.messageId}</eb:MessageId>
          <eb:RefToMessageId>${sub.correlationId}</eb:RefToMessageId>
        </eb:MessageInfo>
        <eb:PartyInfo>
          <eb:From><eb:PartyId>${MANUFACTURER_SRN}</eb:PartyId></eb:From>
          <eb:To><eb:PartyId>EUDAMED-AP</eb:PartyId></eb:To>
        </eb:PartyInfo>
        <eb:CollaborationInfo>
          <eb:Service>VIGILANCE</eb:Service>
          <eb:Action>Push</eb:Action>
        </eb:CollaborationInfo>
        <eb:MessageProperties>
          <eb:Property name="serviceOperation">POST</eb:Property>
          <eb:Property name="nodeCode">${MANUFACTURER_SRN}</eb:Property>
          <eb:Property name="serviceAccessToken">***</eb:Property>
        </eb:MessageProperties>
      </eb:UserMessage>
    </eb:Messaging>
  </soap:Header>
  <soap:Body>
    <payload encoding="base64">${b64(inner)}</payload>
  </soap:Body>
</soap:Envelope>
<!-- Dekodierter Payload:
${inner}
-->`;
}

function simLog(m: Omit<SimMessage, 'id' | 'timestamp'>) {
  state.simMessages.unshift({ ...m, id: `MSG-${(state.simMessages.length + 1).toString().padStart(5, '0')}`, timestamp: iso() });
}

function nextReference(r: RegulatoryReport, channel: Channel, j: Jurisdiction) {
  state.counters.ref++;
  const n = state.counters.ref.toString().padStart(6, '0');
  const y = new Date(now()).getFullYear();
  const prefix = r.type.startsWith('MIR') ? 'MIR' : r.type;
  if (channel === 'HPRA') return `HPRA-${prefix}-${y}-${n}`;
  if (channel === 'MHRA_MORE') return `MORE-${j}-${y}-${n}`;
  return `${prefix}-${j === 'EU' ? 'IE' : j}-${y}-${n}`;
}

function preSubmissionCheck(c: InternalCase): string[] {
  const problems: string[] = [];
  const dev = state.devices.find((d) => d.udiDi === c.udiDi);
  if (!dev) problems.push('Gerät nicht im Stammdatenbestand');
  else if (!dev.registered) problems.push(`Gerät ${dev.tradeName} nicht in EUDAMED registriert (Art. 123(3)(ec))`);
  const mf = state.actors.find((a) => a.srn === MANUFACTURER_SRN);
  if (!mf || mf.status !== 'ACTIVE') problems.push('Hersteller-Actor nicht aktiv');
  if (dev) {
    const cert = state.certificates.find((x) => x.basicUdiDis.includes(dev.basicUdiDi) && x.status === 'VALID' && x.validUntil >= iso().slice(0, 10));
    if (!cert) problems.push('Kein gültiges Zertifikat');
  }
  return problems;
}

function finishSubmission(c: InternalCase, r: RegulatoryReport, sub: Submission) {
  const f = state.simFaults;
  let ack: Submission['ackCode'] = 'SUCCESS';
  const report: Submission['processingReport'] = [];
  if (f.timeout) {
    sub.status = 'FAILED';
    ack = 'ERROR';
    report.push({ entity: 'Transport', status: 'ERROR', message: 'Timeout: kein Acknowledge innerhalb SLA (Retry erschöpft)' });
  } else if (f.tokenExpired && sub.channel === 'EUDAMED') {
    ack = 'ERROR';
    report.push({ entity: 'Security', status: 'ERROR', message: 'serviceAccessToken abgelaufen' });
  } else if (f.deviceNotRegistered && sub.channel === 'EUDAMED') {
    ack = 'ERROR';
    report.push({ entity: 'Device', status: 'ERROR', message: `UDI-DI ${c.udiDi} nicht registriert` });
  } else if (f.reject) {
    ack = 'ERROR';
    report.push({ entity: 'VigilanceReport', status: 'ERROR', message: 'Pflichtfeldvalidierung fehlgeschlagen: section 4.imdrf' });
  } else {
    report.push({ entity: 'VigilanceReport', status: 'SUCCESS', message: 'Schema- und Pflichtfeldvalidierung bestanden' });
    if (!c.patientPseudonym) {
      ack = 'WARNING';
      report.push({ entity: 'Patient', status: 'WARNING', message: 'Optionale Patientenangaben fehlen' });
    }
  }
  sub.ackCode = ack;
  sub.processingReport = report;
  sub.acknowledgedAt = iso();
  if (ack !== 'ERROR') {
    sub.status = 'ACKNOWLEDGED';
    sub.eudamedReference = nextReference(r, sub.channel, sub.jurisdiction);
  } else {
    sub.status = 'FAILED';
  }
  simLog({
    messageId: uuid('ack'),
    correlationId: sub.messageId,
    direction: 'OUTBOUND',
    type: 'Acknowledge',
    serviceId: 'VIGILANCE',
    serviceOperation: 'POST',
    nodeCode: 'EUDAMED',
    ackCode: ack,
    eudamedReference: sub.eudamedReference,
    payloadXml: `<ack code="${ack}" ref="${sub.eudamedReference ?? ''}">${report.map((x) => `<entry entity="${x.entity}" status="${x.status}">${x.message}</entry>`).join('')}</ack>`,
  });
  audit({
    eventType: 'ACK_RECEIVED',
    actor: 'eudamed-gateway',
    actorType: 'SYSTEM',
    objectType: 'Submission',
    objectId: sub.id,
    summary: `${sub.channel}: ackCode ${ack}${sub.eudamedReference ? `, Referenz ${sub.eudamedReference}` : ''}`,
    payload: { evidenceHash: hashString(sub.xmlEvidence ?? '') },
  });
  const all = r.submissions;
  if (all.every((s) => s.status === 'ACKNOWLEDGED')) {
    r.status = 'ACKNOWLEDGED';
    closeDeadlines(c, ['VIGILANCE_REPORT', 'FOLLOW_UP']);
    if (r.type === 'MIR_FINAL') {
      setStatus(c, 'CLOSED', 'eudamed-gateway', 'SYSTEM');
      return;
    }
    if (r.type === 'MIR_FOLLOWUP') {
      c.deadlines.push({
        id: `DL-${c.reference}-FU${r.sequence ?? 1}`,
        caseId: c.id,
        caseReference: c.reference,
        type: 'FOLLOW_UP',
        label: 'Nächste Folge-/Abschlussmeldung (Art. 89 MDR)',
        startDate: iso(),
        dueDate: iso(now() + 30 * DAY),
        status: 'OPEN',
        escalationLevel: 0,
      });
    }
    setStatus(c, 'ACKNOWLEDGED', 'eudamed-gateway', 'SYSTEM');
  } else if (all.some((s) => s.status === 'FAILED') && all.every((s) => s.status === 'ACKNOWLEDGED' || s.status === 'FAILED')) {
    r.status = 'FAILED';
    setStatus(c, 'SUBMISSION_FAILED', 'eudamed-gateway', 'SYSTEM');
  }
}

function doSubmit(caseId: string, reportId: string, sync = false): RegulatoryReport {
  const me = requireRole('RAReviewer', 'PRRC');
  const { c, r } = findReport(caseId, reportId);
  if (r.status !== 'APPROVED') throw new ApiError(409, 'Übermittlung erst nach Vier-Augen-Freigabe möglich.');
  const problems = preSubmissionCheck(c);
  if (problems.length) {
    audit({ eventType: 'PRECHECK_FAILED', actor: 'eudamed-gateway', actorType: 'SYSTEM', objectType: 'RegulatoryReport', objectId: r.id, summary: problems.join('; ') });
    throw new ApiError(422, `Pre-Submission-Check fehlgeschlagen: ${problems.join('; ')}`);
  }
  r.submissions = [];
  for (const channel of r.channels) {
    const j = r.jurisdictions.find((x) => (channel === 'HPRA' ? x === 'IE' : channel === 'MHRA_MORE' ? x === 'GB' || x === 'NI' : x === 'EU' || x === 'IE')) ?? r.jurisdictions[0];
    state.counters.sub++;
    const sub: Submission = {
      id: `SUB-${state.counters.sub.toString().padStart(4, '0')}`,
      reportId: r.id,
      channel,
      jurisdiction: j,
      messageId: uuid('msg' + r.id + channel),
      correlationId: uuid('corr' + c.id),
      status: 'SENT',
      ackCode: null,
      submittedAt: iso(),
    };
    sub.xmlEvidence = buildXml(r, sub);
    r.submissions.push(sub);
    simLog({
      messageId: sub.messageId,
      correlationId: sub.correlationId,
      direction: 'INBOUND',
      type: 'Push',
      serviceId: r.type === 'PSUR' ? 'PSUR' : 'VIGILANCE',
      serviceOperation: 'POST',
      nodeCode: MANUFACTURER_SRN,
      nodeId: 'EXAMPLEIMPLANT-AP-01',
      payloadXml: sub.xmlEvidence,
    });
    audit({
      eventType: 'SUBMISSION_SENT',
      actor: me.id,
      actorType: 'HUMAN',
      objectType: 'Submission',
      objectId: sub.id,
      summary: `${r.type} über ${channel} (${j}) gesendet, messageID ${sub.messageId}`,
      payload: { evidenceHash: hashString(sub.xmlEvidence) },
    });
  }
  r.status = 'SUBMITTED';
  setStatus(c, 'SUBMITTED', me.id);
  const complete = () => {
    for (const sub of r.submissions) if (sub.status === 'SENT') finishSubmission(c, r, sub);
  };
  if (sync || state.simFaults.latencyMs <= 0) complete();
  else setTimeout(complete, state.simFaults.latencyMs);
  return r;
}

// ---------------------------------------------------------------- Lesemodelle
function getInternal(id: string): InternalCase {
  const c = state.cases.find((x) => x.id === id || x.reference === id);
  if (!c) throw new ApiError(404, `Fall ${id} nicht gefunden.`);
  return c;
}

function publicCase(c: InternalCase): CaseDetail {
  const { _input, _clusterKey, _firstDecisionAt, _fieldMeta, _runVersion, _runOverrides, _history, _resetWarning, _extractionHint, _pendingDays, ...rest } = c;
  void _pendingDays;
  void _runVersion;
  void _runOverrides;
  void _history;
  void _resetWarning;
  void _extractionHint;
  void _input;
  void _clusterKey;
  void _firstDecisionAt;
  void _fieldMeta;
  const me = currentUserForMock();
  const links = c.links ?? [];
  return {
    ...rest,
    deadlines: c.deadlines.map(decorateDeadline),
    nextDeadline: nextDeadline(c),
    canRerunAi: canRerunAi(c),
    canRerun: canRerunAi(c),
    pipelineRuns: pipelineRuns(c),
    aiRunHistory: runHistory(c),
    rerunSteps: [...RERUN_STEPS],
    canRerunExtraction: canRerunExtraction(c),
    rerunExtractionHint: rerunExtractionHint(c),
    rerunAiHint: rerunAiHint(c),
    reviewResetWarning: reviewResetWarning(c),
    canAddDocument:
      ['MedicalReviewer', 'RAReviewer', 'Admin'].some((r) => me.roles.includes(r as Role)) && EDITABLE_STATUSES.includes(c.status),
    processSteps: processSteps(c),
    caseFields: caseFields(c),
    canEditFields:
      ['MedicalReviewer', 'RAReviewer', 'Admin'].some((r) => me.roles.includes(r as Role)) && EDITABLE_STATUSES.includes(c.status),
    links,
    countedInStatistics: !links.some((l) => l.status === 'ACTIVE' && l.linkType === 'DUPLICATE_OF' && l.targetType === 'CASE'),
    reports: c.reports.map(publicReport),
    awareness: awarenessOf(c),
    deadlineProtection: publicProtection(c, me),
    missingInformationItems: c.missingInformationItems ?? [],
    informationStatus: informationStatusOf(c),
    informationRequests: c.informationRequests ?? [],
    awarenessClarification: c.awarenessClarification ?? { required: false, status: 'NOT_REQUIRED' },
    canResolveAwarenessClarification:
      (c.awarenessClarification?.status === 'PENDING' || c.awarenessClarification?.status === 'RESOLVED') &&
      me.roles.some((r) => r === 'RAReviewer' || r === 'PRRC') &&
      CLARIFICATION_STATUSES.includes(c.status),
    alreadyReported: c.alreadyReported ?? null,
  };
}

function summary(c: InternalCase): CaseSummary {
  return {
    id: c.id,
    reference: c.reference,
    title: c.title,
    status: c.status,
    jurisdiction: c.jurisdiction,
    deviceFamily: c.deviceFamily,
    deviceName: c.deviceName,
    udiDi: c.udiDi,
    lot: c.lot,
    criticality: c.criticality,
    serious: c.serious,
    awarenessDate: c.awarenessDate,
    nextDeadline: nextDeadline(c),
    signalCount: c.signals.length,
    createdAt: c.createdAt,
    updatedAt: c.updatedAt,
    aiStatus: c.aiStatus,
    failedAgents: c.failedAgents,
    failsafeReason: c.failsafeReason ?? null,
    canRerunAi: canRerunAi(c),
    manualAssessmentRequired: c.manualAssessmentRequired,
    deadlineRelaxationPending: !!c.deadlineProtection?.pendingRelaxation,
    dissentResolutionPending: !!c.medicalAssessment?.dissent?.resolutionRequired && !c.medicalAssessment.dissent.humanResolution,
    informationStatus: informationStatusOf(c),
    awarenessClarificationPending: c.awarenessClarification?.status === 'PENDING',
    sphtReviewRequired: !!c.criticalityProposal?.sphtCheck?.decisionRequired,
  };
}

function allDeadlines(): Deadline[] {
  return [...state.cases.flatMap((c) => c.deadlines), ...state.extraDeadlines].map(decorateDeadline);
}

function alerts(): Alert[] {
  return allDeadlines()
    .filter((d) => (d.status === 'OPEN' || d.status === 'BREACHED') && (d.escalationLevel >= 1 || d.status === 'BREACHED'))
    .sort((a, b) => (b.consumedPct ?? 0) - (a.consumedPct ?? 0))
    .map((d) => {
      const level: Alert['level'] = d.status === 'BREACHED' || d.escalationLevel === 3 ? 'CRITICAL' : d.escalationLevel === 2 ? 'WARNING' : 'INFO';
      const what = d.caseReference ? `Fall ${d.caseReference}` : d.label ?? d.type;
      const msg =
        d.status === 'BREACHED'
          ? `${what}: Frist überschritten (${d.label ?? d.type})!`
          : level === 'CRITICAL'
            ? `${what}: ${d.consumedPct} % der Frist verbraucht – kritischer Alarm`
            : level === 'WARNING'
              ? `${what}: ${d.consumedPct} % der Frist verbraucht – Eskalation an PRRC`
              : `${what}: ${d.consumedPct} % der Frist verbraucht – Hinweis`;
      return { id: `AL-${d.id}`, level, message: msg, caseId: d.caseId ?? null, deadlineId: d.id, createdAt: iso(), agent: 'deadline-watch' };
    });
}

function kpis(): DashboardKpis {
  const open = state.cases.filter((c) => !['CLOSED', 'CLOSED_NOT_REPORTABLE', 'ACKNOWLEDGED'].includes(c.status));
  const byStatus: DashboardKpis['openCasesByStatus'] = {};
  for (const c of open) byStatus[c.status] = (byStatus[c.status] ?? 0) + 1;
  const durations = state.cases
    .filter((c) => c._firstDecisionAt)
    .map((c) => (new Date(c._firstDecisionAt!).getTime() - new Date(c.awarenessDate).getTime()) / 3_600_000)
    .sort((a, b) => a - b);
  const median = durations.length ? durations[Math.floor(durations.length / 2)] : null;
  const medDecisions = state.cases.flatMap((c) => c.reviewDecisions.filter((d) => d.role === 'MedicalReviewer' && d.action !== 'REQUEST_INFO'));
  const overrides = medDecisions.filter((d) => d.action === 'ACCEPT_WITH_CHANGES').length;
  const subs = state.cases.flatMap((c) => c.reports.flatMap((r) => r.submissions));
  const byAck: DashboardKpis['submissionsByAckCode'] = {};
  for (const s of subs) if (s.ackCode) byAck[s.ackCode] = (byAck[s.ackCode] ?? 0) + 1;
  const dls = allDeadlines();
  return {
    openCasesByStatus: byStatus,
    openCasesTotal: open.length,
    signalToDecisionHoursMedian: median !== null ? Math.round(median * 10) / 10 : null,
    deadlinesAtRisk: dls.filter((d) => d.status === 'OPEN' && d.escalationLevel >= 2).length,
    deadlinesBreached: dls.filter((d) => d.status === 'BREACHED').length,
    overrideRatePct: medDecisions.length ? Math.round((overrides / medDecisions.length) * 1000) / 10 : null,
    submissionsTotal: subs.length,
    submissionsByAckCode: byAck,
    signalsLast30Days: state.signals.filter((s) => now() - new Date(s.receivedAt).getTime() < 30 * DAY).length,
  };
}

function filterCases(f: CaseFilters = {}): CaseSummary[] {
  return state.cases
    .map(summary)
    .filter((c) => !f.status || c.status === f.status)
    .filter((c) => !f.jurisdiction || c.jurisdiction === f.jurisdiction)
    .filter((c) => !f.deviceFamily || c.deviceFamily === f.deviceFamily)
    .filter((c) => !f.criticality || c.criticality === f.criticality)
    .filter(
      (c) =>
        f.deadlineWithinDays === undefined ||
        f.deadlineWithinDays === '' ||
        (!!c.nextDeadline && new Date(c.nextDeadline.dueDate).getTime() - now() <= Number(f.deadlineWithinDays) * DAY),
    )
    .filter((c) => !f.q || `${c.reference} ${c.title} ${c.deviceName} ${c.lot ?? ''}`.toLowerCase().includes(f.q.toLowerCase()))
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}

// ---------------------------------------------------------------- Periodische Reports
const FAMILY_NAMES: Record<string, string> = {
  HEART_VALVE: 'AortaValve TX',
  STENT: 'Jelmoran DES',
  HIP: 'Gelvaro Pro',
  KNEE: 'Lorvinta',
  SPINE: 'SpinaDisc C',
  ICD: 'Dunvoral ICD',
};

function genPeriodic(type: PeriodicReportType, req: PeriodicReportRequest): PeriodicReport {
  state.counters.periodic++;
  const casesF = state.cases.filter((c) => c.deviceFamily === req.deviceFamily);
  const base = req.deviceFamily === 'HIP' ? 0.8 : req.deviceFamily === 'ICD' ? 0.15 : 0.5;
  const threshold = +(base * 2).toFixed(2);
  const series = ['Q1/25', 'Q2/25', 'Q3/25', 'Q4/25', 'Q1/26', 'Q2/26', 'Q3/26', 'Q4/26'].map((p, i) => {
    const bump = req.deviceFamily === 'HIP' && i === 7 ? 2.4 : req.deviceFamily === 'ICD' && i === 7 ? 1.4 : 0;
    const value = +(base * (0.85 + ((i * 7) % 5) / 15) + bump).toFixed(2);
    return { period: p, value, baseline: base, threshold, breach: value > threshold };
  });
  const breach = series.some((s) => s.breach);
  const lineageTag = `data@${iso().slice(0, 10)}|plan=PMS-PLAN-2026.2|seed=${hashString(req.deviceFamily + type).slice(0, 8)}`;
  const name = FAMILY_NAMES[req.deviceFamily];
  const tableRows = casesF.map((c) => [
    c.reference,
    c.medicalAssessment?.imdrfCodes.map((x) => x.code).join(', ') ?? '–',
    c.criticality ?? '–',
    c.status,
  ]);
  const r: PeriodicReport = {
    id: `${type}-${state.counters.periodic.toString().padStart(3, '0')}`,
    type,
    deviceFamily: req.deviceFamily,
    periodFrom: req.periodFrom,
    periodTo: req.periodTo,
    status: 'DRAFT',
    generatedAt: iso(),
    pmsPlanVersion: 'PMS-PLAN-2026.2',
    lineageTag,
    indicator: req.indicator || (type === 'TREND' ? `Nicht-schwerw. Vorkommnisse je 1.000 Implantate (${name})` : undefined),
    method: type === 'TREND' ? 'Poisson-Exakttest + CUSUM, Baseline 8 Quartale' : undefined,
    breach: type === 'TREND' ? breach : undefined,
    series,
    summary:
      type === 'TREND'
        ? breach
          ? `Signifikanter Anstieg im letzten Quartal (Schwelle ${threshold} überschritten) → Trendmeldung nach Art. 88 empfohlen.`
          : 'Keine Schwellwertverletzung im Beobachtungszeitraum.'
        : type === 'PSR'
          ? `Periodischer Sammelbericht ${name}: ${casesF.length} gleichartige, bekannte Vorkommnisse (Vereinbarung mit Behörde vorausgesetzt).`
          : `PSUR-Entwurf ${name} ${req.periodFrom} – ${req.periodTo}. Nutzen-Risiko-Schlussfolgerung als KI-Entwurf, Freigabe durch PRRC (Vier-Augen).`,
    tables: [
      { title: 'Vorkommnisse (IMDRF)', columns: ['Fall', 'IMDRF', 'Kategorie', 'Status'], rows: tableRows },
      ...(type === 'PSUR'
        ? [
            {
              title: 'Verkaufszahlen / Population',
              columns: ['Markt', 'Implantate im Zeitraum', 'Kumuliert'],
              rows: [
                ['EU', 3120, 14250],
                ['IE', 410, 1880],
                ['GB', 650, 2960],
                ['NI', 95, 410],
              ],
            },
          ]
        : []),
    ],
    sections:
      type === 'PSUR'
        ? [
            { title: '1 Zusammenfassung', content: `Im Berichtszeitraum ${casesF.length} Fälle für ${name}.` },
            { title: '2 Trends & Signale', content: breach ? 'Schwellwertverletzung im letzten Quartal, siehe MTR.' : 'Keine Trendverletzung.' },
            { title: '3 FSCA / CAPA', content: casesF.some((c) => c.reports.some((r) => r.type === 'FSCA')) ? 'FSCA eingeleitet.' : 'Keine FSCA im Zeitraum.' },
            { title: '4 Literatur & PMCF', content: 'Literaturrecherche über Foundry IQ; PMCF-Studie PMCF-01 laufend.' },
            { title: '5 Nutzen-Risiko-Schlussfolgerung (KI-Entwurf)', content: 'Das Nutzen-Risiko-Verhältnis bleibt positiv; Überwachung der identifizierten Signale fortsetzen. [Entwurf – PRRC-Freigabe erforderlich]' },
          ]
        : undefined,
  };
  state.periodic.unshift(r);
  audit({ eventType: 'PERIODIC_REPORT_GENERATED', actor: 'regulatory-reporting', actorType: 'AGENT', objectType: 'PeriodicReport', objectId: r.id, summary: `${type} ${name} ${req.periodFrom}–${req.periodTo}` });
  return r;
}

// ---------------------------------------------------------------- API-Vertrag v2 (Fail-safe, Felder, Quellen, Links, Wissensbasis, PDF)
const EDITABLE_STATUSES: CaseStatus[] = ['AI_FAILED', 'MEDICAL_REVIEW', 'INFO_REQUESTED', 'DEFERRED', 'RA_REVIEW'];
const AI_RERUN_MS = 4000;

function markAiFailed(c: InternalCase, reason: FailsafeReason) {
  c.aiStatus = 'FAILED';
  c.failsafeReason = reason;
  c.failedAgents = reason === 'MANUAL_EXTRACTION' ? ['signal_intake'] : ['medical_assessment'];
  const lastSig = c.signals[c.signals.length - 1];
  if (reason === 'MANUAL_EXTRACTION' && lastSig)
    lastSig.processingErrors = [{ step: 'EXTRACTION', status: 'MANUAL', at: lastSig.receivedAt, runVersion: 1, ...NO_TEXT_LAYER_ERROR }];
  c.medicalAssessment = null;
  c.rationale = null;
  c.rationaleSections = null;
  c.correlations = null;
  c.risk = null;
  c.criticalityProposal = null;
  c.criticality = null;
  audit({
    eventType: 'AGENT_RUN',
    actor: c.failedAgents[0],
    actorType: 'AGENT',
    objectType: 'Case',
    objectId: c.id,
    summary:
      reason === 'MANUAL_EXTRACTION'
        ? 'Extraktion fehlgeschlagen (Scan ohne Text) – Fail-safe: manuelle Bewertung erforderlich'
        : 'KI-Agent fehlgeschlagen (Timeout) – Fail-safe: Fall bleibt prüfbar ohne KI-Vorschlag',
  });
  setStatus(c, 'AI_FAILED', 'workflow', 'SYSTEM');
}

function canRerunAi(c: InternalCase): boolean {
  if (c.aiStatus === 'RUNNING') return false;
  return c.status === 'AI_FAILED' || (c.status === 'MEDICAL_REVIEW' && !c.reviewDecisions.some((d) => d.role === 'MedicalReviewer'));
}

// ---------------------------------------------------------------- §9 Paket K: Pipeline-Läufe, Fehlerdetails, Re-Runs
const RERUN_STEPS = ['INTAKE', 'MEDICAL', 'CORRELATION', 'RISK'] as const;
const PIPELINE_DEFS: { step: PipelineStep; agent: string; label: string; model?: string; reasoningEffort?: string }[] = [
  { step: 'EXTRACTION', agent: 'extraction', label: 'Extraktion' },
  { step: 'INTAKE', agent: 'signal_intake', label: 'Signal-Intake', model: 'gpt-4.1-mini (Mock)' },
  { step: 'MEDICAL', agent: 'medical_assessment', label: 'Medizinische Bewertung', model: 'o4-mini (Mock)', reasoningEffort: 'medium' },
  { step: 'VERIFIER', agent: 'verifier', label: 'Verifier', model: 'o4-mini (Mock)', reasoningEffort: 'low' },
  { step: 'CORRELATION', agent: 'correlation', label: 'Korrelation', model: 'gpt-4.1-mini (Mock)' },
  { step: 'RISK', agent: 'risk_statistics', label: 'Risiko & Kritikalität', model: 'gpt-4.1-mini (Mock)' },
];

const NO_TEXT_LAYER_ERROR: PipelineError = {
  type: 'NO_TEXT_LAYER',
  typeLabel: 'Kein Textlayer',
  messageDe: 'Das Dokument enthält keinen maschinenlesbaren Text (Scan/Bild). Die Felder müssen manuell erfasst werden.',
  recommendationDe: 'Felder manuell erfassen oder ein lesbares Folgedokument hinzufügen und „Extraktion neu starten“.',
  recommendedAction: 'EDIT_FIELDS',
  technical: 'pdf_text_layer=false; ocr=disabled (Content Understanding nicht aktiviert); pages=1',
};

function pipelineRuns(c: InternalCase): PipelineRun[] {
  const version = c._runVersion ?? 1;
  const running = c.aiStatus === 'RUNNING';
  const manualExtraction = c.aiStatus === 'FAILED' && c.failsafeReason === 'MANUAL_EXTRACTION';
  const agentFailure = c.aiStatus === 'FAILED' && !manualExtraction;
  let failedSeen = false;
  return PIPELINE_DEFS.map((d, i) => {
    const run: PipelineRun = {
      step: d.step,
      agent: d.agent,
      label: d.label,
      status: 'OK',
      runVersion: version,
      at: c.updatedAt ?? c.createdAt,
      model: d.model ?? null,
      reasoningEffort: d.reasoningEffort ?? null,
      provider: d.model ? 'azure-openai' : null,
      method: d.step === 'EXTRACTION' ? 'text' : null,
      error: null,
    };
    if (running) run.status = i === 0 ? 'OK' : i === 1 ? 'RUNNING' : 'NOT_RUN';
    else if (manualExtraction) {
      if (i === 0) Object.assign(run, { status: 'MANUAL', method: 'manual', error: NO_TEXT_LAYER_ERROR });
      else run.status = 'NOT_RUN';
    } else if (agentFailure) {
      if (d.step === 'MEDICAL')
        Object.assign(run, {
          status: 'FAILED',
          error: {
            type: 'TIMEOUT',
            typeLabel: 'Zeitüberschreitung',
            messageDe: 'Der KI-Agent hat nicht rechtzeitig geantwortet.',
            recommendationDe: '„KI-Bewertung neu starten“ oder den Fall manuell bewerten.',
            recommendedAction: 'RERUN_AI',
            technical: 'TimeoutError: medical_assessment exceeded 120s',
          },
        });
      else if (i > 2) run.status = 'NOT_RUN';
    }
    const o = c._runOverrides?.[d.step];
    if (o) Object.assign(run, o);
    if (failedSeen && !o && run.status === 'OK') run.status = 'NOT_RUN';
    if (run.status === 'FAILED') failedSeen = true;
    return run;
  });
}

function aiResultOf(c: InternalCase): AiRunResult {
  return {
    category: c.criticalityProposal?.category ?? null,
    severity: c.medicalAssessment?.harmSeverity ?? null,
    deadlineDays: c.criticalityProposal?.deadlineDays ?? null,
    failedAgents: c.failedAgents ?? [],
  };
}

function ensureHistory(c: InternalCase): AiRunVersion[] {
  if (!c._history) {
    c._history = [
      {
        version: 1,
        kind: 'INITIAL',
        fromStep: null,
        requestedAt: c.createdAt,
        requestedBy: 'system',
        justification: null,
        status: c.aiStatus === 'FAILED' ? 'FAILED' : c.aiStatus === 'RUNNING' ? 'RUNNING' : 'COMPLETED',
        reviewReset: false,
        humanAuthoritative: [],
        result: aiResultOf(c),
        diff: [],
      },
    ];
    c._runVersion = 1;
  }
  return c._history;
}

function runHistory(c: InternalCase): AiRunVersion[] {
  const h = ensureHistory(c);
  const current = c._runVersion ?? h[h.length - 1].version;
  return h.map((v) => ({ ...v, current: v.version === current }));
}

function canRerunExtraction(c: InternalCase): boolean {
  return c.aiStatus !== 'RUNNING' && EDITABLE_STATUSES.includes(c.status) && c.status !== 'RA_REVIEW';
}

function rerunExtractionHint(c: InternalCase): string | null {
  if (c.aiStatus === 'RUNNING') return 'Ein Lauf ist bereits aktiv.';
  if (!canRerunExtraction(c)) return `Neu-Extraktion ist im Status ${c.status} nicht möglich.`;
  if (c._extractionHint) return c._extractionHint;
  if (c.failsafeReason === 'MANUAL_EXTRACTION' || c._runOverrides?.EXTRACTION?.status === 'MANUAL')
    return 'Extraktion war manuell (kein Textlayer) – nach Hinzufügen eines lesbaren Dokuments neu starten.';
  return 'Liest alle Dokumente neu ein und startet anschließend die KI-Bewertung vollständig neu.';
}

function rerunAiHint(c: InternalCase): string | null {
  if (c.aiStatus === 'RUNNING') return 'Ein Lauf ist bereits aktiv.';
  if (!canRerunAi(c)) return `KI-Bewertung kann im Status ${c.status} nicht neu gestartet werden.`;
  return 'Verwendet die vorhandenen extrahierten Felder; manuell korrigierte Felder bleiben maßgeblich.';
}

function reviewResetWarning(c: InternalCase): string | null {
  if (c._resetWarning) return c._resetWarning;
  if (c.reviewDecisions.length > 0 && c.status !== 'AI_FAILED')
    return 'Für diesen Fall liegt bereits eine Review-Entscheidung vor. Ein Neustart setzt die Review-Entscheidung zurück; der Fall muss erneut geprüft werden.';
  return null;
}

function requireResetConfirmation(c: InternalCase, confirm?: boolean): boolean {
  const warning = reviewResetWarning(c);
  if (!warning) return false;
  if (!confirm)
    throw new ApiError(409, 'review reset confirmation required', undefined, warning, 'REVIEW_RESET_CONFIRMATION_REQUIRED', {
      code: 'REVIEW_RESET_CONFIRMATION_REQUIRED',
      detailDe: warning,
    });
  return true;
}

function startRerun(
  c: InternalCase,
  me: Me,
  kind: AiRunVersion['kind'],
  fromStep: string | null,
  justification: string,
  reset: boolean,
) {
  const h = ensureHistory(c);
  const prev = h[h.length - 1];
  const version = prev.version + 1;
  const humanAuthoritative = Object.keys(c._fieldMeta ?? {});
  const entry: AiRunVersion = {
    version,
    kind,
    fromStep,
    requestedAt: iso(),
    requestedBy: me.id,
    justification: justification.trim(),
    status: 'RUNNING',
    reviewReset: reset,
    humanAuthoritative,
    result: null,
    diff: [],
  };
  h.push(entry);
  c._runVersion = version;
  if (reset) {
    c._resetWarning = null;
    c.reviewDecisions = [];
    c.reportability = null as unknown as CaseDetail['reportability'];
    audit({ eventType: 'REVIEW_RESET', actor: me.id, actorType: 'HUMAN', objectType: 'Case', objectId: c.id, summary: 'Review-Entscheidung durch Neustart zurückgesetzt' });
  }
  setStatus(c, 'TRIAGED', me.id);
  c.aiStatus = 'RUNNING';
  c.failedAgents = [];
  const ref = c;
  const storeAtStart = state;
  setTimeout(() => {
    if (state !== storeAtStart || ref.aiStatus !== 'RUNNING') return;
    ref.failsafeReason = null;
    ref.manualAssessmentRequired = false;
    ref._runOverrides = undefined;
    assess(ref, ref._input, detectDevice(ref._input), Math.max(1, ref.signals.filter((s) => s.status !== 'DUPLICATE').length));
    ref.aiStatus = 'COMPLETED';
    entry.status = 'COMPLETED';
    entry.result = aiResultOf(ref);
    const before = prev.result ?? null;
    const after = entry.result;
    const labels: Record<string, string> = { category: 'Kritikalität', deadlineDays: 'Meldefrist (Tage)', severity: 'Schweregrad' };
    entry.diff = (['category', 'deadlineDays', 'severity'] as const)
      .filter((k) => (before?.[k] ?? null) !== (after[k] ?? null))
      .map((k) => ({ field: k, label: labels[k], before: before?.[k] ?? null, after: after[k] ?? null }));
    setStatus(ref, 'AI_ASSESSED', 'workflow', 'SYSTEM');
    setStatus(ref, 'MEDICAL_REVIEW', 'workflow', 'SYSTEM');
  }, AI_RERUN_MS);
}

function requireJustification(justification: string) {
  if (!justification || justification.trim().length < 5) throw new ApiError(422, 'justification required', undefined, 'Begründung ist ein Pflichtfeld (mind. 5 Zeichen).');
}

function doRerunExtraction(id: string, justification: string, opts?: RerunExtractionOptions): CaseDetail {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'Admin');
  const c = getInternal(id);
  requireJustification(justification);
  if (!canRerunExtraction(c)) {
    throw new ApiError(409, `invalid transition: extraction rerun not allowed in status ${c.status}`, undefined, `Extraktion kann im Status ${c.status} nicht neu gestartet werden.`);
  }
  const reset = requireResetConfirmation(c, opts?.confirmResetReview);
  audit({ eventType: 'EXTRACTION_RERUN_REQUESTED', actor: me.id, actorType: 'HUMAN', objectType: 'Case', objectId: c.id, summary: `Extraktion neu gestartet: ${justification.trim()}` });
  for (const s of c.signals) s.processingErrors = [];
  c._extractionHint = null;
  startRerun(c, me, 'EXTRACTION_RERUN', 'EXTRACTION', justification, reset);
  return publicCase(c);
}

function doAddCaseDocument(id: string, file: File, meta: AddCaseDocumentMeta): AddCaseDocumentResponse {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'Admin');
  const c = getInternal(id);
  requireJustification(meta?.justification);
  if (!file) throw new ApiError(422, 'file required', undefined, 'Bitte eine Datei auswählen.');
  if (!EDITABLE_STATUSES.includes(c.status)) {
    throw new ApiError(409, `document not allowed in status ${c.status}`, undefined, `Im Status ${c.status} können keine Folgedokumente hinzugefügt werden.`);
  }
  state.counters.signal++;
  const sigId = `SIG-${state.counters.signal.toString().padStart(4, '0')}`;
  const sourceType = (meta.sourceType as SignalCreate['sourceType']) || c._input.sourceType;
  const signal: Signal = {
    id: sigId,
    sourceType,
    title: `Folgedokument: ${file.name}`,
    narrative: meta.justification.trim(),
    jurisdiction: c.jurisdiction,
    awarenessDate: iso(),
    receivedAt: iso(),
    status: 'PROCESSED',
    caseId: c.id,
    linkType: 'FOLLOW_UP',
    extractedFields: [],
    deviceUdiDi: c.udiDi ?? undefined,
    lot: c.lot ?? undefined,
    documents: [{ id: `${sigId}-DOC1`, fileName: file.name, contentType: file.type || 'application/octet-stream', sizeBytes: file.size }],
  };
  state.signals.push(signal);
  docBlobs.set(sigId, file);
  c.signals.push(signal);
  c.signalCount = c.signals.length;
  c._extractionHint = 'Neues Folgedokument hinzugefügt – „Extraktion neu starten“ empfohlen.';
  const fulfilled = (meta.fulfillsItems ?? []).filter(Boolean);
  if (fulfilled.length) {
    for (const it of c.missingInformationItems ?? []) {
      if (fulfilled.includes(it.key) && it.status !== 'RECEIVED') {
        it.status = 'RECEIVED';
        it.receivedAt = iso();
      }
    }
    if (c.status === 'INFO_REQUESTED') setStatus(c, 'MEDICAL_REVIEW', me.id);
  }
  audit({
    eventType: 'FOLLOWUP_DOCUMENT_ADDED',
    actor: me.id,
    actorType: 'HUMAN',
    objectType: 'Case',
    objectId: c.id,
    summary: `Folgedokument ${file.name} (${sigId}) hinzugefügt: ${meta.justification.trim()}`,
  });
  return { signal, case: publicCase(c) };
}

const STEP_DEFS: [string, string][] = [
  ['SIGNAL_RECEIVED', 'Signal eingegangen'],
  ['EXTRACTION', 'Extraktion'],
  ['AI_MEDICAL', 'KI-Medizinbewertung'],
  ['CORRELATION', 'Korrelation'],
  ['RISK_DEADLINE', 'Risiko & Frist'],
  ['MEDICAL_REVIEW', 'Medical Review'],
  ['RA_REVIEW', 'RA Review'],
  ['REPORT_APPROVAL', 'Meldung & Freigabe'],
  ['SUBMISSION', 'Übermittlung'],
  ['ACK_CLOSED', 'Quittung / Abschluss'],
];

function processSteps(c: InternalCase): ProcessStep[] {
  const ids = new Set<string>([c.id, ...c.signals.map((s) => s.id), ...c.reviewDecisions.map((d) => d.id), ...c.reports.map((r) => r.id)]);
  const evs = state.audit.filter((e) => ids.has(e.objectId));
  const last = (pred: (e: AuditEvent) => boolean) => [...evs].reverse().find(pred);
  const evFor: Record<string, AuditEvent | undefined> = {
    SIGNAL_RECEIVED: evs.find((e) => e.eventType === 'SIGNAL_RECEIVED'),
    EXTRACTION: evs.find((e) => e.eventType === 'AGENT_RUN' && e.actor === 'signal-intake-triage'),
    AI_MEDICAL: last((e) => e.eventType === 'AGENT_RUN' && e.actor === 'medical-assessment'),
    CORRELATION: last((e) => e.eventType === 'AGENT_RUN' && e.actor === 'correlation-signal-detection'),
    RISK_DEADLINE: last((e) => e.eventType === 'AGENT_RUN' && e.actor === 'risk-criticality'),
    MEDICAL_REVIEW: last((e) => e.eventType === 'MEDICAL_REVIEW'),
    RA_REVIEW: last((e) => e.eventType === 'RA_REVIEW'),
    REPORT_APPROVAL: last((e) => e.eventType === 'REPORT_APPROVED'),
    SUBMISSION: last((e) => e.eventType === 'SUBMISSION_SENT'),
    ACK_CLOSED: last((e) => e.eventType === 'ACK_RECEIVED'),
  };
  const activeIdx: Partial<Record<CaseStatus, number>> = {
    RECEIVED: 1,
    TRIAGED: 2,
    AI_ASSESSED: 2,
    AI_FAILED: 5,
    MEDICAL_REVIEW: 5,
    DEFERRED: 5,
    INFO_REQUESTED: 5,
    RA_REVIEW: 6,
    REPORT_DRAFTED: 7,
    SUBMISSION_APPROVED: 8,
    SUBMITTED: 9,
    SUBMISSION_FAILED: 8,
    ACKNOWLEDGED: 10,
    CLOSED: 10,
    CLOSED_NOT_REPORTABLE: 7,
  };
  const idx = activeIdx[c.status] ?? 0;
  const aiFailed = c.aiStatus === 'FAILED' || c.manualAssessmentRequired;
  return STEP_DEFS.map(([key, label], i) => {
    const ev = evFor[key];
    const step: ProcessStep = { key, label, status: i < idx ? 'done' : i === idx ? 'active' : 'open', at: null, actor: null, detail: null };
    if (step.status === 'done' && ev) {
      step.at = ev.timestamp;
      step.actor = ev.actor;
    }
    if (aiFailed && i >= 1 && i <= 4) {
      const extractionFailed = c.failsafeReason === 'MANUAL_EXTRACTION';
      if (i === 1) {
        step.status = extractionFailed ? 'error' : 'done';
        if (extractionFailed) step.detail = 'Scan ohne Text – manuelle Extraktion';
      } else if (i === 2) {
        step.status = c.aiStatus === 'RUNNING' ? 'active' : 'error';
        step.detail = c.aiStatus === 'RUNNING' ? 'läuft erneut' : `fehlgeschlagen: ${(c.failedAgents ?? []).join(', ') || 'KI'}`;
      } else step.status = 'skipped';
    }
    if (c.aiStatus === 'RUNNING' && i === 2) {
      step.status = 'active';
      step.detail = 'KI-Analyse läuft';
    }
    if (key === 'MEDICAL_REVIEW' && step.status === 'active') {
      if (c.status === 'DEFERRED') step.detail = 'Zurückgestellt';
      else if (c.status === 'INFO_REQUESTED') step.detail = 'Informationen nachgefordert';
      else if (c.status === 'AI_FAILED') step.status = 'open';
    }
    if (c.status === 'CLOSED_NOT_REPORTABLE' && i >= 7) {
      step.status = 'skipped';
      if (key === 'ACK_CLOSED') step.detail = 'Geschlossen – nicht meldepflichtig';
    }
    if (c.status === 'SUBMISSION_FAILED' && key === 'SUBMISSION') {
      step.status = 'error';
      step.detail = 'Übermittlung fehlgeschlagen';
    }
    return step;
  });
}

const FIELD_LABELS: Record<string, string> = {
  udiDi: 'UDI-DI',
  lotNumber: 'Los-/Chargennummer',
  deviceName: 'Produkt',
  deviceFamily: 'Produktfamilie',
  implantDate: 'Implantationsdatum',
  eventDate: 'Ereignisdatum',
  awarenessDate: 'Kenntnisdatum',
  patientAge: 'Patientenalter',
  patientSex: 'Geschlecht',
  outcome: 'Outcome',
  jurisdiction: 'Jurisdiktion',
  country: 'Land',
  reporter: 'Melder',
};
const INTAKE_NAME: Record<string, string> = { lotNumber: 'lot' };
const COUNTRY: Record<Jurisdiction, string> = { EU: 'DE', IE: 'IE', GB: 'GB', NI: 'GB-NIR' };

function rawFieldValue(c: InternalCase, key: string): unknown {
  const i = c._input;
  switch (key) {
    case 'udiDi':
      return c.udiDi ?? null;
    case 'lotNumber':
      return c.lot ?? null;
    case 'deviceName':
      return c.deviceName;
    case 'deviceFamily':
      return c.deviceFamily;
    case 'implantDate':
      return (i.implantDate as string | undefined) ?? null;
    case 'eventDate':
      return i.eventDate?.slice(0, 10) ?? null;
    case 'awarenessDate':
      return c.awarenessDate.slice(0, 10);
    case 'patientAge':
      return i.patient?.ageYears ?? null;
    case 'patientSex':
      return i.patient?.sex ?? null;
    case 'outcome':
      return i.outcome ?? null;
    case 'jurisdiction':
      return c.jurisdiction;
    case 'country':
      return (i.country as string | undefined) ?? COUNTRY[c.jurisdiction];
    case 'reporter':
      return i.reporter ?? null;
  }
  return null;
}

function quoteFor(text: string, value: unknown): string | null {
  if (value === null || value === undefined || value === '') return null;
  const v = String(value);
  const pos = text.toLowerCase().indexOf(v.toLowerCase());
  if (pos < 0) return null;
  const start = Math.max(0, text.lastIndexOf(' ', Math.max(0, pos - 30)) + 1);
  const end = Math.min(text.length, pos + v.length + 30);
  return text.slice(start, end).trim();
}

function caseFields(c: InternalCase): Record<string, CaseField> {
  const lead = c.signals[0];
  const fromDocument = !!lead?.documents?.some((d) => d.contentType !== 'application/json');
  const text = c._input.narrative ?? '';
  const out: Record<string, CaseField> = {};
  for (const key of Object.keys(FIELD_LABELS)) {
    const value = rawFieldValue(c, key);
    const meta = c._fieldMeta?.[key];
    const ex = lead?.extractedFields?.find((f) => f.name === (INTAKE_NAME[key] ?? key));
    const readonly = key === 'deviceName' || key === 'deviceFamily';
    out[key] = {
      value,
      label: FIELD_LABELS[key],
      editable: !readonly,
      origin: meta ? 'MANUAL' : value === null || value === undefined ? 'NONE' : fromDocument ? 'AI' : 'SUBMITTED',
      confidence: meta ? null : fromDocument ? (ex?.confidence ?? null) : null,
      quote: meta ? null : quoteFor(text, value),
      correctedBy: meta?.by ?? null,
      correctedAt: meta?.at ?? null,
      justification: meta?.justification ?? null,
    };
  }
  return out;
}

const LOT_PREFIX: Record<string, string> = {
  '04260123450012': 'AV',
  '04260123450029': 'CF',
  '04260123450036': 'OH',
  '04260123450043': 'LRV',
  '04260123450050': 'SD',
  '04260123450067': 'CP',
};

function lotsFor(udiDi?: string): LotRecord[] {
  const out: LotRecord[] = [];
  for (const d of state.devices) {
    if (udiDi && d.udiDi !== udiDi) continue;
    const p = LOT_PREFIX[d.udiDi] ?? 'XX';
    const known = new Set<string>(
      [...state.cases.filter((c) => c.udiDi === d.udiDi).map((c) => c.lot), ...SAMPLE_SIGNALS.map((s) => (s.signal as SignalCreate).device).filter((dv) => dv?.udiDi === d.udiDi).map((dv) => dv?.lot)].filter(
        (x): x is string => !!x,
      ),
    );
    for (const n of ['2311-204', '2402-031', '2403-117', '2404-009', '2405-033', '2405-088', '2406-012', '2501-145']) known.add(`${p}-${n}`);
    for (const lot of [...known].sort()) {
      const m = /-(\d{2})(\d{2})-/.exec(lot);
      out.push({
        lotNumber: lot,
        udiDi: d.udiDi,
        deviceName: d.tradeName,
        deviceFamily: d.family,
        manufacturingDate: m ? `20${m[1]}-${m[2]}-01` : null,
      });
    }
  }
  return out;
}

function doRerunAi(id: string, justification: string, opts?: RerunAiOptions): CaseDetail {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'Admin');
  const c = getInternal(id);
  if (!justification || justification.trim().length < 5) throw new ApiError(422, 'justification required', undefined, 'Begründung ist ein Pflichtfeld (mind. 5 Zeichen).');
  if (!canRerunAi(c)) {
    throw new ApiError(409, `invalid transition: AI rerun not allowed in status ${c.status}`, undefined, `KI-Analyse kann im Status ${c.status} nicht erneut ausgeführt werden.`);
  }
  const reset = requireResetConfirmation(c, opts?.confirmResetReview);
  const fromStep = opts?.fromStep && opts.fromStep !== 'INTAKE' ? opts.fromStep : null;
  audit({
    eventType: 'AI_RERUN_REQUESTED',
    actor: me.id,
    actorType: 'HUMAN',
    objectType: 'Case',
    objectId: c.id,
    summary: `KI-Analyse erneut angestoßen${fromStep ? ` (ab ${fromStep})` : ''}: ${justification.trim()}`,
  });
  startRerun(c, me, fromStep ? 'PARTIAL_RERUN' : 'AI_RERUN', fromStep, justification, reset);
  return publicCase(c);
}

function doManualAssessment(id: string, justification: string): CaseDetail {
  const me = requireRole('MedicalReviewer');
  const c = getInternal(id);
  if (!justification || justification.trim().length < 5) throw new ApiError(422, 'justification required', undefined, 'Begründung ist ein Pflichtfeld (mind. 5 Zeichen).');
  if (c.status !== 'AI_FAILED') throw new ApiError(409, `invalid transition: ${c.status} -> MEDICAL_REVIEW`, undefined, 'Manuelle Bewertung ist nur im Status „KI-Analyse fehlgeschlagen“ möglich.');
  c.manualAssessmentRequired = true;
  audit({ eventType: 'MANUAL_ASSESSMENT_STARTED', actor: me.id, actorType: 'HUMAN', role: 'MedicalReviewer', objectType: 'Case', objectId: c.id, summary: `Manuelle Bewertung ohne KI: ${justification.trim()}` });
  setStatus(c, 'MEDICAL_REVIEW', me.id);
  return publicCase(c);
}

function doUpdateFields(id: string, body: CaseFieldsUpdateRequest): CaseFieldsUpdateResponse {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'Admin');
  const c = getInternal(id);
  if (!EDITABLE_STATUSES.includes(c.status)) throw new ApiError(409, `invalid transition: fields not editable in status ${c.status}`, undefined, `Falldaten sind im Status ${c.status} nicht änderbar.`);
  if (!body.justification || body.justification.trim().length < 5) throw new ApiError(422, 'justification required', undefined, 'Begründung ist ein Pflichtfeld (mind. 5 Zeichen).');
  const changes = { ...(body.changes ?? {}) };
  if (Object.keys(changes).length === 0) throw new ApiError(422, 'no changes', undefined, 'Keine Änderungen übermittelt.');
  for (const k of Object.keys(changes)) {
    if (!(k in FIELD_LABELS) || k === 'deviceName' || k === 'deviceFamily') throw new ApiError(422, `field ${k} not editable`, undefined, `Feld „${FIELD_LABELS[k] ?? k}“ ist nicht änderbar.`);
  }
  const udiDi = (changes.udiDi as string | undefined) ?? c.udiDi;
  const device = udiDi ? state.devices.find((d) => d.udiDi === udiDi) : undefined;
  if (changes.udiDi !== undefined && !device) throw new ApiError(422, 'unknown device', undefined, 'Produkt (UDI-DI) ist in den Stammdaten nicht bekannt.');
  const lot = (changes.lotNumber as string | undefined) ?? (changes.udiDi !== undefined ? undefined : c.lot);
  if (changes.lotNumber !== undefined && changes.lotNumber !== null && !lotsFor(udiDi).some((l) => l.lotNumber === changes.lotNumber)) {
    throw new ApiError(422, 'lot does not match device', undefined, 'Das Los passt nicht zum gewählten Produkt (Stammdaten).');
  }
  if (changes.jurisdiction !== undefined && !['EU', 'IE', 'GB', 'NI'].includes(String(changes.jurisdiction))) throw new ApiError(422, 'invalid jurisdiction', undefined, 'Ungültige Jurisdiktion.');

  // Fristauswirkung prüfen
  const open = c.deadlines.find((d) => d.type === 'VIGILANCE_REPORT' && d.status === 'OPEN');
  let deadlineImpact: CaseFieldsUpdateResponse['deadlineImpact'] = null;
  const newAwareness = changes.awarenessDate ? new Date(`${String(changes.awarenessDate).slice(0, 10)}T00:00:00Z`).toISOString() : c.awarenessDate;
  if (open && (changes.awarenessDate !== undefined || changes.jurisdiction !== undefined)) {
    const days = effectiveCriticality(c).deadlineDays ?? Math.round((new Date(open.dueDate).getTime() - new Date(open.startDate).getTime()) / DAY);
    const after = iso(new Date(newAwareness).getTime() + days * DAY);
    if (after.slice(0, 10) !== open.dueDate.slice(0, 10)) {
      const relaxed = after > open.dueDate;
      const items: DeadlineImpactItem[] = [
        {
          jurisdiction: String(changes.jurisdiction ?? c.jurisdiction),
          previousJurisdiction: changes.jurisdiction !== undefined ? c.jurisdiction : null,
          deadlineType: ruleDeadlineFor(days),
          targetDeadlineType: ruleDeadlineFor(days),
          before: open.dueDate,
          after,
          effect: relaxed ? 'RELAXED' : 'SHORTENED',
        },
      ];
      deadlineImpact = { before: open.dueDate, after, shortened: !relaxed, relaxed, deadlineType: ruleDeadlineFor(days), items };
      if (relaxed) {
        throw new ApiError(
          422,
          'deadline relaxation not permitted',
          undefined,
          'Die Korrektur würde die offene Meldefrist verlängern. Eine Fristlockerung ist über die Falldatenkorrektur nicht zulässig.',
          'DEADLINE_RELAXATION_NOT_PERMITTED',
          { code: 'DEADLINE_RELAXATION_NOT_PERMITTED', deadlineImpact },
        );
      }
      if (!body.confirmDeadlineChange) {
        throw new ApiError(
          409,
          'deadline change confirmation required',
          undefined,
          `Die Änderung verschiebt die offene Meldefrist von ${open.dueDate.slice(0, 10)} auf ${after.slice(0, 10)}${deadlineImpact.shortened ? ' (Frist wird VERKÜRZT)' : ''}. Bitte bestätigen.`,
          'DEADLINE_CHANGE_CONFIRMATION_REQUIRED',
          { code: 'DEADLINE_CHANGE_CONFIRMATION_REQUIRED', deadlineImpact },
        );
      }
    }
  }

  const diff: FieldChange[] = [];
  const t = iso();
  c._fieldMeta ??= {};
  for (const [k, v] of Object.entries(changes)) {
    const before = rawFieldValue(c, k);
    if (JSON.stringify(before ?? null) === JSON.stringify(v ?? null)) continue;
    diff.push({ field: k, before, after: v });
    c._fieldMeta[k] = { by: me.id, at: t, justification: body.justification.trim() };
    switch (k) {
      case 'udiDi':
        c.udiDi = device?.udiDi;
        c.deviceName = device?.tradeName ?? c.deviceName;
        c.deviceFamily = device?.family ?? c.deviceFamily;
        c._input = { ...c._input, device: { ...(c._input.device ?? {}), udiDi: device?.udiDi, tradeName: device?.tradeName } };
        if (changes.lotNumber === undefined) c.lot = lot;
        break;
      case 'lotNumber':
        c.lot = (v as string | null) ?? undefined;
        c._input = { ...c._input, device: { ...(c._input.device ?? {}), lot: c.lot } };
        break;
      case 'awarenessDate': {
        const prev = awarenessOf(c);
        c.awarenessDate = newAwareness;
        c.awareness = {
          ...prev,
          awarenessDate: newAwareness,
          basis: 'MANUAL_CORRECTION',
          basisNote: { messageCode: 'AWARENESS_BASIS_MANUAL_CORRECTION', messageParams: { by: demoUserName(me.id) } },
          determinedBy: me.id,
          determinedByName: demoUserName(me.id),
          determinedAt: t,
          history: [
            ...(prev.history ?? []),
            { awarenessDate: prev.awarenessDate, basis: prev.basis, determinedBy: prev.determinedBy ?? 'system', determinedAt: prev.determinedAt ?? prev.receivedAt, justification: null },
          ],
        };
        break;
      }
      case 'jurisdiction':
        c.jurisdiction = v as Jurisdiction;
        break;
      case 'eventDate':
        c._input = { ...c._input, eventDate: (v as string | null) ?? undefined };
        break;
      case 'patientAge':
        c._input = { ...c._input, patient: { ...(c._input.patient ?? {}), ageYears: v === null || v === '' ? undefined : Number(v) } };
        break;
      case 'patientSex':
        c._input = { ...c._input, patient: { ...(c._input.patient ?? {}), sex: (v as 'F' | 'M' | 'U' | null) ?? undefined } };
        break;
      default:
        c._input = { ...c._input, [k]: v ?? undefined };
    }
  }
  if (diff.length === 0) throw new ApiError(422, 'no changes', undefined, 'Keine tatsächlichen Änderungen gegenüber den aktuellen Werten.');
  if (open && deadlineImpact) {
    open.startDate = c.awarenessDate;
    open.dueDate = deadlineImpact.after!;
  }
  c.updatedAt = t;
  audit({
    eventType: 'CASE_FIELDS_CORRECTED',
    actor: me.id,
    actorType: 'HUMAN',
    objectType: 'Case',
    objectId: c.id,
    summary: `Falldaten korrigiert (${diff.map((d) => FIELD_LABELS[d.field] ?? d.field).join(', ')}): ${body.justification.trim()}`,
    diff,
  });
  const rerunRecommended = diff.some((d) => ['udiDi', 'lotNumber', 'implantDate', 'eventDate', 'awarenessDate', 'outcome'].includes(d.field));
  return { ...publicCase(c), rerunRecommended, deadlineImpact };
}

function viewerKindFor(contentType: string, fileName: string): SignalSource['viewerKind'] {
  const n = fileName.toLowerCase();
  if (contentType === 'application/pdf' || n.endsWith('.pdf')) return 'pdf';
  if (contentType.startsWith('image/')) return 'image';
  if (contentType === 'message/rfc822' || n.endsWith('.eml') || n.endsWith('.msg')) return 'email';
  if (contentType.startsWith('text/') || n.endsWith('.txt')) return 'text';
  return 'none';
}

function findSignal(id: string): Signal {
  const s = state.signals.find((x) => x.id === id);
  if (!s) throw new ApiError(404, 'signal not found', undefined, `Signal ${id} nicht gefunden.`);
  return s;
}

function signalSource(id: string): SignalSource {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin');
  const s = findSignal(id);
  const c = s.caseId ? state.cases.find((x) => x.id === s.caseId) : undefined;
  const doc = s.documents?.[0];
  const raw = c?.signals[0]?.id === s.id ? c._input : undefined;
  const isJson = !doc || doc.contentType === 'application/json';
  const viewerKind = isJson ? 'none' : viewerKindFor(doc.contentType, doc.fileName);
  const extractedText = isJson ? (s.narrative ?? null) : (doc.textPreview ?? s.narrative ?? null);
  audit({ eventType: 'DOCUMENT_VIEWED', actor: me.id, actorType: 'HUMAN', objectType: 'Signal', objectId: s.id, summary: 'Quelle angezeigt (metadata)', payload: { mode: 'metadata' } });
  const method = s.extractionMethod ?? (isJson ? 'text' : viewerKind === 'pdf' || viewerKind === 'image' ? 'cu' : 'llm');
  const text = extractedText ?? '';
  return {
    signalId: s.id,
    hasDocument: !isJson,
    fileName: doc?.fileName ?? null,
    contentType: doc?.contentType ?? null,
    sizeBytes: doc?.sizeBytes ?? (doc?.textPreview ? doc.textPreview.length : null),
    sha256: hashString(`${s.id}:${doc?.fileName ?? ''}`).slice(0, 64),
    viewerKind,
    extractionMethod: method,
    extraction: { model: method === 'cu' ? 'Content Understanding (Mock)' : method === 'llm' ? 'gpt-4.1 (Mock)' : 'Klartext', pages: viewerKind === 'pdf' ? 1 : null },
    extractedText,
    extractedFields: (s.extractedFields ?? []).map((f) => ({ field: f.label ?? f.name, value: f.value, confidence: f.confidence, quote: quoteFor(text, f.value) })),
    rawSignal: (raw as Record<string, unknown> | undefined) ?? { title: s.title, narrative: s.narrative, sourceType: s.sourceType, jurisdiction: s.jurisdiction },
    documentUrl: isJson ? null : `/api/signals/${s.id}/document`,
    downloadUrl: isJson ? null : `/api/signals/${s.id}/document?download=true`,
  };
}

function signalDocument(id: string, download: boolean): BlobDownload {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin');
  const s = findSignal(id);
  const doc = s.documents?.[0];
  if (!doc) throw new ApiError(404, 'document not found', undefined, 'Zu diesem Signal liegt kein Originaldokument vor.');
  audit({ eventType: 'DOCUMENT_VIEWED', actor: me.id, actorType: 'HUMAN', objectType: 'Signal', objectId: s.id, summary: `Originaldokument ${download ? 'heruntergeladen' : 'angezeigt'}`, payload: { mode: download ? 'download' : 'inline' } });
  let blob = docBlobs.get(s.id);
  if (!blob) {
    blob =
      doc.contentType === 'application/pdf'
        ? makePdfBlob(doc.fileName, (doc.textPreview ?? s.narrative ?? '').split(/\n/))
        : new Blob([doc.textPreview ?? s.narrative ?? ''], { type: doc.contentType || 'text/plain' });
  }
  return { blob, fileName: doc.fileName, contentType: doc.contentType || blob.type, sha256: hashString(`${s.id}:${doc.fileName}`).slice(0, 64) };
}

function linkTargetLabel(type: LinkTargetType, targetId: string): { label: string; caseId: string | null } {
  if (type === 'CASE') {
    const t = state.cases.find((c) => c.id === targetId || c.reference === targetId);
    if (!t) throw new ApiError(404, 'target case not found', undefined, `Zielfall ${targetId} nicht gefunden.`);
    return { label: `${t.reference} – ${t.title}`, caseId: t.id };
  }
  if (type === 'SIGNAL') {
    const s = findSignal(targetId);
    return { label: `${s.id} – ${s.title}`, caseId: s.caseId ?? null };
  }
  const [kind, id] = targetId.includes(':') ? targetId.split(':', 2) : ['KB', targetId];
  const kb = KB_DOCS.find((d) => d.id === id);
  return { label: kb ? `${kb.reference ?? kb.id} – ${kb.title}` : `${kind} ${id}`, caseId: null };
}

function doCreateLink(caseId: string, body: CaseLinkCreate): CaseLink {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin');
  const c = getInternal(caseId);
  if (!body.justification || body.justification.trim().length < 5) throw new ApiError(422, 'justification required', undefined, 'Begründung ist ein Pflichtfeld (mind. 5 Zeichen).');
  if (body.targetType === 'CASE' && (body.targetId === c.id || body.targetId === c.reference)) throw new ApiError(422, 'cannot link case to itself', undefined, 'Ein Fall kann nicht mit sich selbst verknüpft werden.');
  c.links ??= [];
  if (c.links.some((l) => l.status === 'ACTIVE' && l.targetType === body.targetType && l.targetId === body.targetId && l.linkType === body.linkType)) {
    throw new ApiError(409, 'link already exists', undefined, 'Diese Verknüpfung existiert bereits.');
  }
  const t = linkTargetLabel(body.targetType, body.targetId);
  const link: CaseLink = {
    id: `LNK-${c.id}-${c.links.length + 1}`,
    caseId: c.id,
    targetType: body.targetType,
    targetId: body.targetType === 'CASE' && t.caseId ? t.caseId : body.targetId,
    targetLabel: t.label,
    targetCaseId: t.caseId,
    linkType: body.linkType,
    justification: body.justification.trim(),
    createdBy: me.id,
    createdAt: iso(),
    status: 'ACTIVE',
  };
  c.links.push(link);
  c.updatedAt = link.createdAt;
  // M2 (Vertrag §5/§18): Bestätigen (DUPLICATE_OF) bzw. Verwerfen (RELATED) des Abgleichs „bereits gemeldet“
  const ar = c.alreadyReported;
  if (ar && ar.matchedCaseId && link.targetType === 'CASE' && link.targetId === ar.matchedCaseId) {
    if (body.linkType === 'DUPLICATE_OF') {
      c.alreadyReported = {
        ...ar,
        status: ar.matchedReportId ? 'CONFIRMED_DUPLICATE' : 'UNKNOWN',
        basis: [{ messageCode: 'ALREADY_REPORTED_DUPLICATE_LINK', messageParams: { caseNumber: ar.matchedCaseNumber, eudamedReference: ar.eudamedReference ?? null } }],
      };
    } else if (body.linkType === 'RELATED' && ar.status === 'POSSIBLE_MATCH') {
      c.alreadyReported = {
        status: 'NO_MATCH',
        matchedCaseId: null,
        matchedCaseNumber: null,
        matchedReportId: null,
        eudamedReference: null,
        basis: [{ messageCode: 'ALREADY_REPORTED_NO_MATCH', messageParams: {} }],
        publicationClaim: ar.publicationClaim ?? null,
        followUpCheckRequired: false,
      };
    }
  }
  audit({ eventType: 'CASE_LINK_CREATED', actor: me.id, actorType: 'HUMAN', objectType: 'Case', objectId: c.id, summary: `${body.linkType} → ${t.label}: ${link.justification}` });
  return link;
}

function doRemoveLink(caseId: string, linkId: string, justification: string): CaseLink {
  const me = requireRole('MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin');
  const c = getInternal(caseId);
  if (!justification || justification.trim().length < 5) throw new ApiError(422, 'justification required', undefined, 'Begründung ist ein Pflichtfeld (mind. 5 Zeichen).');
  const l = (c.links ?? []).find((x) => x.id === linkId);
  if (!l) throw new ApiError(404, 'link not found', undefined, 'Verknüpfung nicht gefunden.');
  if (l.status === 'REMOVED') throw new ApiError(409, 'link already removed', undefined, 'Verknüpfung wurde bereits entfernt.');
  l.status = 'REMOVED';
  l.removedBy = me.id;
  l.removedAt = iso();
  l.removalJustification = justification.trim();
  audit({ eventType: 'CASE_LINK_REMOVED', actor: me.id, actorType: 'HUMAN', objectType: 'Case', objectId: c.id, summary: `Verknüpfung ${l.linkType} → ${l.targetLabel} entfernt: ${l.removalJustification}` });
  return l;
}

interface KbDoc {
  id: string;
  kind: 'DOCUMENT' | 'KB';
  title: string;
  content: string;
  source: string;
  documentType: string;
  deviceFamily?: string;
  jurisdiction?: string;
  date: string;
  reference?: string;
}

const KB_DOCS: KbDoc[] = [
  { id: 'FSN-MHRA-2026-201', kind: 'DOCUMENT', title: 'MHRA FSN: CoCrMo-Hüftschaft Ermüdungsbrüche (Wettbewerber, fiktiv)', content: 'Field Safety Notice: Ermüdungsbrüche am Halsteil von CoCrMo-Hüftschäften nach fehlerhafter Wärmebehandlung beim Zulieferer. Betroffen sind Chargen 2023/2024. Meldung durch [NAME], Klinik [ORT], Explantation am [DATUM].', source: 'AUTHORITY', documentType: 'FSN', deviceFamily: 'HIP', jurisdiction: 'GB', date: '2026-11-01', reference: 'FSN-MHRA-2026-201' },
  { id: 'FSN-BfArM-2026-118', kind: 'DOCUMENT', title: 'BfArM: FSN Wettbewerber-DES Polymerablösung (fiktiv)', content: 'Kundeninformation zur Polymerablösung an medikamentenfreisetzenden Stents. Kein gleiches Polymer wie Jelmoran DES. Patient [PATIENT] (Alter [ALTER]) mit Stentthrombose am [DATUM].', source: 'AUTHORITY', documentType: 'FSN', deviceFamily: 'STENT', jurisdiction: 'EU', date: '2026-06-20', reference: 'FSN-BfArM-2026-118' },
  { id: 'LIT-0091', kind: 'KB', title: 'Leaflet thrombosis after TAVR – meta-analysis (fiktiv)', content: 'Meta-Analyse zur subklinischen und klinischen Klappenthrombose nach TAVI. Klinische Inzidenz 0,5–1,2 %, Risikofaktor fehlende Antikoagulation. Fallbericht: [PATIENT], [DATUM].', source: 'KB_LITERATURE', documentType: 'Literatur', deviceFamily: 'HEART_VALVE', date: '2025-03-01', reference: 'doi:10.0000/fiktiv.tavr.2025.091' },
  { id: 'LIT-0112', kind: 'KB', title: 'Registerdaten PS-Design Revision (fiktiv)', content: 'Registerauswertung posterior-stabilisierter Knieendoprothesen: Revisionsrate 3,1 % nach 5 Jahren, aseptische Lockerung häufigste Ursache.', source: 'KB_LITERATURE', documentType: 'Literatur', deviceFamily: 'KNEE', date: '2026-09-01', reference: 'doi:10.0000/fiktiv.knee.2026.112' },
  { id: 'MDCG-2023-3', kind: 'KB', title: 'MDCG 2023-3 rev.2 – Vigilanz-Q&A (Auszug)', content: 'Fragen und Antworten zu Vigilanzbegriffen: Kenntnisdatum (awareness date) = Tag 0; Kausalitätskategorien; schwerwiegende Gefahr für die öffentliche Gesundheit (SPHT) 2 Tage.', source: 'KB_REGULATORY', documentType: 'Leitlinie', date: '2023-05-01', reference: 'MDCG 2023-3 rev.2' },
  { id: 'IFU-DVL-ICD', kind: 'KB', title: 'IFU Dunvoral ICD – Abschnitt 7 Warnhinweise', content: 'Vorzeitige Batterieerschöpfung ist ein bekanntes Risiko (Häufigkeit < 0,1 %). Elective Replacement Indicator (ERI) beachten.', source: 'KB_PRODUCT', documentType: 'IFU', deviceFamily: 'ICD', date: '2025-01-15', reference: 'IFU-DVL-ICD rev. 7' },
];

const PII_PATTERNS: [RegExp, string][] = [
  [/PAT-[0-9A-F]{4}/g, '[PATIENT]'],
  [/\bDr\. [A-ZÄÖÜ][a-zäöüß]+/g, '[NAME]'],
  [/\b\d{2}\.\d{2}\.\d{4}\b/g, '[DATUM]'],
];
function pseudonymize(text: string, maskAge: boolean): string {
  let out = text;
  for (const [re, tok] of PII_PATTERNS) out = out.replace(re, tok);
  if (maskAge) out = out.replace(/\b\d{1,3}(-jährig[a-z]*| ?J\.| Jahre)/g, '[ALTER]');
  return out;
}

function knowledgeIndex(maskAge: boolean): KnowledgeItem[] {
  const items: KnowledgeItem[] = [];
  for (const s of state.signals) {
    const c = s.caseId ? state.cases.find((x) => x.id === s.caseId) : undefined;
    const doc = s.documents?.[0];
    items.push({
      kind: 'SIGNAL',
      id: s.id,
      title: s.title,
      snippet: '',
      score: 0,
      content: pseudonymize(s.narrative ?? '', maskAge),
      source: s.sourceType === 'QUALITY_TEST' ? 'QUALITY' : s.sourceType,
      documentType: doc ? (doc.contentType === 'application/json' ? 'JSON' : doc.fileName.split('.').pop()?.toUpperCase() ?? null) : null,
      deviceFamily: c?.deviceFamily ?? null,
      lot: s.lot ?? null,
      udiDi: s.deviceUdiDi ?? null,
      jurisdiction: s.jurisdiction,
      date: s.awarenessDate.slice(0, 10),
      caseId: c?.id ?? null,
      caseReference: c?.reference ?? null,
      signalId: s.id,
      hasDocument: !!doc && doc.contentType !== 'application/json',
      piiMasked: maskAge,
      metadata: { status: s.status, receivedAt: s.receivedAt, fileName: doc?.fileName ?? null },
    });
  }
  for (const c of state.cases) {
    items.push({
      kind: 'CASE',
      id: c.id,
      title: `${c.reference} – ${c.title}`,
      snippet: '',
      score: 0,
      content: pseudonymize(`${c.narrative}\n\n${c.medicalAssessment?.summary ?? ''}`, maskAge),
      source: c.signals[0]?.sourceType === 'QUALITY_TEST' ? 'QUALITY' : (c.signals[0]?.sourceType ?? null),
      deviceFamily: c.deviceFamily,
      lot: c.lot ?? null,
      udiDi: c.udiDi ?? null,
      jurisdiction: c.jurisdiction,
      date: c.awarenessDate.slice(0, 10),
      caseId: c.id,
      caseReference: c.reference,
      hasDocument: false,
      piiMasked: maskAge,
      metadata: { status: c.status, criticality: c.criticality, signals: c.signals.length },
    });
  }
  for (const d of KB_DOCS) {
    items.push({
      kind: d.kind,
      id: d.id,
      title: d.title,
      snippet: '',
      score: 0,
      content: pseudonymize(d.content, maskAge),
      source: d.source,
      documentType: d.documentType,
      deviceFamily: d.deviceFamily ?? null,
      jurisdiction: d.jurisdiction ?? null,
      date: d.date,
      reference: d.reference ?? null,
      hasDocument: false,
      piiMasked: maskAge,
      metadata: { reference: d.reference, documentType: d.documentType },
    });
  }
  return items;
}

function snippetOf(content: string, terms: string[]): string {
  const lc = content.toLowerCase();
  const pos = terms.map((t) => lc.indexOf(t)).filter((p) => p >= 0).sort((a, b) => a - b)[0] ?? 0;
  const start = Math.max(0, pos - 60);
  const s = content.slice(start, start + 220).replace(/\s+/g, ' ').trim();
  return `${start > 0 ? '… ' : ''}${s}${start + 220 < content.length ? ' …' : ''}`;
}

function isAuditorOnly(me: Me): boolean {
  return !me.roles.some((r) => ['MedicalReviewer', 'RAReviewer', 'PRRC', 'Admin'].includes(r));
}

function doSearch(p: SearchParams): SearchResult {
  const me = currentUserForMock();
  const terms = (p.q ?? '').toLowerCase().split(/\s+/).filter((t) => t.length > 1);
  const hits: SearchHit[] = [];
  for (const it of knowledgeIndex(isAuditorOnly(me))) {
    if (p.kinds?.length && !p.kinds.includes(it.kind)) continue;
    if (p.deviceFamily && it.deviceFamily !== p.deviceFamily) continue;
    if (p.lot && !(it.lot ?? '').toLowerCase().includes(p.lot.toLowerCase())) continue;
    if (p.source && it.source !== p.source) continue;
    if (p.jurisdiction && it.jurisdiction !== p.jurisdiction) continue;
    if (p.dateFrom && (it.date ?? '') < p.dateFrom) continue;
    if (p.dateTo && (it.date ?? '9999') > p.dateTo) continue;
    const hay = `${it.title} ${it.content} ${it.lot ?? ''} ${it.reference ?? ''} ${it.caseReference ?? ''} ${it.id}`.toLowerCase();
    const matched = terms.filter((t) => hay.includes(t)).length;
    if (terms.length && matched === 0) continue;
    const { content, metadata, ...hit } = it;
    void metadata;
    hits.push({ ...hit, snippet: snippetOf(content, terms), score: terms.length ? Math.round((matched / terms.length) * 1000) / 1000 : 0.5 });
  }
  hits.sort((a, b) => b.score - a.score || (b.date ?? '').localeCompare(a.date ?? ''));
  const limit = p.limit ?? 50;
  return { items: hits.slice(0, limit), total: hits.length, semantic: false, engine: 'sql+local-kb' };
}

function doKnowledgeItem(kind: SearchKind, id: string): KnowledgeItem {
  const me = currentUserForMock();
  const it = knowledgeIndex(isAuditorOnly(me)).find((x) => x.kind === kind && x.id === id);
  if (!it) throw new ApiError(404, 'item not found', undefined, `Eintrag ${kind} ${id} nicht gefunden.`);
  return { ...it, snippet: snippetOf(it.content, []), score: 1 };
}

function caseReportPdf(caseId: string, reportId: string): BlobDownload {
  const { c, r } = findReport(caseId, reportId);
  const lines = [
    `Fall: ${c.reference} – ${c.title}`,
    `Meldung: ${r.type} v${r.version} – Status ${r.status}`,
    `Jurisdiktionen: ${r.jurisdictions.join(', ')} – Kanäle: ${r.channels.join(', ')}`,
    `Autor: ${r.author}${r.approvedBy ? ` – freigegeben von ${r.approvedBy}` : ''}`,
    '',
    ...r.sections.flatMap((s) => [`== ${s.title} ==`, ...s.fields.map((f) => `${f.label}: ${f.value}`), '']),
  ];
  audit({ eventType: 'REPORT_PDF_DOWNLOADED', actor: currentUserForMock().id, actorType: 'HUMAN', objectType: 'Report', objectId: r.id, summary: `PDF ${r.type} heruntergeladen` });
  const blob = makePdfBlob(`Cohors – ${r.type} ${c.reference}`, lines);
  return { blob, fileName: `${c.reference}_${r.type}_v${r.version}.pdf`, contentType: 'application/pdf', sha256: hashString(lines.join('\n')).slice(0, 64) };
}

function periodicReportPdf(type: PeriodicReportType, reportId: string): BlobDownload {
  const r = state.periodic.find((x) => x.id === reportId && x.type === type);
  if (!r) throw new ApiError(404, 'report not found', undefined, 'Bericht nicht gefunden.');
  const lines = [
    `${type} – ${r.deviceFamily} – Zeitraum ${r.periodFrom} bis ${r.periodTo}`,
    `Status: ${r.status} – PMS-Plan ${r.pmsPlanVersion} – erzeugt ${r.generatedAt.slice(0, 10)}`,
    '',
    r.summary,
    '',
    ...(r.sections ?? []).flatMap((s) => [`== ${s.title} ==`, ...s.content.split('\n'), '']),
    ...(r.tables ?? []).flatMap((t) => [`== ${t.title} ==`, t.columns.join(' | '), ...t.rows.map((row) => row.join(' | ')), '']),
  ];
  audit({ eventType: 'REPORT_PDF_DOWNLOADED', actor: currentUserForMock().id, actorType: 'HUMAN', objectType: 'PeriodicReport', objectId: r.id, summary: `PDF ${type} heruntergeladen` });
  const blob = makePdfBlob(`Cohors – ${type} ${r.deviceFamily}`, lines);
  return { blob, fileName: `${type}_${r.deviceFamily}_${r.periodFrom}_${r.periodTo}.pdf`, contentType: 'application/pdf', sha256: hashString(lines.join('\n')).slice(0, 64) };
}

/** Blob-Antworten nicht JSON-klonen (Blob würde verloren gehen). */
async function respondBlob(fn: () => BlobDownload): Promise<BlobDownload> {
  if (mockDelayMs > 0) await new Promise((r) => setTimeout(r, mockDelayMs));
  return fn();
}

// ---------------------------------------------------------------- Seed
function asUser<T>(id: string, fn: () => T): T {
  const prev = seedUser;
  seedUser = id;
  try {
    return fn();
  } finally {
    seedUser = prev;
  }
}

function at<T>(t: number, fn: () => T): T {
  const prev = clockOverride;
  clockOverride = t;
  try {
    return fn();
  } finally {
    clockOverride = prev;
  }
}

function sample(key: string, awareness: number): SignalCreate {
  const s = SAMPLE_SIGNALS.find((x) => x.key === key)!;
  return { ...clone(s.signal), awarenessDate: iso(awareness) } as SignalCreate;
}

export function resetMockStore() {
  state = freshState();
  docBlobs = new Map();
  const T = Date.now();
  const H = 3_600_000;
  const seed = (key: string, awareAgoDays: number) => at(T - awareAgoDays * DAY + 2 * H, () => ingest(sample(key, T - awareAgoDays * DAY)));
  const caseOf = (s: Signal) => s.caseId!;

  // 1 Klappenthrombose → MEDICAL_REVIEW (15 Tage, 3 Tage alt)
  const s1 = seed('S01-aortavalve-thrombosis', 3);
  // 2 Tod nach Stent-Thrombose → medizinisch angenommen, RA_REVIEW (10 Tage, 6 Tage alt → Hinweis)
  const s2 = seed('S02-jelmoran-death', 6);
  at(T - 5 * DAY, () => asUser('dr.mueller', () => doMedicalReview(caseOf(s2), { action: 'ACCEPT', justification: 'KI-Bewertung plausibel, Tod mit möglichem Produktzusammenhang. Explant anfordern.' })));
  // 11 Duplikat zu 2
  at(T - 4 * DAY, () => ingest(sample('S11-duplicate-jelmoran', T - 4 * DAY)));
  // 3 ICD-Häufung → SPHT (2 Tage), erste Meldung vor 1,6 Tagen
  seed('S03a-dunvoral-battery', 1.6);
  at(T - 1.2 * DAY, () => ingest(sample('S03b-dunvoral-battery', T - 1.2 * DAY)));
  at(T - 0.4 * DAY, () => ingest(sample('S03c-dunvoral-battery', T - 0.4 * DAY)));
  // 4 Gelvaro QS + Feldmeldung → Ändern+Annehmen → RA → MIR-Entwurf
  const s4 = seed('S04-gelvaro-qs', 9);
  at(T - 8 * DAY, () => ingest(sample('S04b-gelvaro-field', T - 8 * DAY)));
  at(T - 7 * DAY, () =>
    asUser('dr.fischer', () =>
      doMedicalReview(caseOf(s4), {
        action: 'ACCEPT_WITH_CHANGES',
        changes: { causality: 'PROBABLE', trendRelevant: true },
        justification: 'Explantanalyse ausstehend – Kausalität vorerst „wahrscheinlich" statt „kausal". Trendrelevant wegen Lot-Korrelation.',
      }),
    ),
  );
  at(T - 6.5 * DAY, () =>
    asUser('s.schmidt', () =>
      doRaReview(caseOf(s4), {
        decision: 'REPORTABLE',
        reportType: 'MIR_INITIAL',
        jurisdictions: ['EU'],
        channels: ['EUDAMED'],
        justification: 'Schwerwiegendes Vorkommnis (Revision), Erstmeldung 15 Tage; Folgemeldung nach Explantanalyse.',
      }),
    ),
  );
  // 6 Behörden-Notice (Korrelationsinput, eigener Fall → zurückgestellt)
  const s6 = seed('S06-authority-fsn', 2);
  at(T - 1.5 * DAY, () => asUser('dr.fischer', () => doMedicalReview(caseOf(s6), { action: 'DEFER', justification: 'Wettbewerberprodukt; als Korrelation zu Gelvaro-Fall verknüpft, kein eigenes Vorkommnis.' })));
  // 5 Literatur → MEDICAL_REVIEW
  seed('S05-lorvinta-literature', 4);
  // 8 Social Media → DEFERRED
  const s8 = seed('S08-social-rumour', 5);
  at(T - 4.5 * DAY, () => asUser('dr.mueller', () => doMedicalReview(caseOf(s8), { action: 'DEFER', justification: 'Gerücht ohne verwertbare Produkt- oder Patientendaten. Beobachten.' })));
  // 7 Patient → nicht meldepflichtig
  const s7 = seed('S07-patient-pain', 12);
  at(T - 11 * DAY, () => asUser('dr.fischer', () => doMedicalReview(caseOf(s7), { action: 'ACCEPT', justification: 'Nicht schwerwiegend, Trend-Input.' })));
  at(T - 10 * DAY, () => asUser('s.schmidt', () => doRaReview(caseOf(s7), { decision: 'NOT_REPORTABLE', jurisdictions: ['IE'], channels: [], justification: 'Nicht schwerwiegend; Erfassung im Trendmonitoring (Art. 88).' })));
  // 9 Hüft-Lockerungen Trend → RA_REVIEW (Trend)
  const s9 = seed('S09-hip-loosening-trend', 3);
  at(T - 2 * DAY, () => asUser('dr.fischer', () => doMedicalReview(caseOf(s9), { action: 'ACCEPT', justification: 'Häufung nicht-schwerwiegender Lockerungen, Schwelle überschritten – Trendmeldung prüfen.' })));
  // 10a GB → bestätigt (MHRA MORE)
  const s10a = seed('S10a-gb-jelmoran', 14);
  at(T - 13 * DAY, () => asUser('dr.mueller', () => doMedicalReview(caseOf(s10a), { action: 'ACCEPT', justification: 'Schwerwiegend, Notfall-OP.' })));
  at(T - 12 * DAY, () =>
    asUser('s.schmidt', () => doRaReview(caseOf(s10a), { decision: 'REPORTABLE', reportType: 'MIR_INITIAL', jurisdictions: ['GB'], channels: ['MHRA_MORE'], justification: 'GB-Fall, UK MDR Part 4A, Meldung über MORE.' })),
  );
  const c10a = getInternal(caseOf(s10a));
  at(T - 11.5 * DAY, () => asUser('dr.weber', () => doApprove(c10a.id, c10a.reports[0].id, 'Geprüft.')));
  at(T - 11.4 * DAY, () => asUser('s.schmidt', () => doSubmit(c10a.id, c10a.reports[0].id, true)));
  // 10b NI → Übermittlung fehlgeschlagen
  const s10b = seed('S10b-ni-aortavalve', 10);
  at(T - 9 * DAY, () => asUser('dr.mueller', () => doMedicalReview(caseOf(s10b), { action: 'ACCEPT', justification: 'Intervention erforderlich, schwerwiegend.' })));
  at(T - 8.5 * DAY, () =>
    asUser('j.keller', () =>
      doRaReview(caseOf(s10b), { decision: 'REPORTABLE', reportType: 'MIR_INITIAL', jurisdictions: ['NI'], channels: ['MHRA_MORE', 'EUDAMED'], justification: 'NI: EU-MDR, Meldung via MORE (EU-Formular); EUDAMED-Simulation parallel.' }),
    ),
  );
  const c10b = getInternal(caseOf(s10b));
  at(T - 8 * DAY, () => asUser('dr.weber', () => doApprove(c10b.id, c10b.reports[0].id)));
  state.simFaults.reject = true;
  at(T - 7.9 * DAY, () => asUser('j.keller', () => doSubmit(c10b.id, c10b.reports[0].id, true)));
  state.simFaults.reject = false;
  // 12 SpinaDisc → Info nachgefordert
  const s12 = seed('S12-spinadisc-migration', 5);
  at(T - 4 * DAY, () => asUser('dr.fischer', () => doMedicalReview(caseOf(s12), { action: 'REQUEST_INFO', justification: 'Neurologischer Status fehlt – Nachforderung an Klinik (Frist läuft weiter).' })));
  // 13 Fail-safe: Klinik-Fax (PDF), KI-Agent fehlgeschlagen → AI_FAILED
  const faxLines = [
    'Klinikum Testhausen – Orthopädie, Fax an Hersteller-Vigilanz',
    'Betreff: Instabilität und Revision Lorvinta, Lot LRV-2402-031',
    'Patient PAT-7C21, 71 Jahre, weiblich. Implantation am 12.03.2025.',
    'Am 02.11.2026 Vorstellung mit Instabilität und Schmerzen; Revision am 05.11.2026 durchgeführt.',
    'Intraoperativ Lockerung der Tibiakomponente. Explantat wird asserviert.',
    'Melder: Dr. Brandt, Oberarzt Orthopädie.',
  ];
  const faxInput: SignalCreate = {
    sourceType: 'HOSPITAL',
    jurisdiction: 'EU',
    awarenessDate: iso(T - 0.3 * DAY),
    title: 'Klinik-Fax: Revision Lorvinta nach Instabilität',
    narrative: faxLines.join(' '),
    reporter: 'Dr. Brandt (Klinikum Testhausen)',
    device: { udiDi: '04260123450043', tradeName: 'Lorvinta', lot: 'LRV-2402-031' },
    patient: { ageYears: 71, sex: 'F' },
    eventDate: '2026-11-02',
    outcome: 'Revision',
  };
  const faxBlob = makePdfBlob('Fax Klinikum Testhausen – Vorkommnismeldung', faxLines);
  const faxSig = at(T - 0.3 * DAY, () =>
    ingest(
      faxInput,
      { fileName: 'Fax_Klinikum-Testhausen_Lorvinta.pdf', contentType: 'application/pdf', sizeBytes: faxBlob.size, text: faxLines.join('\n'), blob: faxBlob },
      { aiFail: 'AGENT_FAILURE' },
    ),
  );
  // §9 Paket K: Fax-Fall mit Fehlerdetails (Extraktion manuell, Medical-Schema-Fehler)
  const faxCase = getInternal(caseOf(faxSig));
  const faxSchemaError: PipelineError = {
    type: 'SCHEMA_VALIDATION',
    typeLabel: 'Schema-Validierung',
    field: 'dedup_key',
    messageDe: 'Die KI-Antwort entsprach nicht dem erwarteten Schema: Pflichtfeld „dedup_key“ fehlt.',
    recommendationDe: '„KI-Bewertung neu starten“ (ab Medizinische Bewertung). Tritt der Fehler erneut auf, Fall manuell bewerten.',
    recommendedAction: 'RERUN_AI',
    technical: "ValidationError: 1 validation error for MedicalAssessmentOutput\ndedup_key\n  Field required [type=missing, input_type=dict]",
  };
  faxCase._runOverrides = {
    EXTRACTION: { status: 'MANUAL', method: 'manual', error: { ...NO_TEXT_LAYER_ERROR, technical: 'page 2/2: pdf_text_layer=false (Fax-Scan); page 1/2: text ok' } },
    MEDICAL: { status: 'FAILED', error: faxSchemaError },
  };
  faxSig.processingErrors = [
    { step: 'EXTRACTION', status: 'MANUAL', at: faxSig.receivedAt, runVersion: 1, ...NO_TEXT_LAYER_ERROR, technical: 'page 2/2: pdf_text_layer=false (Fax-Scan)' },
    { step: 'MEDICAL', status: 'FAILED', at: faxSig.receivedAt, runVersion: 1, ...faxSchemaError },
  ] satisfies SignalProcessingError[];

  // §9 Paket K: CASE-101 mit zwei KI-Läufen (Diff) und Review-Reset-Warnung
  const c1 = getInternal(caseOf(s1));
  const r1 = aiResultOf(c1);
  c1._history = [
    {
      version: 1,
      kind: 'INITIAL',
      fromStep: null,
      requestedAt: c1.createdAt,
      requestedBy: 'system',
      justification: null,
      status: 'COMPLETED',
      reviewReset: false,
      humanAuthoritative: [],
      result: { ...r1, category: 'NON_SERIOUS', deadlineDays: null, severity: 'NON_SERIOUS' },
      diff: [],
    },
    {
      version: 2,
      kind: 'AI_RERUN',
      fromStep: null,
      requestedAt: iso(T - 2.5 * DAY),
      requestedBy: 'dr.mueller',
      justification: 'Echo-Befund nachgereicht – Neubewertung der Schwere erforderlich.',
      status: 'COMPLETED',
      reviewReset: false,
      humanAuthoritative: ['patient_age'],
      result: r1,
      diff: [
        { field: 'category', label: 'Kritikalität', before: 'NON_SERIOUS', after: r1.category },
        { field: 'deadlineDays', label: 'Meldefrist (Tage)', before: null, after: r1.deadlineDays ?? null },
        { field: 'severity', label: 'Schweregrad', before: 'NON_SERIOUS', after: r1.severity },
      ].filter((d) => d.before !== d.after),
    },
  ];
  c1._runVersion = 2;
  c1._resetWarning =
    'Für diesen Fall liegen bereits manuelle Feldkorrekturen bzw. ein begonnenes Medical Review vor. Ein Neustart setzt die Review-Entscheidung zurück; der Fall muss erneut geprüft werden.';

  // Manuelle Verknüpfung: Behörden-FSN ↔ Gelvaro-Fall
  at(T - 1.4 * DAY, () =>
    asUser('dr.fischer', () =>
      doCreateLink(caseOf(s6), { targetType: 'CASE', targetId: caseOf(s4), linkType: 'LITERATURE_FSN', justification: 'Wettbewerber-FSN (gleicher Zulieferer) als Referenz zum Gelvaro-Fall.' }),
    ),
  );

  // Fristen ohne Fall
  state.extraDeadlines.push(
    { id: 'DL-PSUR-AV-2026', caseId: null, type: 'PSUR_CYCLE', label: 'PSUR AortaValve TX (jährlich)', startDate: iso(T - 340 * DAY), dueDate: iso(T + 25 * DAY), status: 'OPEN', escalationLevel: 0 },
    { id: 'DL-MD-SPINA', caseId: null, type: 'MASTERDATA_UPDATE', label: 'Registrierung SpinaDisc C (Art. 123(3)(e))', startDate: iso(T - 20 * DAY), dueDate: iso(T + 10 * DAY), status: 'OPEN', escalationLevel: 0 },
  );
  // Periodische Reports
  at(T - 2 * DAY, () => genPeriodic('TREND', { deviceFamily: 'HIP', periodFrom: '2025-01-01', periodTo: '2026-12-31' }));
  at(T - 1 * DAY, () => genPeriodic('PSUR', { deviceFamily: 'HEART_VALVE', periodFrom: '2025-12-01', periodTo: '2026-11-30' }));
  // Stammdaten-Sync (initial)
  for (const a of state.actors) a.lastSyncedAt = iso(T - 3 * DAY);
  for (const d of state.devices) d.lastSyncedAt = iso(T - 3 * DAY);
  for (const c of state.certificates) c.lastSyncedAt = iso(T - 3 * DAY);

  seedEval2(T, caseOf, s10a);
}

/** Eval2/MDR-Demofälle (Backend-Vertrag v1) – am Ende gesät, damit bestehende Fallnummern stabil bleiben. */
function seedEval2(T: number, caseOf: (s: Signal) => string, s10a: Signal) {
  // A: gerichteter Dissens – Verifier strenger; Schutzfrist 10 Tage gilt bis zur Auflösung
  const sa = at(T - 1 * DAY, () =>
    ingest({
      sourceType: 'HOSPITAL',
      jurisdiction: 'IE',
      awarenessDate: iso(T - 1 * DAY),
      title: 'Klinikmeldung: paravalvuläres Leck nach AortaValve TX, Re-Intervention',
      narrative:
        'Patient 78 J., 9 Monate nach TAVI mit AortaValve TX. Zunehmende Dyspnoe NYHA III, Echo: mittelgradiges paravalvuläres Leck. Valve-in-Valve-Re-Intervention am 18.11.2026 durchgeführt, postoperativ stabil.',
      reporter: 'Dr. Byrne (Kardiologie, Dublin)',
      device: { udiDi: '04260123450012', tradeName: 'AortaValve TX', lot: 'AV-2406-012' },
      patient: { ageYears: 78, sex: 'M' },
      eventDate: '2026-11-15',
      outcome: 'Re-Intervention',
    }),
  );
  const ca = getInternal(caseOf(sa));
  if (ca.medicalAssessment && ca.criticalityProposal) {
    ca.criticalityProposal = { ...ca.criticalityProposal, category: 'SERIOUS_INCIDENT', deadlineDays: 15, serious: true, spht: false };
    ca.criticality = 'SERIOUS_INCIDENT';
    ca.serious = true;
    at(T - 1 * DAY, () => setVigilanceDeadline(ca, 15, { force: true }));
    ca.medicalAssessment.dissent = {
      fields: ['category', 'deadlineDays'],
      primary: { category: 'OTHER_SERIOUS_INCIDENT', deadline: 'OTHER_SERIOUS_INCIDENT', deadlineDays: 15, reportabilityTendency: 'REPORTABLE' },
      verifier: { category: 'DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION', deadline: 'DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION', deadlineDays: 10, reportabilityTendency: 'REPORTABLE' },
      severity: 'HIGH',
      resolution: 'HUMAN_REVIEW',
      direction: 'VERIFIER_STRICTER',
      fieldDirections: { category: 'STRICTER', deadlineDays: 'STRICTER' },
      underReportingRisk: true,
      primaryRationale:
        'Re-Intervention erfolgreich, Patient stabil; keine unmittelbare Lebensgefahr dokumentiert – schwerwiegendes Vorkommnis (15 Tage).',
      verifierRationale:
        'Valve-in-Valve-Eingriff zur Abwendung einer dauerhaften Beeinträchtigung einer Körperfunktion = schwerwiegende Verschlechterung des Gesundheitszustands (Art. 2 Nr. 58 MDR) – 10 Tage.',
      resolutionRequired: true,
      adoptVerifierCategory: 'DEATH_OR_SERIOUS_DETERIORATION',
      protectiveDeadlineApplied: true,
      protectiveDeadlineType: 'DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION',
      protectiveDeadlineDays: 10,
    };
    at(T - 1 * DAY, () => setVigilanceDeadline(ca, 10, { force: true }));
    ca.deadlineProtection = {
      protectiveDeadlineApplied: true,
      protectiveDeadlineType: 'DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION',
      protectiveDeadlineDays: 10,
      proposalDeadlineType: 'OTHER_SERIOUS_INCIDENT',
      reasons: [{ messageCode: 'DEADLINE_PROTECTION_VERIFIER_STRICTER', messageParams: { days: 10 } }],
    };
  }

  // B: Laien-/Forenquelle mit fehlenden Angaben – Frist läuft trotzdem (keine Hemmung)
  const sb = at(T - 0.5 * DAY, () =>
    ingest({
      sourceType: 'PATIENT',
      jurisdiction: 'EU',
      awarenessDate: iso(T - 0.5 * DAY),
      title: 'Patientenforum: „Defi meines Vaters hat gepiept, Notaufnahme“',
      narrative:
        'Forumsbeitrag einer Angehörigen: Der implantierte Defibrillator (vermutlich Dunvoral) ihres Vaters habe nachts gepiept, er sei in die Notaufnahme gebracht worden. Keine Angaben zu Klinik, Seriennummer oder Befund.',
      device: { tradeName: 'Dunvoral' },
    } as SignalCreate),
  );
  const cb = getInternal(caseOf(sb));
  cb.awareness = {
    receivedAt: cb.createdAt,
    awarenessDate: cb.awarenessDate,
    basis: 'SIGNAL_RECEIPT',
    basisNote: { messageCode: 'AWARENESS_BASIS_RECEIPT' },
    determinedBy: 'signal-intake-triage',
    determinedAt: cb.createdAt,
    history: [],
  };
  cb.missingInformationItems = [
    { key: 'REPORTER', group: 'REPORTER', source: 'RULE', status: 'OPEN' },
    { key: 'PATIENT_IDENTIFIER', group: 'PATIENT', source: 'RULE', status: 'OPEN' },
    { key: 'LOT_NUMBER', group: 'DEVICE', source: 'RULE', status: 'OPEN' },
    { key: 'CLINICAL_DOCUMENTATION', group: 'CLINICAL', source: 'RULE', status: 'OPEN' },
    { key: 'AI_1', label: 'Geräteabfrage (Interrogation) der Notaufnahme inkl. Batteriestatus', group: 'CLINICAL', source: 'AI', status: 'OPEN' },
  ];
  cb.deadlineProtection = {
    protectiveDeadlineApplied: true,
    protectiveDeadlineType: 'OTHER_SERIOUS_INCIDENT',
    protectiveDeadlineDays: 15,
    reasons: [{ messageCode: 'DEADLINE_PROTECTION_INSUFFICIENT_INFORMATION' }],
  };
  if (!cb.deadlines.some((d) => d.type === 'VIGILANCE_REPORT' && d.status === 'OPEN')) at(T - 0.5 * DAY, () => setVigilanceDeadline(cb, 15, { force: true }));
  cb.sourceAssessment = {
    reliability: 'UNVERIFIED',
    sourceType: 'PATIENT',
    claims: ['Defibrillator hat gepiept', 'Notaufnahme-Aufenthalt'],
    documentedFacts: [],
    rationale: 'Angehörigenbericht in einem Forum ohne überprüfbare Kontaktdaten.',
    origin: 'RULE+AI',
  };

  // C: vager Hinweis – Kenntnis-Klärung RA/PRRC offen, Fall im RA Review
  const sc = at(T - 2 * DAY, () =>
    ingest({
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      awarenessDate: iso(T - 2 * DAY),
      title: 'Außendienst-Notiz: „Problem mit Gelvaro Pro erwähnt“',
      narrative:
        'Außendienstmitarbeiter berichtet, ein Oberarzt habe beim Kongress beiläufig „Probleme mit Gelvaro Pro“ erwähnt. Kein Patient, kein Ereignis, kein Datum genannt.',
      reporter: 'Außendienst (intern)',
      device: { tradeName: 'Gelvaro Pro', udiDi: '04260123450036' },
    }),
  );
  const ccId = caseOf(sc);
  const cc = getInternal(ccId);
  cc.awarenessClarification = {
    required: true,
    status: 'PENDING',
    reasons: [{ messageCode: 'AWARENESS_CLARIFICATION_VAGUE_SOURCE', messageParams: { sourceType: 'HOSPITAL' } }],
  };
  cc.sourceAssessment = {
    reliability: 'VAGUE',
    sourceType: 'HOSPITAL',
    claims: ['„Probleme mit Gelvaro Pro“'],
    documentedFacts: [],
    rationale: 'Mündlicher Hinweis aus zweiter Hand, kein Patient, kein Ereignis, kein Datum.',
    origin: 'RULE+AI',
  };
  at(T - 1.8 * DAY, () => asUser('dr.fischer', () => doMedicalReview(ccId, { action: 'ACCEPT', justification: 'Medizinisch kein konkretes Ereignis erkennbar – Kenntnis/Meldepflicht durch RA klären.' })));

  // D: verknüpfte Folgemeldung zur bestätigten GB-Erstmeldung
  const c10a = getInternal(caseOf(s10a));
  const initial = c10a.reports[0];
  if (initial && initial.status === 'ACKNOWLEDGED' && c10a.status === 'ACKNOWLEDGED') {
    at(T - 2 * DAY, () =>
      asUser('s.schmidt', () =>
        doCreateFollowUp(c10a.id, initial.id, { reportType: 'MIR_FOLLOWUP', reason: 'Ergebnis der Explantanalyse liegt vor – Nachmeldung der Herstelleruntersuchung.' }),
      ),
    );
  }

  // E: SPHT nur vom Agenten vorgeschlagen – fachliche Entscheidung im Medical Review erforderlich
  const se = at(T - 0.3 * DAY, () =>
    ingest({
      sourceType: 'HOSPITAL',
      jurisdiction: 'GB',
      awarenessDate: iso(T - 0.3 * DAY),
      title: 'Klinikmeldung: Jelmoran DES – späte Stentthrombose, Hinweis auf Häufung',
      narrative:
        'Patientin 64 J., 11 Monate nach Implantation Jelmoran DES: späte Stentthrombose mit STEMI, erfolgreiche PCI. Der Kardiologe erwähnt „zwei ähnliche Fälle im Haus in diesem Jahr“.',
      reporter: 'Dr. Patel (Cardiology, Leeds)',
      device: { udiDi: '04260123450029', tradeName: 'Jelmoran DES', lot: 'CF-2405-007' },
      patient: { ageYears: 64, sex: 'F' },
      eventDate: iso(T - 1 * DAY).slice(0, 10),
      outcome: 'Myokardinfarkt, PCI',
    }),
  );
  const ce = getInternal(caseOf(se));
  if (ce.criticalityProposal && ce.status === 'MEDICAL_REVIEW') {
    ce.criticalityProposal = {
      ...ce.criticalityProposal,
      category: 'DEATH_OR_SERIOUS_DETERIORATION',
      deadlineDays: 10,
      serious: true,
      spht: false,
      sphtCheck: {
        proposed: true,
        proposedBy: ['RISK_AGENT'],
        status: 'REVIEW_REQUIRED',
        criteriaMet: [],
        criteriaOpen: [
          { messageCode: 'SPHT_CRITERION_OPEN_AGENT_ONLY', messageParams: { proposedBy: 'RISK_AGENT' } },
          { messageCode: 'SPHT_CRITERION_OPEN_RATE_SIGNAL', messageParams: { ratePer1000: 2.6, pValue: 0.03 } },
        ],
        statisticsBasis: { window: 'CALENDAR_QUARTER', sameLotClusterSize: 1, clusterWindowDays: 90, ratePer1000: 2.6, baselineRatePer1000: 1.2, pValue: 0.03, source: 'SQL' },
        decisionRequired: true,
      },
    };
    ce.criticality = 'DEATH_OR_SERIOUS_DETERIORATION';
    ce.serious = true;
    at(T - 0.3 * DAY, () => setVigilanceDeadline(ce, 2, { force: true }));
    ce.deadlineProtection = {
      protectiveDeadlineApplied: true,
      protectiveDeadlineType: 'SPHT',
      protectiveDeadlineDays: 2,
      reasons: [{ messageCode: 'DEADLINE_PROTECTION_SPHT_PROPOSED', messageParams: { proposedBy: 'RISK_AGENT' } }],
    };
  }

  // F: Literatur-Einzelfall – möglicherweise bereits als MIR gemeldet (M2, rein informativ)
  const initialRef = initial?.submissions.find((s) => s.eudamedReference)?.eudamedReference ?? null;
  if (initial && initialRef) {
    const sf = at(T - 0.2 * DAY, () =>
      ingest({
        sourceType: 'LITERATURE',
        jurisdiction: 'GB',
        awarenessDate: iso(T - 0.2 * DAY),
        device: c10a._input?.device,
        title: 'Case Report (fiktiv): Explantation nach Komplikation – bereits behördlich gemeldet',
        narrative:
          'Fallbericht in einer Fachzeitschrift zu einem Einzelfall, der dem bereits gemeldeten Vorkommnis stark ähnelt. Die Autoren geben an, der Fall sei „an die zuständige Behörde gemeldet“ worden.',
      } as SignalCreate),
    );
    const cf = getInternal(caseOf(sf));
    cf.alreadyReported = {
      status: 'POSSIBLE_MATCH',
      matchedCaseId: c10a.id,
      matchedCaseNumber: c10a.reference,
      matchedReportId: initial.id,
      eudamedReference: initialRef,
      basis: [
        { messageCode: 'ALREADY_REPORTED_POSSIBLE_MATCH', messageParams: { caseNumber: c10a.reference } },
        { messageCode: 'ALREADY_REPORTED_PUBLICATION_CLAIM_UNVERIFIED', messageParams: {} },
      ],
      publicationClaim: 'an die zuständige Behörde gemeldet',
      followUpCheckRequired: false,
    };
  }
}

const requireRoleImpl = requireRole;

resetMockStore();

// ---------------------------------------------------------------- PmsApi
export const mockApi: PmsApi = {
  getMe: () => respond(() => currentUserForMock()),
  getUserDirectory: () => respond(() => Object.fromEntries(DEMO_USERS.map((u) => [u.id, u.displayName]))),
  getKpis: () => respond(kpis),

  listSignals: () => respond(() => [...state.signals].reverse()),
  getSignal: (id) =>
    respond(() => {
      const s = state.signals.find((x) => x.id === id);
      if (!s) throw new ApiError(404, 'Signal nicht gefunden');
      return s;
    }),
  createSignal: (body) =>
    respond(() => {
      if (!body.title || !body.narrative) throw new ApiError(422, 'Titel und Beschreibung sind Pflicht.');
      return ingest(body);
    }),
  uploadSignal: async (file, meta: SignalUploadMeta) => {
    let text = '';
    try {
      text = typeof file.text === 'function' ? await file.text() : '';
    } catch {
      text = '';
    }
    if (file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')) {
      text = (text.match(/\(([^)]{3,})\)\s*Tj/g) ?? []).map((m) => m.replace(/^\(|\)\s*Tj$/g, '')).join(' ') || `[PDF ${file.name} – Content Understanding (Mock)]`;
    }
    const body: SignalCreate = {
      sourceType: meta.sourceType,
      jurisdiction: meta.jurisdiction,
      awarenessDate: meta.awarenessDate,
      title: meta.title || file.name,
      narrative: text.replace(/\s+/g, ' ').trim().slice(0, 4000) || file.name,
    };
    const dev = detectDevice(body);
    if (dev) body.device = { udiDi: dev.udiDi, tradeName: dev.tradeName, lot: (text.match(/Lot[:\s]+([A-Z]{2,4}-\d{4}-\d{3})/i) ?? [])[1] };
    // Scan/Bild ohne Text → Extraktion nicht möglich → Fail-safe AI_FAILED (manuelle Bewertung)
    const scanWithoutText = (file.type || '').startsWith('image/');
    if (scanWithoutText) body.narrative = `[Scan ${file.name} – kein maschinenlesbarer Text]`;
    return respond(() =>
      ingest(
        body,
        { fileName: file.name, contentType: file.type || 'application/octet-stream', sizeBytes: file.size, text: scanWithoutText ? '' : text, blob: file },
        scanWithoutText ? { aiFail: 'MANUAL_EXTRACTION' } : undefined,
      ),
    );
  },

  listCases: (f) => respond(() => filterCases(f)),
  getCase: (id) => respond(() => publicCase(getInternal(id))),
  medicalReview: (id, body) => respond(() => doMedicalReview(id, body)),
  raReview: (id, body) => respond(() => doRaReview(id, body)),

  getReport: (c, r) => respond(() => publicReport(findReport(c, r).r)),
  updateReport: (c, r, body) => respond(() => publicReport(doUpdateReport(c, r, body.sections))),
  approveReport: (c, r, body) =>
    respond(() => publicReport(doApprove(c, r, body.comment, { acknowledgeIncomplete: body.acknowledgeIncomplete, incompleteJustification: body.incompleteJustification }))),
  submitReport: (c, r) => respond(() => publicReport(doSubmit(c, r))),

  getCaseAudit: (id) =>
    respond(() => {
      const c = getInternal(id);
      const ids = new Set<string>([c.id, ...c.signals.map((s) => s.id), ...c.reviewDecisions.map((d) => d.id), ...c.reports.map((r) => r.id), ...c.reports.flatMap((r) => r.submissions.map((s) => s.id)), ...c.deadlines.map((d) => d.id)]);
      return state.audit.filter((e) => ids.has(e.objectId));
    }),
  verifyLedger: () =>
    respond(() => {
      requireRoleImpl('Auditor', 'Admin');
      const v = verifyChain();
      return {
        verified: v.ok,
        verifiedAt: iso(),
        method: 'Hash-Chain-Emulation (Mock) – produktiv: sys.sp_verify_database_ledger_from_digest_storage',
        message: v.ok ? `Ledger konsistent: ${state.audit.length} Einträge, Kette lückenlos.` : `Ledger-Verletzung bei Eintrag #${v.brokenAt}`,
        digestCount: Math.ceil(state.audit.length / 25),
        lastDigest: state.audit[state.audit.length - 1]?.payloadHash.slice(0, 64),
        checkedEvents: state.audit.length,
      };
    }),

  listDeadlines: () => respond(() => allDeadlines().sort((a, b) => a.dueDate.localeCompare(b.dueDate))),
  listAlerts: () => respond(alerts),

  listPeriodicReports: (t) => respond(() => state.periodic.filter((r) => r.type === t)),
  generatePeriodicReport: (t, body) =>
    respond(() => {
      requireRoleImpl('RAReviewer', 'PRRC', 'Admin');
      return genPeriodic(t, body);
    }),

  listActors: () => respond(() => state.actors),
  listDevices: () => respond(() => state.devices),
  listCertificates: () => respond(() => state.certificates),
  syncMasterData: (body) =>
    respond(() => {
      requireRoleImpl('Admin', 'RAReviewer');
      const t = iso();
      const ents = body.entity === 'ALL' ? (['ACTOR', 'DEVICE', 'CERTIFICATE'] as const) : [body.entity];
      const msgIds: string[] = [];
      let pulled = 0;
      for (const e of ents) {
        const mid = uuid('pull' + e);
        msgIds.push(mid);
        simLog({ messageId: mid, correlationId: mid, direction: 'INBOUND', type: 'PullRequest', serviceId: e, serviceOperation: 'GET', nodeCode: MANUFACTURER_SRN });
        const list = e === 'ACTOR' ? state.actors : e === 'DEVICE' ? state.devices : state.certificates;
        list.forEach((x) => (x.lastSyncedAt = t));
        pulled += list.length;
        simLog({ messageId: uuid('resp' + e), correlationId: mid, direction: 'OUTBOUND', type: 'PullResponse', serviceId: e, serviceOperation: 'GET', nodeCode: 'EUDAMED', ackCode: 'SUCCESS', payloadXml: `<pullResponse entity="${e}" pageNumber="1" pageSize="50" total="${list.length}"/>` });
      }
      // Demo: Nach Sync ist der Importeur aktiv
      const imp = state.actors.find((a) => a.role === 'IM');
      if (imp) imp.status = 'ACTIVE';
      audit({ eventType: 'MASTERDATA_SYNC', actor: currentUserForMock().id, actorType: 'HUMAN', objectType: 'MasterData', objectId: body.entity, summary: `EUDAMED-Pull ${ents.join(', ')}: ${pulled} Datensätze` });
      return { entity: body.entity, pulled, updated: 1, messageIds: msgIds, syncedAt: t };
    }),

  getGatewaySubmission: (id) =>
    respond(() => {
      for (const c of state.cases) for (const r of c.reports) for (const s of r.submissions) if (s.id === id) return { ...s, reportType: r.type };
      throw new ApiError(404, 'Submission nicht gefunden');
    }),

  getSimStatus: () => respond(() => ({ mode: 'SIMULATOR' as const, faults: state.simFaults, messageCount: state.simMessages.length })),
  listSimMessages: () => respond(() => state.simMessages),
  setSimFaults: (faults) =>
    respond(() => {
      requireRoleImpl('Admin');
      state.simFaults = { ...faults };
      return state.simFaults;
    }),
  resetSim: () =>
    respond(() => {
      requireRoleImpl('Admin');
      state.simMessages = [];
      state.simFaults = { latencyMs: 1500, reject: false, timeout: false, tokenExpired: false, deviceNotRegistered: false };
    }),

  // ---- API-Vertrag v2 ----
  rerunAi: (id, justification, options) => respond(() => doRerunAi(id, justification, options)),
  rerunExtraction: (id, justification, options) => respond(() => doRerunExtraction(id, justification, options)),
  addCaseDocument: (id, file, meta) => respond(() => doAddCaseDocument(id, file, meta)),
  manualAssessment: (id, justification) => respond(() => doManualAssessment(id, justification)),
  updateCaseFields: (id, body) => respond(() => doUpdateFields(id, body)),
  listLots: (udiDi) => respond(() => lotsFor(udiDi)),
  getSignalSource: (id) => respond(() => signalSource(id)),
  getSignalDocument: (id, download = false) => respondBlob(() => signalDocument(id, download)),
  listCaseLinks: (id) => respond(() => getInternal(id).links ?? []),
  createCaseLink: (id, body) => respond(() => doCreateLink(id, body)),
  removeCaseLink: (id, linkId, justification) => respond(() => doRemoveLink(id, linkId, justification)),
  searchKnowledge: (p) => respond(() => doSearch(p)),
  getKnowledgeItem: (kind, id) => respond(() => doKnowledgeItem(kind, id)),
  getCaseReportPdf: (c, r) => respondBlob(() => caseReportPdf(c, r)),
  getPeriodicReportPdf: (t, r) => respondBlob(() => periodicReportPdf(t, r)),

  // ---- Eval2/MDR (Vertrag v1) ----
  resolveAwarenessClarification: (id, body) => respond(() => doResolveAwarenessClarification(id, body)),
  createFollowUpReport: (caseId, reportId, body) => respond(() => doCreateFollowUp(caseId, reportId, body)),
};
