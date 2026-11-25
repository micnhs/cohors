/** Lernkreislauf (/api/learning): Korrekturgründe, Feedback-Datensatz, Präzedenzfälle, Abweichungsanalyse,
 * Änderungsvorschläge (Vier-Augen + Evaluation-Gate + Schattenmodus) und Gold-Set. Keys sind camelCase (http.camelize). */

export interface ReasonCode {
  code: string;
  label: string;
  aiError: boolean;
}

export interface Correction {
  id: string;
  caseId: string;
  caseNumber?: string;
  source: 'MEDICAL_REVIEW' | 'RA_REVIEW' | 'FIELD_EDIT' | 'DUPLICATE_LINK' | string;
  field: string;
  fieldLabel?: string;
  agent?: string | null;
  aiValue: unknown;
  humanValue: unknown;
  aiOrigin: boolean;
  reasonCode: string;
  reasonLabel?: string;
  reasonText?: string | null;
  justification?: string | null;
  agentVersion?: string | null;
  model?: string | null;
  promptHash?: string | null;
  rulesetVersion?: string | null;
  deviceFamily?: string | null;
  jurisdiction?: string | null;
  user: string;
  role?: string | null;
  createdAt: string;
  isAiError: boolean;
}

export type ImdrfGroups = Partial<Record<'A' | 'E' | 'F', string[]>>;

export interface Precedent {
  id: string;
  key: string;
  caseId?: string | null;
  status: 'CANDIDATE' | 'APPROVED' | 'RETIRED' | 'REJECTED' | string;
  deviceFamily?: string | null;
  productName?: string | null;
  lotNumber?: string | null;
  jurisdiction?: string | null;
  outcome?: string | null;
  outcomes?: string[];
  failureMechanism?: string[];
  imdrf?: ImdrfGroups;
  summary?: string | null;
  finalCategory?: string | null;
  reportable?: boolean | null;
  deadlineDays?: number | null;
  causality?: string | null;
  severity?: string | null;
  decisionRationale?: string | null;
  aiCorrected?: boolean;
  rulesetVersion?: string | null;
  reviewDue?: string | null;
  expired?: boolean;
  pseudonymised?: boolean;
  createdBy?: string;
  approvedBy?: string | null;
  approvedAt?: string | null;
  createdAt?: string;
  /** nur in precedentsUsed: Abweichungen (true = unterschiedlich) */
  differences?: Record<string, boolean>;
}

export interface PrecedentAnalysis {
  precedentId: string;
  changesResult: boolean;
  differences: Record<string, { differs: boolean; detail?: string | null }>;
  differencesComputed?: Record<string, boolean>;
  note?: string | null;
  reviewerFinal?: Record<string, unknown>;
}

export interface ReconciliationChange {
  field: string;
  stage1?: unknown;
  proposed?: unknown;
  value?: unknown;
  precedent?: string | null;
  justification?: string | null;
  reason?: string | null;
  from?: unknown;
  adoptsPrecedentValue?: boolean;
}

export interface PrecedentReconciliation {
  precedentsUsed: Precedent[];
  analysis: PrecedentAnalysis[];
  appliedChanges: ReconciliationChange[];
  rejectedChanges: ReconciliationChange[];
  changed: boolean;
  stage1: Record<string, unknown>;
  final: Record<string, unknown>;
  summary?: string | null;
  anchoring?: { adoptions: number; attempts: number; blocked: number; adoptionAttemptsWithDifferences: number };
  retrieval?: { backend: string; candidates: number; mixed: boolean; scores?: Record<string, number> };
  status: string;
  model?: string | null;
  createdAt?: string;
}

export interface RateRow {
  key: string;
  corrections: number;
  cases: number;
  rate: number;
}

export interface CorrectionPattern {
  agent: string;
  field: string;
  aiValue: unknown;
  humanValue: unknown;
  deviceFamily?: string | null;
  support: number;
  caseIds: string[];
  jurisdictions: string[];
  reasons: Record<string, number>;
  direction: 'stricter' | 'laxer' | 'neutral' | string;
  rulesetVersions?: string[];
  promptHashes?: string[];
  signature: string;
}

export interface ShadowRun {
  id: string;
  caseId: string;
  caseNumber?: string;
  candidate: string;
  production: Record<string, unknown>;
  candidateResult: Record<string, unknown>;
  delta: { field: string; production: unknown; candidate: unknown }[];
  createdAt: string;
}

export interface ShadowSummary {
  candidate: string;
  runs: number;
  deltas: number;
  deltaRate: number | null;
  fields: Record<string, number>;
}

export interface LearningDashboard {
  periodDays: number;
  casesReviewed: number;
  casesCorrected: number;
  correctionRate: number;
  corrections: number;
  byAgent: RateRow[];
  byField: RateRow[];
  byProduct: RateRow[];
  byJurisdiction: RateRow[];
  timeline: { month: string; corrections: number; aiErrors: number; casesCorrected: number; casesReviewed: number; rate: number }[];
  reasons: { code: string; label: string; count: number }[];
  direction: { stricter: number; laxer: number };
  topPatterns: CorrectionPattern[];
  shadow: ShadowSummary[];
  overlay?: { version: number; label: string; keys: string[]; rules: unknown[]; prompts: Record<string, string[]> };
}

export type GateMetrics = Record<string, number>;

export interface GateFailure {
  metric: string;
  baseline?: number;
  candidate?: number;
  reason?: string;
}

export interface GateResult {
  key: string;
  kind: string;
  twinOf?: string | null;
  expected: Record<string, unknown>;
  actual?: Record<string, unknown> | null;
  score?: { pass: boolean; categoryOk?: boolean; reportableOk?: boolean; deadlineOk?: boolean; errorDirection?: string | null };
  baseline?: { actual?: Record<string, unknown> | null; score?: GateResult['score'] };
  error?: string | null;
}

export interface GateRun {
  id: string;
  candidateLabel: string;
  proposalId?: string | null;
  goldSetVersion?: string | null;
  provider?: string;
  status: 'PASSED' | 'FAILED' | 'RUNNING' | 'ERROR' | string;
  metrics: GateMetrics;
  baselineMetrics?: GateMetrics | null;
  failures: GateFailure[];
  createdBy: string;
  createdAt: string;
  results?: GateResult[];
}

export type ProposalStatus = 'PROPOSED' | 'UNDER_REVIEW' | 'APPROVED' | 'RELEASED' | 'REJECTED';
export type ProposalAction = 'START_REVIEW' | 'APPROVE' | 'RELEASE' | 'REJECT' | 'RETIRE';

export interface ChangeProposal {
  id: string;
  key: string;
  kind: 'RULE' | 'PROMPT';
  title: string;
  targetAgent?: string | null;
  status: ProposalStatus;
  shadow: boolean;
  change: Record<string, unknown>;
  support: number;
  createdBy: string;
  reviewedBy?: string | null;
  approvedBy?: string | null;
  releasedBy?: string | null;
  releasedVersion?: string | null;
  decisionNote?: string | null;
  approvedAt?: string | null;
  releasedAt?: string | null;
  createdAt: string;
  gate?: GateRun | null;
  pattern?: CorrectionPattern;
  evidence?: {
    caseId: string;
    caseNumber?: string;
    aiValue: unknown;
    humanValue: unknown;
    reasonCode: string;
    justification?: string | null;
    rulesetVersion?: string | null;
    promptHash?: string | null;
    at?: string;
  }[];
  shadowRuns?: ShadowRun[];
}

export interface GoldEntry {
  id?: string;
  key: string;
  caseId?: string | null;
  kind: 'CASE' | 'TWIN' | string;
  origin: 'SEED' | 'PROMOTED' | 'TWIN' | string;
  twinOf?: string | null;
  status?: 'CANDIDATE' | 'APPROVED' | 'REJECTED' | string;
  contested?: boolean;
  signal?: Record<string, unknown>;
  expected: Record<string, unknown>;
  debatable?: boolean;
  note?: string | null;
  title?: string | null;
  sourceRef?: string | null;
  pseudonymised?: boolean;
  createdBy?: string;
  curatedBy?: string | null;
  approvedBy?: string | null;
  approvedAt?: string | null;
  createdAt?: string;
}

export interface GoldVersion {
  id: string;
  version: string;
  entries: number;
  goldKeys?: string[];
  contentHash?: string;
  changelog?: string | null;
  createdBy: string;
  createdAt: string;
}

export interface GoldOverview {
  seed: GoldEntry[];
  seedVersion: string;
  cases: GoldEntry[];
  versions: GoldVersion[];
  latestVersion: GoldVersion | null;
}

export interface CaseLearning {
  precedent: Precedent | null;
  gold: GoldEntry | null;
}
