import { ApiError } from './client';
import { currentLang, tr } from '../i18n';

/** Known English backend messages → i18n keys in namespace `errors` (order = priority). */
const KNOWN: [RegExp, string][] = [
  [/manual assessment required/i, 'manualAssessmentRequired'],
  [/four[- ]?eyes|self[- ]?approv|author cannot approve|own report/i, 'fourEyes'],
  [/justification (is )?required|justification must|missing justification|justification.*(empty|too short)/i, 'justificationRequired'],
  [/deadline change (confirmation )?required|confirm.*deadline/i, 'deadlineConfirm'],
  [/invalid (status |state )?transition|cannot transition|not allowed in (status|state)|invalid state/i, 'invalidTransition'],
  [/lot .*(does not match|not match|mismatch)/i, 'lotMismatch'],
  [/unknown (udi|device|lot|product)/i, 'unknownMasterData'],
  [/(role|roles) .*required|requires role|insufficient (role|permission)|forbidden|not authori[sz]ed|permission denied|access denied/i, 'forbidden'],
  [/not authenticated|unauthori[sz]ed|token (expired|invalid)|missing token/i, 'unauthenticated'],
  [/already (exists|linked)|duplicate link/i, 'alreadyExists'],
  [/ai (analysis )?(is )?(still )?running|already running/i, 'aiRunning'],
  [/simulator admin API disabled/i, 'simAdminDisabled'],
  [/not found|does not exist|no such/i, 'notFound'],
  [/field required|value error|validation/i, 'validation'],
  [/failed to fetch|networkerror|network error|load failed/i, 'network'],
];

const STATUS_KEYS = [400, 401, 403, 404, 409, 413, 415, 422, 429, 500, 502, 503, 504];

const GERMAN_HINT = /[äöüßÄÖÜ]|\b(nicht|bitte|erforderlich|und|der|die|das|ist|nur|kein|keine|Fall|Rolle|Begründung|Pflicht)\b/;

function known(msg: string): string | undefined {
  for (const [re, key] of KNOWN) if (re.test(msg)) return tr(`errors:known.${key}`);
  return undefined;
}

/**
 * User-facing error message in the current UI language:
 * localized backend `message` (matching `lang`) → `detailDe` (German UI) → known message → status code → original text.
 */
export function errorMessage(error: unknown): string {
  if (error === null || error === undefined) return '';
  const lang = currentLang();
  if (error instanceof ApiError) {
    const body = error.body ?? {};
    const localized = typeof body.message === 'string' && body.lang === lang ? (body.message as string) : undefined;
    if (localized) return localized;
    if (lang === 'de' && error.detailDe) return error.detailDe;
    const msg = error.message ?? '';
    if (lang === 'de' && msg && GERMAN_HINT.test(msg)) return msg;
    const k = known(msg);
    if (k) return k;
    const st = STATUS_KEYS.includes(error.status) ? error.status : error.status >= 500 ? 500 : undefined;
    const byStatus = st ? tr(`errors:status.${st}`) : undefined;
    if (byStatus) return msg && !/^HTTP \d+$/.test(msg) ? `${byStatus} (${msg})` : byStatus;
    return msg || tr('errors:unknown', { status: error.status });
  }
  const msg = error instanceof Error ? error.message : String(error);
  if (lang === 'de' && GERMAN_HINT.test(msg)) return msg;
  return known(msg) ?? msg;
}

/** @deprecated use errorMessage – kept for existing callers; returns the message in the current UI language. */
export const errorMessageDe = errorMessage;

export function isApiError(error: unknown, status?: number): error is ApiError {
  return error instanceof ApiError && (status === undefined || error.status === status);
}
