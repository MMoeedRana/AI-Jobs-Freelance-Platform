"use client";

import { AnimatePresence, motion } from "motion/react";
import { Laptop, Loader2, LogOut, ShieldCheck, Smartphone } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/field";
import { ApiError, authApi, type SessionInfo } from "@/lib/api";
import { useAuth, useUser } from "@/lib/auth-context";
import { cn, initials } from "@/lib/utils";

function describeAgent(ua: string | null) {
  if (!ua) return { label: "Unknown device", mobile: false };
  const mobile = /Mobile|Android|iPhone|iPad/i.test(ua);
  const browser = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "Browser";
  const os = /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "macOS" : /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iOS" : /Linux/.test(ua) ? "Linux" : "";
  return { label: [browser, os].filter(Boolean).join(" on "), mobile };
}

const fmt = (iso: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));

export function Settings() {
  const user = useUser();
  const { signOut } = useAuth();
  const [sessions, setSessions] = useState<SessionInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSessions(await authApi.sessions());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load sessions.");
    }
  }, []);
  useEffect(() => {
    if (!user) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data load
    void load();
  }, [load, user]);

  if (!user) return null;

  const revoke = async (id: string) => {
    setRevoking(id);
    try {
      await authApi.revokeSession(id);
      setSessions((s) => s?.filter((x) => x.id !== id) ?? null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not revoke session.");
    } finally {
      setRevoking(null);
    }
  };

  return (
    <div className="space-y-5">
      <h1 className="text-display text-[clamp(2rem,4.6vw,3.4rem)]">
        Settings & <span className="serif-accent ember-text animate-sheen">security</span>
      </h1>

      <div className="grid gap-5 lg:grid-cols-[360px_minmax(0,1fr)]">
        <section className="rounded-[28px] border border-line bg-surface p-6 shadow-(--shadow-soft)" aria-labelledby="profile-title">
          <h2 id="profile-title" className="sr-only">Account</h2>
          <span className="grid h-16 w-16 place-items-center rounded-full bg-gradient-to-br from-dusk via-peach to-ember text-xl font-semibold">
            {initials(user.full_name)}
          </span>
          <p className="mt-4 text-[1.2rem] font-medium tracking-[-0.03em]">{user.full_name}</p>
          <p className="text-[14px] text-ink-3">{user.email}</p>
          <dl className="mt-5 space-y-2 text-[13.5px]">
            {[
              ["Account type", user.account_type === "employer" ? "Employer / client" : "Talent"],
              ["Email", user.email_verified ? "Verified" : "Not verified"],
              ["Member since", new Intl.DateTimeFormat(undefined, { dateStyle: "long" }).format(new Date(user.created_at))],
              ...user.organizations.map((o) => ["Workspace", `${o.name} (${o.role})`]),
            ].map(([k, v], i) => (
              <div key={i} className="flex justify-between gap-4 rounded-2xl bg-surface-2 px-3.5 py-2.5">
                <dt className="text-ink-3">{k}</dt>
                <dd className="truncate text-right font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          <Button variant="secondary" className="mt-5 w-full" icon={<LogOut className="h-4 w-4" />} onClick={() => void signOut()}>
            Sign out
          </Button>
        </section>

        <section className="rounded-[28px] border border-line bg-surface p-6 shadow-(--shadow-soft)" aria-labelledby="sessions-title">
          <div className="flex items-start gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-2xl bg-ink text-surface">
              <ShieldCheck className="h-5 w-5" />
            </span>
            <div>
              <h2 id="sessions-title" className="text-[1.15rem] font-medium tracking-[-0.03em]">Active sessions</h2>
              <p className="text-[13.5px] text-ink-3">Devices signed in to your account. Revoke anything you don&apos;t recognise.</p>
            </div>
          </div>
          {error && <Alert tone="danger" className="mt-4">{error}</Alert>}
          {!sessions && !error && (
            <p className="mt-6 flex items-center gap-2 text-[14px] text-ink-3"><Loader2 className="h-4 w-4 animate-spin" /> Loading sessions…</p>
          )}
          <ul className="mt-5 space-y-2.5">
            <AnimatePresence initial={false}>
              {sessions?.map((s) => {
                const d = describeAgent(s.user_agent);
                const Icon = d.mobile ? Smartphone : Laptop;
                return (
                  <motion.li
                    key={s.id}
                    layout
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, x: 40, transition: { duration: 0.35 } }}
                    className={cn("flex flex-col gap-3 rounded-2xl border p-4 sm:flex-row sm:items-center", s.current ? "border-ember/30 bg-ember-100/40" : "border-line bg-surface-2")}
                  >
                    <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-surface shadow-(--shadow-soft)">
                      <Icon className="h-[18px] w-[18px]" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="flex flex-wrap items-center gap-2 text-[14px] font-medium">
                        {d.label}
                        {s.current && <span className="rounded-full bg-ember px-2 py-0.5 text-[10.5px] font-medium text-white">This device</span>}
                      </p>
                      <p className="truncate text-[12.5px] text-ink-3">
                        {s.ip_address ?? "Unknown IP"} · last active {fmt(s.last_used_at)}
                      </p>
                    </div>
                    {!s.current && (
                      <Button size="sm" variant="secondary" loading={revoking === s.id} onClick={() => void revoke(s.id)}>
                        Revoke
                      </Button>
                    )}
                  </motion.li>
                );
              })}
            </AnimatePresence>
          </ul>
        </section>
      </div>
    </div>
  );
}
