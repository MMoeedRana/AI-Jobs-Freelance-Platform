"use client";

import { motion } from "motion/react";
import { BookOpen, CircleCheck, CircleX, Cpu, FlaskConical, RefreshCw } from "lucide-react";
import { useState } from "react";
import { RunRow } from "@/components/ai/runs";
import { Button } from "@/components/ui/button";
import { Badge, Card, EASE, ErrorState, ListSkeleton, StatTile, toast } from "@/components/ui/kit";
import { aiApi } from "@/lib/ai";
import { useApi, errorMessage } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const PROVIDER_LABEL: Record<string, string> = { gemini: "Gemini", openai: "OpenAI", anthropic: "Anthropic", scripted: "Scripted (tests)" };

const EVAL_LABEL: Record<string, string> = {
  retrieval: "Help-centre search",
  retrieval_holdout: "Search (holdout set)",
  injection: "Injection detection",
  advisor: "Career coach",
  copilot: "Application copilot",
  shortlist: "Shortlist assistant",
  permissions: "Tool permissions",
};

export function AIAdmin({ admin }: { admin: boolean }) {
  const res = useApi(() => aiApi.overview(), []);
  const runs = useApi(() => aiApi.adminRuns(), []);
  const [syncing, setSyncing] = useState(false);

  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const o = res.data;
  const totalRuns = o.runs_by_workflow.reduce((n, r) => n + r.runs, 0);
  const failed = o.runs_by_workflow.filter((r) => r.status === "failed").reduce((n, r) => n + r.runs, 0);
  const fallback = o.runs_by_workflow.filter((r) => r.mode === "fallback").reduce((n, r) => n + r.runs, 0);
  const refused = o.tools.filter((t) => t.status !== "ok").reduce((n, t) => n + t.calls, 0);
  const executed = Object.values(o.approvals).reduce((n, a) => n + (a.executed ?? 0), 0);
  const byWorkflow = Object.values(
    o.runs_by_workflow.reduce<Record<string, { label: string; runs: number; completed: number; waiting: number; failed: number; ms: number }>>((acc, r) => {
      const w = (acc[r.workflow] ??= { label: r.label, runs: 0, completed: 0, waiting: 0, failed: 0, ms: 0 });
      w.runs += r.runs;
      w.ms += r.avg_ms * r.runs;
      if (r.status === "completed") w.completed += r.runs;
      if (r.status === "awaiting_approval") w.waiting += r.runs;
      if (r.status === "failed") w.failed += r.runs;
      return acc;
    }, {}),
  );

  const tools = Object.values(
    o.tools.reduce<Record<string, { tool: string; kind: string; ok: number; refused: number }>>((acc, t) => {
      const row = (acc[t.tool] ??= { tool: t.tool, kind: t.kind, ok: 0, refused: 0 });
      if (t.status === "ok") row.ok += t.calls;
      else row.refused += t.calls;
      return acc;
    }, {}),
  ).sort((a, b) => b.ok + b.refused - (a.ok + a.refused));

  const sync = async () => {
    setSyncing(true);
    try {
      const r = await aiApi.syncKnowledge();
      toast(`Help centre re-indexed: ${r.created} new, ${r.updated} updated, ${r.removed} removed.`);
      void res.reload();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="space-y-5">
      <p className="text-[13px] text-ink-3">Last 30 days. Staff see run metadata only — never questions, drafts or answers.</p>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="AI tasks" value={totalRuns} hint={`${failed} stopped early`} index={0} />
        <StatTile label="Without a model" value={totalRuns ? `${Math.round((fallback / totalRuns) * 100)}%` : "—"} hint="Rules and search only" index={1} />
        <StatTile label="Approved actions" value={executed} hint="Sent or moved after a person approved" index={2} tone="ink" />
        <StatTile label="Refused tool calls" value={refused} hint="Blocked by permissions or checks" index={3} tone={refused ? "ember" : "neutral"} />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card className="p-5">
          <p className="flex items-center gap-2 text-[15px] font-medium"><Cpu className="h-4 w-4 text-ember" /> Model providers</p>
          <ul className="mt-3 space-y-2">
            {o.providers.map((p) => (
              <li key={p.name} className="flex items-center gap-3 rounded-2xl bg-surface-2 px-3.5 py-2.5 text-[13px]">
                <span className="font-mono text-[11px] text-ink-4">#{p.priority}</span>
                <span className="font-medium">{PROVIDER_LABEL[p.name] ?? p.name}</span>
                <span className="truncate text-ink-3">{p.model}</span>
                <span className="ml-auto">
                  {p.circuit_open ? <Badge tone="danger">Paused</Badge> : p.configured ? <Badge tone="success" dot>Ready</Badge> : <Badge>No key</Badge>}
                </span>
              </li>
            ))}
          </ul>
          {o.llm_by_provider.length > 0 && (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[420px] text-left text-[12.5px]">
                <thead className="text-ink-3">
                  <tr><th className="py-1.5 font-normal">Provider</th><th className="font-normal">Operation</th><th className="font-normal">Status</th><th className="text-right font-normal">Calls</th><th className="text-right font-normal">Avg</th></tr>
                </thead>
                <tbody>
                  {o.llm_by_provider.map((r, i) => (
                    <tr key={i} className="border-t border-line">
                      <td className="py-1.5">{PROVIDER_LABEL[r.provider] ?? r.provider}</td><td>{r.operation}</td><td>{r.status}</td>
                      <td className="text-right tabular-nums">{r.calls}</td><td className="text-right tabular-nums">{r.avg_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <p className="flex items-center gap-2 text-[15px] font-medium"><FlaskConical className="h-4 w-4 text-ember" /> Latest evaluation</p>
          {!o.evals ? (
            <p className="mt-2 text-[13px] leading-relaxed text-ink-3">
              No report on this server yet. Run <code className="rounded bg-surface-2 px-1.5 py-0.5 font-mono text-[12px]">python -m app.ai.evals</code> in the API folder to create one.
            </p>
          ) : (
            <>
              <p className={cn("mt-2 inline-flex items-center gap-1.5 text-[13px] font-medium", o.evals.passed ? "text-success" : "text-danger")}>
                {o.evals.passed ? <CircleCheck className="h-4 w-4" /> : <CircleX className="h-4 w-4" />}
                {o.evals.passed ? "Every suite met its threshold" : "Some suites are below threshold"}
              </p>
              <ul className="mt-3 grid gap-2 sm:grid-cols-2">
                {Object.entries(o.evals.suites).map(([name, s], i) => (
                  <motion.li key={name} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04, duration: 0.4, ease: EASE }} className="rounded-2xl bg-surface-2 px-3.5 py-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13px] font-medium">{EVAL_LABEL[name] ?? name}</span>
                      {s.passed ? <CircleCheck className="h-4 w-4 text-success" /> : <CircleX className="h-4 w-4 text-danger" />}
                    </div>
                    <p className="mt-0.5 text-[11.5px] text-ink-3">
                      {Object.entries(s)
                        .filter(([k]) => !["passed", "n"].includes(k))
                        .slice(0, 3)
                        .map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`)
                        .join(" · ")}
                    </p>
                  </motion.li>
                ))}
              </ul>
            </>
          )}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card className="p-5">
          <p className="text-[15px] font-medium">Workflows</p>
          {byWorkflow.length === 0 ? (
            <p className="mt-2 text-[13px] text-ink-3">No runs in the last 30 days.</p>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {byWorkflow.map((w) => (
                <li key={w.label}>
                  <div className="flex items-baseline justify-between text-[13px]">
                    <span className="font-medium">{w.label}</span>
                    <span className="tabular-nums text-ink-3">{w.runs} runs · avg {Math.round(w.ms / Math.max(1, w.runs))} ms</span>
                  </div>
                  <div className="mt-1.5 flex h-2 overflow-hidden rounded-full bg-ink/[0.06]">
                    {[
                      { n: w.completed, c: "bg-success" },
                      { n: w.waiting, c: "bg-warning" },
                      { n: w.failed, c: "bg-danger" },
                    ].map((seg, i) => (
                      <motion.span key={i} className={seg.c} initial={{ width: 0 }} animate={{ width: `${(seg.n / w.runs) * 100}%` }} transition={{ duration: 0.9, ease: EASE, delay: i * 0.1 }} />
                    ))}
                  </div>
                </li>
              ))}
              <li className="flex gap-4 pt-1 text-[11.5px] text-ink-3">
                <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-success" /> completed</span>
                <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-warning" /> waiting for a person</span>
                <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-danger" /> stopped</span>
              </li>
            </ul>
          )}
          {tools.length > 0 && (
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[360px] text-left text-[12.5px]">
                <thead className="text-ink-3">
                  <tr><th className="py-1.5 font-normal">Tool</th><th className="font-normal">Kind</th><th className="text-right font-normal">Succeeded</th><th className="text-right font-normal">Refused</th></tr>
                </thead>
                <tbody>
                  {tools.map((t) => (
                    <tr key={t.tool} className="border-t border-line">
                      <td className="py-1.5 font-mono text-[11.5px]">{t.tool}</td>
                      <td><Badge tone={t.kind === "write" ? "ember" : "neutral"}>{t.kind}</Badge></td>
                      <td className="text-right tabular-nums">{t.ok}</td>
                      <td className={cn("text-right tabular-nums", t.refused ? "font-medium text-danger" : "text-ink-4")}>{t.refused}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="flex items-start justify-between gap-3">
            <p className="flex items-center gap-2 text-[15px] font-medium"><BookOpen className="h-4 w-4 text-ember" /> Knowledge base</p>
            {admin && (
              <Button size="sm" variant="secondary" loading={syncing} onClick={() => void sync()} icon={<RefreshCw className="h-3.5 w-3.5" />}>Re-index</Button>
            )}
          </div>
          <ul className="mt-3 space-y-2">
            {o.knowledge.by_source.map((k) => (
              <li key={k.source_type} className="flex items-center justify-between rounded-2xl bg-surface-2 px-3.5 py-2.5 text-[13px]">
                <span className="font-medium">{k.label}</span>
                <span className="tabular-nums text-ink-3">{k.documents} docs · {k.chunks} passages · {k.embedded ? `${k.embedded} embedded` : "keyword search"}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[12px] leading-relaxed text-ink-3">CVs appear here only as counts. Each one is indexed only while its owner keeps it switched on.</p>
        </Card>
      </div>

      <div>
        <p className="mb-3 text-[15px] font-medium">Recent runs</p>
        {!runs.data ? (
          <ListSkeleton rows={2} />
        ) : runs.data.length === 0 ? (
          <p className="text-[13px] text-ink-3">No runs yet.</p>
        ) : (
          <ul className="space-y-2.5">
            {runs.data.slice(0, 12).map((r, i) => <RunRow key={r.id} run={r} index={i} />)}
          </ul>
        )}
      </div>
    </div>
  );
}
