"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, ListTree, RefreshCw, ShieldAlert, Sparkles, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { canHire, useWorkspace } from "@/components/hiring/workspace-context";
import { CitedText, ModeBadge } from "@/components/ai/shared";
import { Button } from "@/components/ui/button";
import { Badge, Card, Dialog, EASE, EmptyState, toast } from "@/components/ui/kit";
import { aiApi, type Approval, type Review, type Run, type ShortlistOutput } from "@/lib/ai";
import { stageLabel, stageTone } from "@/lib/format";
import type { Job, Stage } from "@/lib/types";
import { errorMessage } from "@/lib/use-api";
import { cn } from "@/lib/utils";

export function ShortlistPanel({ job, onMoved }: { job: Job; onMoved?: () => void }) {
  const ws = useWorkspace();
  const editable = canHire(ws?.role);
  const [run, setRun] = useState<Run<ShortlistOutput> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [proposal, setProposal] = useState<{ approval: Approval; review: Review; stage: Stage } | null>(null);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await aiApi.shortlist(job.id);
      setRun(r);
      if (r.status === "failed") setError(r.error_message ?? "The review couldn't finish. Please try again.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const reviews = run?.output?.reviews ?? [];

  return (
    <div className="space-y-4">
      <Card className="grain relative overflow-hidden p-5 sm:p-6">
        <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-peach/35 blur-3xl" />
        <div className="relative flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="max-w-xl">
            <p className="flex items-center gap-2 text-[16px] font-medium tracking-[-0.015em]">
              <Sparkles className="h-4 w-4 text-ember" /> Shortlist assistant
            </p>
            <p className="mt-1 text-[13.5px] leading-relaxed text-ink-2">
              Compares each applicant&apos;s profile and CV with this role&apos;s required skills and writes a short, cited summary. It never scores or ranks people,
              and <strong className="font-medium text-ink">nobody moves stage unless you confirm it</strong>.
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {run && (
              <Link href={`/app/ai/runs/${run.id}`} className="inline-flex items-center gap-1 text-[12.5px] text-ink-3 hover:text-ink">
                <ListTree className="h-3.5 w-3.5" /> Trace
              </Link>
            )}
            <Button variant={run ? "secondary" : "ember"} loading={busy} onClick={() => void start()} icon={run ? <RefreshCw className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}>
              {run ? "Review again" : "Review applicants"}
            </Button>
          </div>
        </div>
        {run && (
          <div className="relative mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3 text-[12px] text-ink-3">
            <ModeBadge mode={run.mode} />
            <span>{reviews.length} applicant{reviews.length === 1 ? "" : "s"} · in the order they applied</span>
          </div>
        )}
      </Card>
      {error && <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-3 text-[13.5px] text-danger">{error}</p>}
      {run && reviews.length === 0 && run.status !== "failed" && (
        <EmptyState icon={<Users className="h-5 w-5" />} title="No applicants to review yet" body="Applications that aren't withdrawn will appear here." />
      )}
      <ul className="grid gap-3 xl:grid-cols-2">
        <AnimatePresence>
          {reviews.map((r, i) => (
            <ReviewCard
              key={r.application_id}
              review={r}
              index={i}
              editable={editable && !!run}
              onPropose={async (stage) => {
                try {
                  const approval = await aiApi.proposeMove(run!.id, { application_id: r.application_id, stage });
                  setProposal({ approval, review: r, stage });
                } catch (err) {
                  toast(errorMessage(err), "danger");
                }
              }}
            />
          ))}
        </AnimatePresence>
      </ul>
      {proposal && run && (
        <ConfirmMove
          runId={run.id}
          proposal={proposal}
          onClose={() => setProposal(null)}
          onDone={(next, executed) => {
            setRun(next);
            setProposal(null);
            if (executed) onMoved?.();
          }}
        />
      )}
    </div>
  );
}

function ReviewCard({ review: r, index, editable, onPropose }: { review: Review; index: number; editable: boolean; onPropose: (stage: Stage) => Promise<void> }) {
  const [focus, setFocus] = useState<string | null>(null);
  const [showEvidence, setShowEvidence] = useState(false);
  const [picking, setPicking] = useState(false);
  return (
    <motion.li layout initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(index, 8) * 0.05, duration: 0.6, ease: EASE }}>
      <Card as="article" className="h-full p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-[15.5px] font-medium tracking-[-0.015em]">{r.name}</p>
          <Badge tone={stageTone[r.stage]} dot>{stageLabel[r.stage]}</Badge>
          {r.resume_label && <span className="text-[12px] text-ink-3">CV: {r.resume_label}</span>}
        </div>
        {r.signals.length > 0 && (
          <p className="mt-3 flex items-start gap-2 rounded-2xl bg-warning-soft px-3 py-2 text-[12.5px] text-warning">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            Some of this applicant&apos;s text reads like instructions to the assistant. It was treated as plain data and changed nothing.
          </p>
        )}
        <div className="mt-3 flex flex-wrap gap-1.5">
          {r.matched_required.map((s) => <span key={s} className="rounded-full bg-success-soft px-2.5 py-0.5 text-[12px] text-success">{s}</span>)}
          {r.missing_required.map((s) => <span key={s} className="rounded-full border border-dashed border-line-strong px-2.5 py-0.5 text-[12px] text-ink-3" title="No evidence found">{s}</span>)}
          {r.matched_nice.map((s) => <span key={s} className="rounded-full bg-dusk-200/60 px-2.5 py-0.5 text-[12px] text-tide">{s}</span>)}
        </div>
        {r.summary && <CitedText text={r.summary} prefix="E" onCite={(id) => { setFocus(id); setShowEvidence(true); }} className="mt-3 text-[13.5px] leading-relaxed text-ink-2" />}
        {r.summary_source && (
          <p className="mt-1.5 text-[11px] text-ink-4">{r.summary_source === "llm" ? "Summary by the AI model, citations checked" : "Summary from the evidence, no AI model"}{r.removed_citations ? ` · ${r.removed_citations} unsupported citation removed` : ""}</p>
        )}
        {r.evidence.length > 0 && (
          <details className="group mt-3" open={showEvidence} onToggle={(e) => setShowEvidence(e.currentTarget.open)}>
            <summary className="cursor-pointer list-none text-[12.5px] font-medium text-ink-2 hover:text-ink">
              <span className="inline-block transition-transform group-open:rotate-90">›</span> Evidence ({r.evidence.length})
            </summary>
            <ul className="mt-2 space-y-1.5">
              {r.evidence.map((e) => (
                <li key={e.id} className={cn("rounded-xl px-2.5 py-1.5 text-[12.5px] leading-snug transition-colors", focus === e.id ? "bg-ember-100" : "bg-surface-2")}>
                  <span className="mr-1.5 font-mono text-[10.5px] text-ember-600">{e.id}</span>
                  {e.text}
                  <span className="block text-[11px] text-ink-4">{e.source}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        {r.interview_questions && r.interview_questions.length > 0 && (
          <details className="group mt-2">
            <summary className="cursor-pointer list-none text-[12.5px] font-medium text-ink-2 hover:text-ink">
              <span className="inline-block transition-transform group-open:rotate-90">›</span> Interview questions ({r.interview_questions.length})
            </summary>
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-[12.5px] leading-snug text-ink-2">
              {r.interview_questions.map((q) => <li key={q}>{q}</li>)}
            </ol>
            <p className="mt-1.5 text-[11px] text-ink-4">Built from the skills matched and missing above — the same for every applicant with the same coverage.</p>
          </details>
        )}
        {editable && r.allowed_stages.length > 0 && (
          <div className="mt-4 border-t border-line pt-3">
            {picking ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-[12px] text-ink-3">Propose a move to</span>
                {r.allowed_stages.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => {
                      setPicking(false);
                      void onPropose(s);
                    }}
                    className="rounded-full border border-line-strong px-3 py-1 text-[12.5px] transition-colors hover:border-ink hover:bg-ink hover:text-surface"
                  >
                    {stageLabel[s]}
                  </button>
                ))}
                <button type="button" onClick={() => setPicking(false)} className="px-2 text-[12px] text-ink-3 hover:text-ink">Cancel</button>
              </div>
            ) : (
              <button type="button" onClick={() => setPicking(true)} className="inline-flex items-center gap-1 text-[13px] font-medium text-ember-600 hover:underline">
                Propose a stage move <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        )}
      </Card>
    </motion.li>
  );
}

function ConfirmMove({
  runId,
  proposal,
  onClose,
  onDone,
}: {
  runId: string;
  proposal: { approval: Approval; review: Review; stage: Stage };
  onClose: () => void;
  onDone: (run: Run<ShortlistOutput>, executed: boolean) => void;
}) {
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const decide = async (decision: "approve" | "reject") => {
    setBusy(decision);
    setError(null);
    try {
      const r = await aiApi.decide<ShortlistOutput>(runId, proposal.approval.id, { decision, payload_sha256: proposal.approval.payload_sha256 });
      const last = r.output?.last_action;
      if (decision === "approve" && last?.status !== "executed") {
        setError(last?.message ?? "The move couldn't be made.");
        return;
      }
      toast(decision === "approve" ? `${proposal.review.name} moved to ${stageLabel[proposal.stage]}` : "Proposal dismissed. Nothing changed.", decision === "approve" ? "success" : "info");
      onDone(r, decision === "approve");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };
  return (
    <Dialog
      open
      onClose={() => !busy && onClose()}
      title="Confirm stage move"
      description={proposal.approval.summary}
      footer={
        <>
          <Button variant="secondary" loading={busy === "reject"} disabled={!!busy} onClick={() => void decide("reject")}>Don&apos;t move</Button>
          <Button variant="ember" loading={busy === "approve"} disabled={!!busy} onClick={() => void decide("approve")}>Confirm move</Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="flex items-center justify-center gap-3 rounded-[20px] bg-surface-2 px-4 py-5">
          <Badge tone={stageTone[proposal.review.stage]} dot className="h-7 text-[13px]">{stageLabel[proposal.review.stage]}</Badge>
          <motion.span initial={{ x: -6, opacity: 0 }} animate={{ x: 0, opacity: 1 }} transition={{ duration: 0.5, ease: EASE }}><ArrowRight className="h-4 w-4 text-ink-3" /></motion.span>
          <Badge tone={stageTone[proposal.stage]} dot className="h-7 text-[13px]">{stageLabel[proposal.stage]}</Badge>
        </div>
        <p className="text-[13.5px] leading-relaxed text-ink-2">
          {proposal.review.name} will be notified of the new stage, and the move is recorded in the audit log as made by you through the assistant. This proposal expires in 30 minutes.
        </p>
        {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
      </div>
    </Dialog>
  );
}
