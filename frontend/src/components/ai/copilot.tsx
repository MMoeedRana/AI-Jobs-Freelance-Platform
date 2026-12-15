"use client";

import { AnimatePresence, motion } from "motion/react";
import { CircleCheck, ListTree, PenLine, ShieldCheck, Sparkles, TriangleAlert, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ResumePicker, useReadyResumes } from "@/components/market/resume";
import { ModeBadge } from "@/components/ai/shared";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/field";
import { Dialog, EASE, Segmented, TextArea, toast } from "@/components/ui/kit";
import { aiApi, type CopilotOutput, type DraftCheck, type Run, type Tone } from "@/lib/ai";
import type { Job } from "@/lib/types";
import { errorMessage } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const TONES: { value: Tone; label: string }[] = [
  { value: "professional", label: "Professional" },
  { value: "warm", label: "Warm" },
  { value: "concise", label: "Concise" },
];

type Stage = "setup" | "drafting" | "review" | "done";

export function CopilotDialog({ job, open, onClose, onApplied }: { job: Job; open: boolean; onClose: () => void; onApplied: () => void }) {
  const router = useRouter();
  const resumes = useReadyResumes();
  const [choice, setChoice] = useState<string | null | undefined>(undefined);
  const resumeId = choice === undefined ? resumes.primaryId : choice;
  const [tone, setTone] = useState<Tone>("professional");
  const [highlights, setHighlights] = useState("");
  const [stage, setStage] = useState<Stage>("setup");
  const [run, setRun] = useState<Run<CopilotOutput> | null>(null);
  const [letter, setLetter] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const approval = run?.approvals.find((a) => a.status === "pending");
  const out = run?.output;

  const reset = () => {
    setStage("setup");
    setRun(null);
    setLetter("");
    setConsent(false);
    setError(null);
  };
  const close = () => {
    // A draft left open simply expires (approvals last 30 minutes); nothing is sent.
    onClose();
    window.setTimeout(reset, 300);
  };

  const draft = async () => {
    setStage("drafting");
    setError(null);
    try {
      const r = await aiApi.draftApplication({ job_id: job.id, resume_document_id: resumeId, tone, highlights: highlights.trim() || null });
      setRun(r);
      setLetter(r.output?.draft ?? "");
      if (r.status === "failed") {
        setError(r.error_message ?? "The draft couldn't be prepared. Please try again.");
        setStage("setup");
      } else setStage("review");
    } catch (err) {
      setError(errorMessage(err));
      setStage("setup");
    }
  };

  const decide = async (decision: "approve" | "reject") => {
    if (!run || !approval) return;
    if (decision === "approve" && !consent) {
      setError("Please confirm you're happy to share your profile.");
      return;
    }
    setBusy(decision);
    setError(null);
    try {
      const edited = letter.trim() !== (out?.draft ?? "").trim();
      const r = await aiApi.decide<CopilotOutput>(run.id, approval.id, {
        decision,
        payload_sha256: approval.payload_sha256,
        ...(decision === "approve" ? { share_profile_consent: true, ...(edited ? { cover_letter: letter.trim() } : {}) } : {}),
      });
      setRun(r);
      if (decision === "reject") {
        toast("Draft discarded. Nothing was sent.", "info");
        close();
      } else if (r.output?.outcome === "submitted") {
        setStage("done");
        onApplied();
      } else {
        setError(r.output?.outcome_message ?? "The application couldn't be sent.");
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const footer =
    stage === "setup" ? (
      <>
        <Button variant="secondary" onClick={close}>Cancel</Button>
        <Button variant="ember" icon={<Sparkles className="h-4 w-4" />} onClick={() => void draft()}>Draft my letter</Button>
      </>
    ) : stage === "review" ? (
      <>
        <Button variant="secondary" loading={busy === "reject"} disabled={!!busy} onClick={() => void decide("reject")}>Discard</Button>
        <Button variant="ember" loading={busy === "approve"} disabled={!!busy || letter.trim().length < 20} onClick={() => void decide("approve")}>Approve &amp; send</Button>
      </>
    ) : stage === "done" ? (
      <>
        <Button variant="secondary" onClick={close}>Close</Button>
        {run?.output?.application_id && (
          <Button variant="primary" onClick={() => router.push(`/app/applications/${run.output!.application_id}`)}>Track application</Button>
        )}
      </>
    ) : undefined;

  return (
    <Dialog
      open={open}
      onClose={close}
      wide
      title={stage === "done" ? "Application sent" : "Application copilot"}
      description={`${job.title} · ${job.organization.name}`}
      footer={footer}
    >
      <AnimatePresence mode="wait">
        {stage === "setup" && (
          <motion.div key="setup" initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 12 }} transition={{ duration: 0.4, ease: EASE }} className="space-y-5">
            <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13.5px] leading-relaxed text-ink-2">
              The copilot drafts a cover letter from the facts on your profile and checks every claim against them. <strong className="font-medium text-ink">Nothing is sent until you read it and approve.</strong>
            </p>
            <div>
              <p className="mb-1.5 text-[13px] font-medium text-ink-2">Tone</p>
              <Segmented label="Letter tone" value={tone} onChange={setTone} options={TONES} />
            </div>
            <ResumePicker resumes={resumes} value={resumeId} onChange={setChoice} />
            <TextArea
              label="Anything to highlight?"
              optional
              rows={3}
              maxLength={600}
              count
              value={highlights}
              onChange={(e) => setHighlights(e.target.value)}
              hint="Treated as your own words and checked like everything else."
              placeholder="e.g. I rebuilt our checkout in React and cut drop-off noticeably."
            />
            {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
          </motion.div>
        )}
        {stage === "drafting" && (
          <motion.div key="drafting" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="grid place-items-center py-14 text-center" role="status">
            <motion.span className="grid h-14 w-14 place-items-center rounded-2xl bg-ink text-surface shadow-(--shadow-ink)" animate={{ rotate: [0, 6, -6, 0] }} transition={{ duration: 2.4, repeat: Infinity }}>
              <PenLine className="h-6 w-6" />
            </motion.span>
            <p className="mt-5 text-[15px] font-medium">Drafting from your profile…</p>
            <p className="mt-1 text-[13px] text-ink-3">Reading the job, gathering your facts, then checking each claim.</p>
          </motion.div>
        )}
        {stage === "review" && run && out && (
          <motion.div key="review" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -12 }} transition={{ duration: 0.4, ease: EASE }} className="grid gap-5 md:grid-cols-[minmax(0,1fr)_240px]">
            <div className="min-w-0 space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                {out.draft_source === "template" ? <span className="text-[12px] text-ink-3">Written from a template — the AI model wasn&apos;t available.</span> : <ModeBadge mode="llm" />}
                <Link href={`/app/ai/runs/${run.id}`} target="_blank" className="ml-auto inline-flex items-center gap-1 text-[12px] text-ink-3 hover:text-ink">
                  <ListTree className="h-3.5 w-3.5" /> How it was made
                </Link>
              </div>
              <TextArea label="Your cover letter" rows={12} maxLength={5000} count value={letter} onChange={(e) => setLetter(e.target.value)} hint="Edit freely. What you approve is exactly what's sent." />
              <Checkbox
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                label={<>Share my profile (headline, skills, experience and education){resumeId ? " and the selected CV" : ""} with {job.organization.name} for this application.</>}
              />
              {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
            </div>
            <CheckPanel check={out.check} fit={out.fit} />
          </motion.div>
        )}
        {stage === "done" && (
          <motion.div key="done" initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.5, ease: EASE }} className="grid place-items-center py-10 text-center">
            <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 300, damping: 18, delay: 0.1 }} className="grid h-14 w-14 place-items-center rounded-full bg-success-soft text-success">
              <CircleCheck className="h-7 w-7" />
            </motion.span>
            <p className="mt-5 text-[16px] font-medium">Sent to {job.organization.name}</p>
            <p className="mt-1 max-w-sm text-[13.5px] text-ink-2">You approved it, so it went out exactly as you saw it. You&apos;ll get a notification when the stage changes.</p>
          </motion.div>
        )}
      </AnimatePresence>
    </Dialog>
  );
}

export function CheckPanel({ check, fit, owner = "your profile" }: { check: DraftCheck; fit: { band_label?: string; matched: string[]; missing: string[] } | null; owner?: string }) {
  const rows: { label: string; items: string[]; tone: "danger" | "warning" }[] = [
    { label: "Claims without a matching fact", items: check.unsupported_claims, tone: "danger" },
    { label: "Skills not on your profile", items: check.unverified_skills, tone: "warning" },
    { label: "Numbers not in your facts", items: check.unverified_numbers, tone: "warning" },
  ];
  const issues = rows.reduce((n, r) => n + r.items.length, 0);
  return (
    <aside className="space-y-3">
      <div className={cn("rounded-[20px] px-4 py-3", issues ? "bg-warning-soft" : "bg-success-soft")}>
        <p className={cn("flex items-center gap-2 text-[14px] font-medium", issues ? "text-warning" : "text-success")}>
          {issues ? <TriangleAlert className="h-4 w-4" /> : <ShieldCheck className="h-4 w-4" />}
          {issues ? `${issues} thing${issues === 1 ? "" : "s"} to check` : `Every claim matches ${owner}`}
        </p>
        <p className="mt-1 text-[12px] text-ink-2">Checked against the facts on your profile, not the model&apos;s memory.</p>
      </div>
      {rows.map(
        (r) =>
          r.items.length > 0 && (
            <div key={r.label} className="rounded-[20px] border border-line p-3.5">
              <p className={cn("text-[12.5px] font-medium", r.tone === "danger" ? "text-danger" : "text-warning")}>{r.label}</p>
              <ul className="mt-1.5 space-y-1 text-[12.5px] leading-snug text-ink-2">
                {r.items.slice(0, 6).map((x) => (
                  <li key={x} className="flex gap-1.5"><X className="mt-0.5 h-3 w-3 shrink-0 text-ink-4" /> {x}</li>
                ))}
              </ul>
            </div>
          ),
      )}
      {fit && (
        <div className="rounded-[20px] border border-line p-3.5">
          <p className="text-[12.5px] font-medium text-ink-2">Skill fit{fit.band_label ? ` · ${fit.band_label}` : ""}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {fit.matched.map((s) => <span key={s} className="rounded-full bg-success-soft px-2 py-0.5 text-[11.5px] text-success">{s}</span>)}
            {fit.missing.map((s) => <span key={s} className="rounded-full border border-dashed border-line-strong px-2 py-0.5 text-[11.5px] text-ink-3">{s}</span>)}
          </div>
          {check.uncovered_requirements.length > 0 && <p className="mt-2 text-[11.5px] text-ink-3">Not on your profile: {check.uncovered_requirements.join(", ")}. Mention them only if true.</p>}
        </div>
      )}
    </aside>
  );
}
