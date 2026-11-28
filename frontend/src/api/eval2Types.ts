/**
 * Eval2 / MDR Art. 87 – additive API-Felder gemäß Backend-Vertrag v1 (docs/api-contract-eval2-mdr87.md).
 *
 * Alle Felder sind optional; fehlen sie, verhält sich die UI wie bisher. Fachregeln (Dissens-Richtung, Schutzfristen,
 * Pflichtangaben, Vollständigkeit) rechnet ausschließlich das Backend; die UI zeigt sie an und schickt die
 * menschliche Entscheidung. Pflicht und Aktionen kommen aus Backend-Flags (resolutionRequired, decisionRequired, canX).
 * Grundsatz: Fehlende Informationen halten die Meldefrist weder an noch verschieben sie sie.
 */
import type { CriticalityCategory, ReportType } from './types';

/**
 * Vertrag §12.6: Fristschlüssel der Eval2-Felder sind immer Rule-Namen (nicht die UI-`Deadline.type`).
 * Gilt für DeadlineRef, deadlineImpact(.items), protective/proposalDeadlineType und dissent.primary/verifier.deadline.
 */
export type RuleDeadlineType =
  | 'SPHT'
  | 'DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION'
  | 'OTHER_SERIOUS_INCIDENT'
  | 'TREND'
  | 'FSCA'
  | 'FOLLOW_UP'
  | 'FSN_COMMENT'
  | 'PSUR_CYCLE'
  | 'MASTERDATA_UPDATE';
type DeadlineType = RuleDeadlineType;

/** Regelbasierter Servertext; UI rendert de/en über i18n `case:eval2.msg.<messageCode>` */
export interface ServerMessage {
  messageCode: string;
  messageParams?: Record<string, unknown> | null;
}

// ---------- 1 Fristenschutz R1 ----------
export interface DeadlineRef {
  deadlineType: DeadlineType;
  jurisdiction: string;
  days: number | null;
  dueDate: string | null;
}

export type RelaxationSource = 'MEDICAL_REVIEW' | 'DISSENT_RESOLUTION' | 'SPHT_REJECTED';
export type BlockedRelaxationSource = 'AI_RUN' | 'FAILSAFE' | 'SYSTEM';

export interface PendingRelaxation {
  status: 'PENDING_RA_CONFIRMATION';
  source: RelaxationSource;
  proposedBy: string;
  proposedByName?: string | null;
  proposedAt: string;
  justification?: string | null;
  before: DeadlineRef[];
  /** [] = keine Meldefrist mehr */
  after: DeadlineRef[];
  /** aktuelle Person darf im RA Review bestätigen (Rolle, Status, Vier-Augen) */
  canConfirm: boolean;
}

export interface DeadlineProtection {
  protectiveDeadlineApplied: boolean;
  protectiveDeadlineType?: DeadlineType | null;
  protectiveDeadlineDays?: number | null;
  proposalDeadlineType?: DeadlineType | null;
  reasons?: ServerMessage[];
  pendingRelaxation?: PendingRelaxation | null;
  lastConfirmedRelaxation?: {
    confirmedBy: string;
    confirmedByName?: string | null;
    confirmedAt: string;
    justification: string;
    before: DeadlineRef[];
    after: DeadlineRef[];
  } | null;
  blockedRelaxations?: Array<{ at: string; source: BlockedRelaxationSource; before: DeadlineRef[]; after: DeadlineRef[] }>;
}

export type DeadlineImpactEffect = 'SHORTENED' | 'RELAXED' | 'UNCHANGED' | 'NEW' | 'REMOVED';
export interface DeadlineImpactItem {
  jurisdiction: string;
  /** nur bei Jurisdiktionskorrektur */
  previousJurisdiction?: string | null;
  deadlineType: DeadlineType;
  targetDeadlineType?: DeadlineType | null;
  before?: string | null;
  after?: string | null;
  effect: DeadlineImpactEffect;
}

// ---------- 2 M1 Gerichteter Verifier-Dissens ----------
export type DissentDirection = 'VERIFIER_STRICTER' | 'VERIFIER_LAXER' | 'MIXED' | 'NONE';
export type DissentFieldDirection = 'STRICTER' | 'LAXER' | 'DIFFERENT';
export type DissentResolution = 'ADOPT_VERIFIER' | 'KEEP_PRIMARY' | 'OWN_ASSESSMENT';
export const DISSENT_RESOLUTIONS: DissentResolution[] = ['ADOPT_VERIFIER', 'KEEP_PRIMARY', 'OWN_ASSESSMENT'];

export interface DissentDirectionInfo {
  direction?: DissentDirection | null;
  fieldDirections?: Record<string, DissentFieldDirection> | null;
  /** Verifier ist bei Kategorie, Frist oder Meldepflicht strenger */
  underReportingRisk?: boolean | null;
  primaryRationale?: string | null;
  verifierRationale?: string | null;
  resolutionRequired?: boolean | null;
  protectiveDeadlineApplied?: boolean | null;
  protectiveDeadlineType?: DeadlineType | null;
  protectiveDeadlineDays?: number | null;
  humanResolution?: DissentResolution | null;
  /** UI-Kategorie, die ADOPT_VERIFIER setzen würde; null → nicht ableitbar (422 DISSENT_ADOPT_NOT_DERIVABLE) */
  adoptVerifierCategory?: CriticalityCategory | null;
  resolvedBy?: string | null;
  resolvedByName?: string | null;
  resolvedAt?: string | null;
  resolutionJustification?: string | null;
}

// ---------- 3.1 Kenntniszeitpunkt ----------
export type AwarenessBasis = 'SIGNAL_AWARENESS_DATE' | 'SIGNAL_RECEIPT' | 'MANUAL_CORRECTION';

export interface CaseAwareness {
  receivedAt: string;
  /** = case.awarenessDate, Fristbeginn */
  awarenessDate: string;
  basis: AwarenessBasis;
  basisNote?: ServerMessage | null;
  determinedBy?: string | null;
  determinedByName?: string | null;
  determinedAt?: string | null;
  history?: Array<{ awarenessDate: string; basis: string; determinedBy: string; determinedAt: string; justification: string | null }>;
}

// ---------- 3.2 Fehlende Angaben / Nachforderung ----------
export const MISSING_INFO_KEYS = [
  'REPORTER',
  'PATIENT_IDENTIFIER',
  'DEVICE_IDENTIFICATION',
  'UDI_DI',
  'LOT_NUMBER',
  'EVENT_DATE',
  'IMPLANT_DATE',
  'PATIENT_OUTCOME',
  'CLINICAL_DOCUMENTATION',
] as const;
export type MissingInfoFixedKey = (typeof MISSING_INFO_KEYS)[number];
export type MissingInfoStatus = 'OPEN' | 'REQUESTED' | 'RECEIVED';
export type MissingInfoGroup = 'REPORTER' | 'PATIENT' | 'DEVICE' | 'EVENT' | 'CLINICAL';

export interface MissingInformationItem {
  /** fester Schlüssel oder `AI_<n>` */
  key: string;
  /** nur bei AI_* (Freitext der KI); feste Schlüssel → UI-Label je key */
  label?: string | null;
  group: MissingInfoGroup;
  source: 'RULE' | 'AI';
  status: MissingInfoStatus;
  requestedAt?: string | null;
  receivedAt?: string | null;
  requestId?: string | null;
}

export type InformationStatus = 'COMPLETE' | 'OPEN' | 'REQUESTED';

export interface InformationRequest {
  id: string;
  requestedAt: string;
  requestedBy: string;
  requestedByName?: string | null;
  recipient?: string | null;
  items: string[];
  note?: string | null;
}

// ---------- 3.3 Quellenbewertung ----------
export type SourceReliability = 'CONFIRMED' | 'CREDIBLE' | 'UNVERIFIED' | 'VAGUE';
export interface SourceAssessment {
  reliability: SourceReliability;
  sourceType: string;
  claims: string[];
  documentedFacts: string[];
  rationale?: string | null;
  origin: 'RULE' | 'AI' | 'RULE+AI';
}

// ---------- 3.4 Kenntnis-Klärung RA/PRRC ----------
export type AwarenessClarificationOutcome = 'AWARE' | 'IN_DOUBT' | 'NOT_AWARE';
export const AWARENESS_CLARIFICATION_OUTCOMES: AwarenessClarificationOutcome[] = ['AWARE', 'IN_DOUBT', 'NOT_AWARE'];

export interface AwarenessClarification {
  required: boolean;
  status: 'NOT_REQUIRED' | 'PENDING' | 'RESOLVED';
  reasons?: ServerMessage[];
  outcome?: AwarenessClarificationOutcome | null;
  justification?: string | null;
  decidedBy?: string | null;
  decidedByName?: string | null;
  decidedAt?: string | null;
  history?: Array<{ outcome: string; justification: string; decidedBy: string; decidedAt: string }>;
}

export interface AwarenessClarificationRequest {
  outcome: AwarenessClarificationOutcome;
  justification: string;
}

// ---------- 3.5 Unvollständige Meldung ----------
export interface ReportMissingField {
  /** Feldpfad wie in sections[].fields[].key */
  key: string;
  label: string;
  /** Abschnittsschlüssel wie in sections[].key */
  section: string;
  /** v1.5: Abschnittstitel in der Anfragesprache */
  sectionTitle?: string | null;
}

export interface ReportCompleteness {
  complete: boolean;
  missingFields: ReportMissingField[];
}

export interface IncompleteAcknowledgement {
  by: string;
  byName?: string | null;
  at: string;
  justification: string;
}

export interface ApproveReportRequest {
  comment?: string;
  acknowledgeIncomplete?: boolean;
  incompleteJustification?: string;
}

// ---------- 3.6 Verknüpfte Folgemeldung ----------
export interface ReportLineage {
  parentReportId?: string | null;
  initialReportId?: string | null;
  /** 0 = Erstmeldung, 1.. = Folgemeldungen */
  sequence?: number | null;
  initialEudamedReference?: string | null;
  followUpReportIds?: string[] | null;
  followUpReason?: string | null;
  canCreateFollowUp?: boolean;
  /** v1.1: erster zutreffender Hinderungsgrund (rollenunabhängig), null = Folgemeldung fachlich möglich */
  followUpBlock?: FollowUpBlock | null;
}

export type FollowUpBlock =
  | 'NOT_MIR'
  | 'CASE_CLOSED'
  | 'FOLLOW_UP_ALREADY_OPEN'
  | 'NOT_LATEST_IN_CHAIN'
  | 'PARENT_NOT_ACKNOWLEDGED'
  | 'CASE_NOT_ACKNOWLEDGED';

export type FollowUpReportType = Extract<ReportType, 'MIR_FOLLOWUP' | 'MIR_FINAL'>;
export interface FollowUpReportCreate {
  reportType: FollowUpReportType;
  reason: string;
}

// ---------- 4 M4 SPHT ----------
export type SphtProposer = 'RULES' | 'MEDICAL_AGENT' | 'RISK_AGENT' | 'VERIFIER';
export type SphtCheckStatus = 'NOT_PROPOSED' | 'CONFIRMED_BY_RULE' | 'REVIEW_REQUIRED' | 'CONFIRMED_BY_REVIEWER' | 'REJECTED_BY_REVIEWER';
export type SphtDecision = 'CONFIRM' | 'REJECT';

export interface SphtCheck {
  proposed: boolean;
  proposedBy?: SphtProposer[];
  status: SphtCheckStatus;
  criteriaMet?: ServerMessage[];
  criteriaOpen?: ServerMessage[];
  statisticsBasis?: {
    window: 'CALENDAR_QUARTER';
    sameLotClusterSize: number | null;
    clusterWindowDays: number | null;
    ratePer1000: number | null;
    baselineRatePer1000: number | null;
    pValue: number | null;
    source: 'SQL' | 'FABRIC';
  } | null;
  decisionRequired: boolean;
  decision?: SphtDecision | null;
  decidedBy?: string | null;
  decidedByName?: string | null;
  decidedAt?: string | null;
  justification?: string | null;
}

// ---------- 5 M2 Literatur-Einzelfall ----------
export interface AlreadyReported {
  status: 'CONFIRMED_DUPLICATE' | 'POSSIBLE_MATCH' | 'NO_MATCH' | 'UNKNOWN';
  matchedCaseId?: string | null;
  matchedCaseNumber?: string | null;
  matchedReportId?: string | null;
  eudamedReference?: string | null;
  basis?: ServerMessage[];
  publicationClaim?: string | null;
  followUpCheckRequired?: boolean;
}

/** Fehlercodes, die die UI gezielt behandelt (Vertrag Abschnitt 8) */
export const EVAL2_ERROR_CODES = {
  dissentResolutionRequired: 'DISSENT_RESOLUTION_REQUIRED',
  dissentResolutionConflict: 'DISSENT_RESOLUTION_CONFLICT',
  dissentAdoptNotDerivable: 'DISSENT_ADOPT_NOT_DERIVABLE',
  dissentOwnAssessmentChangesRequired: 'DISSENT_OWN_ASSESSMENT_CHANGES_REQUIRED',
  sphtDecisionRequired: 'SPHT_DECISION_REQUIRED',
  deadlineRelaxationNotPermitted: 'DEADLINE_RELAXATION_NOT_PERMITTED',
  deadlineChangeConfirmationRequired: 'DEADLINE_CHANGE_CONFIRMATION_REQUIRED',
  awarenessClarificationRequired: 'AWARENESS_CLARIFICATION_REQUIRED',
  awarenessInDoubtReportRequired: 'AWARENESS_IN_DOUBT_REPORT_REQUIRED',
  invalidStatusForClarification: 'INVALID_STATUS_FOR_CLARIFICATION',
  reportIncompleteAckRequired: 'REPORT_INCOMPLETE_ACK_REQUIRED',
  followUpAlreadyOpen: 'FOLLOW_UP_ALREADY_OPEN',
  followUpNotAllowed: 'FOLLOW_UP_NOT_ALLOWED',
} as const;
