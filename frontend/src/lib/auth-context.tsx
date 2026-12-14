"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, authApi, type User } from "@/lib/api";

type State =
  | { status: "loading"; user: null; error: null }
  | { status: "authenticated"; user: User; error: null }
  | { status: "error"; user: null; error: ApiError };

interface AuthValue {
  state: State;
  reload: () => Promise<void>;
  setUser: (u: User) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

export function useUser() {
  const { state } = useAuth();
  return state.status === "authenticated" ? state.user : null;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<State>({ status: "loading", user: null, error: null });
  const router = useRouter();
  const pathname = usePathname();

  const reload = useCallback(async () => {
    try {
      const user = await authApi.me();
      setState({ status: "authenticated", user, error: null });
    } catch (err) {
      const e = err instanceof ApiError ? err : new ApiError("Unexpected error", 0, "unknown");
      if (e.status === 401) {
        router.replace(`/login?next=${encodeURIComponent(pathname)}`);
        return;
      }
      setState({ status: "error", user: null, error: e });
    }
  }, [router, pathname]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial session fetch
    void reload();
    // Only on mount: navigation inside the shell keeps the same session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const signOut = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      router.replace("/login");
      router.refresh();
    }
  }, [router]);

  const setUser = useCallback((user: User) => setState({ status: "authenticated", user, error: null }), []);

  return <AuthContext.Provider value={{ state, reload, setUser, signOut }}>{children}</AuthContext.Provider>;
}
