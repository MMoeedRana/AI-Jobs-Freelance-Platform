"use client";

import { motion } from "motion/react";
import { ArrowUpRight, CircleCheck, Loader2, MapPin, Plus, Search, Send, Sparkles, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, ButtonLink } from "@/components/ui/button";
import { Alert } from "@/components/ui/field";
import { Badge, EmptyState, ListSkeleton, Skeleton, StatTile } from "@/components/ui/kit";
import { JobCard } from "@/components/market/jobs";
import { OrgAvatar } from "@/components/market/shared";
import { ApiError, authApi, systemApi, type AssistResponse, type Health, type ProviderStatus } from "@/lib/api";
import { useUser } from "@/lib/auth-context";
import { jobStatusLabel, plural, jobStatusTone, timeAgo } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Job, Overview } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import { useWorkspace } from "@/components/hiring/workspace-context";

const EASE = [0.22, 1, 0.36, 1] as const;
const ACTIVE_STAGES = ["applied", "in_review", "shortlisted", "interview", "offer"] as const;

export function Dashboard() {
  const user = useUser();
  const params = useSearchParams();
  const overview = useApi(user ? () => marketApi.overview() : null, [user?.id]);
  if (!user) return null;
  const first = user.full_name.split(" ")[0];
  const welcome = params.get("welcome") === "1";
  const org = user.organizations[0];
  const employer = user.account_type === "employer";
  const o = overview.data;

  return (
    <div className="space-y-5 md:space-y-6">
      <section>
        <motion.h1
          className="text-display text-[clamp(2.1rem,5vw,3.9rem)]"
          initial={{ opacity: 0, y: 18, filter: "blur(8px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ duration: 0.9, ease: EASE }}
        >
          {welcome ? "Welcome" : "Welcome back"}, <span className="serif-accent ember-text animate-sheen">{first}</span>
        </motion.h1>
        <motion.ul
          className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[13.5px] text-ink-3"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.8 }}
        >
          <li>{employer ? "Hiring workspace" : "Talent account"}</li>
          {org && <li>{org.name} · {org.role.replace("_", " ")}</li>}
          {!employer && o && (
            <li>
              Profile strength {o.profile_completeness}% ·{" "}
              <Link href="/app/profile" className="text-ember-600 hover:underline">{o.profile_completeness < 100 ? "improve it" : "view"}</Link>
            </li>
          )}
        </motion.ul>
      </section>

      {!user.email_verified && <VerifyBanner />}

      {employer ? <EmployerOverview overview={o} /> : <TalentOverview overview={o} />}

      <div className="grid gap-5 lg:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[320px_minmax(0,1fr)]">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-1 lg:content-start">
          {!employer && <UploadCard />}
          <AssistantCard />
          <div className={cn(!employer && "sm:col-span-2 lg:col-span-1")}>
            <StatusCard />
          </div>
        </div>
        {employer ? <EmployerJobs /> : <Recommended />}
      </div>
    </div>
  );
}

function TalentOverview({ overview: o }: { overview: Overview | null }) {
  const active = o ? ACTIVE_STAGES.reduce((n, s) => n + (o.applications[s] ?? 0), 0) : null;
  const interviews = o ? (o.applications.interview ?? 0) + (o.applications.offer ?? 0) : null;
  const proposals = o ? (o.proposals.submitted ?? 0) + (o.proposals.shortlisted ?? 0) : null;
  return (
    <>
      <SearchPanel />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatTile index={0} tone="ink" label="Active applications" value={active ?? "–"} hint="Across all employers" href="/app/applications" />
        <StatTile index={1} label="Interviews & offers" value={interviews ?? "–"} hint="Keep an eye on messages" href="/app/applications" />
        <StatTile index={2} label="Open proposals" value={proposals ?? "–"} hint="Freelance pitches" href="/app/proposals" />
        <StatTile index={3} label="Unread messages" value={o?.unread_messages ?? "–"} hint={`${o?.saved_jobs ?? 0} saved jobs`} href="/app/messages" />
      </div>
    </>
  );
}

function EmployerOverview({ overview: o }: { overview: Overview | null }) {
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <ButtonLink href="/app/hiring/new" variant="ember" icon={<Plus className="h-4 w-4" />}>Post a job</ButtonLink>
        <ButtonLink href="/app/client/new" variant="secondary" icon={<Plus className="h-4 w-4" />}>Post a project</ButtonLink>
        <ButtonLink href="/app/workspace" variant="ghost">Invite your team</ButtonLink>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatTile index={0} tone="ink" label="New applicants" value={o?.new_applicants ?? "–"} hint="Waiting for a first look" href="/app/hiring" />
        <StatTile index={1} label="Live jobs" value={o?.open_jobs ?? "–"} href="/app/hiring" />
        <StatTile index={2} label="Open projects" value={o?.open_projects ?? "–"} href="/app/client" />
        <StatTile index={3} label="New proposals" value={o?.pending_proposals ?? "–"} hint={`${o?.unread_messages ?? 0} unread messages`} href="/app/client" />
      </div>
    </>
  );
}

function Recommended() {
  const profile = useApi(() => marketApi.profile(), []);
  const slugs = profile.data?.skills.map((s) => s.slug) ?? [];
  const ready = profile.data !== null || profile.error !== null;
  const jobs = useApi(ready ? () => marketApi.searchJobs({ skills: slugs.slice(0, 10), limit: 6 }) : null, [ready, slugs.join(",")]);
  const fallback = useApi(jobs.data && jobs.data.items.length === 0 ? () => marketApi.searchJobs({ sort: "newest", limit: 6 }) : null, [jobs.data?.items.length === 0]);
  const list: Job[] = jobs.data?.items.length ? jobs.data.items : fallback.data?.items ?? [];
  const personalised = !!jobs.data?.items.length && slugs.length > 0;
  return (
    <section aria-labelledby="matches-title">
      <div className="mb-3 flex items-end justify-between gap-3">
        <div>
          <h2 id="matches-title" className="text-[1.25rem] font-medium tracking-[-0.03em]">{personalised ? "Matched to your skills" : "Latest jobs"}</h2>
          <p className="text-[12.5px] text-ink-3">{personalised ? "Jobs that require skills on your profile." : slugs.length ? "No exact skill matches yet — here's what's new." : "Add skills to your profile for personalised matches."}</p>
        </div>
        <Link href="/app/jobs" className="inline-flex items-center gap-1 text-[13px] font-medium text-ember-600 hover:underline">All jobs <ArrowUpRight className="h-3.5 w-3.5" /></Link>
      </div>
      {!jobs.data && !jobs.error ? (
        <div className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-64 rounded-[26px]" />)}</div>
      ) : list.length === 0 ? (
        <EmptyState icon={<Search className="h-5 w-5" />} title="No jobs published yet" body="As employers publish roles, the best matches for you appear here." />
      ) : (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 2xl:grid-cols-3">
          {list.map((job, i) => <JobCard key={job.id} job={job} index={i} />)}
        </ul>
      )}
    </section>
  );
}

function EmployerJobs() {
  const ws = useWorkspace();
  const jobs = useApi(ws ? () => marketApi.orgJobs(ws.id) : null, [ws?.id]);
  const items = (jobs.data ?? []).filter((j) => j.status !== "closed").slice(0, 6);
  return (
    <section aria-labelledby="roles-title">
      <div className="mb-3 flex items-end justify-between gap-3">
        <h2 id="roles-title" className="text-[1.25rem] font-medium tracking-[-0.03em]">Your roles</h2>
        <Link href="/app/hiring" className="inline-flex items-center gap-1 text-[13px] font-medium text-ember-600 hover:underline">Hiring <ArrowUpRight className="h-3.5 w-3.5" /></Link>
      </div>
      {!jobs.data ? (
        <ListSkeleton rows={3} />
      ) : items.length === 0 ? (
        <EmptyState icon={<Send className="h-5 w-5" />} title="Post your first role" body="Drafts stay private until you publish. Clear pay ranges attract better applicants." action={<ButtonLink href="/app/hiring/new">Post a job</ButtonLink>} />
      ) : (
        <ul className="space-y-3">
          {items.map((j, i) => (
            <motion.li key={j.id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05, ease: EASE, duration: 0.6 }}>
              <Link href={`/app/hiring/${j.id}`} className="group flex items-center gap-4 rounded-[22px] border border-line bg-surface p-4 shadow-(--shadow-soft) transition-[transform,box-shadow] duration-500 hover:-translate-y-0.5 hover:shadow-(--shadow-lift)">
                <OrgAvatar org={j.organization} size="sm" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[15px] font-medium">{j.title}</p>
                  <p className="text-[12.5px] text-ink-3">{plural(j.applicant_count ?? 0, "applicant")} · {j.stage_counts?.applied ?? 0} new · updated {timeAgo(j.created_at)}</p>
                </div>
                <Badge tone={jobStatusTone[j.status]} dot>{jobStatusLabel[j.status]}</Badge>
              </Link>
            </motion.li>
          ))}
        </ul>
      )}
    </section>
  );
}

function VerifyBanner() {
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  return (
    <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-col gap-3 rounded-3xl border border-warning/20 bg-warning-soft px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-[14px] text-ink-2">
        <span className="font-medium text-ink">Verify your email</span> to apply and message employers. We sent a link when you signed up.
      </p>
      <Button
        size="sm"
        variant="secondary"
        loading={state === "sending"}
        disabled={state === "sent"}
        onClick={async () => {
          setState("sending");
          try {
            await authApi.resendVerification();
          } finally {
            setState("sent");
          }
        }}
      >
        {state === "sent" ? "Link sent" : "Resend link"}
      </Button>
    </motion.div>
  );
}

function SearchPanel() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [loc, setLoc] = useState("");
  const [workplace, setWorkplace] = useState("");
  const [seniority, setSeniority] = useState("");
  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        const sp = new URLSearchParams();
        if (q.trim()) sp.set("q", q.trim());
        if (loc.trim()) sp.set("location", loc.trim());
        if (workplace) sp.set("workplace", workplace);
        if (seniority) sp.set("seniority", seniority);
        router.push(`/app/jobs${sp.size ? `?${sp}` : ""}`);
      }}
      className="grid gap-3 rounded-[28px] border border-line bg-surface p-4 shadow-(--shadow-soft) sm:grid-cols-2 md:p-5 xl:grid-cols-[1.3fr_1.1fr_1fr_1fr_auto] xl:items-end"
    >
      <InputWithIcon label="Job title / keywords" placeholder="e.g. UI Designer, Python" icon={Search} value={q} onChange={setQ} />
      <InputWithIcon label="Location" placeholder="e.g. Lahore, Berlin" icon={MapPin} value={loc} onChange={setLoc} />
      <MiniSelect label="Workplace" value={workplace} onChange={setWorkplace} options={[["", "Any workplace"], ["remote", "Remote"], ["hybrid", "Hybrid"], ["onsite", "On-site"]]} />
      <MiniSelect label="Experience level" value={seniority} onChange={setSeniority} options={[["", "Any level"], ["junior", "Junior"], ["mid", "Mid level"], ["senior", "Senior"], ["lead", "Lead"]]} />
      <Button type="submit" size="lg" className="h-12 sm:col-span-2 xl:col-span-1 xl:px-8" icon={<Search className="h-4 w-4" />}>
        Search
      </Button>
    </form>
  );
}

function InputWithIcon({ label, placeholder, icon: Icon, value, onChange }: { label: string; placeholder: string; icon: typeof Search; value: string; onChange: (v: string) => void }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-medium text-ink-2">{label}</span>
      <span className="relative block">
        <Icon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-4" />
        <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className="h-12 w-full rounded-2xl border border-transparent bg-surface-2 pl-10 pr-3 text-[14px] outline-none transition-[border-color,box-shadow] placeholder:text-ink-4 focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]" />
      </span>
    </label>
  );
}

function MiniSelect({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-medium text-ink-2">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="h-12 w-full appearance-none rounded-2xl border border-transparent bg-surface-2 bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%23857b70%22 stroke-width=%222%22><path d=%22m7 15 5 5 5-5M7 9l5-5 5 5%22/></svg>')] bg-[length:14px] bg-[right_14px_center] bg-no-repeat px-3.5 text-[14px] outline-none transition-[border-color,box-shadow] focus:border-ember focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]">
        {options.map(([v, l]) => (
          <option key={v} value={v}>{l}</option>
        ))}
      </select>
    </label>
  );
}

function UploadCard() {
  return (
    <section className="rounded-[28px] border border-line bg-surface p-5 text-center shadow-(--shadow-soft)" aria-labelledby="upload-title">
      <h2 id="upload-title" className="text-[1.2rem] font-medium tracking-[-0.03em]">Let AI find your ideal job</h2>
      <p className="mt-1 text-[13px] text-ink-3">Upload your CV and get matched instantly</p>
      <div className="group mt-4 grid place-items-center rounded-3xl border-2 border-dashed border-line-strong bg-surface-2 px-4 py-8 transition-colors duration-500 hover:border-ember/50 hover:bg-ember-100/40">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-surface shadow-(--shadow-soft) transition-transform duration-500 ease-(--ease-spring) group-hover:-translate-y-1">
          <Upload className="h-5 w-5 text-ink-2" />
        </span>
        <p className="mt-3 text-[12.5px] text-ink-3">PDF, DOCX or scanned image · up to 10 MB</p>
        <span className="mt-3 rounded-full bg-dusk-200/60 px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-ink-2">Phase 3</span>
      </div>
      <Button className="mt-4 w-full" disabled>
        Get matched
      </Button>
    </section>
  );
}

function AssistantCard() {
  const [prompt, setPrompt] = useState("How can I make my product designer CV stand out?");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AssistResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const ask = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    setRes(null);
    try {
      setRes(await systemApi.assist(prompt));
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "AI is unavailable right now.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section data-surface="dark" className="grain overflow-hidden rounded-[28px] bg-ink p-5 text-surface shadow-(--shadow-ink)" aria-labelledby="assist-title">
      <div className="flex items-center gap-2">
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-ember"><Sparkles className="h-4 w-4" /></span>
        <h2 id="assist-title" className="text-[15px] font-medium">Career assistant</h2>
      </div>
      <form onSubmit={ask} className="mt-4">
        <label htmlFor="assist-prompt" className="sr-only">Ask the career assistant</label>
        <textarea
          id="assist-prompt"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          rows={3}
          maxLength={4000}
          className="w-full resize-none rounded-2xl border border-white/10 bg-white/[0.06] p-3 text-[13.5px] text-surface outline-none placeholder:text-surface/40 focus:border-ember"
        />
        <Button type="submit" variant="ember" size="sm" className="mt-2 w-full" loading={busy} icon={<Send className="h-3.5 w-3.5" />}>
          Ask
        </Button>
      </form>
      <div aria-live="polite">
        {err && <p className="mt-3 rounded-2xl bg-white/[0.06] p-3 text-[12.5px] leading-snug text-surface/70">{err}</p>}
        {res && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-3 rounded-2xl bg-white/[0.06] p-3 text-[13px]">
            <p className="font-medium">{res.result.headline}</p>
            <ul className="mt-2 space-y-1.5 text-surface/75">
              {res.result.tips.map((t) => (
                <li key={t} className="flex gap-2"><CircleCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ember-300" /> {t}</li>
              ))}
            </ul>
            <p className="mt-2 font-mono text-[10px] uppercase tracking-wider text-surface/40">
              {res.provider} · {res.model} · {res.latency_ms}ms — {res.disclaimer}
            </p>
          </motion.div>
        )}
      </div>
    </section>
  );
}

const statusTone: Record<string, string> = {
  ok: "bg-success",
  degraded: "bg-warning",
  down: "bg-danger",
  not_configured: "bg-ink-4",
};

const componentLabel: Record<string, string> = { database: "PostgreSQL", pgvector: "pgvector", redis: "Redis", ai: "AI providers" };

function StatusCard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [providers, setProviders] = useState<ProviderStatus[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all([systemApi.ready().catch(() => null), systemApi.providers().catch(() => null)]).then(([h, p]) => {
      if (!alive) return;
      setHealth(h);
      setProviders(p);
      setFailed(!h);
    });
    return () => {
      alive = false;
    };
  }, []);

  return (
    <section className="rounded-[28px] border border-line bg-surface p-5 shadow-(--shadow-soft)" aria-labelledby="status-title">
      <div className="flex items-center justify-between">
        <h2 id="status-title" className="text-[15px] font-medium">Platform status</h2>
        {health && (
          <span className="flex items-center gap-1.5 text-[12px] capitalize text-ink-3">
            <span className={cn("h-2 w-2 rounded-full", statusTone[health.status], health.status === "ok" && "animate-pulse-dot")} />
            {health.status}
          </span>
        )}
      </div>
      {!health && !failed && <p className="mt-3 flex items-center gap-2 text-[13px] text-ink-3"><Loader2 className="h-4 w-4 animate-spin" /> Checking…</p>}
      {failed && <Alert tone="warning" className="mt-3">Status unavailable.</Alert>}
      {health && (
        <ul className="mt-3 space-y-2">
          {Object.entries(health.components).map(([name, c]) => (
            <li key={name} className="flex items-center justify-between gap-3 rounded-2xl bg-surface-2 px-3 py-2 text-[12.5px]">
              <span className="flex items-center gap-2"><span className={cn("h-1.5 w-1.5 rounded-full", statusTone[c.status])} />{componentLabel[name] ?? name}</span>
              <span className="truncate text-ink-3">{c.detail ?? (c.latency_ms != null ? `${c.latency_ms} ms` : c.status)}</span>
            </li>
          ))}
        </ul>
      )}
      {providers && (
        <div className="mt-4">
          <p className="eyebrow text-[10px] text-ink-3">AI fallback chain</p>
          <ol className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px]">
            {providers.map((p, i) => (
              <li key={p.name} className="flex items-center gap-1.5">
                <span className={cn("rounded-full px-2.5 py-1", p.configured ? "bg-ink text-surface" : "bg-surface-2 text-ink-3")} title={p.model}>
                  {p.name}
                </span>
                {i < providers.length - 1 && <span className="text-ink-4">→</span>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
