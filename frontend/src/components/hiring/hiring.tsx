"use client";

import { AnimatePresence, motion } from "motion/react";
import {
  ArrowLeft,
  ArrowRight,
  Briefcase,
  CircleAlert,
  Eye,
  GripVertical,
  MessageSquare,
  MoreHorizontal,
  Pause,
  Pencil,
  Plus,
  Rocket,
  ShieldAlert,
  Square,
  StickyNote,
  Users,
  Download,
  FileText,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Button, ButtonLink } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import {
  Badge,
  Card,
  Dialog,
  EASE,
  EmptyState,
  ErrorState,
  ListSkeleton,
  MenuItem,
  PageHeader,
  Popover,
  Segmented,
  SelectField,
  Skeleton,
  TextArea,
  toast,
} from "@/components/ui/kit";
import { MatchDetail, MatchMeter, SkillInput } from "@/components/market/shared";
import { canHire, NoWorkspace, useWorkspace, WorkspaceSwitcher } from "@/components/hiring/workspace-context";
import { ShortlistPanel } from "@/components/ai/shortlist";
import {
  employmentLabel,
  jobStatusLabel,
  jobStatusTone,
  payRange,
  PIPELINE,
  seniorityLabel,
  stageLabel,
  stageTone,
  timeAgo,
  workplaceLabel,
  plural,
} from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Application, Job, JobInput, JobStatus, QualityFlag, Stage } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import { NarratorPanel } from "@/components/ai/views";

/* ── Jobs overview ────────────────────────────────────────────────────────── */

type Tab = "active" | "drafts" | "closed";
const TAB_STATUSES: Record<Tab, JobStatus[]> = {
  active: ["published", "paused", "pending_review"],
  drafts: ["draft", "rejected"],
  closed: ["closed"],
};

export function HiringJobs() {
  const ws = useWorkspace();
  const res = useApi(ws ? () => marketApi.orgJobs(ws.id) : null, [ws?.id]);
  const [tab, setTab] = useState<Tab>("active");
  if (!ws) return <NoWorkspace purpose="post jobs" />;
  const all = res.data ?? [];
  const items = all.filter((j) => TAB_STATUSES[tab].includes(j.status));
  const hire = canHire(ws.role);

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow={`Hiring · ${ws.name}`}
        title="Your open"
        accent="roles."
        description="Post roles with transparent pay, review applicants in a clear pipeline, and keep every decision on record."
        actions={hire ? <ButtonLink href="/app/hiring/new" variant="ember" icon={<Plus className="h-4 w-4" />}>Post a job</ButtonLink> : undefined}
      >
        <div className="mt-4"><WorkspaceSwitcher /></div>
      </PageHeader>
      {hire && all.length > 0 && <NarratorPanel key={ws.id} scope="hiring" organizationId={ws.id} />}
      <Segmented
        label="Filter jobs"
        value={tab}
        onChange={setTab}
        options={(["active", "drafts", "closed"] as Tab[]).map((t) => ({
          value: t,
          label: t === "active" ? "Active" : t === "drafts" ? "Drafts" : "Closed",
          count: all.filter((j) => TAB_STATUSES[t].includes(j.status)).length,
        }))}
      />
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {res.loading && !res.data ? (
        <ListSkeleton />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Briefcase className="h-5 w-5" />}
          title={tab === "active" ? "No active jobs" : tab === "drafts" ? "No drafts" : "No closed jobs"}
          body={hire ? "Create a posting — it stays a draft until you publish." : "Jobs your team posts will appear here."}
          action={hire ? <ButtonLink href="/app/hiring/new">Post a job</ButtonLink> : undefined}
        />
      ) : (
        <ul className="space-y-3">
          {items.map((job, i) => (
            <HiringJobRow key={job.id} job={job} index={i} canManage={hire} onChange={(j) => res.setData((d) => d?.map((x) => (x.id === j.id ? j : x)) ?? null)} />
          ))}
        </ul>
      )}
    </div>
  );
}

function HiringJobRow({ job, index, canManage, onChange }: { job: Job; index: number; canManage: boolean; onChange: (j: Job) => void }) {
  const counts = job.stage_counts ?? {};
  return (
    <motion.li initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 8) * 0.05, duration: 0.6, ease: EASE }}>
      <Card as="article" className="group flex flex-col gap-4 p-4 transition-shadow duration-500 hover:shadow-(--shadow-lift) sm:p-5 md:flex-row md:items-center">
        <Link href={`/app/hiring/${job.id}`} className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={jobStatusTone[job.status]} dot>{jobStatusLabel[job.status]}</Badge>
            {job.quality_flags?.some((f) => f.severity === "block") && <Badge tone="danger"><ShieldAlert className="h-3 w-3" /> Needs review</Badge>}
            <span className="text-[12px] text-ink-3">Updated {timeAgo(job.created_at)}</span>
          </div>
          <p className="mt-2 truncate text-[17px] font-medium tracking-[-0.02em] group-hover:text-ember-600">{job.title}</p>
          <p className="text-[13px] text-ink-3">{employmentLabel[job.employment_type]} · {workplaceLabel[job.workplace]}{job.location ? ` · ${job.location}` : ""}</p>
        </Link>
        <div className="flex items-center gap-1.5 overflow-x-auto scrollbar-none md:max-w-[420px]">
          {PIPELINE.map((s) => (
            <div key={s} className={cn("min-w-14 rounded-2xl px-2.5 py-2 text-center", counts[s] ? "bg-surface-2" : "bg-transparent")}>
              <p className="text-[16px] font-medium tabular-nums">{counts[s] ?? 0}</p>
              <p className="text-[10.5px] text-ink-3">{stageLabel[s]}</p>
            </div>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <ButtonLink href={`/app/hiring/${job.id}`} size="sm" icon={<Users className="h-3.5 w-3.5" />}>{job.applicant_count ?? 0}</ButtonLink>
          {canManage && <JobActions job={job} onChange={onChange} />}
        </div>
      </Card>
    </motion.li>
  );
}

export function JobActions({ job, onChange }: { job: Job; onChange: (j: Job) => void }) {
  const router = useRouter();
  const run = async (fn: () => Promise<Job>, msg: (j: Job) => string) => {
    try {
      const j = await fn();
      onChange(j);
      toast(msg(j), j.status === "pending_review" ? "info" : "success");
    } catch (err) {
      toast(errorMessage(err), "danger");
    }
  };
  const publishMsg = (j: Job) => (j.status === "pending_review" ? "Sent for a quick safety review." : "Job is live.");
  return (
    <Popover
      trigger={({ toggle, open }) => (
        <button type="button" onClick={toggle} aria-expanded={open} aria-label="Job actions" className="grid h-9 w-9 place-items-center rounded-full border border-line-strong bg-surface transition-colors hover:bg-surface-2">
          <MoreHorizontal className="h-4 w-4" />
        </button>
      )}
    >
      {(close) => (
        <>
          <MenuItem onClick={() => { close(); router.push(`/app/hiring/${job.id}?tab=edit`); }} disabled={job.status === "closed"}><Pencil className="h-4 w-4 text-ink-3" /> Edit posting</MenuItem>
          <MenuItem onClick={() => { close(); router.push(`/app/jobs/${job.id}`); }}><Eye className="h-4 w-4 text-ink-3" /> View as candidate</MenuItem>
          {["draft", "paused", "rejected"].includes(job.status) && (
            <MenuItem onClick={() => { close(); void run(() => marketApi.publishJob(job.id), publishMsg); }}><Rocket className="h-4 w-4 text-ink-3" /> Publish</MenuItem>
          )}
          {job.status === "published" && (
            <MenuItem onClick={() => { close(); void run(() => marketApi.setJobStatus(job.id, "paused"), () => "Job paused."); }}><Pause className="h-4 w-4 text-ink-3" /> Pause</MenuItem>
          )}
          {job.status === "pending_review" && (
            <MenuItem onClick={() => { close(); void run(() => marketApi.setJobStatus(job.id, "draft"), () => "Moved back to drafts."); }}><Pencil className="h-4 w-4 text-ink-3" /> Withdraw from review</MenuItem>
          )}
          {["published", "paused", "draft", "rejected"].includes(job.status) && (
            <MenuItem danger onClick={() => { close(); void run(() => marketApi.setJobStatus(job.id, "closed"), () => "Job closed."); }}><Square className="h-4 w-4" /> Close job</MenuItem>
          )}
        </>
      )}
    </Popover>
  );
}

/* ── Posting form ─────────────────────────────────────────────────────────── */

const blank: JobInput = {
  title: "",
  description: "",
  employment_type: "full_time",
  workplace: "remote",
  location: "",
  seniority: "mid",
  salary_min: "",
  salary_max: "",
  currency: "USD",
  pay_period: "year",
  closes_at: null,
  skills: [],
  nice_to_have: [],
};

function fromJob(j: Job): JobInput {
  return {
    title: j.title,
    description: j.description,
    employment_type: j.employment_type,
    workplace: j.workplace,
    location: j.location ?? "",
    seniority: j.seniority,
    salary_min: j.salary_min ? String(Number(j.salary_min)) : "",
    salary_max: j.salary_max ? String(Number(j.salary_max)) : "",
    currency: j.currency,
    pay_period: j.pay_period,
    closes_at: j.closes_at,
    skills: j.skills.filter((s) => s.required).map((s) => s.name),
    nice_to_have: j.skills.filter((s) => !s.required).map((s) => s.name),
  };
}

export function JobForm({ job, onSaved }: { job?: Job; onSaved?: (j: Job) => void }) {
  const ws = useWorkspace();
  const router = useRouter();
  const [v, setV] = useState<JobInput>(job ? fromJob(job) : blank);
  const [busy, setBusy] = useState<"save" | "publish" | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = <K extends keyof JobInput>(k: K, val: JobInput[K]) => setV((x) => ({ ...x, [k]: val }));

  if (!ws) return <NoWorkspace purpose="post jobs" />;
  if (!canHire(ws.role)) return <ErrorState message="Your workspace role can't post jobs. Ask an owner or admin." />;

  const validate = () => {
    const e: Record<string, string> = {};
    if (v.title.trim().length < 4) e.title = "Add a clear title (4+ characters).";
    if (v.description.trim().length < 30) e.description = "Describe the role (30+ characters).";
    if (v.workplace !== "remote" && !v.location?.trim()) e.location = "Add a location for hybrid or on-site roles.";
    if (v.salary_min && v.salary_max && Number(v.salary_min) > Number(v.salary_max)) e.salary_max = "Maximum must be at least the minimum.";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const submit = async (publish: boolean) => {
    if (!validate()) return;
    if (publish && v.skills.length === 0) {
      setErrors({ skills: "Tag at least one required skill before publishing." });
      return;
    }
    setBusy(publish ? "publish" : "save");
    const body: JobInput = {
      ...v,
      title: v.title.trim(),
      description: v.description.trim(),
      location: v.location?.trim() || null,
      salary_min: v.salary_min || null,
      salary_max: v.salary_max || null,
    };
    try {
      let saved = job ? await marketApi.updateJob(job.id, body) : await marketApi.createJob(ws.id, body);
      if (publish && ["draft", "paused", "rejected"].includes(saved.status)) saved = await marketApi.publishJob(saved.id);
      toast(
        saved.status === "pending_review" ? "Saved — sent for a quick safety review before going live." : saved.status === "published" ? "Job is live." : "Draft saved.",
        saved.status === "pending_review" ? "info" : "success",
      );
      if (onSaved) onSaved(saved);
      else router.push(`/app/hiring/${saved.id}`);
    } catch (err) {
      setErrors({ form: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  };

  const flags = job?.quality_flags ?? [];
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
      <Card className="space-y-5 p-5 sm:p-7">
        <TextField label="Job title" maxLength={140} placeholder="e.g. Senior Backend Engineer (Python)" value={v.title} onChange={(e) => set("title", e.target.value)} error={errors.title} />
        <div className="grid gap-4 sm:grid-cols-3">
          <SelectField label="Type" value={v.employment_type} onChange={(e) => set("employment_type", e.target.value as JobInput["employment_type"])} options={Object.entries(employmentLabel).map(([value, label]) => ({ value, label }))} />
          <SelectField label="Workplace" value={v.workplace} onChange={(e) => set("workplace", e.target.value as JobInput["workplace"])} options={Object.entries(workplaceLabel).map(([value, label]) => ({ value, label }))} />
          <SelectField label="Seniority" value={v.seniority} onChange={(e) => set("seniority", e.target.value as JobInput["seniority"])} options={Object.entries(seniorityLabel).map(([value, label]) => ({ value, label }))} />
        </div>
        <TextField label={v.workplace === "remote" ? "Location (optional for remote)" : "Location"} maxLength={120} placeholder="City, country" value={v.location ?? ""} onChange={(e) => set("location", e.target.value)} error={errors.location} />
        <fieldset>
          <legend className="mb-1.5 text-[13px] font-medium text-ink-2">Pay range <span className="font-normal text-ink-4">· listings with pay get more trust</span></legend>
          <div className="grid gap-3 sm:grid-cols-4">
            <TextField label="From" inputMode="decimal" value={v.salary_min ?? ""} onChange={(e) => set("salary_min", e.target.value.replace(/[^\d.]/g, ""))} />
            <TextField label="To" inputMode="decimal" value={v.salary_max ?? ""} onChange={(e) => set("salary_max", e.target.value.replace(/[^\d.]/g, ""))} error={errors.salary_max} />
            <SelectField label="Currency" value={v.currency} onChange={(e) => set("currency", e.target.value)} options={["USD", "PKR", "EUR", "GBP", "AED", "INR"].map((c) => ({ value: c, label: c }))} />
            <SelectField label="Per" value={v.pay_period} onChange={(e) => set("pay_period", e.target.value as JobInput["pay_period"])} options={[{ value: "year", label: "Year" }, { value: "month", label: "Month" }, { value: "hour", label: "Hour" }]} />
          </div>
        </fieldset>
        <TextArea label="Description" rows={12} maxLength={20000} count value={v.description} onChange={(e) => set("description", e.target.value)} error={errors.description} hint="Responsibilities, must-haves, the interview process and benefits. Keep contact on-platform." />
        <SkillInput label="Required skills" max={25} value={v.skills} onChange={(s) => set("skills", s)} hint={errors.skills ?? "These drive candidates' match scores."} />
        <SkillInput label="Nice to have" tone="soft" max={15} value={v.nice_to_have} onChange={(s) => set("nice_to_have", s)} />
        <TextField label="Closing date" type="date" value={v.closes_at ? v.closes_at.slice(0, 10) : ""} onChange={(e) => set("closes_at", e.target.value ? new Date(`${e.target.value}T23:59:00`).toISOString() : null)} hint="Optional. Applications stop automatically after this date." />
        {errors.form && <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-3 text-[13.5px] text-danger">{errors.form}</p>}
        <div className="flex flex-col-reverse gap-2 border-t border-line pt-5 sm:flex-row sm:justify-end">
          <Button variant="secondary" loading={busy === "save"} onClick={() => void submit(false)}>{job ? "Save changes" : "Save draft"}</Button>
          {(!job || ["draft", "paused", "rejected"].includes(job.status)) && (
            <Button variant="ember" loading={busy === "publish"} icon={<Rocket className="h-4 w-4" />} onClick={() => void submit(true)}>Save & publish</Button>
          )}
        </div>
      </Card>
      <aside className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
        {job?.moderation_note && (
          <Card className="border-danger/20 bg-danger-soft p-5">
            <p className="flex items-center gap-2 text-[14px] font-medium text-danger"><CircleAlert className="h-4 w-4" /> Moderator note</p>
            <p className="mt-2 text-[13.5px] text-ink-2">{job.moderation_note}</p>
          </Card>
        )}
        <QualityPanel flags={flags} saved={!!job} />
        <Card className="p-5">
          <p className="text-[14px] font-medium">How publishing works</p>
          <ul className="mt-3 space-y-2 text-[13px] text-ink-2">
            <li>• Drafts are private to your workspace.</li>
            <li>• Clean postings go live instantly.</li>
            <li>• Postings that mention fees, off-platform chat apps or unrealistic pay are held for a human safety review.</li>
            <li>• Every status change is recorded in the audit log.</li>
          </ul>
        </Card>
      </aside>
    </div>
  );
}

export function QualityPanel({ flags, saved }: { flags: QualityFlag[]; saved: boolean }) {
  return (
    <Card className="p-5">
      <p className="text-[14px] font-medium">Posting quality</p>
      {!saved ? (
        <p className="mt-2 text-[13px] text-ink-3">Save to run the automatic checks for clarity and safety.</p>
      ) : flags.length === 0 ? (
        <p className="mt-2 flex items-center gap-2 text-[13px] text-success">✓ Looks clear and complete.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {flags.map((f) => (
            <li key={f.code} className={cn("rounded-2xl px-3.5 py-2.5 text-[13px]", f.severity === "block" ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning")}>
              {f.message}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/* ── Job workspace: pipeline + edit ───────────────────────────────────────── */

export function HiringJob({ id, initialTab }: { id: string; initialTab?: string }) {
  const res = useApi(() => marketApi.job(id), [id]);
  const [tab, setTab] = useState<"pipeline" | "assistant" | "edit">(initialTab === "edit" ? "edit" : initialTab === "assistant" ? "assistant" : "pipeline");
  if (res.error) return <ErrorState message={res.error.status === 404 ? "Job not found." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const job = res.data;
  const pay = payRange(job.salary_min, job.salary_max, job.currency, job.pay_period);

  return (
    <div className="space-y-5">
      <Link href="/app/hiring" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> All roles
      </Link>
      <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={jobStatusTone[job.status]} dot>{jobStatusLabel[job.status]}</Badge>
            <span className="text-[12.5px] text-ink-3">{plural(job.applicant_count ?? 0, "applicant")}</span>
          </div>
          <h1 className="text-display mt-2 text-[clamp(1.8rem,4vw,3rem)]">{job.title}</h1>
          <p className="mt-1 text-[13.5px] text-ink-3">{employmentLabel[job.employment_type]} · {workplaceLabel[job.workplace]}{job.location ? ` · ${job.location}` : ""}{pay ? ` · ${pay}` : ""}</p>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <Segmented label="Job view" value={tab} onChange={setTab} options={[{ value: "pipeline", label: "Pipeline" }, { value: "assistant", label: "AI review" }, { value: "edit", label: "Posting" }]} />
          {job.can_manage && <JobActions job={job} onChange={(j) => res.setData(j)} />}
        </div>
      </header>
      {job.status === "pending_review" && (
        <p className="rounded-2xl bg-warning-soft px-4 py-3 text-[13.5px] text-warning">This posting is waiting for a human safety review. It isn&apos;t visible to candidates yet.</p>
      )}
      {tab === "pipeline" && <Pipeline job={job} />}
      {/* Kept mounted so a review survives a look at the pipeline; the pipeline refetches on return. */}
      <div hidden={tab !== "assistant"}>
        <ShortlistPanel job={job} />
      </div>
      {tab === "edit" && <JobForm job={job} onSaved={(j) => { res.setData(j); setTab("pipeline"); }} />}
    </div>
  );
}

function Pipeline({ job }: { job: Job }) {
  const ws = useWorkspace();
  const [sort, setSort] = useState<"newest" | "match">("newest");
  const res = useApi(() => marketApi.jobApplications(job.id, sort), [job.id, sort]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<Stage | null>(null);
  const editable = canHire(ws?.role);

  const byStage = useMemo(() => {
    const m: Partial<Record<Stage, Application[]>> = {};
    for (const a of res.data ?? []) (m[a.stage] ??= []).push(a);
    return m;
  }, [res.data]);

  const replace = (a: Application) => res.setData((d) => d?.map((x) => (x.id === a.id ? { ...x, ...a, applicant: a.applicant ?? x.applicant, match: a.match ?? x.match } : x)) ?? null);

  const move = async (app: Application, stage: Stage) => {
    if (app.stage === stage) return;
    if (!app.allowed_stages.includes(stage)) {
      toast(`Can't move from ${stageLabel[app.stage]} to ${stageLabel[stage]}.`, "danger");
      return;
    }
    const previous = app;
    replace({ ...app, stage });
    try {
      replace(await marketApi.moveStage(app.id, stage));
      toast(`${app.applicant?.full_name ?? "Applicant"} → ${stageLabel[stage]}`);
    } catch (err) {
      replace(previous);
      toast(errorMessage(err), "danger");
    }
  };

  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">{PIPELINE.map((s) => <Skeleton key={s} className="h-64 rounded-[24px]" />)}</div>;
  if (res.data.length === 0)
    return (
      <EmptyState
        icon={<Users className="h-5 w-5" />}
        title="No applicants yet"
        body={job.status === "published" ? "Share the posting — applicants will appear here the moment they apply." : "Publish the job to start receiving applications."}
      />
    );

  const closed = [...(byStage.rejected ?? []), ...(byStage.withdrawn ?? [])];
  const current = res.data.find((a) => a.id === openId) ?? null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-[13px] text-ink-3">{editable ? "Drag cards between stages, or open one for details." : "Read-only view."}</p>
        <Segmented className="ml-auto" label="Sort applicants" value={sort} onChange={setSort} options={[{ value: "newest", label: "Newest" }, { value: "match", label: "Skill match" }]} />
      </div>
      <MobileStages byStage={byStage} onOpen={setOpenId} />
      <div className="hidden overflow-x-auto pb-2 md:block" data-lenis-prevent>
        <div className="grid grid-cols-[repeat(6,minmax(220px,1fr))] gap-3">
          {PIPELINE.map((stage) => (
            <section
              key={stage}
              aria-label={stageLabel[stage]}
              onDragOver={(e) => {
                if (!editable || !dragging) return;
                e.preventDefault();
                setOver(stage);
              }}
              onDragLeave={() => setOver((o) => (o === stage ? null : o))}
              onDrop={(e) => {
                e.preventDefault();
                setOver(null);
                const app = res.data?.find((a) => a.id === dragging);
                setDragging(null);
                if (app) void move(app, stage);
              }}
              className={cn(
                "flex min-h-80 flex-col rounded-[24px] border p-2.5 transition-[background-color,border-color] duration-300",
                over === stage ? "border-ember bg-ember-100/60" : "border-line bg-surface-2/70",
              )}
            >
              <header className="flex items-center justify-between px-2 pb-2 pt-1">
                <span className="flex items-center gap-2 text-[13px] font-medium">
                  <span className={cn("h-2 w-2 rounded-full", stage === "hired" ? "bg-success" : stage === "applied" ? "bg-ink-3" : "bg-ember")} />
                  {stageLabel[stage]}
                </span>
                <span className="rounded-full bg-surface px-2 text-[11.5px] tabular-nums text-ink-3">{byStage[stage]?.length ?? 0}</span>
              </header>
              <ul className="flex flex-1 flex-col gap-2">
                <AnimatePresence initial={false}>
                  {(byStage[stage] ?? []).map((a) => (
                    <PipelineCard key={a.id} app={a} draggable={editable} onOpen={() => setOpenId(a.id)} onDragStart={() => setDragging(a.id)} onDragEnd={() => { setDragging(null); setOver(null); }} />
                  ))}
                </AnimatePresence>
              </ul>
            </section>
          ))}
        </div>
      </div>
      {closed.length > 0 && (
        <details className="group rounded-[24px] border border-line bg-surface-2/60 p-4">
          <summary className="cursor-pointer list-none text-[13.5px] font-medium">
            Closed · {closed.length} <span className="text-ink-3">(not selected or withdrawn)</span>
          </summary>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {closed.map((a) => (
              <PipelineCard key={a.id} app={a} draggable={false} onOpen={() => setOpenId(a.id)} />
            ))}
          </ul>
        </details>
      )}
      <ApplicantSheet appId={current?.id ?? null} onClose={() => setOpenId(null)} onChange={replace} editable={editable} />
    </div>
  );
}

function MobileStages({ byStage, onOpen }: { byStage: Partial<Record<Stage, Application[]>>; onOpen: (id: string) => void }) {
  const first = PIPELINE.find((s) => byStage[s]?.length) ?? "applied";
  const [stage, setStage] = useState<Stage>(first);
  return (
    <div className="space-y-3 md:hidden">
      <Segmented label="Stage" value={stage} onChange={setStage} options={PIPELINE.map((s) => ({ value: s, label: stageLabel[s], count: byStage[s]?.length ?? 0 }))} />
      <ul className="space-y-2">
        {(byStage[stage] ?? []).map((a) => (
          <PipelineCard key={a.id} app={a} draggable={false} onOpen={() => onOpen(a.id)} />
        ))}
        {!byStage[stage]?.length && <li className="rounded-2xl bg-surface-2 px-4 py-6 text-center text-[13px] text-ink-3">Nobody at this stage.</li>}
      </ul>
    </div>
  );
}

function PipelineCard({ app, draggable, onOpen, onDragStart, onDragEnd }: { app: Application; draggable: boolean; onOpen: () => void; onDragStart?: () => void; onDragEnd?: () => void }) {
  const a = app.applicant;
  return (
    <motion.li layout initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} transition={{ type: "spring", stiffness: 420, damping: 34 }}>
      <div
        role="button"
        tabIndex={0}
        draggable={draggable}
        onDragStart={(e) => {
          e.dataTransfer.effectAllowed = "move";
          onDragStart?.();
        }}
        onDragEnd={onDragEnd}
        onClick={onOpen}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onOpen())}
        className="group relative cursor-pointer rounded-[18px] border border-line bg-surface p-3 shadow-(--shadow-soft) transition-[box-shadow,transform] duration-300 hover:-translate-y-0.5 hover:shadow-(--shadow-lift) focus-visible:outline-2 focus-visible:outline-ember active:cursor-grabbing"
        data-cursor-label="Open"
      >
        <div className="flex items-start gap-2">
          {draggable && <GripVertical className="absolute top-3.5 -left-0.5 h-4 w-4 text-ink-4 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />}
          <div className="min-w-0 flex-1">
            <p className="truncate text-[14px] font-medium">{a?.full_name ?? "Applicant"}</p>
            <p className="truncate text-[12px] text-ink-3">{a?.headline ?? (a?.location || "No headline yet")}</p>
          </div>
          {app.match && (
            <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[11.5px] font-semibold tabular-nums", app.match.score >= 75 ? "bg-success-soft text-success" : app.match.score >= 40 ? "bg-ember-100 text-ember-600" : "bg-ink/[0.06] text-ink-3")}>
              {app.match.score}%
            </span>
          )}
        </div>
        <p className="mt-2 text-[11.5px] text-ink-4">{timeAgo(app.stage_changed_at)}</p>
      </div>
    </motion.li>
  );
}

function ApplicantSheet({ appId, onClose, onChange, editable }: { appId: string | null; onClose: () => void; onChange: (a: Application) => void; editable: boolean }) {
  const res = useApi(appId ? () => marketApi.application(appId) : null, [appId]);
  const [stage, setStage] = useState<Stage | "">("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const app = appId && res.data?.id === appId ? res.data : null;

  const doMove = async () => {
    if (!app || !stage) return;
    setBusy("move");
    try {
      const updated = await marketApi.moveStage(app.id, stage, reason.trim() || undefined);
      res.setData(updated);
      onChange(updated);
      setStage("");
      setReason("");
      toast(`Moved to ${stageLabel[updated.stage]}.`);
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(null);
    }
  };
  const addNote = async () => {
    if (!app || !note.trim()) return;
    setBusy("note");
    try {
      const n = await marketApi.addNote(app.id, note.trim());
      res.setData({ ...app, notes: [n, ...(app.notes ?? [])] });
      setNote("");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(null);
    }
  };

  return (
    <Dialog open={!!appId} onClose={onClose} wide title={app?.applicant?.full_name ?? "Applicant"} description={app ? app.applicant?.headline ?? app.job.title : undefined}>
      {!app ? (
        <ListSkeleton rows={2} />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={stageTone[app.stage]} dot>{stageLabel[app.stage]}</Badge>
            {app.applicant?.location && <Badge>{app.applicant.location}</Badge>}
            {app.applicant?.years_experience != null && <Badge>{app.applicant.years_experience} yrs experience</Badge>}
            <span className="text-[12.5px] text-ink-3">Applied {timeAgo(app.created_at)}</span>
          </div>
          {app.match && (
            <div className="flex gap-4 rounded-[22px] bg-surface-2 p-4">
              <MatchMeter match={app.match} size={56} showDetail={false} />
              <div className="min-w-0 flex-1"><MatchDetail match={{ ...app.match, explanation: app.match.explanation.replace("You list", "They list") }} /></div>
            </div>
          )}
          {app.resume && (
            <section className="flex items-center gap-3 rounded-[22px] border border-line p-4">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-surface-2 text-ink-2"><FileText className="h-4.5 w-4.5" /></span>
              <div className="min-w-0 flex-1">
                <p className="text-[12px] text-ink-3">CV sent with this application</p>
                <p className="truncate text-[14px] font-medium">{app.resume.label}</p>
              </div>
              {app.resume.id ? (
                <a href={marketApi.applicationResumeUrl(app.id)} className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-ink px-3.5 text-[13px] text-surface transition-opacity hover:opacity-85">
                  <Download className="h-3.5 w-3.5" /> Download
                </a>
              ) : (
                <span className="shrink-0 text-[12px] text-ink-3">Deleted by candidate</span>
              )}
            </section>
          )}
          {app.cover_letter && (
            <section>
              <h3 className="eyebrow text-ink-3">Their note</h3>
              <p className="mt-2 whitespace-pre-line text-[14px] leading-relaxed text-ink-2">{app.cover_letter}</p>
            </section>
          )}
          <div className="flex flex-wrap gap-2">
            {app.applicant && <ButtonLink href={`/app/talent/${app.applicant.user_id}`} variant="secondary" size="sm" icon={<Eye className="h-3.5 w-3.5" />}>Full profile</ButtonLink>}
            {app.conversation_id && <ButtonLink href={`/app/messages?c=${app.conversation_id}`} size="sm" icon={<MessageSquare className="h-3.5 w-3.5" />}>Message</ButtonLink>}
          </div>
          {editable && app.allowed_stages.length > 0 && (
            <section className="rounded-[22px] border border-line p-4">
              <h3 className="text-[14px] font-medium">Move to a stage</h3>
              <div className="mt-3 flex flex-wrap gap-2">
                {app.allowed_stages.map((s) => (
                  <button key={s} type="button" onClick={() => setStage(s)} aria-pressed={stage === s} className={cn("h-9 rounded-full border px-3.5 text-[13px] transition-colors", stage === s ? (s === "rejected" ? "border-danger bg-danger text-white" : "border-ink bg-ink text-surface") : "border-line-strong hover:border-ink/40")}>
                    {stageLabel[s]}
                  </button>
                ))}
              </div>
              {stage && (
                <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} className="mt-3 space-y-3">
                  <TextField label="Reason (internal, optional)" value={reason} onChange={(e) => setReason(e.target.value)} placeholder={stage === "rejected" ? "e.g. Needs more backend depth" : "e.g. Strong portfolio"} />
                  <Button loading={busy === "move"} variant={stage === "rejected" ? "primary" : "ember"} iconRight={<ArrowRight className="h-4 w-4" />} onClick={() => void doMove()}>
                    Move to {stageLabel[stage]}
                  </Button>
                  <p className="text-[12px] text-ink-3">The candidate is notified of the new stage. Reasons and notes stay private to your team.</p>
                </motion.div>
              )}
            </section>
          )}
          <section>
            <h3 className="flex items-center gap-2 text-[14px] font-medium"><StickyNote className="h-4 w-4" /> Team notes</h3>
            {editable && (
              <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
                <TextArea className="flex-1" label="Add a private note" rows={2} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
                <Button size="md" loading={busy === "note"} onClick={() => void addNote()} disabled={!note.trim()} className="sm:mb-7">Add</Button>
              </div>
            )}
            <ul className="mt-3 space-y-2">
              {(app.notes ?? []).map((n) => (
                <li key={n.id} className="rounded-2xl bg-surface-2 px-4 py-3">
                  <p className="whitespace-pre-line text-[13.5px]">{n.body}</p>
                  <p className="mt-1 text-[11.5px] text-ink-3">{n.author_name ?? "Former member"} · {timeAgo(n.created_at)}</p>
                </li>
              ))}
              {(app.notes ?? []).length === 0 && <li className="text-[13px] text-ink-3">No notes yet.</li>}
            </ul>
          </section>
          <section>
            <h3 className="text-[14px] font-medium">History</h3>
            <ul className="mt-3 space-y-2">
              {[...app.events].reverse().map((e) => (
                <li key={e.id} className="flex gap-3 text-[13px]">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-ember" />
                  <span>
                    <span className="font-medium">{e.from_stage ? `${stageLabel[e.from_stage]} → ` : ""}{stageLabel[e.to_stage]}</span>
                    <span className="text-ink-3"> · {e.actor_name ?? "System"} · {timeAgo(e.created_at)}</span>
                    {e.reason && <span className="block text-ink-2">“{e.reason}”</span>}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </Dialog>
  );
}
