"use client";

import { motion } from "motion/react";
import { AlertTriangle, ArrowUpRight, Bookmark, BookmarkCheck, ChartNoAxesColumn, Info, ListTree, ShieldAlert, Sparkles } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ModeBadge } from "@/components/ai/shared";
import { Button } from "@/components/ui/button";
import { Badge, Card, EASE, EmptyState, toast } from "@/components/ui/kit";
import { aiApi, type DiscoveryOutput, type DiscoveryResult, type NarratorOutput, type Run, type TriageItem, type TriageOutput } from "@/lib/ai";
import type { Tone } from "@/lib/format";
import { marketApi } from "@/lib/market";
import { errorMessage } from "@/lib/use-api";
import { cn } from "@/lib/utils";

// ── Discovery ────────────────────────────────────────────────────────────────

const KIND_LABEL: Record<DiscoveryResult["kind"], string> = { job: "Job", partner: "Partner listing", project: "Freelance project" };
const WORKPLACE: Record<string, string> = { remote: "Remote", hybrid: "Hybrid", onsite: "On-site" };

export function DiscoveryView({ out }: { out: DiscoveryOutput }) {
  const f = out.filters;
  const chips = f
    ? [
        f.kind !== "both" ? (f.kind === "jobs" ? "Jobs" : "Projects") : null,
        ...f.skills,
        ...f.keywords.map((k) => `“${k}”`),
        f.workplace ? WORKPLACE[f.workplace] : null,
        f.location,
        f.seniority,
        f.min_salary ? `Salary from ${Number(f.min_salary).toLocaleString()}` : null,
        f.min_budget ? `Budget from ${Number(f.min_budget).toLocaleString()}` : null,
      ].filter((x): x is string => !!x)
    : [];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[12px] text-ink-3">Searched for</span>
        {chips.length ? chips.map((c) => <span key={c} className="rounded-full bg-ink/[0.05] px-2.5 py-0.5 text-[12px] text-ink-2">{c}</span>) : <span className="text-[12px] text-ink-3">everything open</span>}
        {out.parse_source === "llm" && <ModeBadge mode="llm" />}
      </div>
      {out.relaxed && <p className="flex items-center gap-1.5 text-[12.5px] text-ink-3"><Info className="h-3.5 w-3.5" /> Nothing matched every filter, so the search was loosened once.</p>}
      {out.results.length === 0 ? (
        <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13.5px] text-ink-2">Nothing open matches that right now. Try fewer filters, or browse <Link href="/app/jobs" className="font-medium text-ember-600 hover:underline">all jobs</Link>.</p>
      ) : (
        <ul className="grid gap-2.5 md:grid-cols-2">
          {out.results.map((r, i) => <ResultCard key={`${r.kind}-${r.id}`} r={r} index={i} />)}
        </ul>
      )}
      <p className="text-[11.5px] text-ink-3">{out.notice}</p>
    </div>
  );
}

function ResultCard({ r, index }: { r: DiscoveryResult; index: number }) {
  const [saved, setSaved] = useState(r.saved);
  const [busy, setBusy] = useState(false);
  const toggle = async () => {
    setBusy(true);
    try {
      if (saved) await marketApi.unsaveJob(r.id);
      else await marketApi.saveJob(r.id);
      setSaved(!saved);
      toast(saved ? "Removed from saved jobs." : "Saved for later.", "info");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <motion.li initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.04 * index, duration: 0.5, ease: EASE }} className="flex flex-col rounded-[22px] border border-line bg-surface p-4 shadow-(--shadow-soft)">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-[11.5px] text-ink-3">{KIND_LABEL[r.kind]} · {r.organization}</p>
          <Link href={r.link} className="mt-0.5 block text-[15px] font-medium leading-snug hover:text-ember-600">{r.title}</Link>
        </div>
        {r.fit_label && <Badge tone={r.fit_band === "strong" ? "success" : r.fit_band === "good" ? "dusk" : "neutral"}>{r.fit_label}</Badge>}
      </div>
      <p className="mt-1.5 text-[12.5px] text-ink-2">{[r.workplace ? WORKPLACE[r.workplace] ?? r.workplace : null, r.location, r.pay].filter(Boolean).join(" · ")}</p>
      {(r.matched.length > 0 || r.missing.length > 0) && (
        <div className="mt-2.5 flex flex-wrap gap-1">
          {r.matched.slice(0, 5).map((s) => <span key={s} className="rounded-full bg-success-soft px-2 py-0.5 text-[11.5px] text-success">{s}</span>)}
          {r.missing.slice(0, 3).map((s) => <span key={s} className="rounded-full border border-dashed border-line-strong px-2 py-0.5 text-[11.5px] text-ink-3">{s}</span>)}
        </div>
      )}
      {r.reasons.length > 0 && <ul className="mt-2.5 space-y-0.5 text-[12.5px] leading-snug text-ink-2">{r.reasons.slice(0, 3).map((x) => <li key={x}>· {x}</li>)}</ul>}
      <div className="mt-auto flex items-center gap-2 pt-3">
        <Link href={r.link} className="inline-flex items-center gap-1 text-[13px] font-medium text-ember-600 hover:underline">Open <ArrowUpRight className="h-3.5 w-3.5" /></Link>
        {r.kind === "job" && (
          <button type="button" disabled={busy} onClick={() => void toggle()} aria-pressed={saved} className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-full border border-line px-3 text-[12.5px] text-ink-2 transition-colors hover:border-line-strong hover:text-ink disabled:opacity-50">
            {saved ? <BookmarkCheck className="h-3.5 w-3.5 text-ember" /> : <Bookmark className="h-3.5 w-3.5" />}
            {saved ? "Saved" : "Save"}
          </button>
        )}
      </div>
    </motion.li>
  );
}

// ── Analytics narrator ───────────────────────────────────────────────────────

const GROUP_LABEL: Record<string, string> = {
  summary: "Summary",
  funnel: "Pipeline",
  speed: "Speed",
  jobs: "Busiest jobs",
  supply: "Supply",
  activity: "Activity",
  trust: "Trust & safety",
  skills: "In-demand skills",
};

function metricValue(m: NarratorOutput["metrics"][number]) {
  return m.unit === "days" ? `${m.text} d` : m.text;
}

export function NarratorView({ out }: { out: NarratorOutput }) {
  const groups = out.metrics.reduce<Record<string, NarratorOutput["metrics"]>>((acc, m) => {
    (acc[m.group] ??= []).push(m);
    return acc;
  }, {});
  return (
    <div className="space-y-4">
      <div className="rounded-[22px] border border-line bg-surface p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-[14px] font-medium">What the numbers say</p>
          {out.source === "llm" ? <ModeBadge mode="llm" /> : <span className="text-[12px] text-ink-3">Written from a template</span>}
          {out.dropped > 0 && <Badge tone="warning">{out.dropped} unverified line{out.dropped === 1 ? "" : "s"} removed</Badge>}
        </div>
        {out.thin ? (
          <p className="mt-3 text-[13.5px] text-ink-2">There&apos;s not enough activity yet for a useful summary. Check back once applications start arriving.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {out.bullets.map((b, i) => (
              <motion.li key={b} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.06 * i, duration: 0.5, ease: EASE }} className="flex gap-2.5 text-[14px] leading-relaxed">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-ember" />
                {b}
              </motion.li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-[11.5px] text-ink-3">{out.notice}</p>
      </div>
      {out.questions.length > 0 && (
        <div className="rounded-[22px] bg-surface-2 px-4 py-3">
          <p className="text-[12.5px] font-medium">Worth looking into</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[13px] leading-snug text-ink-2">{out.questions.map((q) => <li key={q}>{q}</li>)}</ul>
        </div>
      )}
      <details className="group rounded-[22px] border border-line px-4 py-3">
        <summary className="cursor-pointer select-none text-[13px] font-medium">The numbers behind it ({out.metrics.length})</summary>
        <div className="mt-3 space-y-3">
          {Object.entries(groups).map(([g, ms]) => (
            <div key={g}>
              <p className="eyebrow text-ink-3">{GROUP_LABEL[g] ?? g}</p>
              <dl className="mt-1.5 grid gap-x-4 gap-y-1 sm:grid-cols-2">
                {ms.map((m) => (
                  <div key={m.key} className="flex items-baseline justify-between gap-3 border-b border-line/70 py-1 text-[12.5px]">
                    <dt className="min-w-0 truncate text-ink-2" title={m.label}>{m.label}</dt>
                    <dd className="shrink-0 font-medium tabular-nums">{metricValue(m)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      </details>
    </div>
  );
}

export function NarratorPanel({ scope, organizationId, className }: { scope: "hiring" | "platform"; organizationId?: string | null; className?: string }) {
  const [run, setRun] = useState<Run<NarratorOutput> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await aiApi.insights({ scope, organization_id: organizationId ?? null });
      if (r.status === "failed") setError(r.error_message ?? "The summary couldn't be prepared.");
      setRun(r);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card className={cn("p-5 sm:p-6", className)}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-ink text-surface"><ChartNoAxesColumn className="h-4.5 w-4.5" /></span>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-medium">{scope === "hiring" ? "Hiring insights" : "Platform insights"}</p>
          <p className="text-[12.5px] text-ink-3">A plain-language read of {scope === "hiring" ? "this workspace's pipeline" : "platform activity"}. Every number is checked against the data.</p>
        </div>
        <div className="flex items-center gap-2">
          {run && <Link href={`/app/ai/runs/${run.id}`} className="inline-flex items-center gap-1 text-[12px] text-ink-3 hover:text-ink"><ListTree className="h-3.5 w-3.5" /> Trace</Link>}
          <Button variant={run ? "secondary" : "ember"} size="sm" loading={busy} icon={<Sparkles className="h-4 w-4" />} onClick={() => void generate()}>{run ? "Refresh" : "Summarise"}</Button>
        </div>
      </div>
      {error && <p role="alert" className="mt-3 text-[13px] text-danger">{error}</p>}
      {run?.output && (
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: EASE }} className="mt-4">
          <NarratorView out={run.output} />
        </motion.div>
      )}
    </Card>
  );
}

// ── Safety triage ────────────────────────────────────────────────────────────

const BAND: Record<TriageItem["band"], { label: string; tone: Tone; bar: string }> = {
  urgent: { label: "Urgent", tone: "danger", bar: "bg-danger" },
  high: { label: "High", tone: "warning", bar: "bg-warning" },
  normal: { label: "Normal", tone: "dusk", bar: "bg-dusk" },
  low: { label: "Low", tone: "neutral", bar: "bg-ink/20" },
};
const TARGET_LABEL: Record<TriageItem["kind"], string> = { job: "Job", project: "Project", user: "User", organization: "Organisation", message: "Message" };

export function TriageView({ out, onOpen }: { out: TriageOutput; onOpen?: (item: TriageItem) => void }) {
  if (!out.items.length) return <EmptyState icon={<ShieldAlert className="h-5 w-5" />} title="Nothing waiting" body="No open reports or listings awaiting review." />;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {(Object.keys(BAND) as TriageItem["band"][]).map((b) => (out.counts[b] ? <Badge key={b} tone={BAND[b].tone} dot>{BAND[b].label} · {out.counts[b]}</Badge> : null))}
      </div>
      <p className="flex items-start gap-1.5 text-[12.5px] text-ink-3"><Info className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {out.notice}</p>
      <ol className="space-y-2.5">
        {out.items.map((it, i) => (
          <motion.li key={`${it.kind}-${it.id}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.03 * i, duration: 0.45, ease: EASE }} className="relative overflow-hidden rounded-[22px] border border-line bg-surface p-4 pl-5">
            <span className={cn("absolute inset-y-0 left-0 w-1", BAND[it.band].bar)} />
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[12px] tabular-nums text-ink-3">#{i + 1}</span>
              <Badge tone={BAND[it.band].tone} dot>{BAND[it.band].label}</Badge>
              <span className="text-[12px] text-ink-3">{TARGET_LABEL[it.kind]} · {it.source === "review" ? "awaiting review" : `${it.reports} report${it.reports === 1 ? "" : "s"} from ${it.reporters}`}{it.source === "both" ? " · awaiting review" : ""}</span>
              <span className="ml-auto text-[12px] tabular-nums text-ink-3" title="Priority score">score {it.score}</span>
            </div>
            <p className="mt-1.5 text-[14.5px] font-medium leading-snug">{it.title}</p>
            <p className="mt-0.5 text-[13px] text-ink-2">{it.summary}</p>
            {it.signals.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {it.signals.map((s) => (
                  <span key={s.code} title={s.detail} className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11.5px]", s.weight >= 25 ? "bg-danger-soft text-danger" : "bg-ink/[0.05] text-ink-2")}>
                    {s.weight >= 25 && <AlertTriangle className="h-3 w-3" />}{s.label} <span className="tabular-nums opacity-60">+{s.weight}</span>
                  </span>
                ))}
              </div>
            )}
            {it.checks.length > 0 && (
              <details className="mt-2 text-[12.5px] text-ink-2">
                <summary className="cursor-pointer select-none text-ink-3">What to check</summary>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">{it.checks.map((c) => <li key={c}>{c}</li>)}</ul>
              </details>
            )}
            {onOpen && <button type="button" onClick={() => onOpen(it)} className="mt-2 text-[12.5px] font-medium text-ember-600 hover:underline">Open in queue →</button>}
          </motion.li>
        ))}
      </ol>
    </div>
  );
}

export function TriagePanel({ onOpen }: { onOpen?: (item: TriageItem) => void }) {
  const [run, setRun] = useState<Run<TriageOutput> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await aiApi.triage();
      if (r.status === "failed") setError(r.error_message ?? "Triage couldn't run.");
      setRun(r);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-4">
      <Card className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-ink text-surface"><ShieldAlert className="h-4.5 w-4.5" /></span>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-medium">Triage assistant</p>
          <p className="text-[12.5px] text-ink-3">Orders open reports and listings awaiting review by risk, with the signals behind each score. It never decides anything.</p>
        </div>
        <div className="flex items-center gap-2">
          {run && <Link href={`/app/ai/runs/${run.id}`} className="inline-flex items-center gap-1 text-[12px] text-ink-3 hover:text-ink"><ListTree className="h-3.5 w-3.5" /> Trace</Link>}
          <Button variant={run ? "secondary" : "ember"} size="sm" loading={busy} icon={<Sparkles className="h-4 w-4" />} onClick={() => void go()}>{run ? "Re-run" : "Prioritise the queue"}</Button>
        </div>
      </Card>
      {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
      {run?.output && <TriageView out={run.output} onOpen={onOpen} />}
    </div>
  );
}
