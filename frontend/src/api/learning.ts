import { config } from '../config';
import { tr } from '../i18n';
import { request, requestBlob } from './http';
import type { BlobDownload } from './types';
import type {
  CaseLearning,
  ChangeProposal,
  Correction,
  GateRun,
  GoldEntry,
  GoldOverview,
  GoldVersion,
  LearningDashboard,
  Precedent,
  ProposalAction,
  ReasonCode,
} from './learningTypes';

const STATIC_REASON_CODES: [string, boolean][] = [
  ['DEADLINE_WRONG', true],
  ['CATEGORY_WRONG', true],
  ['REPORTABILITY_WRONG', true],
  ['CAUSALITY_OVERESTIMATED', true],
  ['CAUSALITY_UNDERESTIMATED', true],
  ['SEVERITY_WRONG', true],
  ['IMDRF_WRONG', true],
  ['EXTRACTION_WRONG', true],
  ['DUPLICATE_MISSED', true],
  ['DUPLICATE_WRONG', true],
  ['RATIONALE_INCOMPLETE', true],
  ['NEW_INFORMATION', false],
  ['OTHER', true],
];

/** Fallback, falls /learning/reasons nicht erreichbar ist (gleich wie backend/app/learning/catalog.py); Labels in der aktuellen UI-Sprache. */
export function staticReasons(): ReasonCode[] {
  return STATIC_REASON_CODES.map(([code, aiError]) => ({ code, label: tr(`learning:reasons.${code}`), aiError }));
}

export interface LearningApi {
  reasons(): Promise<ReasonCode[]>;
  caseLearning(caseId: string): Promise<CaseLearning>;
  caseCorrections(caseId: string): Promise<Correction[]>;
  proposePrecedent(caseId: string, justification: string): Promise<Precedent>;
  promoteGold(caseId: string, justification: string): Promise<GoldEntry>;
  precedents(status?: string): Promise<Precedent[]>;
  decidePrecedent(id: string, action: 'APPROVE' | 'REJECT' | 'RETIRE', justification: string, reviewDue?: string): Promise<Precedent>;
  dashboard(days?: number): Promise<LearningDashboard>;
  runPatterns(minSupport?: number): Promise<{ patterns: number; created: ChangeProposal[] }>;
  feedbackDownload(format: 'csv' | 'jsonl'): Promise<BlobDownload>;
  proposals(status?: string): Promise<ChangeProposal[]>;
  proposal(id: string): Promise<ChangeProposal>;
  proposalAction(id: string, action: ProposalAction, note: string): Promise<ChangeProposal>;
  proposalShadow(id: string, enabled: boolean, runNow: boolean, note?: string): Promise<ChangeProposal>;
  runGate(proposalId?: string): Promise<{ status: string; run?: GateRun; job?: string }>;
  gateRuns(proposalId?: string): Promise<GateRun[]>;
  gold(): Promise<GoldOverview>;
  curateGold(id: string, body: { expected?: Record<string, unknown>; note?: string; debatable?: boolean; pseudonymised?: boolean; justification: string }): Promise<GoldEntry>;
  decideGold(id: string, action: 'APPROVE' | 'REJECT', justification: string): Promise<GoldEntry>;
  freezeGold(changelog: string): Promise<GoldVersion>;
  goldExport(version?: string): Promise<BlobDownload>;
}

const base = () => config.apiBaseUrl;
const get = <T,>(p: string) => request<T>(base(), `/learning${p}`);
const send = <T,>(p: string, body: unknown, method = 'POST') =>
  request<T>(base(), `/learning${p}`, { method, body: JSON.stringify(body) });

function qs(params: Record<string, unknown>) {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') s.set(k, String(v));
  const str = s.toString();
  return str ? `?${str}` : '';
}

const httpLearning: LearningApi = {
  reasons: () => get('/reasons'),
  caseLearning: (id) => get(`/cases/${id}`),
  caseCorrections: (id) => get(`/cases/${id}/corrections`),
  proposePrecedent: (id, justification) => send(`/cases/${id}/precedent`, { justification }),
  promoteGold: (id, justification) => send(`/cases/${id}/gold`, { justification }),
  precedents: (status) => get(`/precedents${qs({ status })}`),
  decidePrecedent: (id, action, justification, reviewDue) =>
    send(`/precedents/${id}/decision`, { action, justification, reviewDue }),
  dashboard: (days) => get(`/dashboard${qs({ days })}`),
  runPatterns: (minSupport) => send(`/patterns/run${qs({ minSupport })}`, {}),
  feedbackDownload: (format) =>
    requestBlob(base(), `/learning/feedback?format=${format}`, `feedback_dataset.${format}`),
  proposals: (status) => get(`/proposals${qs({ status })}`),
  proposal: (id) => get(`/proposals/${id}`),
  proposalAction: (id, action, note) => send(`/proposals/${id}/action`, { action, note }),
  proposalShadow: (id, enabled, runNow, note = '') => send(`/proposals/${id}/shadow`, { enabled, runNow, note }),
  runGate: (proposalId) => send('/gate/run', { proposalId, wait: true }),
  gateRuns: (proposalId) => get(`/gate/runs${qs({ proposalId })}`),
  gold: () => get('/gold'),
  curateGold: (id, body) => send(`/gold/${id}`, body, 'PATCH'),
  decideGold: (id, action, justification) => send(`/gold/${id}/decision`, { action, justification }),
  freezeGold: (changelog) => send('/gold/versions', { changelog }),
  goldExport: (version) => requestBlob(base(), `/learning/gold/export.yaml${qs({ version })}`, 'gold_set.yaml'),
};

/** Offline-Mock (VITE_USE_MOCK): leere, aber wohlgeformte Antworten, damit die Seiten rendern. */
const now = () => new Date().toISOString();
const emptyDashboard: LearningDashboard = {
  periodDays: 365,
  casesReviewed: 0,
  casesCorrected: 0,
  correctionRate: 0,
  corrections: 0,
  byAgent: [],
  byField: [],
  byProduct: [],
  byJurisdiction: [],
  timeline: [],
  reasons: [],
  direction: { stricter: 0, laxer: 0 },
  topPatterns: [],
  shadow: [],
};
const unsupported = () => Promise.reject(new Error(tr('learning:mock.unavailable')));
const blob = (name: string, text: string): Promise<BlobDownload> =>
  Promise.resolve({ blob: new Blob([text]), fileName: name, contentType: 'text/plain', sha256: null });

const mockLearning: LearningApi = {
  reasons: () => Promise.resolve(staticReasons()),
  caseLearning: () => Promise.resolve({ precedent: null, gold: null }),
  caseCorrections: () => Promise.resolve([]),
  proposePrecedent: unsupported,
  promoteGold: unsupported,
  precedents: () => Promise.resolve([]),
  decidePrecedent: unsupported,
  dashboard: () => Promise.resolve(emptyDashboard),
  runPatterns: () => Promise.resolve({ patterns: 0, created: [] }),
  feedbackDownload: (f) => blob(`feedback_dataset.${f}`, ''),
  proposals: () => Promise.resolve([]),
  proposal: unsupported,
  proposalAction: unsupported,
  proposalShadow: unsupported,
  runGate: unsupported,
  gateRuns: () => Promise.resolve([]),
  gold: () => Promise.resolve({ seed: [], seedVersion: 'mock', cases: [], versions: [], latestVersion: null }),
  curateGold: unsupported,
  decideGold: unsupported,
  freezeGold: () => Promise.resolve({ id: 'mock', version: 'mock', entries: 0, createdBy: 'mock', createdAt: now() }),
  goldExport: () => blob('gold_set.yaml', ''),
};

export const learningApi: LearningApi = config.useMock ? mockLearning : httpLearning;
