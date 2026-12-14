"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";

export interface Resource<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => Promise<void>;
  setData: React.Dispatch<React.SetStateAction<T | null>>;
}

/** Minimal data hook: fetch on mount / when `key` changes, keep previous data while reloading. */
export function useApi<T>(fetcher: (() => Promise<T>) | null, key: unknown[] = []): Resource<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(fetcher !== null);
  const ref = useRef(fetcher);
  const seq = useRef(0);
  useEffect(() => {
    ref.current = fetcher;
  });

  const reload = useCallback(async () => {
    const f = ref.current;
    if (!f) return;
    const id = ++seq.current;
    setLoading(true);
    try {
      const result = await f();
      if (id === seq.current) {
        setData(result);
        setError(null);
      }
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      if (id === seq.current) setError(err instanceof ApiError ? err : new ApiError("Something went wrong.", 0, "unknown"));
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- caller controls refetch via key
  }, key);

  return { data, error, loading, reload, setData };
}

export function errorMessage(err: unknown) {
  if (err instanceof ApiError) {
    if (Array.isArray(err.details)) {
      const first = (err.details as { message?: string }[]).find((d) => typeof d?.message === "string");
      if (first?.message) return first.message.replace(/^Value error, /, "");
    }
    return err.message;
  }
  return "Something went wrong. Please try again.";
}
