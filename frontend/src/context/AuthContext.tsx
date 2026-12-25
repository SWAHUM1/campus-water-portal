import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import {
  clearAccessToken,
  refreshSession,
  setAccessToken,
} from "../services/api";
import { loginRequest, logoutRequest } from "../services/auth";
import type { User } from "../types/api";

export type AuthStatus = "loading" | "authenticated" | "anonymous";

export interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    let active = true;

    const handleExpired = () => {
      if (active) {
        setUser(null);
        setStatus("anonymous");
      }
    };

    const handleRefreshed = (event: Event) => {
      const refreshedUser = (event as CustomEvent<User>).detail;
      if (active && refreshedUser) {
        setUser(refreshedUser);
        setStatus("authenticated");
      }
    };

    window.addEventListener("auth:expired", handleExpired);
    window.addEventListener("auth:refreshed", handleRefreshed);

    refreshSession()
      .then((session) => {
        if (!active) {
          return;
        }
        if (session) {
          setAccessToken(session.access_token);
          setUser(session.user);
          setStatus("authenticated");
        } else {
          setStatus("anonymous");
        }
      })
      .catch(() => {
        if (active) {
          setUser(null);
          setStatus("anonymous");
        }
      });

    return () => {
      active = false;
      window.removeEventListener("auth:expired", handleExpired);
      window.removeEventListener("auth:refreshed", handleRefreshed);
    };
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const session = await loginRequest(username, password);
    setUser(session.user);
    setStatus("authenticated");
  }, []);

  const logout = useCallback(async () => {
    await logoutRequest().catch(() => undefined);
    clearAccessToken();
    setUser(null);
    setStatus("anonymous");
  }, []);

  const value = useMemo(
    () => ({ status, user, login, logout }),
    [status, user, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
