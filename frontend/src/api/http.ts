import { config } from '../config';
import { ApiError, type PmsApi } from './client';
import { currentLang } from '../i18n';
import type { BlobDownload, CaseFilters, PeriodicReportType, SimStatus } from './types';

/** Liefert Auth-Header (Bearer-Token bei Entra ID, X-Demo-User im Demo-Modus). Wird vom AuthProvider gesetzt. */
type HeaderProvider = () => Promise<Record<string, string>>;
let headerProvider: HeaderProvider = async () => ({});
export function setAuthHeaderProvider(p: HeaderProvider) {
  headerProvider = p;
}
export function getAuthHeaders() {
  return headerProvider();
}

const SNAKE = /^[a-z][a-z0-9]*(_[a-z0-9]+)+$/;
function snakeToCamel(k: string) {
  return k.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());
}

/** Normalisiert snake_case-Keys des Backends (FastAPI/Pydantic) rekursiv auf camelCase. Enum-Keys (GROSS) bleiben unverändert. */
export function camelize<T>(value: unknown): T {
  if (Array.isArray(value)) return value.map((v) => camelize(v)) as T;
  if (value && typeof value === 'object' && !(value instanceof Blob)) {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      out[SNAKE.test(k) ? snakeToCamel(k) : k] = camelize(v);
    }
    return out as T;
  }
  return value as T;
}

/** Listen dürfen als Array oder als { items: [...] } kommen. */
function asList<T>(v: unknown): T[] {
  if (Array.isArray(v)) return v as T[];
  if (v && typeof v === 'object' && Array.isArray((v as { items?: unknown }).items)) return (v as { items: T[] }).items;
  return [];
}

function apiErrorFrom(status: number, data: unknown): ApiError {
  const body = data && typeof data === 'object' && !Array.isArray(data) ? camelize<Record<string, unknown>>(data) : undefined;
  const detail = (data as { detail?: unknown })?.detail ?? data;
  const msg =
    typeof detail === 'string' && detail
      ? detail
      : Array.isArray(detail)
        ? detail.map((d: { msg?: string }) => d?.msg ?? JSON.stringify(d)).join('; ')
        : detail && typeof detail === 'object' && typeof (detail as { message?: unknown }).message === 'string'
          ? String((detail as { message: string }).message)
          : `HTTP ${status}`;
  // detailDe/code dürfen auf oberster Ebene oder innerhalb von detail stehen
  const nested = detail && typeof detail === 'object' && !Array.isArray(detail) ? camelize<Record<string, unknown>>(detail) : undefined;
  const detailDe = (body?.detailDe ?? nested?.detailDe) as string | undefined;
  const code = (body?.code ?? nested?.code) as string | undefined;
  return new ApiError(status, msg, detail, detailDe || undefined, code || undefined, { ...(nested ?? {}), ...(body ?? {}) });
}

export async function request<T>(base: string, path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Accept-Language': currentLang(),
    ...(await headerProvider()),
    ...((init.headers as Record<string, string>) || {}),
  };
  if (init.body && !(init.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(`${base}${path}`, { ...init, headers });
  const text = await res.text();
  let data: unknown = undefined;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) throw apiErrorFrom(res.status, data);
  return camelize<T>(data);
}

/** Dateiname aus Content-Disposition (RFC 6266/5987: filename* bevorzugt). */
export function fileNameFromDisposition(header: string | null | undefined, fallback = 'download'): string {
  if (!header) return fallback;
  const star = /filename\*\s*=\s*([^']*)''([^;]+)/i.exec(header);
  if (star) {
    try {
      return decodeURIComponent(star[2].trim().replace(/^"|"$/g, ''));
    } catch {
      /* weiter mit filename= */
    }
  }
  const plain = /filename\s*=\s*("([^"]*)"|[^;]+)/i.exec(header);
  if (plain) return (plain[2] ?? plain[1]).trim();
  return fallback;
}

/** Binärdaten mit Auth-Header als Blob laden (Originaldokumente, PDF-Export). */
export async function requestBlob(base: string, path: string, fallbackName: string): Promise<BlobDownload> {
  const headers: Record<string, string> = { Accept: '*/*', ...(await headerProvider()) };
  const res = await fetch(`${base}${path}`, { headers });
  if (!res.ok) {
    const text = await res.text();
    let data: unknown = text;
    try {
      data = text ? JSON.parse(text) : undefined;
    } catch {
      /* Text-Fehler */
    }
    throw apiErrorFrom(res.status, data);
  }
  const blob = await res.blob();
  return {
    blob,
    fileName: fileNameFromDisposition(res.headers.get('Content-Disposition'), fallbackName),
    contentType: res.headers.get('Content-Type') ?? blob.type ?? 'application/octet-stream',
    sha256: res.headers.get('X-Content-SHA256'),
  };
}

export { errorMessageDe } from './errors';

const api = (p: string, init?: RequestInit) => request<unknown>(config.apiBaseUrl, p, init);
const gw = (p: string, init?: RequestInit) => request<unknown>(config.gatewayBaseUrl, p, init);
const sim = (p: string, init?: RequestInit) => request<unknown>(config.simBaseUrl, p, init);
const json = (body: unknown, method = 'POST'): RequestInit => ({ method, body: JSON.stringify(body) });

function qs(params: Record<string, unknown>) {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') s.set(k, String(v));
  }
  const str = s.toString();
  return str ? `?${str}` : '';
}

const periodicPath: Record<PeriodicReportType, string> = { TREND: 'trend', PSR: 'psr', PSUR: 'psur' };

export const httpApi: PmsApi = {
  getMe: async () => (await api('/me')) as never,
  getUserDirectory: async () => (await api('/users/directory')) as never,
  getKpis: async () => (await api('/dashboard/kpis')) as never,

  listSignals: async () => asList(await api('/signals')),
  getSignal: async (id) => (await api(`/signals/${encodeURIComponent(id)}`)) as never,
  createSignal: async (body) => (await api('/signals', json(body))) as never,
  uploadSignal: async (file, meta) => {
    const fd = new FormData();
    fd.append('file', file);
    // camelCase gemäß Vertragsstil (11.1); snake_case zusätzlich für FastAPI-Form-Parameter
    fd.append('sourceType', meta.sourceType);
    fd.append('source_type', meta.sourceType);
    fd.append('jurisdiction', meta.jurisdiction);
    fd.append('awarenessDate', meta.awarenessDate);
    fd.append('awareness_date', meta.awarenessDate);
    if (meta.title) fd.append('title', meta.title);
    return (await api('/signals/upload', { method: 'POST', body: fd })) as never;
  },

  listCases: async (f: CaseFilters = {}) =>
    asList(
      await api(
        `/cases${qs({
          status: f.status,
          jurisdiction: f.jurisdiction,
          device_family: f.deviceFamily,
          criticality: f.criticality,
          deadline_within_days: f.deadlineWithinDays,
          q: f.q,
        })}`,
      ),
    ),
  getCase: async (id) => (await api(`/cases/${encodeURIComponent(id)}`)) as never,
  medicalReview: async (id, body) => (await api(`/cases/${encodeURIComponent(id)}/medical-review`, json(body))) as never,
  raReview: async (id, body) => (await api(`/cases/${encodeURIComponent(id)}/ra-review`, json(body))) as never,

  getReport: async (c, r) => (await api(`/cases/${encodeURIComponent(c)}/reports/${encodeURIComponent(r)}`)) as never,
  updateReport: async (c, r, body) =>
    (await api(`/cases/${encodeURIComponent(c)}/reports/${encodeURIComponent(r)}`, json(body, 'PUT'))) as never,
  approveReport: async (c, r, body) =>
    (await api(`/cases/${encodeURIComponent(c)}/reports/${encodeURIComponent(r)}/approve`, json(body))) as never,
  submitReport: async (c, r) =>
    (await api(`/cases/${encodeURIComponent(c)}/reports/${encodeURIComponent(r)}/submit`, json({}))) as never,

  getCaseAudit: async (id) => asList(await api(`/cases/${encodeURIComponent(id)}/audit`)),
  verifyLedger: async () => (await api('/audit/verify')) as never,

  listDeadlines: async () => asList(await api('/deadlines')),
  listAlerts: async () => asList(await api('/alerts')),

  listPeriodicReports: async (t) => asList(await api(`/reports/${periodicPath[t]}`)),
  generatePeriodicReport: async (t, body) => (await api(`/reports/${periodicPath[t]}`, json(body))) as never,

  listActors: async () => asList(await api('/master/actors')),
  listDevices: async () => asList(await api('/master/devices')),
  listCertificates: async () => asList(await api('/master/certificates')),
  syncMasterData: async (body) => (await api('/master/sync', json(body))) as never,

  getGatewaySubmission: async (id) => (await gw(`/submissions/${encodeURIComponent(id)}`)) as never,

  getSimStatus: async () => (await sim('/admin/status')) as SimStatus,
  listSimMessages: async () => asList(await sim('/admin/messages')),
  setSimFaults: async (faults) => (await sim('/admin/faults', json(faults, 'PUT'))) as never,
  resetSim: async () => {
    await sim('/admin/reset', json({}));
  },

  // ---- API-Vertrag v2 ----
  rerunAi: async (id, justification, options = {}) =>
    (await api(
      `/cases/${encodeURIComponent(id)}/rerun-ai`,
      json({
        justification,
        ...(options.fromStep ? { fromStep: options.fromStep } : {}),
        ...(options.confirmResetReview ? { confirmResetReview: true } : {}),
      }),
    )) as never,
  rerunExtraction: async (id, justification, options = {}) =>
    (await api(
      `/cases/${encodeURIComponent(id)}/rerun-extraction`,
      json({ justification, ...(options.confirmResetReview ? { confirmResetReview: true } : {}) }),
    )) as never,
  addCaseDocument: async (id, file, meta) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('justification', meta.justification);
    if (meta.sourceType) {
      fd.append('sourceType', meta.sourceType);
      fd.append('source_type', meta.sourceType);
    }
    if (meta.fulfillsItems?.length) fd.append('fulfillsItems', meta.fulfillsItems.join(','));
    return (await api(`/cases/${encodeURIComponent(id)}/documents`, { method: 'POST', body: fd })) as never;
  },
  manualAssessment: async (id, justification) =>
    (await api(`/cases/${encodeURIComponent(id)}/manual-assessment`, json({ justification }))) as never,
  updateCaseFields: async (id, body) =>
    (await api(`/cases/${encodeURIComponent(id)}/fields`, json(body, 'PATCH'))) as never,
  listLots: async (udiDi) => asList(await api(`/master/lots${qs({ udiDi })}`)),
  getSignalSource: async (id) => (await api(`/signals/${encodeURIComponent(id)}/source`)) as never,
  getSignalDocument: (id, download = false) =>
    requestBlob(
      config.apiBaseUrl,
      `/signals/${encodeURIComponent(id)}/document${download ? '?download=true' : ''}`,
      `signal-${id}`,
    ),
  listCaseLinks: async (id) => asList(await api(`/cases/${encodeURIComponent(id)}/links`)),
  createCaseLink: async (id, body) => (await api(`/cases/${encodeURIComponent(id)}/links`, json(body))) as never,
  removeCaseLink: async (id, linkId, justification) =>
    (await api(
      `/cases/${encodeURIComponent(id)}/links/${encodeURIComponent(linkId)}/remove`,
      json({ justification }),
    )) as never,
  searchKnowledge: async (p) =>
    (await api(
      `/knowledge/search${qs({
        q: p.q,
        kinds: p.kinds?.length ? p.kinds.join(',') : undefined,
        deviceFamily: p.deviceFamily,
        lot: p.lot,
        source: p.source,
        jurisdiction: p.jurisdiction,
        dateFrom: p.dateFrom,
        dateTo: p.dateTo,
        limit: p.limit ?? 50,
      })}`,
    )) as never,
  getKnowledgeItem: async (kind, id) =>
    (await api(`/knowledge/items/${encodeURIComponent(kind)}/${encodeURIComponent(id)}`)) as never,
  getCaseReportPdf: (c, r) =>
    requestBlob(
      config.apiBaseUrl,
      `/cases/${encodeURIComponent(c)}/reports/${encodeURIComponent(r)}/pdf`,
      `${r}.pdf`,
    ),
  getPeriodicReportPdf: (t, r) =>
    requestBlob(config.apiBaseUrl, `/reports/${periodicPath[t]}/${encodeURIComponent(r)}/pdf`, `${r}.pdf`),

  // ---- Eval2/MDR (VORLÄUFIG) ----
  resolveAwarenessClarification: async (id, body) =>
    (await api(`/cases/${encodeURIComponent(id)}/awareness-clarification`, json(body))) as never,
  createFollowUpReport: async (id, rid, body) =>
    (await api(`/cases/${encodeURIComponent(id)}/reports/${encodeURIComponent(rid)}/follow-up`, json(body))) as never,
};
