import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { api, onUnauthorized, tokenStore } from '../api/client';
import type { SecurityCheck } from '../api/client';
import type { RegisterRequest, Role, UserOut } from '../api/types';

interface AuthState {
  user: UserOut | null;
  /** True while the stored token is being checked on first load. */
  loading: boolean;
  login(email: string, password: string, check?: SecurityCheck): Promise<UserOut>;
  /** Creates the account; returns null when the user must then log in (security check on). */
  register(body: RegisterRequest, check?: SecurityCheck): Promise<UserOut | null>;
  logout(): void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserOut | null>(null);
  const [loading, setLoading] = useState(() => tokenStore.get() !== null);

  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
  }, []);

  useEffect(() => {
    // Any 401 from an authenticated call drops the session; route guards then redirect to /login.
    onUnauthorized(() => setUser(null));
    return () => onUnauthorized(null);
  }, []);

  useEffect(() => {
    if (!tokenStore.get()) return;
    let cancelled = false;
    api
      .me()
      .then((u) => {
        if (!cancelled) setUser(u);
      })
      .catch(() => {
        if (!cancelled) logout();
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [logout]);

  const login = useCallback(async (email: string, password: string, check?: SecurityCheck) => {
    const tok = await api.login(email, password, check);
    tokenStore.set(tok.access_token, tok.expires_in);
    const me = await api.me();
    setUser(me);
    return me;
  }, []);

  const register = useCallback(
    async (body: RegisterRequest, check?: SecurityCheck) => {
      await api.register(body, check);
      // Human checks are single use, so with one on the user logs in separately.
      if (check?.turnstileToken || check?.captchaId) return null;
      return login(body.email, body.password);
    },
    [login],
  );

  const value = useMemo(
    () => ({ user, loading, login, register, logout }),
    [user, loading, login, register, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}

/** Admins use the teacher UI. */
export function isStaff(role: Role | undefined): boolean {
  return role === 'teacher' || role === 'admin';
}

export function homePath(role: Role): string {
  if (role === 'admin') return '/admin';
  return isStaff(role) ? '/teacher/questions' : '/student/questions';
}

/** URL prefixes a role may be sent back to after logging in. */
export function roleAreas(role: Role): string[] {
  if (role === 'admin') return ['/admin', '/teacher'];
  return isStaff(role) ? ['/teacher'] : ['/student'];
}
