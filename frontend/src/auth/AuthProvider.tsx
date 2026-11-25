import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import type { AccountInfo, IPublicClientApplication } from '@azure/msal-browser';
import { config } from '../config';
import { setAuthHeaderProvider } from '../api/http';
import { ROLES, type Me, type Role } from '../api/types';
import { DEMO_USERS, getCurrentDemoUser, setCurrentDemoUser } from './demoUsers';

export interface AuthState {
  mode: 'entra' | 'demo';
  me: Me | null;
  loading: boolean;
  error?: string;
  switchDemoUser: (id: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth außerhalb AuthProvider');
  return ctx;
}

function rolesFromAccount(acc: AccountInfo): Role[] {
  const claims = (acc.idTokenClaims ?? {}) as { roles?: string[] };
  return (claims.roles ?? []).filter((r): r is Role => (ROLES as string[]).includes(r));
}

/** Demo-Modus: Benutzerwechsel, Header X-Demo-User. */
function DemoAuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [userId, setUserId] = useState(getCurrentDemoUser().id);
  useEffect(() => {
    setAuthHeaderProvider(async () => ({ 'X-Demo-User': userId }));
  }, [userId]);
  // Header sofort beim ersten Render setzen (vor dem ersten Query)
  setAuthHeaderProvider(async () => ({ 'X-Demo-User': userId }));
  const switchDemoUser = useCallback(
    (id: string) => {
      setCurrentDemoUser(id);
      setUserId(id);
      void qc.invalidateQueries();
    },
    [qc],
  );
  const me = DEMO_USERS.find((u) => u.id === userId) ?? DEMO_USERS[0];
  const value = useMemo<AuthState>(
    () => ({ mode: 'demo', me, loading: false, switchDemoUser, logout: () => undefined }),
    [me, switchDemoUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** Entra-ID-Modus (MSAL, Redirect-Flow). Rollen aus dem Token-Claim `roles`. */
function EntraAuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<{ me: Me | null; loading: boolean; error?: string }>({ me: null, loading: true });
  const [pca, setPca] = useState<IPublicClientApplication | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const msal = await import('@azure/msal-browser');
        const app = new msal.PublicClientApplication({
          auth: { clientId: config.aadClientId, authority: config.aadAuthority, redirectUri: config.aadRedirectUri },
          cache: { cacheLocation: 'sessionStorage' },
        });
        await app.initialize();
        const res = await app.handleRedirectPromise();
        const account = res?.account ?? app.getAllAccounts()[0];
        if (!account) {
          await app.loginRedirect({ scopes: ['openid', 'profile', ...(config.aadApiScope ? [config.aadApiScope] : [])] });
          return;
        }
        app.setActiveAccount(account);
        setAuthHeaderProvider(async (): Promise<Record<string, string>> => {
          if (!config.aadApiScope) return {};
          try {
            const t = await app.acquireTokenSilent({ scopes: [config.aadApiScope], account });
            return { Authorization: `Bearer ${t.accessToken}` };
          } catch (e) {
            if (e instanceof msal.InteractionRequiredAuthError) {
              await app.acquireTokenRedirect({ scopes: [config.aadApiScope], account });
            }
            throw e;
          }
        });
        if (cancelled) return;
        setPca(app);
        setState({
          loading: false,
          me: { id: account.username, displayName: account.name ?? account.username, email: account.username, roles: rolesFromAccount(account) },
        });
      } catch (e) {
        if (!cancelled) setState({ me: null, loading: false, error: e instanceof Error ? e.message : String(e) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      mode: 'entra',
      ...state,
      switchDemoUser: () => undefined,
      logout: () => void pca?.logoutRedirect(),
    }),
    [state, pca],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  return config.authMode === 'entra' ? <EntraAuthProvider>{children}</EntraAuthProvider> : <DemoAuthProvider>{children}</DemoAuthProvider>;
}
