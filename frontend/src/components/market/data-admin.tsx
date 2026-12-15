"use client";

import { motion } from "motion/react";
import { Activity, ArrowLeft, ArrowUpRight, BrainCircuit, Database, ExternalLink, Pause, Play, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { BarList, CalibrationChart, Columns, CurveChart, DivergingBars } from "@/components/market/charts";
import { usePoll } from "@/components/market/messages";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/field";
import { AIAdmin } from "@/components/ai/admin-ai";
import { Badge, Card, DemoBadge, Dialog, EASE, EmptyState, ErrorState, ListSkeleton, PageHeader, Segmented, StatTile, TextArea, toast } from "@/components/ui/kit";
import { useUser } from "@/lib/auth-context";
import { dataAdminApi } from "@/lib/discovery";
import type { Tone } from "@/lib/format";
import { shortDate, timeAgo } from "@/lib/format";
import type { IngestionRun, IngestionSource, ModelMetrics, ModelVersion, ModelVersionDetail } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import { NarratorPanel } from "@/components/ai/views";

const sourceTone: Record<IngestionSource["status"], Tone> = { approved: "success", pending_review: "warning", paused: "neutral" };
const sourceLabel: Record<IngestionSource["status"], string> = { approved: "Approved", pending_review: "Needs terms review", paused: "Paused" };
const runTone: Record<IngestionRun["status"], Tone> = { queued: "neutral", running: "dusk", succeeded: "success", partial: "warning", failed: "danger", skipped: "neutral" };
const modelTone: Record<ModelVersion["status"], Tone> = { training: "dusk", candidate: "neutral", active: "success", retired: "neutral", failed: "danger" };

type Tab = "sources" | "runs" | "models" | "insights" | "ai";

function useStaff() {
  const user = useUser();
  return {
    staff: !!user && ["moderator", "admin"].includes(user.platform_role),
    admin: user?.platform_role === "admin",
  };
}

export function DataAdmin() {
  const { staff, admin } = useStaff();
  const [tab, setTab] = useState<Tab>("sources");
  if (!staff) return <ErrorState message="This area is for platform staff." />;
  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow="Data & ML"
        title="Data you can"
        accent="account for."
        description="Job sources are read only after a terms review, every import is logged, and the job-fit model is versioned with its evaluation. Moderators can look; admins can change things."
      />
      <Segmented
        label="Data views"
        value={tab}
        onChange={setTab}
        options={[
          { value: "sources", label: "Sources" },
          { value: "runs", label: "Import runs" },
          { value: "models", label: "Models" },
          { value: "insights", label: "Insights" },
          { value: "ai", label: "AI" },
        ]}
      />
      {tab === "sources" && <Sources admin={admin} />}
      {tab === "runs" && <Runs />}
      {tab === "models" && <Models admin={admin} />}
      {tab === "insights" && <InsightsView />}
      {tab === "ai" && <AIAdmin admin={admin} />}
    </div>
  );
}

/* ── Sources ───────────────────────────────────────────────────────────────── */

function Sources({ admin }: { admin: boolean }) {
  const res = useApi(() => dataAdminApi.sources(), []);
  const busy = res.data?.some((s) => s.last_run && ["queued", "running"].includes(s.last_run.status)) ?? false;
  usePoll(() => void res.reload(), 2500, busy);
  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton />;
  return (
    <ul className="grid gap-4 xl:grid-cols-2">
      {res.data.map((s, i) => (
        <SourceCard key={s.id} source={s} index={i} admin={admin} onChange={(next) => res.setData((d) => d?.map((x) => (x.id === next.id ? next : x)) ?? null)} reload={() => void res.reload()} />
      ))}
    </ul>
  );
}

function SourceCard({ source: s, index, admin, onChange, reload }: { source: IngestionSource; index: number; admin: boolean; onChange: (s: IngestionSource) => void; reload: () => void }) {
  const [approve, setApprove] = useState(false);
  const [pause, setPause] = useState(false);
  const [running, setRunning] = useState(false);
  const run = async () => {
    setRunning(true);
    try {
      await dataAdminApi.run(s.id);
      toast("Run started — counts update here when it finishes.");
      reload();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setRunning(false);
    }
  };
  const last = s.last_run;
  return (
    <motion.li initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.06, duration: 0.6, ease: EASE }}>
      <Card as="article" className="flex h-full flex-col p-5">
        <div className="flex flex-wrap items-start gap-3">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-ink text-surface">
            <Database className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-2 text-[16px] font-medium tracking-[-0.02em]">
              {s.name} {s.is_demo && <DemoBadge />}
            </p>
            <a href={s.homepage_url} target="_blank" rel="noopener noreferrer nofollow" className="text-[12.5px] text-ink-3 hover:text-ink">
              {s.homepage_url.replace("https://", "")}
            </a>
          </div>
          <Badge tone={sourceTone[s.status]} dot>
            {sourceLabel[s.status]}
          </Badge>
        </div>
        <p className="mt-4 text-[13.5px] leading-relaxed text-ink-2">{s.terms_summary}</p>
        {s.status_reason && <p className="mt-2 rounded-2xl bg-surface-2 px-3 py-2 text-[12.5px] text-ink-2">{s.status_reason}</p>}
        <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-[12.5px] sm:grid-cols-4">
          <Fact label="Live listings" value={String(s.active_jobs)} />
          <Fact label="Every" value={s.min_interval_minutes >= 60 ? `${Math.round(s.min_interval_minutes / 60)} h` : `${s.min_interval_minutes} min`} />
          <Fact label="Max per run" value={String(s.max_items_per_run)} />
          <Fact label="Next run" value={s.status === "approved" ? (s.next_run_at ? shortDate(s.next_run_at) : "on next check") : "—"} />
        </dl>
        {last && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3 text-[12.5px] text-ink-2">
            <Badge tone={runTone[last.status]} dot>
              {last.status}
            </Badge>
            <span>{timeAgo(last.created_at)}</span>
            {last.counts.fetched !== undefined && (
              <span className="tabular-nums text-ink-3">
                {last.counts.fetched} fetched · {last.counts.created} new · {last.counts.updated} updated · {last.counts.duplicates} duplicates · {last.counts.rejected} held back
              </span>
            )}
            {last.error_code && <span className="text-danger">{last.error_code.replaceAll("_", " ")}</span>}
          </div>
        )}
        <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
          {s.terms_url && (
            <a href={s.terms_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line-strong px-3.5 text-[13px] hover:bg-ink/5">
              Terms <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
          {admin && s.status !== "approved" && (
            <Button size="sm" onClick={() => setApprove(true)} icon={<ShieldCheck className="h-4 w-4" />}>
              Review & approve
            </Button>
          )}
          {admin && s.status === "approved" && (
            <>
              <Button size="sm" variant="ember" loading={running} onClick={() => void run()} icon={<Play className="h-4 w-4" />}>
                Run now
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setPause(true)} icon={<Pause className="h-4 w-4" />}>
                Pause
              </Button>
            </>
          )}
        </div>
      </Card>
      <ApproveDialog source={s} open={approve} onClose={() => setApprove(false)} onDone={onChange} />
      <PauseDialog source={s} open={pause} onClose={() => setPause(false)} onDone={onChange} />
    </motion.li>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-ink-3">{label}</dt>
      <dd className="mt-0.5 font-medium tabular-nums">{value}</dd>
    </div>
  );
}

function ApproveDialog({ source, open, onClose, onDone }: { source: IngestionSource; open: boolean; onClose: () => void; onDone: (s: IngestionSource) => void }) {
  const [read, setRead] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async () => {
    if (!read) {
      setError("Confirm you've read the current terms first.");
      return;
    }
    setBusy(true);
    try {
      onDone(await dataAdminApi.approve(source.id, note.trim()));
      toast(`${source.name} approved. It will be read on its schedule.`);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Approve ${source.name}`}
      description="Nothing is fetched from a source until someone approves it here. The approval is audit-logged with your name."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button loading={busy} onClick={() => void submit()}>
            Approve source
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13.5px] text-ink-2">{source.terms_summary}</p>
        {source.terms_url && (
          <a href={source.terms_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1.5 text-[13.5px] font-medium text-ember-600 hover:underline">
            Read the current terms <ArrowUpRight className="h-3.5 w-3.5" />
          </a>
        )}
        <ul className="list-disc space-y-1 pl-5 text-[13px] text-ink-2">
          <li>Listings link back to the source and show: “{source.attribution}”.</li>
          <li>robots.txt is checked; a 401/403 pauses the source automatically.</li>
          <li>At most {source.max_items_per_run} listings per run, one request every {(source.request_delay_ms / 1000).toFixed(1)} s.</li>
        </ul>
        <TextArea label="Note for the audit log" optional rows={2} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Terms checked on today's date; attribution required." />
        <Checkbox checked={read} onChange={(e) => setRead(e.target.checked)} label="I've read this source's current terms and they allow this use." error={error && !read ? error : undefined} />
        {error && read && <p role="alert" className="text-[13px] text-danger">{error}</p>}
      </div>
    </Dialog>
  );
}

function PauseDialog({ source, open, onClose, onDone }: { source: IngestionSource; open: boolean; onClose: () => void; onDone: (s: IngestionSource) => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (reason.trim().length < 3) {
      toast("Add a short reason.", "info");
      return;
    }
    setBusy(true);
    try {
      onDone(await dataAdminApi.pause(source.id, reason.trim()));
      toast(`${source.name} paused.`);
      onClose();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Pause ${source.name}`}
      description="Existing listings stay until they expire; no new requests are made."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button loading={busy} onClick={() => void submit()}>
            Pause
          </Button>
        </>
      }
    >
      <TextArea label="Reason" rows={2} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
    </Dialog>
  );
}

/* ── Runs ──────────────────────────────────────────────────────────────────── */

function Runs() {
  const res = useApi(() => dataAdminApi.runs(), []);
  const [open, setOpen] = useState<string | null>(null);
  const busy = res.data?.some((r) => ["queued", "running"].includes(r.status)) ?? false;
  usePoll(() => void res.reload(), 2500, busy);
  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton />;
  if (res.data.length === 0) return <EmptyState icon={<Activity className="h-5 w-5" />} title="No runs yet" body="Approve a source, then run it or wait for its schedule." />;
  return (
    <Card className="overflow-hidden">
      <ul className="divide-y divide-line">
        {res.data.map((r) => (
          <li key={r.id}>
            <button type="button" onClick={() => setOpen(r.id)} className="grid w-full gap-2 px-4 py-3.5 text-left transition-colors hover:bg-surface-2 sm:grid-cols-[150px_110px_minmax(0,1fr)_90px] sm:items-center sm:px-5">
              <span className="text-[13.5px] font-medium">{r.source_key}</span>
              <span>
                <Badge tone={runTone[r.status]} dot>
                  {r.status}
                </Badge>
              </span>
              <span className="text-[12.5px] tabular-nums text-ink-2">
                {r.error_code ? (
                  <span className="text-danger">{r.error_code.replaceAll("_", " ")}</span>
                ) : (
                  <>
                    {r.counts.fetched ?? 0} fetched · {r.counts.created ?? 0} new · {r.counts.updated ?? 0} updated · {r.counts.unchanged ?? 0} unchanged · {r.counts.duplicates ?? 0} duplicates · {r.counts.rejected ?? 0} held · {r.counts.invalid ?? 0} invalid
                  </>
                )}
              </span>
              <span className="text-[12px] text-ink-3 sm:text-right">
                {timeAgo(r.created_at)}
                {r.duration_ms !== null && <span className="block tabular-nums">{(r.duration_ms / 1000).toFixed(1)} s</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {open && <RunDialog id={open} onClose={() => setOpen(null)} />}
    </Card>
  );
}

function RunDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const res = useApi(() => dataAdminApi.run_detail(id), [id]);
  const r = res.data;
  return (
    <Dialog open onClose={onClose} title="Import run" description={r ? `${r.source_key} · ${r.trigger} · ${shortDate(r.created_at)}` : undefined} wide>
      {!r ? (
        <ListSkeleton rows={2} />
      ) : (
        <div className="space-y-5">
          <dl className="grid grid-cols-2 gap-3 text-[13px] sm:grid-cols-5">
            {Object.entries(r.counts).map(([k, v]) => (
              <Fact key={k} label={k} value={k === "bytes" ? `${(v / 1024).toFixed(1)} KB` : String(v)} />
            ))}
          </dl>
          {r.error_message && <p className="rounded-2xl bg-danger-soft px-4 py-3 text-[13px] text-danger">{r.error_message}</p>}
          <div>
            <p className="eyebrow text-ink-3">Events</p>
            <ol className="mt-2 max-h-72 space-y-1 overflow-y-auto font-mono text-[11.5px] text-ink-2" data-lenis-prevent>
              {r.events.map((e, i) => (
                <li key={i} className="flex gap-3">
                  <span className="text-ink-4">{e.at.slice(11, 19)}</span>
                  <span className="font-medium">{e.kind}</span>
                  <span className="truncate text-ink-3">{Object.entries(e).filter(([k]) => !["at", "kind"].includes(k)).map(([k, v]) => `${k}=${String(v)}`).join(" ")}</span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </Dialog>
  );
}

/* ── Models ────────────────────────────────────────────────────────────────── */

function Models({ admin }: { admin: boolean }) {
  const res = useApi(() => dataAdminApi.models(), []);
  const [train, setTrain] = useState(false);
  const busy = res.data?.some((m) => m.status === "training") ?? false;
  usePoll(() => void res.reload(), 2500, busy);
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-4 p-5">
        <span className="grid h-11 w-11 place-items-center rounded-2xl bg-ember text-white">
          <BrainCircuit className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-medium">Job-fit model</p>
          <p className="text-[13px] text-ink-2">Logistic regression on job-relevant features, evaluated against baselines on people it never saw. One version serves at a time; without one, suggestions fall back to plain skill-matching rules.</p>
        </div>
        {admin && (
          <Button onClick={() => setTrain(true)} loading={busy} icon={<Play className="h-4 w-4" />}>
            Train new version
          </Button>
        )}
      </Card>
      {res.error ? (
        <ErrorState message={res.error.message} onRetry={() => void res.reload()} />
      ) : !res.data ? (
        <ListSkeleton />
      ) : res.data.length === 0 ? (
        <EmptyState icon={<BrainCircuit className="h-5 w-5" />} title="No model versions yet" body="Train one from the synthetic dataset to see its evaluation." />
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {res.data.map((m, i) => (
            <motion.li key={m.id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04, duration: 0.5, ease: EASE }}>
              <Link href={`/app/admin/models/${m.id}`} className="block h-full rounded-[24px] border border-line bg-surface p-4 shadow-(--shadow-soft) transition-[transform,box-shadow] duration-500 hover:-translate-y-0.5 hover:shadow-(--shadow-lift) sm:p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={modelTone[m.status]} dot>
                    {m.status}
                  </Badge>
                  <Badge tone={m.dataset_kind === "synthetic" ? "dusk" : "ink"}>{m.dataset_kind === "synthetic" ? "Synthetic data" : "Platform data"}</Badge>
                  <span className="ml-auto text-[12px] text-ink-3">{timeAgo(m.trained_at ?? m.created_at)}</span>
                </div>
                <p className="mt-3 truncate font-mono text-[12.5px]">{m.version}</p>
                {m.error ? (
                  <p className="mt-2 text-[13px] text-danger">{m.error}</p>
                ) : m.headline.roc_auc !== undefined ? (
                  <dl className="mt-3 grid grid-cols-3 gap-2 text-[12.5px]">
                    <Fact label="ROC-AUC" value={m.headline.roc_auc.toFixed(3)} />
                    <Fact label="Avg precision" value={(m.headline.average_precision ?? 0).toFixed(3)} />
                    <Fact label="NDCG@5" value={(m.headline.ndcg_at_5 ?? 0).toFixed(3)} />
                  </dl>
                ) : (
                  <p className="mt-2 text-[13px] text-ink-3">Training…</p>
                )}
              </Link>
            </motion.li>
          ))}
        </ul>
      )}
      <TrainDialog open={train} onClose={() => setTrain(false)} onStarted={() => void res.reload()} />
    </div>
  );
}

function TrainDialog({ open, onClose, onStarted }: { open: boolean; onClose: () => void; onStarted: () => void }) {
  const [source, setSource] = useState<"synthetic" | "platform">("synthetic");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      await dataAdminApi.train(source);
      toast("Training started. The new version appears as a candidate — it won't serve until you activate it.");
      onStarted();
      onClose();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Train a job-fit version"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button loading={busy} onClick={() => void submit()}>
            Start training
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Segmented
          label="Training data"
          value={source}
          onChange={setSource}
          options={[
            { value: "synthetic", label: "Synthetic demo data" },
            { value: "platform", label: "Real feedback" },
          ]}
        />
        <p className="text-[13.5px] leading-relaxed text-ink-2">
          {source === "synthetic"
            ? "Generated people, jobs and simulated shortlisting decisions. Good for proving the pipeline; its metrics are not real-world accuracy, and the app says so wherever suggestions appear."
            : "Applies, saves and dismissals from people on the platform. Training refuses until there are at least 300 labelled pairs from 30 people with both outcomes."}
        </p>
      </div>
    </Dialog>
  );
}

const BASELINE_LABEL: Record<string, string> = {
  random: "Random order",
  skills_only: "Skills only",
  text_only: "Text similarity only",
  gradient_boosting: "Gradient boosting",
  logistic_regression: "Logistic regression (served)",
};

export function ModelDetailPage({ id }: { id: string }) {
  const { staff, admin } = useStaff();
  const res = useApi(staff ? () => dataAdminApi.model(id) : null, [id, staff]);
  const [busy, setBusy] = useState(false);
  if (!staff) return <ErrorState message="This area is for platform staff." />;
  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const m: ModelVersionDetail = res.data;
  const metrics = "test" in m.metrics ? (m.metrics as ModelMetrics) : null;
  const activate = async () => {
    setBusy(true);
    try {
      await dataAdminApi.activate(m.id);
      toast("This version now serves suggestions.");
      await res.reload();
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-5">
      <Link href="/app/admin/data" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> Data & ML
      </Link>
      <Card className="grain relative overflow-hidden p-5 sm:p-7">
        <div className="pointer-events-none absolute -right-24 -top-28 h-72 w-72 rounded-full bg-dusk/30 blur-3xl" />
        <div className="relative flex flex-wrap items-start gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap gap-2">
              <Badge tone={modelTone[m.status]} dot>
                {m.status}
              </Badge>
              <Badge tone={m.dataset_kind === "synthetic" ? "dusk" : "ink"}>{m.dataset_kind === "synthetic" ? "Synthetic data" : "Platform data"}</Badge>
            </div>
            <h1 className="mt-3 break-all font-mono text-[clamp(1rem,2.4vw,1.35rem)]">{m.version}</h1>
            <p className="mt-1 text-[13px] text-ink-3">
              {m.algorithm} · trained {m.trained_at ? shortDate(m.trained_at) : "—"}
              {metrics?.training_seconds !== undefined && ` in ${metrics.training_seconds}s`}
            </p>
          </div>
          {admin && (m.status === "candidate" || m.status === "retired") && (
            <Button variant="ember" loading={busy} onClick={() => void activate()}>
              Serve this version
            </Button>
          )}
        </div>
        {m.dataset.notice && <p className="relative mt-4 rounded-2xl bg-dusk-200/50 px-4 py-3 text-[13px] text-ink-2">{m.dataset.notice}</p>}
        {m.error && <p className="relative mt-4 rounded-2xl bg-danger-soft px-4 py-3 text-[13px] text-danger">{m.error}</p>}
      </Card>

      {metrics && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile label="ROC-AUC (test)" value={metrics.test.roc_auc.toFixed(3)} hint={`${metrics.test.n} pairs`} index={0} />
            <StatTile label="Average precision" value={metrics.test.average_precision.toFixed(3)} hint={`positive rate ${(metrics.test.positive_rate * 100).toFixed(0)}%`} index={1} />
            <StatTile label="NDCG@5" value={metrics.test.ndcg_at_5.toFixed(3)} hint={`${metrics.test.people} test people`} index={2} />
            <StatTile label="Precision@5" value={metrics.test.precision_at_5.toFixed(3)} hint={`recall@5 ${metrics.test.recall_at_5.toFixed(2)}`} index={3} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-5">
              <p className="text-[15px] font-medium">Against baselines</p>
              <p className="mb-4 text-[12.5px] text-ink-3">ROC-AUC on the same untouched test split</p>
              <BarList
                label="ROC-AUC by model"
                max={1}
                format={(v) => v.toFixed(3)}
                rows={Object.entries(metrics.baselines).map(([k, v]) => ({ label: BASELINE_LABEL[k] ?? k, value: v.roc_auc, emphasis: k === "logistic_regression" }))}
              />
              <p className="mt-4 text-[12.5px] leading-relaxed text-ink-3">Gradient boosting is shown for honesty. Logistic regression serves because each factor&apos;s effect on a suggestion is exact.</p>
            </Card>
            <Card className="p-5">
              <p className="text-[15px] font-medium">What the model learned</p>
              <p className="mb-4 text-[12.5px] text-ink-3">Standardised weights: blue raises fit, orange lowers it</p>
              <DivergingBars label="Feature weights" rows={metrics.weights.map((w) => ({ label: w.label, value: w.weight }))} />
              <p className="mt-3 text-[12.5px] text-ink-3">
                Direction check: {metrics.sanity.sign_violations.length === 0 ? "every weight points the expected way." : `unexpected for ${metrics.sanity.sign_violations.join(", ")}.`}
              </p>
            </Card>
            <Card className="p-5">
              <p className="text-[15px] font-medium">Precision–recall</p>
              <p className="mb-2 text-[12.5px] text-ink-3">Test split · hover for values</p>
              <CurveChart points={metrics.curves.pr} xLabel="recall" yLabel="precision" title="Precision-recall curve on the test split" />
            </Card>
            <Card className="p-5">
              <p className="text-[15px] font-medium">Calibration</p>
              <p className="mb-2 text-[12.5px] text-ink-3">Do scores mean what they say? Dots on the dashed line are well calibrated.</p>
              <CalibrationChart bins={metrics.curves.calibration} title="Reliability diagram: predicted probability versus observed rate" />
            </Card>
            <Card className="p-5">
              <p className="text-[15px] font-medium">ROC</p>
              <p className="mb-2 text-[12.5px] text-ink-3">Dashed line = random ordering</p>
              <CurveChart points={metrics.curves.roc} xLabel="false positive rate" yLabel="true positive rate" diagonal title="ROC curve on the test split" />
            </Card>
            <Card className="p-5">
              <p className="text-[15px] font-medium">At the chosen threshold ({metrics.test.threshold.toFixed(2)})</p>
              <p className="mb-4 text-[12.5px] text-ink-3">Chosen on validation, applied once to test</p>
              <div className="grid grid-cols-2 gap-2 text-center text-[12.5px]">
                <Cell label="True positive" value={metrics.test.confusion.tp} strong />
                <Cell label="False positive" value={metrics.test.confusion.fp} />
                <Cell label="False negative" value={metrics.test.confusion.fn} />
                <Cell label="True negative" value={metrics.test.confusion.tn} strong />
              </div>
              <p className="mt-3 text-[12.5px] tabular-nums text-ink-3">
                precision {metrics.test.precision.toFixed(3)} · recall {metrics.test.recall.toFixed(3)} · F1 {metrics.test.f1.toFixed(3)} · Brier {metrics.test.brier.toFixed(3)}
              </p>
            </Card>
          </div>

          <Card className="p-5">
            <p className="text-[15px] font-medium">Results by group</p>
            <p className="mb-4 text-[12.5px] text-ink-3">Job attributes only — no personal or protected attributes exist in the data. Large gaps between groups need a look before serving.</p>
            <div className="grid gap-5 lg:grid-cols-3">
              {Object.entries(metrics.per_group).map(([col, rows]) => (
                <div key={col} className="min-w-0 overflow-x-auto" data-lenis-prevent>
                  <p className="eyebrow mb-2 text-ink-3">{col.replace("_", " ")}</p>
                  <table className="w-full text-left text-[12.5px] tabular-nums">
                    <thead className="text-ink-3">
                      <tr>
                        <th className="py-1 font-normal">Group</th>
                        <th className="py-1 text-right font-normal">n</th>
                        <th className="py-1 text-right font-normal">Actual</th>
                        <th className="py-1 text-right font-normal">Predicted</th>
                        <th className="py-1 text-right font-normal">Recall</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={r.group} className="border-t border-line">
                          <td className="py-1.5">{r.group}</td>
                          <td className="py-1.5 text-right">{r.n}</td>
                          <td className="py-1.5 text-right">{(r.positive_rate * 100).toFixed(0)}%</td>
                          <td className="py-1.5 text-right">{(r.predicted_positive_rate * 100).toFixed(0)}%</td>
                          <td className="py-1.5 text-right">{r.recall.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {m.model_card && (
        <Card className="p-5 sm:p-7">
          <p className="text-[15px] font-medium">Model card</p>
          <div className="mt-3 whitespace-pre-wrap font-mono text-[12px] leading-relaxed text-ink-2">{m.model_card}</div>
          <p className="mt-4 break-all text-[11.5px] text-ink-3">
            Artifact SHA-256 {m.artifact_sha256} · {m.artifact_bytes ? `${(m.artifact_bytes / 1024).toFixed(1)} KB` : ""} · verified before loading
          </p>
        </Card>
      )}
    </div>
  );
}

function Cell({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return (
    <div className={cn("rounded-2xl px-3 py-3", strong ? "bg-dusk-200/60" : "bg-surface-2")}>
      <p className="text-[1.2rem] font-medium tabular-nums">{value}</p>
      <p className="text-ink-3">{label}</p>
    </div>
  );
}

/* ── Insights ──────────────────────────────────────────────────────────────── */

const label = (s: string) => s.replace("_", " ").replace(/^./, (c) => c.toUpperCase());

function InsightsView() {
  const res = useApi(() => dataAdminApi.insights(), []);
  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton />;
  const d = res.data;
  return (
    <div className="space-y-4">
      <NarratorPanel scope="platform" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatTile label="Live platform jobs" value={d.listings.platform} index={0} />
        <StatTile label="Live partner listings" value={d.listings.external} index={1} />
        <StatTile label="Of which demo" value={d.listings.demo} hint="labelled in the product" index={2} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5">
          <p className="mb-4 text-[15px] font-medium">Most requested skills</p>
          {d.top_skills.length ? <BarList label="Listings per skill" rows={d.top_skills} format={(v) => String(v)} /> : <p className="text-[13px] text-ink-3">No listings yet.</p>}
        </Card>
        <div className="space-y-4">
          <Card className="p-5">
            <p className="mb-4 text-[15px] font-medium">Workplace</p>
            <BarList label="Listings by workplace" rows={d.workplace.map((r) => ({ ...r, label: label(r.label) }))} format={(v) => String(v)} />
          </Card>
          <Card className="p-5">
            <p className="mb-4 text-[15px] font-medium">Level</p>
            <BarList label="Listings by level" rows={d.seniority.map((r) => ({ ...r, label: label(r.label) }))} format={(v) => String(v)} />
          </Card>
        </div>
        <Card className="p-5">
          <p className="text-[15px] font-medium">New listings per week</p>
          <p className="mb-4 text-[12.5px] text-ink-3">Last 8 weeks · hover a column</p>
          {d.weekly_new.length ? <Columns label="New listings per week" rows={d.weekly_new} /> : <p className="text-[13px] text-ink-3">No recent listings.</p>}
        </Card>
        <Card className="p-5">
          <p className="text-[15px] font-medium">Median pay by level</p>
          <p className="mb-4 text-[12.5px] text-ink-3">USD listings with a range, per month</p>
          {d.pay_usd_month.length ? (
            <BarList label="Median monthly pay in USD" rows={d.pay_usd_month.map((r) => ({ label: label(r.seniority), value: r.median, note: `n=${r.n}` }))} format={(v) => `$${Math.round(v).toLocaleString()}`} />
          ) : (
            <p className="text-[13px] text-ink-3">Not enough USD listings with pay.</p>
          )}
        </Card>
        <Card className="p-5 lg:col-span-2">
          <p className="text-[15px] font-medium">Suggestion feedback (30 days)</p>
          <p className="mb-4 text-[12.5px] text-ink-3">Impressions, opens, saves, applies and dismissals — the signal for training on real data later</p>
          {d.recommendation_feedback.length ? <BarList label="Feedback events by action" rows={d.recommendation_feedback.map((r) => ({ ...r, label: label(r.label) }))} format={(v) => String(v)} /> : <p className="text-[13px] text-ink-3">No feedback yet.</p>}
        </Card>
      </div>
      <ul className="space-y-1 text-[12.5px] text-ink-3">
        {d.notes.map((n) => (
          <li key={n}>· {n}</li>
        ))}
      </ul>
    </div>
  );
}
