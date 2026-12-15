"use client";

import { motion } from "motion/react";
import { ArrowLeft, CircleCheck, CircleSlash, Clock, Cpu, KeyRound, ListTree, PenLine, Search, ShieldAlert, Wrench } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { duration, ModeBadge, RunStatusBadge, UsageMeter } from "@/components/ai/shared";
import { Badge, Card, EASE, EmptyState, ErrorState, ListSkeleton, PageHeader, Segmented, StatTile } from "@/components/ui/kit";
import { aiApi, type Approval, nodeLabel, type RunBrief, type Step, type ToolCall } from "@/lib/ai";
import { plural, timeAgo } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

type Filter = "all" | RunBrief["workflow"];

export function RunsList() {
  const [filter, setFilter] = useState<Filter>("all");
  const res = useApi(() => aiApi.runs(filter === "all" ? undefined : filter), [filter]);
  const usage = useApi(() => aiApi.usage(), []);
  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow="AI activity"
        title="Every step,"
        accent="on record."
        description="What the assistants did for you: the steps they took, the tools they used and what you approved. Drafts and answers are visible only to you."
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="min-w-0 space-y-4">
          <Segmented
            label="Filter by assistant"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: "All" },
              { value: "career_assistant", label: "Career coach" },
              { value: "application_copilot", label: "Copilot" },
              { value: "orchestrator", label: "Ask Nuvra AI" },
              { value: "job_discovery", label: "Discovery" },
              { value: "interview_coach", label: "Interview" },
              { value: "proposal_assistant", label: "Proposals" },
              { value: "shortlist_assistant", label: "Shortlist" },
              { value: "analytics_narrator", label: "Insights" },
            ]}
          />
          {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
          {!res.data ? (
            <ListSkeleton />
          ) : res.data.length === 0 ? (
            <EmptyState icon={<ListTree className="h-5 w-5" />} title="Nothing here yet" body="Ask Nuvra AI, practise an interview or draft with the copilot — each task appears here with its full trace." />
          ) : (
            <ul className="space-y-2.5">
              {res.data.map((r, i) => (
                <RunRow key={r.id} run={r} index={i} />
              ))}
            </ul>
          )}
        </div>
        {usage.data && (
          <aside>
            <Card className="p-5 lg:sticky lg:top-24">
              <UsageMeter usage={usage.data} />
              <p className="mt-4 text-[12px] leading-relaxed text-ink-3">
                Limits keep AI use fair and affordable. Tokens today: {usage.data.tokens.toLocaleString()} of {usage.data.token_limit.toLocaleString()}.
              </p>
            </Card>
          </aside>
        )}
      </div>
    </div>
  );
}

export function RunRow({ run: r, index, href }: { run: RunBrief; index: number; href?: string }) {
  return (
    <motion.li initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 10) * 0.035, duration: 0.5, ease: EASE }}>
      <Link href={href ?? `/app/ai/runs/${r.id}`} className="group block rounded-[22px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember">
        <Card as="article" className="flex flex-col gap-2 p-4 transition-shadow duration-500 group-hover:shadow-(--shadow-lift) sm:flex-row sm:items-center sm:gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[12px] font-medium text-ink-3">{r.workflow_label}</span>
              <RunStatusBadge status={r.status} />
              <ModeBadge mode={r.mode} />
              {r.parent_run_id && <span className="text-[11.5px] text-ink-3">via Ask Nuvra AI</span>}
            </div>
            <p className="mt-1 truncate text-[14.5px] font-medium group-hover:text-ember-600">{r.title ?? r.workflow_label}</p>
          </div>
          <p className="shrink-0 text-[12px] tabular-nums text-ink-3">
            {plural(r.steps_used, "step")} · {duration(r.duration_ms)} · {timeAgo(r.created_at)}
          </p>
        </Card>
      </Link>
    </motion.li>
  );
}

const TOOL_TONE: Record<ToolCall["status"], "success" | "danger" | "warning" | "neutral"> = {
  ok: "success",
  denied: "danger",
  invalid: "warning",
  error: "danger",
  timeout: "warning",
};

const APPROVAL_TONE: Record<Approval["status"], "success" | "danger" | "warning" | "neutral" | "dusk"> = {
  pending: "warning",
  approved: "dusk",
  executed: "success",
  rejected: "neutral",
  expired: "neutral",
  failed: "danger",
};

function SummaryValues({ summary }: { summary: Record<string, unknown> }) {
  const entries = Object.entries(summary).filter(([, v]) => v !== null && v !== undefined && !(Array.isArray(v) && v.length === 0));
  if (!entries.length) return null;
  return (
    <dl className="mt-2 flex flex-wrap gap-1.5">
      {entries.map(([k, v]) => (
        <div key={k} className="inline-flex items-center gap-1 rounded-full bg-surface-2 px-2.5 py-0.5 text-[11.5px]">
          <dt className="text-ink-3">{k.replaceAll("_", " ")}</dt>
          <dd className="font-medium text-ink-2">{Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function RunTrace({ id, backHref = "/app/ai/runs" }: { id: string; backHref?: string }) {
  const res = useApi(() => aiApi.run(id), [id]);
  if (res.error) return <ErrorState message={res.error.status === 404 ? "This run doesn't exist, or it isn't yours." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const run = res.data;
  const toolsByStep = new Map<number, ToolCall[]>();
  for (const t of run.tool_calls) toolsByStep.set(t.step_seq ?? 0, [...(toolsByStep.get(t.step_seq ?? 0) ?? []), t]);
  const denied = run.tool_calls.filter((t) => t.status !== "ok").length;
  const writes = run.tool_calls.filter((t) => t.kind === "write" && t.status === "ok").length;
  const childRun = run.workflow === "orchestrator" ? ((run.output as { child_run_id?: string | null } | null)?.child_run_id ?? null) : null;

  return (
    <div className="space-y-5">
      <Link href={backHref} className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> AI activity
      </Link>
      <header>
        <div className="flex flex-wrap items-center gap-2">
          <span className="eyebrow text-ember">{run.workflow_label}</span>
          <RunStatusBadge status={run.status} />
          <ModeBadge mode={run.mode} />
        </div>
        <motion.h1 className="text-display mt-2 text-[clamp(1.6rem,3.6vw,2.6rem)]" initial={{ opacity: 0, y: 10, filter: "blur(6px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={{ duration: 0.8, ease: EASE }}>
          {run.title ?? "Run trace"}
        </motion.h1>
        <p className="mt-1 text-[13px] text-ink-3">
          Started {timeAgo(run.created_at)} · run {run.id.slice(0, 8)}
          {run.parent_run_id && <> · <Link href={`/app/ai/runs/${run.parent_run_id}`} className="font-medium text-ember-600 hover:underline">started by Ask Nuvra AI</Link></>}
          {childRun && <> · <Link href={`/app/ai/runs/${childRun}`} className="font-medium text-ember-600 hover:underline">open the specialist run</Link></>}
        </p>
      </header>
      {run.error_message && (
        <p role="alert" className="rounded-2xl bg-warning-soft px-4 py-3 text-[13.5px] text-warning">
          Stopped: {run.error_message} <span className="font-mono text-[12px]">({run.error_code})</span>
        </p>
      )}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatTile label="Steps" value={`${run.steps_used}`} hint={`of ${run.nodes.length} in this workflow`} index={0} />
        <StatTile label="Duration" value={duration(run.duration_ms)} index={1} />
        <StatTile label="Model calls" value={run.llm_calls} hint={`${(run.input_tokens + run.output_tokens).toLocaleString()} tokens`} index={2} />
        <StatTile label="Tool calls" value={run.tool_calls.length} hint={denied ? `${denied} refused` : writes ? `${writes} approved write${writes === 1 ? "" : "s"}` : "read-only"} tone={denied ? "ember" : "neutral"} index={3} />
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card className="p-5 sm:p-6">
          <p className="text-[15px] font-medium">Steps</p>
          <ol className="relative mt-4 space-y-4 before:absolute before:bottom-2 before:left-[15px] before:top-2 before:w-px before:bg-line">
            {run.steps.map((s, i) => (
              <StepItem key={s.seq} step={s} tools={toolsByStep.get(s.seq) ?? []} index={i} workflow={run.workflow} />
            ))}
            {run.steps.length === 0 && <li className="pl-10 text-[13px] text-ink-3">No steps recorded.</li>}
          </ol>
        </Card>
        <aside className="space-y-4">
          {run.approvals.length > 0 && (
            <Card className="p-5">
              <p className="flex items-center gap-2 text-[15px] font-medium"><KeyRound className="h-4 w-4 text-ember" /> Approvals</p>
              <ul className="mt-3 space-y-2.5">
                {run.approvals.map((a) => (
                  <li key={a.id} className="rounded-2xl bg-surface-2 px-3.5 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[13px] font-medium">{a.summary}</span>
                      <Badge tone={APPROVAL_TONE[a.status]}>{a.status}</Badge>
                    </div>
                    <p className="mt-1 font-mono text-[10.5px] text-ink-4">sha256 {a.payload_sha256.slice(0, 16)}…</p>
                    {a.error && <p className="mt-1 text-[12px] text-danger">{a.error}</p>}
                  </li>
                ))}
              </ul>
            </Card>
          )}
          <Card className="p-5">
            <p className="flex items-center gap-2 text-[15px] font-medium"><Cpu className="h-4 w-4 text-ember" /> Model calls</p>
            {run.llm.length === 0 ? (
              <p className="mt-2 text-[13px] text-ink-3">None — this run used rules and search only.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {run.llm.map((c, i) => (
                  <li key={i} className="rounded-2xl bg-surface-2 px-3.5 py-2.5 text-[12.5px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{c.purpose}</span>
                      <Badge tone={c.status === "ok" ? "success" : c.status === "skipped" ? "neutral" : "danger"}>{c.status}</Badge>
                    </div>
                    <p className="mt-0.5 text-ink-3">
                      {c.provider} · {c.model} · {duration(c.latency_ms)}
                      {c.input_tokens !== null ? ` · ${c.input_tokens}+${c.output_tokens ?? 0} tokens` : ""}
                    </p>
                    {c.prompt && <p className="font-mono text-[10.5px] text-ink-4">prompt {c.prompt}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card className="p-5">
            <p className="text-[13px] font-medium text-ink-2">Privacy</p>
            <p className="mt-1 text-[12.5px] leading-relaxed text-ink-3">
              Traces keep counts, IDs and decisions — never your question, CV text or letter. Staff can see this trace without its output when investigating a problem.
            </p>
          </Card>
        </aside>
      </div>
    </div>
  );
}

const NODE_ICON: Record<string, typeof Search> = { retrieve: Search, draft: PenLine, guard: ShieldAlert, propose: KeyRound, execute: CircleCheck };

function StepItem({ step, tools, index, workflow }: { step: Step; tools: ToolCall[]; index: number; workflow: RunBrief["workflow"] }) {
  const Icon = NODE_ICON[step.node] ?? Wrench;
  const failed = step.status !== "ok";
  return (
    <motion.li className="relative pl-10" initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: index * 0.06, duration: 0.5, ease: EASE }}>
      <span className={cn("absolute left-0 top-0 grid h-[31px] w-[31px] place-items-center rounded-full border-4 border-surface", failed ? "bg-danger text-white" : "bg-ink text-surface")}>
        {failed ? <CircleSlash className="h-3.5 w-3.5" /> : <Icon className="h-3.5 w-3.5" />}
      </span>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[14px] font-medium">{nodeLabel(step.node, workflow)}</p>
        <span className="inline-flex items-center gap-1 text-[11.5px] tabular-nums text-ink-3"><Clock className="h-3 w-3" /> {duration(step.duration_ms)}</span>
      </div>
      <p className="font-mono text-[10.5px] text-ink-4">{step.node}</p>
      {step.error && <p className="mt-1 text-[12.5px] text-danger">{step.error}</p>}
      <SummaryValues summary={step.summary} />
      {tools.length > 0 && (
        <ul className="mt-2 space-y-1.5">
          {tools.map((t, i) => (
            <li key={i} className="flex flex-wrap items-center gap-2 rounded-xl border border-line px-2.5 py-1.5 text-[12px]">
              <Badge tone={t.kind === "write" ? "ember" : "neutral"}>{t.kind}</Badge>
              <span className="font-mono">{t.tool}</span>
              <Badge tone={TOOL_TONE[t.status]}>{t.status}</Badge>
              <span className="ml-auto tabular-nums text-ink-3">{duration(t.duration_ms)}</span>
              {t.error && <span className="w-full text-[11.5px] text-ink-3">{t.error}</span>}
            </li>
          ))}
        </ul>
      )}
    </motion.li>
  );
}
