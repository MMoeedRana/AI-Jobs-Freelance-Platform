"use client";

import { motion } from "motion/react";
import { ArrowLeft, ArrowUpRight, Bookmark, Check, FileText, MessageSquare, Undo2 } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Card, Dialog, EASE, EmptyState, ErrorState, ListSkeleton, PageHeader, Segmented, toast } from "@/components/ui/kit";
import { JobCard } from "@/components/market/jobs";
import { OrgAvatar } from "@/components/market/shared";
import { PIPELINE, shortDate, stageLabel, stageTone, timeAgo } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Application, Stage } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const ACTIVE: Stage[] = ["applied", "in_review", "shortlisted", "interview", "offer"];

export function ApplicationsList() {
  const res = useApi(() => marketApi.myApplications(), []);
  const [tab, setTab] = useState<"active" | "closed" | "all">("active");
  const items = useMemo(() => {
    const all = res.data ?? [];
    if (tab === "active") return all.filter((a) => ACTIVE.includes(a.stage));
    if (tab === "closed") return all.filter((a) => !ACTIVE.includes(a.stage));
    return all;
  }, [res.data, tab]);
  const counts = {
    active: res.data?.filter((a) => ACTIVE.includes(a.stage)).length ?? 0,
    closed: res.data?.filter((a) => !ACTIVE.includes(a.stage)).length ?? 0,
    all: res.data?.length ?? 0,
  };

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow="Applications"
        title="Every application,"
        accent="in plain sight."
        description="See exactly where each application stands. Employers move you through stages; you'll be notified at every step."
        actions={<ButtonLink href="/app/jobs" variant="secondary" iconRight={<ArrowUpRight className="h-4 w-4" />}>Find more jobs</ButtonLink>}
      />
      <Segmented
        label="Filter applications"
        value={tab}
        onChange={setTab}
        options={[
          { value: "active", label: "Active", count: counts.active },
          { value: "closed", label: "Closed", count: counts.closed },
          { value: "all", label: "All", count: counts.all },
        ]}
      />
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {res.loading && !res.data ? (
        <ListSkeleton />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" />}
          title={tab === "active" ? "No active applications" : "Nothing here yet"}
          body="When you apply to a job, you'll track its progress here — from review to offer."
          action={<ButtonLink href="/app/jobs">Browse jobs</ButtonLink>}
        />
      ) : (
        <ul className="space-y-3">
          {items.map((a, i) => (
            <ApplicationRow key={a.id} app={a} index={i} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ApplicationRow({ app, index }: { app: Application; index: number }) {
  return (
    <motion.li initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 8) * 0.05, duration: 0.6, ease: EASE }}>
      <Link
        href={`/app/applications/${app.id}`}
        className="group flex flex-col gap-4 rounded-[24px] border border-line bg-surface p-4 shadow-(--shadow-soft) transition-[transform,box-shadow] duration-500 ease-(--ease-silk) hover:-translate-y-0.5 hover:shadow-(--shadow-lift) sm:flex-row sm:items-center sm:p-5"
      >
        <div className="flex min-w-0 flex-1 items-center gap-3.5">
          <OrgAvatar org={app.job.organization} />
          <div className="min-w-0">
            <p className="truncate text-[15.5px] font-medium tracking-[-0.02em]">{app.job.title}</p>
            <p className="truncate text-[13px] text-ink-3">
              {app.job.organization.name} · applied {timeAgo(app.created_at)}
            </p>
          </div>
        </div>
        <StageRail stage={app.stage} />
        <div className="flex items-center justify-between gap-3 sm:justify-end">
          <Badge tone={stageTone[app.stage]} dot>{stageLabel[app.stage]}</Badge>
          <ArrowUpRight className="h-4 w-4 text-ink-3 transition-transform duration-500 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-ink" />
        </div>
      </Link>
    </motion.li>
  );
}

/** Compact progress rail through the pipeline. */
export function StageRail({ stage, className }: { stage: Stage; className?: string }) {
  const idx = PIPELINE.indexOf(stage);
  const ended = stage === "rejected" || stage === "withdrawn";
  return (
    <div className={cn("flex items-center gap-1", className)} aria-hidden>
      {PIPELINE.map((s, i) => (
        <span
          key={s}
          className={cn(
            "h-1.5 w-6 rounded-full transition-colors md:w-8",
            ended ? "bg-ink/10" : i <= idx ? (stage === "hired" ? "bg-success" : "bg-ember") : "bg-ink/10",
          )}
        />
      ))}
    </div>
  );
}

export function ApplicationDetail({ id }: { id: string }) {
  const res = useApi(() => marketApi.application(id), [id]);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);

  if (res.error) return <ErrorState message={res.error.status === 404 ? "We couldn't find that application." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const app = res.data;
  const canWithdraw = ACTIVE.includes(app.stage);

  const withdraw = async () => {
    setBusy(true);
    try {
      res.setData(await marketApi.withdraw(app.id));
      toast("Application withdrawn.", "info");
      setConfirm(false);
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };

  const currentIdx = PIPELINE.indexOf(app.stage);
  return (
    <div className="space-y-5">
      <Link href="/app/applications" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> All applications
      </Link>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card className="grain relative overflow-hidden p-5 sm:p-8">
          <div className="pointer-events-none absolute -left-20 -top-24 h-64 w-64 rounded-full bg-dusk/30 blur-3xl" />
          <div className="relative">
            <div className="flex items-center gap-4">
              <OrgAvatar org={app.job.organization} size="lg" />
              <div className="min-w-0">
                <p className="text-[13.5px] text-ink-3">{app.job.organization.name}</p>
                <h1 className="text-display text-[clamp(1.7rem,3.6vw,2.6rem)]">{app.job.title}</h1>
              </div>
            </div>

            <ol className="mt-10 grid grid-cols-3 gap-y-6 sm:grid-cols-6" aria-label="Application progress">
              {PIPELINE.map((s, i) => {
                const done = currentIdx >= i && !["rejected", "withdrawn"].includes(app.stage);
                const current = app.stage === s;
                return (
                  <li key={s} className="relative flex flex-col items-center text-center">
                    {i > 0 && <span className={cn("absolute right-1/2 top-4 hidden h-0.5 w-full -translate-y-1/2 sm:block", done ? "bg-ember" : "bg-ink/10")} />}
                    <motion.span
                      initial={{ scale: 0.6, opacity: 0 }}
                      animate={{ scale: 1, opacity: 1 }}
                      transition={{ delay: 0.1 + i * 0.08, type: "spring", stiffness: 380, damping: 22 }}
                      className={cn(
                        "relative z-10 grid h-8 w-8 place-items-center rounded-full text-[12px] font-semibold",
                        current ? "bg-ember text-white shadow-(--shadow-ember)" : done ? "bg-ink text-surface" : "bg-surface-3 text-ink-3",
                      )}
                      aria-current={current ? "step" : undefined}
                    >
                      {done && !current ? <Check className="h-4 w-4" /> : i + 1}
                    </motion.span>
                    <span className={cn("mt-2 text-[12px]", current ? "font-medium text-ink" : "text-ink-3")}>{stageLabel[s]}</span>
                  </li>
                );
              })}
            </ol>
            {(app.stage === "rejected" || app.stage === "withdrawn") && (
              <p className="mt-6 rounded-2xl bg-surface-2 px-4 py-3 text-[13.5px] text-ink-2">
                {app.stage === "rejected"
                  ? "The team decided not to move forward this time. It's not a verdict on you — keep going, the right role is out there."
                  : "You withdrew this application. You can apply again while the job is open."}
              </p>
            )}

            <h2 className="mt-10 text-[17px] font-medium tracking-[-0.02em]">Timeline</h2>
            <ul className="mt-4 space-y-0">
              {[...app.events].reverse().map((e, i) => (
                <li key={e.id} className="relative flex gap-4 pb-5 last:pb-0">
                  {i < app.events.length - 1 && <span className="absolute left-[7px] top-4 h-full w-px bg-line-strong" />}
                  <span className={cn("relative mt-1 h-3.5 w-3.5 shrink-0 rounded-full border-2", i === 0 ? "border-ember bg-ember-100" : "border-line-strong bg-surface")} />
                  <div>
                    <p className="text-[14px] font-medium">{stageLabel[e.to_stage]}</p>
                    <p className="text-[12.5px] text-ink-3">{shortDate(e.created_at)} · {timeAgo(e.created_at)}</p>
                  </div>
                </li>
              ))}
            </ul>
            {app.resume && (
              <p className="mt-10 flex items-center gap-2 rounded-2xl bg-surface-2 px-4 py-3 text-[13.5px] text-ink-2">
                <FileText className="h-4 w-4 shrink-0 text-ink-3" />
                <span className="min-w-0 flex-1 truncate">
                  CV sent: <span className="font-medium text-ink">{app.resume.label}</span>
                  {!app.resume.id && " (since deleted)"}
                </span>
              </p>
            )}
            {app.cover_letter && (
              <>
                <h2 className="mt-10 text-[17px] font-medium tracking-[-0.02em]">Your note</h2>
                <p className="mt-3 whitespace-pre-line rounded-2xl bg-surface-2 p-4 text-[14px] leading-relaxed text-ink-2">{app.cover_letter}</p>
              </>
            )}
          </div>
        </Card>
        <div className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          <Card className="space-y-3 p-5">
            <p className="text-[13px] text-ink-3">Status</p>
            <Badge tone={stageTone[app.stage]} dot className="h-7 text-[13px]">{stageLabel[app.stage]}</Badge>
            <p className="text-[12.5px] text-ink-3">Updated {timeAgo(app.stage_changed_at)}</p>
            {app.conversation_id && (
              <ButtonLink href={`/app/messages?c=${app.conversation_id}`} className="w-full" icon={<MessageSquare className="h-4 w-4" />}>
                Message the team
              </ButtonLink>
            )}
            <ButtonLink href={`/app/jobs/${app.job.id}`} variant="secondary" className="w-full">View job</ButtonLink>
            {canWithdraw && (
              <Button variant="ghost" className="w-full text-danger" icon={<Undo2 className="h-4 w-4" />} onClick={() => setConfirm(true)}>
                Withdraw application
              </Button>
            )}
          </Card>
        </div>
      </div>
      <Dialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title="Withdraw this application?"
        description="The employer will be told you've withdrawn. You can re-apply while the job is open."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirm(false)}>Keep it</Button>
            <Button variant="primary" loading={busy} onClick={() => void withdraw()}>Withdraw</Button>
          </>
        }
      >
        <p className="text-[14px] text-ink-2">{app.job.title} · {app.job.organization.name}</p>
      </Dialog>
    </div>
  );
}

export function SavedJobs() {
  const res = useApi(() => marketApi.savedJobs(), []);
  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader eyebrow="Saved" title="Your" accent="shortlist." description="Jobs you've bookmarked. Unsave one and it leaves this list." />
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {res.loading && !res.data ? (
        <ListSkeleton />
      ) : !res.data?.length ? (
        <EmptyState icon={<Bookmark className="h-5 w-5" />} title="No saved jobs yet" body="Tap the bookmark on any job to keep it here." action={<ButtonLink href="/app/jobs">Browse jobs</ButtonLink>} />
      ) : (
        <ul className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
          {res.data.map((job, i) => (
            <JobCard
              key={job.id}
              job={job}
              index={i}
              onSavedChange={(saved) => !saved && res.setData((d) => d?.filter((j) => j.id !== job.id) ?? null)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
