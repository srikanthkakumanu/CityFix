import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { ApiError, api } from '../api/client';
import type { User } from '../types';

export type AuthStatus = 'loading' | 'anonymous' | 'must-change' | 'authenticated';

interface AuthValue {
  status: AuthStatus;
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  signup: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  changePassword: (current: string, next: string) => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('loading');
  const [user, setUser] = useState<User | null>(null);

  const apply = useCallback((result: User | Error) => {
    if (result instanceof Error) {
      setUser(null);
      setStatus(
        result instanceof ApiError && result.passwordChangeRequired ? 'must-change' : 'anonymous',
      );
    } else {
      setUser(result);
      setStatus('authenticated');
    }
  }, []);

  const load = useCallback(
    () =>
      api
        .me()
        .then(apply, (e: unknown) => apply(e instanceof Error ? e : new Error('request failed'))),
    [apply],
  );

  useEffect(() => {
    let cancelled = false;
    api.me().then(
      (u) => !cancelled && apply(u),
      (e: unknown) => !cancelled && apply(e instanceof Error ? e : new Error('request failed')),
    );
    return () => {
      cancelled = true;
    };
  }, [apply]);

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      login: async (username, password) => {
        const session = await api.login(username, password);
        if (session.must_change_password) {
          setUser(null);
          setStatus('must-change');
        } else {
          await load();
        }
      },
      signup: async (username, password) => {
        await api.signup(username, password);
      },
      logout: async () => {
        try {
          await api.logout();
        } finally {
          setUser(null);
          setStatus('anonymous');
        }
      },
      changePassword: async (current, next) => {
        await api.changePassword(current, next);
        await load();
      },
    }),
    [status, user, load],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components -- the hook belongs with its provider
export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
