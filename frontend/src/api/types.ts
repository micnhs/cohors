import type { DissentDirectionInfo, ReportLineage } from './eval2Types';
/**
 * Typen gemäß Architekturkonzept PMS-Pilot (Abschnitt 4.1 Zustandsmaschine, 5 Datenmodell,
 * 11.1 Backend-API, 11.2 Gateway-API). JSON-Felder in camelCase.
 * Abweichungen zum Backend (z. B. snake_case) werden zentral in src/api/http.ts normalisiert.
 */
import type { TechnicalCorrelation } from '../technical/types';

export type Role = 'MedicalReviewer' | 'RAReviewer' | 'PRRC' | 'Auditor' | 'QA' | 'Admin';
export const ROLES: Role[] = ['MedicalReviewer', 'RAReviewer', 'PRRC', 'Auditor', 'QA', 'Admin'];

export type SourceType =
  | 'HOSPITAL'
  | 'LITERATURE'
  | 'AUTHORITY'
  | 'EUDAMED'
  | 'QUALITY_TEST'
  | 'PATIENT'
  | 'SOCIAL_MEDIA';
export const SOURCE_TYPES: SourceType[] = [
  'HOSPITAL',
  'LITERATURE',
  'AUTHORITY',
  'EUDAMED',
  'QUALITY_TEST',
  'PATIENT',
  'SOCIAL_MEDIA',
];

export type Jurisdiction = 'EU' | 'IE' | 'GB' | 'NI';
export const JURISDICTIONS: Jurisdiction[] = ['EU', 'IE', 'GB', 'NI'];

export type CaseStatus =
  | 'RECEIVED'
  | 'TRIAGED'
  | 'AI_ASSESSED'
  | 'AI_FAILED'
  | 'MEDICAL_REVIEW'
  | 'DEFERRED'
  | 'INFO_REQUESTED'
  | 'RA_REVIEW'
  | 'CLOSED_NOT_REPORTABLE'
  | 'REPORT_DRAFTED'
  | 'SUBMISSION_APPROVED'
  | 'SUBMITTED'
  | 'ACKNOWLEDGED'
  | 'SUBMISSION_FAILED'
  | 'CLOSED';
export const CASE_STATUSES: CaseStatus[] = [
  'RECEIVED',
  'TRIAGED',
  'AI_ASSESSED',
  'AI_FAILED',
  'MEDICAL_REVIEW',
  'DEFERRED',
  'INFO_REQUESTED',
  'RA_REVIEW',
  'CLOSED_NOT_REPORTABLE',
  'REPORT_DRAFTED',
  'SUBMISSION_APPROVED',
  'SUBMITTED',
  'ACKNOWLEDGED',
  'SUBMISSION_FAILED',
  'CLOSED',
];

export type DeviceFamily = 'HEART_VALVE' | 'STENT' | 'HIP' | 'KNEE' | 'SPINE' | 'ICD';
export const DEVICE_FAMILIES: DeviceFamily[] = ['HEART_VALVE', 'STENT', 'HIP', 'KNEE', 'SPINE', 'ICD'];

/** MDR-Kritikalität / Meldekategorie (Art. 87): SPHT 2 Tage, Tod/unerwartete schwerw. Verschlechterung 10 Tage, sonstige schwerw. 15 Tage. */
export type CriticalityCategory =
  | 'SPHT'
  | 'DEATH_OR_SERIOUS_DETERIORATION'
  | 'SERIOUS_INCIDENT'
  | 'NON_SERIOUS'
  | 'NOT_AN_INCIDENT';
export const CRITICALITY_CATEGORIES: CriticalityCategory[] = [
  'SPHT',
  'DEATH_OR_SERIOUS_DETERIORATION',
  'SERIOUS_INCIDENT',
  'NON_SERIOUS',
  'NOT_AN_INCIDENT',
];

export type HarmSeverity = 'DEATH' | 'SERIOUS_DETERIORATION' | 'INTERVENTION_REQUIRED' | 'NON_SERIOUS' | 'NONE' | 'UNKNOWN';
export const HARM_SEVERITIES: HarmSeverity[] = [
  'DEATH',
  'SERIOUS_DETERIORATION',
  'INTERVENTION_REQUIRED',
  'NON_SERIOUS',
  'NONE',
  'UNKNOWN',
];

/** Kausalitätskategorien nach MDCG 2023-3 */
export type Causality = 'NOT_RELATED' | 'POSSIBLE' | 'PROBABLE' | 'CAUSAL_RELATIONSHIP';
export const CAUSALITIES: Causality[] = ['NOT_RELATED', 'POSSIBLE', 'PROBABLE', 'CAUSAL_RELATIONSHIP'];

export type ReportType = 'MIR_INITIAL' | 'MIR_FOLLOWUP' | 'MIR_FINAL' | 'FSCA' | 'TREND' | 'PSR' | 'PSUR';
export const CASE_REPORT_TYPES: ReportType[] = ['MIR_INITIAL', 'MIR_FOLLOWUP', 'MIR_FINAL', 'FSCA', 'TREND'];

export type Channel = 'EUDAMED' | 'HPRA' | 'MHRA_MORE';
export const CHANNELS: Channel[] = ['EUDAMED', 'HPRA', 'MHRA_MORE'];

export type AckCode = 'SUCCESS' | 'WARNING' | 'ERROR';

export type MedicalReviewAction = 'ACCEPT' | 'ACCEPT_WITH_CHANGES' | 'DEFER' | 'REQUEST_INFO' | 'REACTIVATE';
export type RaDecision = 'REPORTABLE' | 'NOT_REPORTABLE';

// ---------- Benutzer ----------
export interface Me {
  id: string;
  displayName: string;
  email?: string;
  roles: Role[];
}

// ---------- Agenten-Provenienz ----------
export interface Citation {
  source: string;
  reference: string;
  excerpt?: string;
  url?: string;
}

export interface AgentProvenance {
  agentName: string;
  agentVersion: string;
  model: string;
  modelVersion?: string;
  promptHash: string;
  rulesetVersion?: string;
  kbSnapshot?: string;
  /** language of the generated free text (en|de); absent for legacy (German) results */
  outputLanguage?: string | null;
  traceId: string;
  runAt: string;
  citations?: Citation[];
}

// ---------- Signale ----------
export interface ExtractedField {
  name: string;
  label?: string;
  value: string | number | boolean | null;
  confidence: number; // 0..1
}

export interface SourceDocument {
  id: string;
  fileName: string;
  contentType: string;
  sizeBytes?: number;
  url?: string;
  textPreview?: string;
}

export type SignalStatus = 'RECEIVED' | 'PROCESSING' | 'PROCESSED' | 'DUPLICATE' | 'FAILED';

export interface Signal {
  id: string;
  sourceType: SourceType;
  title: string;
  narrative?: string;
  jurisdiction: Jurisdiction;
  awarenessDate: string;
  receivedAt: string;
  status: SignalStatus;
  caseId?: string | null;
  duplicateOf?: string | null;
  documents?: SourceDocument[];
  extractedFields?: ExtractedField[];
  extractionMethod?: string | null;
  deviceUdiDi?: string;
  lot?: string;
  /** §9: PRIMARY | FOLLOW_UP | DUPLICATE … */
  linkType?: SignalLinkType | null;
  processingErrors?: SignalProcessingError[];
}

export interface SignalCreate {
  sourceType: SourceType;
  jurisdiction: Jurisdiction;
  awarenessDate: string;
  title: string;
  narrative: string;
  reporter?: string;
  device?: { udiDi?: string; tradeName?: string; lot?: string; serialNumber?: string };
  patient?: { ageYears?: number; sex?: 'F' | 'M' | 'U' };
  eventDate?: string;
  outcome?: string;
  [extra: string]: unknown;
}

export interface SignalUploadMeta {
  sourceType: SourceType;
  jurisdiction: Jurisdiction;
  awarenessDate: string;
  title?: string;
}

// ---------- Bewertungen ----------
export interface ImdrfCode {
  annex: 'A' | 'B' | 'C' | 'D' | 'E' | 'F' | 'G';
  code: string;
  term: string;
}

/** Abschnitt der medizinisch-technischen Begründung (Markdown) */
export interface RationaleSection {
  title: string;
  content: string;
  citations?: Citation[];
}

/** Abweichung zwischen primärer medizinischer Bewertung (Agent 2) und unabhängigem Verifier (Zweitmeinung) */
export interface MedicalDissent extends DissentDirectionInfo {
  fields: string[];
  primary: Record<string, unknown>;
  verifier: Record<string, unknown>;
  verifierNotes?: string[];
  /** HIGH = Dissens (Human Review), LOW = reine Code-Abweichung (Info) */
  severity?: 'HIGH' | 'LOW';
  resolution?: 'HUMAN_REVIEW' | 'INFO';
}

export interface ImdrfBinding {
  catalogVersion?: string;
  mapped?: { annex?: string; from: string; to: string }[];
  dropped?: { annex?: string; code: string }[];
  llmF?: string[];
  fDerivedFromOutcomes?: boolean;
}

export interface MedicalAssessment {
  /** gesetzt, wenn Verifier in Kausalität, Melde-Tendenz, Kategorie oder Frist abweicht (Human Review) */
  dissent?: MedicalDissent | null;
  /** nur IMDRF-Codes/Schweregrad-Formulierung weichen ab – geringe Relevanz, keine Eskalation */
  codeMismatch?: MedicalDissent | null;
  imdrfBinding?: ImdrfBinding | null;
  lossOfTherapyActiveImplant?: boolean;
  verifier?: { status: string; agreement: boolean; notes?: string[]; provenance?: AgentProvenance } | null;
  reportabilityTendency?: string | null;
  /** ausführliche medizinisch-technische Begründung (Markdown); alternativ auf Fallebene (CaseDetail.rationale) */
  rationale?: string;
  rationaleSections?: RationaleSection[];
  harm: boolean;
  harmSeverity: HarmSeverity;
  summary: string;
  imdrfCodes: ImdrfCode[];
  causality: Causality;
  causalityRationale: string;
  missingInformation: string[];
  /** nur positiv belegte SPHT-Kriterien (Art. 2 Nr. 66 MDR); nur diese lösen SPHT/2 Tage aus */
  sphtIndicators?: string[];
  /** SPHT-Prüfhinweise/negative Befunde ohne positiven Beleg (lösen SPHT nicht aus, werden auditiert) */
  sphtReviewNotes?: string[];
  confidence: number;
  provenance: AgentProvenance;
}

export type CorrelationKind = 'SIMILAR_CASE' | 'SAME_LOT' | 'SAME_IMDRF_CODE' | 'LITERATURE' | 'AUTHORITY_NOTICE';

export interface CorrelationItem {
  kind: CorrelationKind;
  refId: string;
  title: string;
  date?: string;
  similarity?: number;
  summary?: string;
  source?: string;
}

export interface CorrelationResult {
  summary: string;
  items: CorrelationItem[];
  provenance: AgentProvenance;
  /** Technische Korrelation gegen die Produktdatenbank (Spezifikation, Designverifizierung, Chargen-QA, RMF). */
  technicalCorrelation?: TechnicalCorrelation | null;
  /** Eval2 M5: Ähnlichkeitsschwelle und Anzahl ausgefilterter schwacher Verknüpfungen */
  similarityThreshold?: number | null;
  weakLinksFiltered?: number | null;
}

export interface RiskSeriesPoint {
  period: string;
  rate: number;
  baseline: number;
  threshold?: number;
}

export interface RiskAssessment {
  indicator: string;
  method: 'POISSON_EXACT' | 'CUSUM' | 'THRESHOLD';
  observedCount: number;
  exposure: number;
  rate: number; // je 1.000 Implantate
  baselineRate: number;
  rateRatio: number;
  pValue: number;
  ciLow: number;
  ciHigh: number;
  threshold?: number;
  thresholdExceeded: boolean;
  pmsPlanVersion: string;
  series: RiskSeriesPoint[];
  provenance: AgentProvenance;
}

export interface CriticalityProposal {
  serious: boolean;
  spht: boolean;
  /** null, wenn keine KI-Bewertung vorliegt (Fail-safe / manuelle Bewertung) */
  category: CriticalityCategory | null;
  deadlineDays: 2 | 10 | 15 | null;
  trendRelevant: boolean;
  fscaRecommended: boolean;
  /** KI-/Regelvorschlag zur Meldepflicht (Basis für den Korrekturgrund im RA Review) */
  reportable?: boolean | null;
  reportType?: ReportType | null;
  rationale: string;
  ruleset: string;
  provenance: AgentProvenance;
  /** Eval2 M4: SPHT-Prüfung (Regel vs. Agentenvorschlag, menschliche Entscheidung) */
  sphtCheck?: import('./eval2Types').SphtCheck | null;
}

// ---------- Entscheidungen ----------
export interface FieldChange {
  field: string;
  before: unknown;
  after: unknown;
}

/** Vom Medical Reviewer änderbare Felder des KI-Vorschlags */
export interface MedicalReviewChanges {
  harmSeverity?: HarmSeverity;
  causality?: Causality;
  imdrfCodes?: ImdrfCode[];
  serious?: boolean;
  spht?: boolean;
  category?: CriticalityCategory;
  deadlineDays?: 2 | 10 | 15 | null;
  trendRelevant?: boolean;
  summary?: string;
  /** überarbeitete medizinisch-technische Begründung (Markdown) */
  rationale?: string;
}

export interface MedicalReviewRequest {
  action: MedicalReviewAction;
  changes?: MedicalReviewChanges;
  justification: string;
  /** Pflicht-Korrekturgrund (Katalog /learning/reasons), wenn KI-Werte geändert werden */
  reasonCode?: string;
  reasonCodes?: Record<string, string>;
  reasonText?: string;
  /** Eval2 M1: Pflicht bei ACCEPT/ACCEPT_WITH_CHANGES, wenn dissent.resolutionRequired */
  dissentResolution?: import('./eval2Types').DissentResolution;
  /** Eval2 M4: Pflicht bei ACCEPT/ACCEPT_WITH_CHANGES, wenn sphtCheck.decisionRequired */
  sphtDecision?: import('./eval2Types').SphtDecision;
  /** Eval2 M3: REQUEST_INFO – Schlüssel aus missingInformationItems und Empfänger; Frist läuft weiter */
  requestedItems?: string[];
  recipient?: string;
}

export interface RaReviewRequest {
  decision: RaDecision;
  reportType?: ReportType;
  jurisdictions: Jurisdiction[];
  channels: Channel[];
  justification: string;
  reasonCode?: string;
  reasonText?: string;
  /** Eval2 R1: Bestätigung einer Fristlockerung (Vier-Augen, mit Begründung) */
  confirmDeadlineChange?: boolean;
}

export interface ReviewDecision {
  id: string;
  role: Role;
  user: string;
  action: MedicalReviewAction | RaDecision | 'APPROVE' | 'SUBMIT' | 'AWARENESS_CLARIFICATION' | (string & {});
  justification: string;
  changes?: FieldChange[];
  reasonCode?: string | null;
  /** R2b: Feld → Begründungscode (RA-Zeilen: {}) */
  reasonCodes?: Record<string, string>;
  /** R2b: bei REQUEST_INFO angeforderte Schlüssel und Empfänger */
  requestedItems?: string[] | null;
  recipient?: string | null;
  /** R2b: z. B. AWARENESS_CLARIFICATION (action = Ergebnis) */
  type?: string | null;
  /** R3: wirksame SPHT-Entscheidung (ausdrücklich oder implizit) */
  sphtDecision?: import('./eval2Types').SphtDecision | null;
  /** R3: REPORT_APPROVAL / REPORT_FOLLOW_UP – betroffener Bericht */
  reportId?: string | null;
  /** Eval2 M1/R2a: im Medical Review gewählte Dissens-Auflösung */
  dissentResolution?: import('./eval2Types').DissentResolution | null;
  createdAt: string;
}

export interface ReportabilityDecision {
  proposal: { category: CriticalityCategory; deadlineDays: number | null; reportType?: ReportType | null; reportable?: boolean | null };
  decision: RaDecision;
  reportType?: ReportType;
  jurisdictions: Jurisdiction[];
  channels: Channel[];
  justification: string;
  decidedBy: string;
  decidedAt: string;
}

// ---------- Fristen & Alerts ----------
export type DeadlineType =
  | 'VIGILANCE_REPORT'
  | 'FOLLOW_UP'
  | 'FSN_COMMENT'
  | 'PSUR_CYCLE'
  | 'MASTERDATA_UPDATE'
  | 'TREND_REPORT';

export interface Deadline {
  id: string;
  caseId?: string | null;
  caseReference?: string;
  type: DeadlineType;
  /** Rule-Fristschlüssel (§12.6), z. B. DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION */
  deadlineType?: import('./eval2Types').RuleDeadlineType | null;
  days?: number | null;
  label?: string;
  startDate: string;
  dueDate: string;
  status: 'OPEN' | 'MET' | 'BREACHED';
  /** 0 = keine, 1 = Hinweis (50 %), 2 = Eskalation PRRC (75 %), 3 = kritisch (90 %) */
  escalationLevel: 0 | 1 | 2 | 3;
  consumedPct?: number;
  /** Eval2 R1: vorläufige Schutzfrist (legalBasis beginnt mit „PROVISORISCH – “) */
  provisional?: boolean;
  legalBasis?: string | null;
  jurisdiction?: string | null;
}

export interface Alert {
  id: string;
  level: 'INFO' | 'WARNING' | 'CRITICAL';
  message: string;
  /** Stable code + params for client-side rendering; `message` is already localised per Accept-Language. */
  messageCode?: string | null;
  messageParams?: Record<string, unknown> | null;
  messageDe?: string | null;
  lang?: string;
  caseId?: string | null;
  deadlineId?: string | null;
  createdAt: string;
  agent?: string;
  acknowledged?: boolean;
}

// ---------- Reports & Submissions ----------
export type ReportFieldType =
  | 'text'
  | 'multiline'
  | 'markdown'
  | 'enum'
  | 'enumList'
  | 'boolean'
  | 'number'
  | 'date'
  | 'list'
  | 'imdrf'
  | 'table';

export interface ReportField {
  /** Dotted payload path, e.g. ``incident.patient.ageYears`` or ``devices.0.lotNumber``. */
  key: string;
  /** Server-localised label (fallback; the UI resolves ``reportField.<leaf>`` first). */
  label: string;
  value: string;
  multiline?: boolean;
  type?: ReportFieldType;
  /** Sub-heading inside the section (e.g. "Patient", "Device: Gelvaro Pro"). */
  group?: string | null;
  readOnly?: boolean;
  /** Enum name for ``enum``/``enumList`` fields (labels: ``reportEnum.<enum>.<code>``). */
  enum?: string;
  options?: { value: string; label: string }[];
  /** Localised display text of enum/boolean values. */
  display?: string;
  /** IMDRF code -> catalogue term. */
  terms?: Record<string, string>;
  columns?: { key: string; label: string }[];
  rows?: Record<string, string>[];
}

export interface ReportSection {
  key: string;
  title: string;
  fields: ReportField[];
}

export type ReportStatus = 'DRAFT' | 'APPROVED' | 'SUBMITTED' | 'ACKNOWLEDGED' | 'FAILED';

export interface ProcessingReportEntry {
  entity: string;
  status: AckCode;
  message: string;
}

export interface Submission {
  id: string;
  reportId?: string;
  channel: Channel;
  jurisdiction: Jurisdiction;
  messageId: string;
  correlationId: string;
  status: 'QUEUED' | 'SENT' | 'ACKNOWLEDGED' | 'FAILED';
  ackCode?: AckCode | null;
  eudamedReference?: string | null;
  processingReport?: ProcessingReportEntry[];
  xmlEvidence?: string | null;
  submittedAt: string;
  acknowledgedAt?: string | null;
}

export interface RegulatoryReport extends ReportLineage {
  /** Eval2 3.5: Vollständigkeit (nur MIR); unvollständige Freigabe nur mit Bestätigung + Begründung */
  completeness?: import('./eval2Types').ReportCompleteness | null;
  incompleteAcknowledged?: import('./eval2Types').IncompleteAcknowledgement | null;
  id: string;
  caseId: string;
  type: ReportType;
  version: number;
  status: ReportStatus;
  jurisdictions: Jurisdiction[];
  channels: Channel[];
  sections: ReportSection[];
  author: string;
  authorName?: string | null;
  createdByName?: string | null;
  approvedByName?: string | null;
  caseNumber?: string | null;
  approvedBy?: string | null;
  approvedAt?: string | null;
  createdAt: string;
  updatedAt: string;
  submissions: Submission[];
  provenance?: AgentProvenance;
}

export interface ReportUpdate {
  sections: ReportSection[];
}

// ---------- Fälle ----------
export interface CaseSummary {
  id: string;
  reference: string;
  title: string;
  status: CaseStatus;
  jurisdiction: Jurisdiction;
  deviceFamily: DeviceFamily;
  deviceName: string;
  udiDi?: string;
  lot?: string;
  criticality?: CriticalityCategory | null;
  serious?: boolean;
  awarenessDate: string;
  nextDeadline?: Deadline | null;
  signalCount: number;
  createdAt: string;
  updatedAt: string;
  aiStatus?: AiStatus;
  failedAgents?: string[];
  failsafeReason?: FailsafeReason | null;
  canRerunAi?: boolean;
  /** älterer Feldname (Fallback für canRerunAi) */
  canRerun?: boolean;
  manualAssessmentRequired?: boolean;
  /** Eval2 (Listenflags) */
  deadlineRelaxationPending?: boolean;
  /** Eval2 M1: offener Dissens wartet auf menschliche Auflösung (manualAssessmentRequired bleibt Fail-safe) */
  dissentResolutionPending?: boolean;
  informationStatus?: import('./eval2Types').InformationStatus | null;
  awarenessClarificationPending?: boolean;
  sphtReviewRequired?: boolean;
}

export interface CaseDetail extends CaseSummary {
  narrative: string;
  /** §9: aktuelle Ausführung je Pipeline-Schritt */
  pipelineRuns?: PipelineRun[];
  /** §9: KI-Läufe (älteste zuerst, letzte = aktuell) */
  aiRunHistory?: AiRunVersion[];
  rerunSteps?: PipelineStep[];
  canRerunExtraction?: boolean;
  rerunExtractionHint?: string | null;
  rerunAiHint?: string | null;
  reviewResetWarning?: string | null;
  canAddDocument?: boolean;
  processSteps?: ProcessStep[];
  caseFields?: Record<string, CaseField>;
  canEditFields?: boolean;
  links?: CaseLink[];
  /** false, wenn der Fall als Duplikat eines anderen Falls verknüpft ist */
  countedInStatistics?: boolean;
  patientPseudonym?: string;
  signals: Signal[];
  medicalAssessment?: MedicalAssessment | null;
  /** medizinisch-technische Begründung des Medical Assessment Agent (Markdown) */
  rationale?: string | null;
  rationaleSections?: RationaleSection[] | null;
  correlations?: CorrelationResult | null;
  risk?: RiskAssessment | null;
  criticalityProposal?: CriticalityProposal | null;
  /** effektive Werte nach menschlicher Änderung (falls vorhanden) */
  humanOverrides?: MedicalReviewChanges | null;
  reviewDecisions: ReviewDecision[];
  reportability?: ReportabilityDecision | null;
  reports: RegulatoryReport[];
  deadlines: Deadline[];
  /** Lernkreislauf: Stufe-2-Abgleich gegen Präzedenzfälle (null = nicht gelaufen) */
  precedentReconciliation?: import('./learningTypes').PrecedentReconciliation | null;
  /** strukturierte Korrekturen (KI-Wert → Menschwert + Korrekturgrund) */
  corrections?: import('./learningTypes').Correction[];
  /** Präzedenzfall, der aus diesem Fall entstanden ist */
  precedent?: import('./learningTypes').Precedent | null;
  /** Eval2 R1: Fristenschutz (Schutzfrist, vorgeschlagene Lockerung, verhinderte Lockerungen) */
  deadlineProtection?: import('./eval2Types').DeadlineProtection | null;
  /** Eval2 3.1: Eingangs-/Kenntniszeitpunkt mit Grundlage */
  awareness?: import('./eval2Types').CaseAwareness | null;
  /** Eval2 3.2: fehlende Angaben (Fallebene) und Nachforderungen */
  missingInformationItems?: import('./eval2Types').MissingInformationItem[] | null;
  informationRequests?: import('./eval2Types').InformationRequest[] | null;
  /** Eval2 3.3: Quellenbewertung */
  sourceAssessment?: import('./eval2Types').SourceAssessment | null;
  /** Eval2 3.4: Kenntnis-Klärung RA/PRRC */
  awarenessClarification?: import('./eval2Types').AwarenessClarification | null;
  canResolveAwarenessClarification?: boolean;
  /** Eval2 M2: Literatur-Einzelfall bereits gemeldet? */
  alreadyReported?: import('./eval2Types').AlreadyReported | null;
}

export interface CaseFilters {
  status?: CaseStatus | '';
  jurisdiction?: Jurisdiction | '';
  deviceFamily?: DeviceFamily | '';
  criticality?: CriticalityCategory | '';
  /** nur Fälle mit Frist innerhalb n Tagen */
  deadlineWithinDays?: number | '';
  q?: string;
}

// ---------- Audit ----------
export interface AuditEvent {
  id: string;
  seq: number;
  timestamp: string;
  eventType: string;
  actor: string;
  actorType: 'AGENT' | 'HUMAN' | 'SYSTEM';
  role?: Role | null;
  objectType: string;
  objectId: string;
  summary?: string;
  payload?: unknown;
  diff?: FieldChange[];
  aiVsHuman?: { field: string; ai: unknown; human: unknown }[];
  payloadHash: string;
  prevHash: string;
}

export interface LedgerVerification {
  verified: boolean;
  verifiedAt: string;
  method: string;
  message: string;
  digestCount?: number;
  lastDigest?: string;
  checkedEvents?: number;
  issues?: unknown[];
  /** Gabelungen durch Nebenläufigkeit (Hashes intakt) – keine Integritätsverletzung */
  warnings?: LedgerWarning[];
}

// ---------- Dashboard ----------
export interface DashboardKpis {
  openCasesByStatus: Partial<Record<CaseStatus, number>>;
  openCasesTotal: number;
  signalToDecisionHoursMedian: number | null;
  deadlinesAtRisk: number;
  deadlinesBreached: number;
  overrideRatePct: number | null;
  submissionsTotal: number;
  submissionsByAckCode: Partial<Record<AckCode, number>>;
  signalsLast30Days?: number;
}

// ---------- Periodische Reports ----------
export type PeriodicReportType = 'TREND' | 'PSR' | 'PSUR';

export interface TrendPoint {
  period: string;
  value: number;
  baseline: number;
  threshold: number;
  breach: boolean;
}

export interface PeriodicReport {
  id: string;
  type: PeriodicReportType;
  deviceFamily: DeviceFamily;
  periodFrom: string;
  periodTo: string;
  status: 'DRAFT' | 'APPROVED' | 'SUBMITTED';
  generatedAt: string;
  pmsPlanVersion: string;
  lineageTag: string;
  summary: string;
  indicator?: string;
  method?: string;
  breach?: boolean;
  series?: TrendPoint[];
  tables?: { title: string; columns: string[]; rows: (string | number)[][] }[];
  sections?: { title: string; content: string }[];
}

export interface PeriodicReportRequest {
  deviceFamily: DeviceFamily;
  periodFrom: string;
  periodTo: string;
  indicator?: string;
}

// ---------- Stammdaten ----------
export interface ActorRecord {
  srn: string;
  role: 'MF' | 'AR' | 'IM';
  name: string;
  country: string;
  status: 'ACTIVE' | 'INACTIVE' | 'PENDING';
  lastSyncedAt?: string;
}

export interface DeviceRecord {
  basicUdiDi: string;
  udiDi: string;
  tradeName: string;
  family: DeviceFamily;
  riskClass: string;
  markets: Jurisdiction[];
  emdn?: string;
  legacy: boolean;
  registered: boolean;
  lastSyncedAt?: string;
}

export interface CertificateRecord {
  certificateNumber: string;
  nbNumber: string;
  nbName?: string;
  type: string;
  validUntil: string;
  basicUdiDis: string[];
  status: 'VALID' | 'EXPIRED' | 'SUSPENDED' | 'WITHDRAWN';
  lastSyncedAt?: string;
}

export interface MasterSyncRequest {
  entity: 'ACTOR' | 'DEVICE' | 'CERTIFICATE' | 'ALL';
}

export interface MasterSyncResult {
  entity: string;
  pulled: number;
  updated: number;
  messageIds?: string[];
  syncedAt: string;
}

// ---------- Gateway / Simulator ----------
export interface GatewaySubmissionStatus extends Submission {
  reportType?: ReportType;
}

export type SimMessageType = 'Push' | 'PullRequest' | 'PullResponse' | 'Acknowledge';

export interface SimMessage {
  id: string;
  messageId: string;
  correlationId: string;
  direction: 'INBOUND' | 'OUTBOUND';
  type: SimMessageType;
  serviceId: string;
  serviceOperation: string;
  nodeCode?: string;
  nodeId?: string;
  ackCode?: AckCode | null;
  eudamedReference?: string | null;
  timestamp: string;
  payloadXml?: string;
}

export interface SimFaults {
  latencyMs: number;
  reject: boolean;
  timeout: boolean;
  tokenExpired: boolean;
  deviceNotRegistered: boolean;
}

export interface SimStatus {
  mode: 'SIMULATOR' | 'PLAYGROUND' | 'PRODUCTION';
  faults: SimFaults;
  messageCount: number;
}

// ---------- API-Vertrag v2: Fail-safe, Prozess, Falldaten, Dokumente, Verknüpfungen, Wissensbasis ----------
export type AiStatus = 'RUNNING' | 'COMPLETED' | 'FAILED' | 'NOT_APPLICABLE';
export type FailsafeReason = 'AGENT_FAILURE' | 'MANUAL_EXTRACTION';

export type ProcessStepStatus = 'done' | 'active' | 'open' | 'error' | 'skipped';
export interface ProcessStep {
  key: string;
  label: string;
  status: ProcessStepStatus;
  at?: string | null;
  actor?: string | null;
  detail?: string | null;
  labelEn?: string;
  detailEn?: string | null;
}

export type CaseFieldOrigin = 'AI' | 'MANUAL' | 'SUBMITTED' | 'NONE';
export interface CaseField {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  value: any;
  origin: CaseFieldOrigin;
  label: string;
  editable: boolean;
  confidence?: number | null;
  quote?: string | null;
  correctedBy?: string | null;
  correctedAt?: string | null;
  justification?: string | null;
}

export interface CaseFieldsUpdateRequest {
  changes: Record<string, string | number | null>;
  justification: string;
  confirmDeadlineChange?: boolean;
  reasonCode?: string;
  reasonCodes?: Record<string, string>;
  reasonText?: string;
}

export interface DeadlineImpact {
  before?: string | null;
  after?: string | null;
  shortened: boolean;
  /** Rule-Fristschlüssel (§12.6) */
  deadlineType?: import('./eval2Types').RuleDeadlineType | null;
  /** Eval2 R1 */
  relaxed?: boolean;
  items?: import('./eval2Types').DeadlineImpactItem[];
}

export interface CaseFieldsUpdateResponse extends CaseDetail {
  rerunRecommended?: boolean;
  deadlineImpact?: DeadlineImpact | null;
}

export interface LotRecord {
  lotNumber: string;
  udiDi: string;
  deviceName?: string;
  deviceFamily?: string;
  manufacturingDate?: string | null;
}

export type ViewerKind = 'pdf' | 'image' | 'text' | 'email' | 'none';
export interface SignalSourceField {
  field: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  value: any;
  confidence?: number | null;
  quote?: string | null;
}
export interface SignalSource {
  signalId: string;
  hasDocument: boolean;
  fileName?: string | null;
  contentType?: string | null;
  sizeBytes?: number | null;
  sha256?: string | null;
  viewerKind: ViewerKind;
  extractionMethod?: string | null;
  extraction?: Record<string, unknown> | null;
  extractedText?: string | null;
  extractedFields?: SignalSourceField[];
  rawSignal?: Record<string, unknown> | null;
  documentUrl?: string | null;
  downloadUrl?: string | null;
}

/** Ergebnis eines Blob-Downloads (Originaldokument, PDF-Export). */
export interface BlobDownload {
  blob: Blob;
  fileName: string;
  contentType: string;
  sha256?: string | null;
}

export type LinkTargetType = 'CASE' | 'SIGNAL' | 'DOCUMENT';
export type LinkType = 'DUPLICATE_OF' | 'RELATED' | 'SAME_LOT_TREND' | 'LITERATURE_FSN';
export const LINK_TYPES: LinkType[] = ['DUPLICATE_OF', 'RELATED', 'SAME_LOT_TREND', 'LITERATURE_FSN'];
export interface CaseLink {
  id: string;
  caseId: string;
  targetType: LinkTargetType;
  targetId: string;
  targetLabel: string;
  targetCaseId?: string | null;
  linkType: LinkType;
  justification: string;
  createdBy: string;
  createdAt: string;
  status: 'ACTIVE' | 'REMOVED';
  removedBy?: string | null;
  removedAt?: string | null;
  removalJustification?: string | null;
}
export interface CaseLinkCreate {
  targetType: LinkTargetType;
  targetId: string;
  linkType: LinkType;
  justification: string;
}

export type SearchKind = 'SIGNAL' | 'CASE' | 'DOCUMENT' | 'KB';
export const SEARCH_KINDS: SearchKind[] = ['SIGNAL', 'CASE', 'DOCUMENT', 'KB'];
export const SEARCH_SOURCES = [
  'HOSPITAL',
  'LITERATURE',
  'EUDAMED',
  'AUTHORITY',
  'QUALITY',
  'PATIENT',
  'SOCIAL_MEDIA',
  'DISTRIBUTOR',
  'KB_LITERATURE',
  'KB_REGULATORY',
  'KB_PRODUCT',
] as const;
export type SearchSource = (typeof SEARCH_SOURCES)[number];

export interface SearchHit {
  kind: SearchKind;
  id: string;
  title: string;
  snippet: string;
  score: number;
  source?: string | null;
  documentType?: string | null;
  deviceFamily?: string | null;
  lot?: string | null;
  udiDi?: string | null;
  jurisdiction?: string | null;
  date?: string | null;
  caseId?: string | null;
  caseReference?: string | null;
  signalId?: string | null;
  hasDocument?: boolean;
  piiMasked: boolean;
  /** DOI / FSN-Nr. */
  reference?: string | null;
}

export interface SearchResult {
  items: SearchHit[];
  total: number;
  semantic: boolean;
  engine: 'ai-search' | 'sql+local-kb' | string;
}

export interface SearchParams {
  q?: string;
  kinds?: SearchKind[];
  deviceFamily?: string;
  lot?: string;
  source?: string;
  jurisdiction?: string;
  dateFrom?: string;
  dateTo?: string;
  limit?: number;
}

export interface KnowledgeItem extends SearchHit {
  content: string;
  metadata: Record<string, unknown>;
}

export interface LedgerWarning {
  auditEventId: string;
  issue: string;
}

// ---------- §9 Paket K: Fehlerdetails, Re-Run-Varianten, Versionierung, Folgedokumente ----------
export type PipelineStep = 'EXTRACTION' | 'INTAKE' | 'MEDICAL' | 'VERIFIER' | 'CORRELATION' | 'RISK';
export const PIPELINE_STEPS: PipelineStep[] = ['EXTRACTION', 'INTAKE', 'MEDICAL', 'VERIFIER', 'CORRELATION', 'RISK'];
export type PipelineRunStatus = 'OK' | 'FAILED' | 'SKIPPED' | 'NOT_RUN' | 'RUNNING' | 'MANUAL';
export type PipelineErrorType =
  | 'SCHEMA_VALIDATION'
  | 'TIMEOUT'
  | 'CONTENT_FILTER'
  | 'RATE_LIMIT'
  | 'AUTH'
  | 'NO_TEXT_LAYER'
  | 'NO_SIGNAL'
  | 'JOB_LOST'
  | 'SERVICE_ERROR'
  | 'UPSTREAM_FAILED'
  | 'UNKNOWN';
export type PipelineRecommendedAction =
  | 'RERUN_AI'
  | 'RERUN_EXTRACTION'
  | 'EDIT_FIELDS'
  | 'ADD_DOCUMENT'
  | 'ENABLE_CU'
  | 'MANUAL_ASSESSMENT';

export interface PipelineError {
  type: PipelineErrorType | string;
  typeLabel?: string | null;
  typeLabelEn?: string | null;
  field?: string | null;
  messageDe?: string | null;
  messageEn?: string | null;
  recommendationDe?: string | null;
  recommendationEn?: string | null;
  recommendedAction?: PipelineRecommendedAction | string | null;
  technical?: string | null;
}

export interface PipelineRun {
  step: PipelineStep | string;
  agent?: string | null;
  label?: string | null;
  status: PipelineRunStatus | string;
  runVersion?: number | null;
  at?: string | null;
  durationMs?: number | null;
  model?: string | null;
  reasoningEffort?: string | null;
  provider?: string | null;
  /** Extraktion: llm | cu | text | manual */
  method?: string | null;
  error?: PipelineError | null;
}

/** Verarbeitungsfehler am Signal (GET /api/signals, /api/signals/{id}, Case-Detail signals[]). */
export interface SignalProcessingError extends PipelineError {
  step: PipelineStep | string;
  at?: string | null;
  status?: PipelineRunStatus | string;
  runVersion?: number | null;
}

export type SignalLinkType = 'PRIMARY' | 'FOLLOW_UP' | 'DUPLICATE' | string;

export type AiRunKind = 'INITIAL' | 'AI_RERUN' | 'PARTIAL_RERUN' | 'EXTRACTION_RERUN';
export interface AiRunResult {
  category: string | null;
  ruleCategory?: string | null;
  severity?: string | null;
  primaryImdrf?: string | null;
  causality?: string | null;
  deadlineKey?: string | null;
  deadlineDays?: number | null;
  reportable?: boolean | null;
  failedAgents?: string[];
}
export interface AiRunDiff {
  field: string;
  label?: string | null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  before: any;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  after: any;
}
export interface AiRunVersion {
  version: number;
  kind: AiRunKind | string;
  fromStep?: PipelineStep | string | null;
  requestedAt: string;
  requestedBy?: string | null;
  justification?: string | null;
  current?: boolean;
  status: 'COMPLETED' | 'FAILED' | 'RUNNING' | string;
  reviewReset?: boolean;
  humanAuthoritative?: string[];
  result?: AiRunResult | null;
  diff?: AiRunDiff[];
}

export type RerunFromStep = 'INTAKE' | 'MEDICAL' | 'CORRELATION' | 'RISK';
export interface RerunAiOptions {
  fromStep?: RerunFromStep | string | null;
  confirmResetReview?: boolean;
}
export interface RerunExtractionOptions {
  confirmResetReview?: boolean;
}
export interface AddCaseDocumentMeta {
  justification: string;
  sourceType?: SourceType | string | null;
  /** Eval2 3.2: Schlüssel aus missingInformationItems, die das Dokument liefert (Formularfeld, kommagetrennt) */
  fulfillsItems?: string[];
}
export interface AddCaseDocumentResponse {
  signal: Signal;
  case: CaseDetail;
}
