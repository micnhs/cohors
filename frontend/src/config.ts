/**
 * Laufzeitkonfiguration.
 * Reihenfolge: window.__PMS_CONFIG__ (von nginx-Entrypoint in /config.js gerendert)
 * → Vite-Build-Variablen (import.meta.env.VITE_*) → Defaults (relative Pfade hinter App Gateway).
 */
export interface RuntimeConfig {
  apiBaseUrl: string;
  gatewayBaseUrl: string;
  simBaseUrl: string;
  useMock: boolean;
  authMode: 'entra' | 'demo';
  aadClientId: string;
  aadTenantId: string;
  aadAuthority: string;
  aadApiScope: string;
  aadRedirectUri: string;
  appInsightsConnectionString: string;
}

type RawConfig = Partial<Record<string, string | undefined>>;

declare global {
  interface Window {
    __PMS_CONFIG__?: RawConfig;
  }
}

function pick(runtime: RawConfig, keys: string[], fallback = ''): string {
  const env = import.meta.env as unknown as RawConfig;
  for (const k of keys) {
    const v = runtime[k];
    // nicht ersetzte Platzhalter (z. B. "${API_BASE_URL}") ignorieren
    if (v !== undefined && v !== null && String(v).trim() !== '' && !String(v).startsWith('${')) return String(v).trim();
  }
  for (const k of keys) {
    const v = env[k];
    if (v !== undefined && v !== null && String(v).trim() !== '') return String(v).trim();
  }
  return fallback;
}

function stripSlash(s: string) {
  return s.endsWith('/') ? s.slice(0, -1) : s;
}

export function loadConfig(): RuntimeConfig {
  const rt: RawConfig = (typeof window !== 'undefined' && window.__PMS_CONFIG__) || {};
  const aadClientId = pick(rt, ['VITE_AAD_CLIENT_ID', 'AAD_CLIENT_ID']);
  const aadTenantId = pick(rt, ['VITE_AAD_TENANT_ID', 'AAD_TENANT_ID']);
  const explicitMode = pick(rt, ['VITE_AUTH_MODE', 'AUTH_MODE']).toLowerCase();
  let authMode: 'entra' | 'demo' =
    explicitMode === 'entra' || explicitMode === 'demo' ? explicitMode : aadClientId ? 'entra' : 'demo';
  if (authMode === 'entra' && !aadClientId) authMode = 'demo';
  return {
    apiBaseUrl: stripSlash(pick(rt, ['VITE_API_BASE_URL', 'API_BASE_URL'], '/api')),
    gatewayBaseUrl: stripSlash(pick(rt, ['VITE_GATEWAY_BASE_URL', 'GATEWAY_BASE_URL'], '/gateway')),
    simBaseUrl: stripSlash(pick(rt, ['VITE_SIM_BASE_URL', 'SIM_BASE_URL'], '/sim')),
    useMock: pick(rt, ['VITE_USE_MOCK', 'USE_MOCK'], 'false').toLowerCase() === 'true',
    authMode,
    aadClientId,
    aadTenantId,
    aadAuthority: pick(
      rt,
      ['VITE_AAD_AUTHORITY', 'AAD_AUTHORITY'],
      aadTenantId ? `https://login.microsoftonline.com/${aadTenantId}` : 'https://login.microsoftonline.com/organizations',
    ),
    aadApiScope: pick(rt, ['VITE_AAD_API_SCOPE', 'AAD_API_SCOPE'], aadClientId ? `api://${aadClientId}/access_as_user` : ''),
    aadRedirectUri: pick(
      rt,
      ['VITE_AAD_REDIRECT_URI', 'AAD_REDIRECT_URI'],
      typeof window !== 'undefined' ? window.location.origin : '',
    ),
    appInsightsConnectionString: pick(rt, [
      'APPLICATIONINSIGHTS_CONNECTION_STRING',
      'VITE_APPLICATIONINSIGHTS_CONNECTION_STRING',
    ]),
  };
}

export const config: RuntimeConfig = loadConfig();
