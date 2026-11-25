/**
 * Client für die Konnektoren-API (FSN-Abruf Behörden, EUDAMED-Stammdatenabgleich, Literatur-Monitoring).
 * Eigenes Modul (additiv) – nutzt camelize/Auth-Header aus http.ts. Im Mock-Modus nicht verfügbar (braucht das Backend).
 */
import { config } from '../config';
import { ApiError } from './client';
import { camelize, getAuthHeaders } from './http';
import { tr } from '../i18n';

export type MatchClass = 'OWN_PRODUCT' | 'COMPETITOR_SIMILAR' | 'IRRELEVANT';
export type LitClass = 'CASE_REPORT_OWN_DEVICE' | 'SAFETY_SIGNAL_DEVICE_CLASS' | 'STATE_OF_THE_ART' | 'IRRELEVANT';

export interface ConnectorRun {
  runId: string;
  kind: 'FSN' | 'MASTERDATA' | 'LITERATURE';
  source: string;
  trigger: string;
  status: 'RUNNING' | 'OK' | 'PARTIAL' | 'FAILED' | string;
  startedAt: string;
  finishedAt?: string | null;
  stats: Record<string, number | string | unknown>;
  error?: string | null;
  cursorBefore?: string | null;
  cursorAfter?: string | null;
  startedBy?: string | null;
}

export interface AuditEntry {
  eventType: string;
  actor: string;
  actorRole?: string | null;
  at: string;
  fromStatus?: string | null;
  toStatus?: string | null;
  justification?: string | null;
  recordHash?: string | null;
}

export interface FsnNotice {
  fsnId: string;
  authority: string;
  country: string;
  authorityRef: string;
  title: string;
  manufacturer?: string | null;
  deviceName?: string | null;
  deviceType?: string | null;
  models: string[];
  lots: string[];
  udiDis: string[];
  actionType?: string | null;
  implantable?: boolean | null;
  implantedDevicesAffected?: boolean | null;
  responseDeadline?: string | null;
  publishedAt?: string | null;
  url?: string | null;
  documentUrl?: string | null;
  matchClass: MatchClass;
  deviceFamily?: string | null;
  status: string;
  duplicateOf?: string | null;
  signalId?: string | null;
  reviewCategory?: string | null;
  reviewOutcome?: string | null;
  hasDocument: boolean;
  createdAt?: string | null;
}

export interface FsnDetail extends FsnNotice {
  problem?: string | null;
  risk?: string | null;
  requiredActions?: string | null;
  contentType?: string | null;
  rawSha256?: string | null;
  extraction?: Record<string, unknown> | null;
  matchDetails?: { reasons?: string[]; score?: number; [k: string]: unknown } | null;
  matchedDeviceId?: string | null;
  reviewComment?: string | null;
  reviewedBy?: string | null;
  reviewedAt?: string | null;
  text?: string;
  duplicates: FsnNotice[];
  audit: AuditEntry[];
}

export interface FsnSource {
  authority: string;
  country: string;
  jurisdiction: string;
  listingUrl: string;
  terms: string;
  lastRun?: ConnectorRun | null;
  running: boolean;
}

export interface MasterdataDelta {
  deltaId: string;
  entity: string;
  localKey: string;
  field: string;
  localValue?: string | null;
  remoteValue?: string | null;
  severity: 'CRITICAL' | 'WARNING' | 'INFO';
  rule?: string | null;
  message: string;
  remoteSnapshot?: Record<string, unknown> | null;
  applicable?: boolean | null;
  status: 'OPEN' | 'ACCEPTED' | 'REJECTED' | 'RESOLVED' | string;
  decidedBy?: string | null;
  decidedAt?: string | null;
  decisionComment?: string | null;
  createdAt?: string | null;
  lastSeenAt?: string | null;
}

export interface LitSourceStatus {
  source: string;
  name: string;
  enabled: boolean;
  cadenceMinutes: number;
  attribution: string;
  lastRun?: ConnectorRun | null;
  lastSuccessAt?: string | null;
  nextDueAt?: string | null;
  due: boolean;
  runs24h: number;
  hits24h: number;
  errors24h: number;
  hitsTotal: number;
}

export interface LitCitation {
  hitId?: string;
  quote: string;
}

export interface LitHit {
  hitId: string;
  source: string;
  sourceId: string;
  pmid?: string | null;
  pmcid?: string | null;
  doi?: string | null;
  nctId?: string | null;
  title: string;
  authors?: string | null;
  journal?: string | null;
  publicationDate?: string | null;
  publicationType?: string | null;
  url?: string | null;
  openAccess?: boolean | null;
  fulltextAvailable?: boolean | null;
  classification?: LitClass | null;
  confidence?: number | null;
  rationale?: string | null;
  citations: LitCitation[];
  status: string;
  profileKey?: string | null;
  profileVersion?: number | null;
  deviceFamily?: string | null;
  matchedTerms: string[];
  signalId?: string | null;
  linkedCaseIds: string[];
  linkedSignalIds: string[];
  alsoIn: string[];
  manualReason?: string | null;
  decidedBy?: string | null;
  decidedAt?: string | null;
  decisionReason?: string | null;
  hasDocument: boolean;
  createdAt?: string | null;
  abstract?: string | null;
  screening?: Record<string, unknown> | null;
}

export interface LitHitDetail extends LitHit {
  linkedCases: { caseId: string; caseNumber: string; title?: string | null }[];
  audit: AuditEntry[];
}

export interface LitProfile {
  profileKey: string;
  version: number;
  isCurrent: boolean;
  active: boolean;
  name: string;
  deviceId?: string | null;
  deviceFamily?: string | null;
  emdnCode?: string | null;
  tradeNames: string[];
  manufacturer?: string | null;
  deviceTerms: string[];
  hazardTerms: string[];
  sources: string[];
  changeNote?: string | null;
  createdBy?: string | null;
  createdAt?: string | null;
}

export interface LiveSearchResult {
  run: ConnectorRun;
  profile: Record<string, unknown>;
  hits: LitHit[];
  errors: string[];
  case?: { caseId: string; caseNumber: string } | null;
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (config.useMock) throw new ApiError(503, tr('market:api.mockUnavailable'));
  const headers: Record<string, string> = { Accept: 'application/json', ...(await getAuthHeaders()) };
  if (init.body) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${config.apiBaseUrl}${path}`, { ...init, headers });
  const text = await res.text();
  let data: unknown;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown })?.detail ?? data;
    throw new ApiError(res.status, typeof detail === 'string' ? detail : `HTTP ${res.status}`, detail);
  }
  return camelize<T>(data);
}

const post = (body: unknown, method = 'POST'): RequestInit => ({ method, body: JSON.stringify(body ?? {}) });
function qs(p: Record<string, unknown>) {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== null && v !== '') s.set(k, String(v));
  const str = s.toString();
  return str ? `?${str}` : '';
}
const enc = encodeURIComponent;

/** URL des gespeicherten Originaldokuments (für iframe/Download; Auth-Header nötig → über fetchDocument). */
export async function fetchDocumentUrl(path: string): Promise<{ url: string; type: string }> {
  const res = await fetch(`${config.apiBaseUrl}${path}`, { headers: await getAuthHeaders() });
  if (!res.ok) throw new ApiError(res.status, res.status === 404 ? tr('market:api.documentUnavailable') : `HTTP ${res.status}`);
  const blob = await res.blob();
  return { url: URL.createObjectURL(blob), type: blob.type };
}

export const connectorsApi = {
  listFsn: (f: { authority?: string; matchClass?: string; status?: string; includeFiltered?: boolean } = {}) =>
    call<FsnNotice[]>(`/fsn${qs({ authority: f.authority, match_class: f.matchClass, status: f.status, include_filtered: f.includeFiltered })}`),
  fsnSources: () => call<FsnSource[]>('/fsn/sources'),
  getFsn: (id: string) => call<FsnDetail>(`/fsn/${enc(id)}`),
  reviewFsn: (id: string, body: { outcome: string; comment?: string; matchClass?: string }) => call<FsnDetail>(`/fsn/${enc(id)}/review`, post(body)),
  fetchFsn: (sources?: string[]) => call<{ status: string }>('/fsn/fetch', post({ sources })),

  listDeltas: (status = 'OPEN') =>
    call<{ deltas: MasterdataDelta[]; lastRun?: ConnectorRun | null; running: boolean }>(`/masterdata/eudamed/deltas${qs({ status })}`),
  decideDelta: (id: string, body: { accept: boolean; comment?: string }) =>
    call<MasterdataDelta>(`/masterdata/eudamed/deltas/${enc(id)}/decide`, post(body)),
  syncEudamed: () => call<{ status: string }>('/masterdata/eudamed/sync', post({})),

  literatureStatus: () => call<{ sources: LitSourceStatus[]; running: boolean; threshold: number }>('/literature/status'),
  listHits: (f: { status?: string; classification?: string; source?: string; includeFiltered?: boolean; caseId?: string } = {}) =>
    call<LitHit[]>(
      `/literature/hits${qs({ status: f.status, classification: f.classification, source: f.source, include_filtered: f.includeFiltered, case_id: f.caseId })}`,
    ),
  getHit: (id: string) => call<LitHitDetail>(`/literature/hits/${enc(id)}`),
  decideHit: (id: string, body: { action: 'IMPORT' | 'ACCEPT' | 'DISCARD'; reason?: string; classification?: string }) =>
    call<LitHit>(`/literature/hits/${enc(id)}/decide`, post(body)),
  linkCase: (id: string, caseId: string, comment?: string) => call<LitHit>(`/literature/hits/${enc(id)}/link-case`, post({ caseId, comment })),
  searchNow: (sources?: string[]) => call<{ status: string }>('/literature/search-now', post({ sources })),
  liveSearch: (body: { query?: string; caseId?: string; sources?: string[]; sinceDays?: number; maxResults?: number }) =>
    call<LiveSearchResult>('/literature/live-search', post(body)),
  listProfiles: () => call<{ profiles: LitProfile[]; sources: { code: string; name: string; attribution: string }[] }>('/literature/profiles'),
  profileVersions: (key: string) => call<LitProfile[]>(`/literature/profiles/${enc(key)}/versions`),
  saveProfile: (key: string, body: Partial<LitProfile> & { changeNote: string }) =>
    call<LitProfile>(`/literature/profiles/${enc(key)}`, post(body, 'PUT')),

  listRuns: (f: { kind?: string; source?: string } = {}) => call<ConnectorRun[]>(`/connectors/runs${qs(f)}`),
};

// ---- Labels (Getter → Übersetzung zur Renderzeit in der aktuellen Sprache) ----
function labelMap<K extends string>(prefix: string, keys: readonly K[]): Record<K, string> {
  const o = {} as Record<K, string>;
  for (const k of keys) Object.defineProperty(o, k, { get: () => tr(`market:${prefix}.${k}`), enumerable: true });
  return o;
}

export const authorityLabel: Record<string, string> = {
  BFARM: 'BfArM (DE)',
  HPRA: 'HPRA (IE)',
  MHRA: 'MHRA (GB/NI)',
  ANSM: 'ANSM (FR)',
};
export const matchClassLabel: Record<MatchClass, string> = labelMap('matchClass', ['OWN_PRODUCT', 'COMPETITOR_SIMILAR', 'IRRELEVANT'] as const);
export const fsnStatusLabel: Record<string, string> = labelMap('fsnStatus', ['NEW', 'FORWARDED', 'TRANSFER_REVIEW', 'DUPLICATE', 'FILTERED', 'REVIEWED']);
export const actionTypeLabel: Record<string, string> = labelMap('actionType', ['RECALL', 'IFU_CHANGE', 'SOFTWARE_UPDATE', 'ADVISORY', 'OTHER']);
export const fsnOutcomeLabel: Record<string, string> = labelMap('fsnOutcome', [
  'FORWARD',
  'NOT_TRANSFERABLE',
  'TRANSFERABLE_ACTION',
  'TRANSFERABLE_NO_ACTION',
  'NOT_RELEVANT',
  'ESCALATED',
]);
export const litClassLabel: Record<LitClass, string> = labelMap('litClass', [
  'CASE_REPORT_OWN_DEVICE',
  'SAFETY_SIGNAL_DEVICE_CLASS',
  'STATE_OF_THE_ART',
  'IRRELEVANT',
] as const);
export const litStatusLabel: Record<string, string> = labelMap('litStatus', [
  'NEW',
  'IMPORTED',
  'MANUAL_SCREENING',
  'TRANSFER_REVIEW',
  'SOTA',
  'DUPLICATE',
  'FILTERED',
  'ACCEPTED',
  'DISCARDED',
  'LIVE_RESULT',
]);
export const deltaStatusLabel: Record<string, string> = labelMap('deltaStatus', ['OPEN', 'ACCEPTED', 'REJECTED', 'RESOLVED']);
export const runStatusColor = (s?: string): 'success' | 'warning' | 'danger' | 'informative' =>
  s === 'OK' ? 'success' : s === 'PARTIAL' ? 'warning' : s === 'FAILED' ? 'danger' : 'informative';
