"use client";

import { AnimatePresence, motion } from "motion/react";
import { CircleCheck, CircleHelp, Eye, ListChecks, ListTree, PenLine, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckPanel } from "@/components/ai/copilot";
import { ModeBadge } from "@/components/ai/shared";
import { Button } from "@/components/ui/button";
import { Checkbox, TextField } from "@/components/ui/field";
import { Dialog, EASE, Segmented, TextArea, toast } from "@/components/ui/kit";
import { aiApi, type ProposalOutput, type Run, type Tone } from "@/lib/ai";
import type { Project } from "@/lib/types";
import { errorMessage } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const TONES: { value: Tone; label: string }[] = [
  { value: "professional", label: "Professional" },
  { value: "warm", label: "Warm" },
  { value: "concise", label: "Concise" },
];
const CHECK_STYLE: Record<ProposalOutput["checklist"][number]["status"], { label: string; cls: string; icon: React.ReactNode }> = {
  from_listing: { label: "From the listing", cls: "text-success", icon: <CircleCheck className="h-3.5 w-3.5" /> },
  to_decide: { label: "You decide", cls: "text-tide", icon: <CircleHelp className="h-3.5 w-3.5" /> },
  watch: { label: "Watch out", cls: "text-warning", icon: <Eye className="h-3.5 w-3.5" /> },
};

type Stage = "setup" | "drafting" | "review" | "done";

export function ProposalAssistantDialog({ project, open, onClose, onSent }: { project: Project; open: boolean; onClose: () => void; onSent: () => void }) {
  const router = useRouter();
  const [tone, setTone] = useState<Tone>("professional");
  const [highlights, setHighlights] = useState("");
  const [stage, setStage] = useState<Stage>("setup");
  const [run, setRun] = useState<Run<ProposalOutput> | null>(null);
  const [letter, setLetter] = useState("");
  const [price, setPrice] = useState("");
  const [days, setDays] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const approval = run?.approvals.find((a) => a.status === "pending");
  const out = run?.output;
  const currency = out?.project?.currency ?? project.currency;
  const hourly = (out?.project?.budget_type ?? project.budget_type) === "hourly";

  const reset = () => {
    setStage("setup");
    setRun(null);
    setLetter("");
    setPrice("");
    setDays("");
    setConsent(false);
    setError(null);
  };
  const close = () => {
    // An unapproved draft simply expires; nothing is sent.
    onClose();
    window.setTimeout(reset, 300);
  };

  const draft = async () => {
    setStage("drafting");
    setError(null);
    try {
      const r = await aiApi.draftProposal({ project_id: project.id, tone, highlights: highlights.trim() || null });
      setRun(r);
      setLetter(r.output?.draft ?? "");
      setPrice(r.output?.suggested?.price ? String(Math.round(Number(r.output.suggested.price))) : "");
      setDays(r.output?.suggested?.timeline_days ? String(r.output.suggested.timeline_days) : "");
      if (r.status === "failed" || !r.output?.draft) {
        setError(r.error_message ?? "The draft couldn't be prepared. Please try again.");
        setStage("setup");
      } else setStage("review");
    } catch (err) {
      setError(errorMessage(err));
      setStage("setup");
    }
  };

  const priceN = Number(price);
  const daysN = Number(days);
  const termsOk = price !== "" && priceN > 0 && Number.isInteger(daysN) && daysN >= 1 && daysN <= 730;

  const decide = async (decision: "approve" | "reject") => {
    if (!run || !approval) return;
    if (decision === "approve") {
      if (!termsOk) return setError("Set a price above zero and a timeline between 1 and 730 days.");
      if (letter.trim().length < 50) return setError("The letter needs at least 50 characters.");
      if (!consent) return setError("Please confirm you're happy to share your profile.");
    }
    setBusy(decision);
    setError(null);
    try {
      const edited = letter.trim() !== (out?.draft ?? "").trim();
      const r = await aiApi.decide<ProposalOutput>(run.id, approval.id, {
        decision,
        payload_sha256: approval.payload_sha256,
        ...(decision === "approve"
          ? { share_profile_consent: true, price: priceN.toFixed(2), timeline_days: daysN, ...(edited ? { cover_letter: letter.trim() } : {}) }
          : {}),
      });
      setRun(r);
      if (decision === "reject") {
        toast("Draft discarded. Nothing was sent.", "info");
        close();
      } else if (r.output?.outcome === "submitted") {
        setStage("done");
        onSent();
      } else {
        setError(r.output?.outcome_message ?? "The proposal couldn't be sent.");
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
        <Button variant="ember" icon={<Sparkles className="h-4 w-4" />} onClick={() => void draft()}>Draft my proposal</Button>
      </>
    ) : stage === "review" ? (
      <>
        <Button variant="secondary" loading={busy === "reject"} disabled={!!busy} onClick={() => void decide("reject")}>Discard</Button>
        <Button variant="ember" loading={busy === "approve"} disabled={!!busy || !approval} onClick={() => void decide("approve")}>Approve &amp; send</Button>
      </>
    ) : stage === "done" ? (
      <>
        <Button variant="secondary" onClick={close}>Close</Button>
        {out?.proposal_id && <Button variant="primary" onClick={() => router.push(`/app/proposals/${out.proposal_id}`)}>View proposal</Button>}
      </>
    ) : undefined;

  return (
    <Dialog open={open} onClose={close} wide title={stage === "done" ? "Proposal sent" : "Proposal assistant"} description={`${project.title} · ${project.organization.name}`} footer={footer}>
      <AnimatePresence mode="wait">
        {stage === "setup" && (
          <motion.div key="setup" initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 12 }} transition={{ duration: 0.4, ease: EASE }} className="space-y-5">
            <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13.5px] leading-relaxed text-ink-2">
              The assistant drafts a proposal from the facts on your profile, checks each claim, and lists the scope questions worth asking. <strong className="font-medium text-ink">You set the price and timeline, and nothing is sent until you approve.</strong>
            </p>
            <div>
              <p className="mb-1.5 text-[13px] font-medium text-ink-2">Tone</p>
              <Segmented label="Proposal tone" value={tone} onChange={setTone} options={TONES} />
            </div>
            <TextArea
              label="Anything to highlight?"
              optional
              rows={3}
              maxLength={600}
              count
              value={highlights}
              onChange={(e) => setHighlights(e.target.value)}
              hint="Treated as your own words and checked like everything else."
              placeholder="e.g. I've shipped two Stripe integrations for small shops."
            />
            {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
          </motion.div>
        )}
        {stage === "drafting" && (
          <motion.div key="drafting" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="grid place-items-center py-14 text-center" role="status">
            <motion.span className="grid h-14 w-14 place-items-center rounded-2xl bg-ink text-surface shadow-(--shadow-ink)" animate={{ rotate: [0, 6, -6, 0] }} transition={{ duration: 2.4, repeat: Infinity }}>
              <PenLine className="h-6 w-6" />
            </motion.span>
            <p className="mt-5 text-[15px] font-medium">Reading the brief…</p>
            <p className="mt-1 text-[13px] text-ink-3">Matching your skills, drafting, then checking every claim.</p>
          </motion.div>
        )}
        {stage === "review" && run && out && (
          <motion.div key="review" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -12 }} transition={{ duration: 0.4, ease: EASE }} className="grid gap-5 md:grid-cols-[minmax(0,1fr)_250px]">
            <div className="min-w-0 space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                {out.draft_source === "template" ? <span className="text-[12px] text-ink-3">Written from a template — the AI model wasn&apos;t available.</span> : <ModeBadge mode="llm" />}
                <Link href={`/app/ai/runs/${run.id}`} target="_blank" className="ml-auto inline-flex items-center gap-1 text-[12px] text-ink-3 hover:text-ink">
                  <ListTree className="h-3.5 w-3.5" /> How it was made
                </Link>
              </div>
              <TextArea label="Your proposal" rows={11} maxLength={6000} count value={letter} onChange={(e) => setLetter(e.target.value)} hint="Edit freely. What you approve is exactly what's sent." />
              <div className="grid gap-3 sm:grid-cols-2">
                <TextField
                  label={hourly ? `Hourly rate (${currency})` : `Fixed price (${currency})`}
                  inputMode="decimal"
                  value={price}
                  onChange={(e) => setPrice(e.target.value.replace(/[^\d.]/g, ""))}
                  hint={out.suggested?.basis}
                />
                <TextField label="Timeline (days)" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, "").slice(0, 3))} hint="Your estimate, 1–730 days." />
              </div>
              <Checkbox checked={consent} onChange={(e) => setConsent(e.target.checked)} label={<>Share my profile (headline, skills, experience and education) with {project.organization.name} for this proposal.</>} />
              {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
              {out.scope_questions.length > 0 && (
                <div className="rounded-[20px] border border-line p-4">
                  <p className="flex items-center gap-2 text-[13px] font-medium"><CircleHelp className="h-4 w-4 text-ember" /> Questions worth asking the client</p>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] leading-snug text-ink-2">{out.scope_questions.map((q) => <li key={q}>{q}</li>)}</ul>
                </div>
              )}
            </div>
            <div className="space-y-3">
              <CheckPanel check={out.check} fit={out.match} />
              {out.checklist.length > 0 && (
                <div className="rounded-[20px] border border-line p-3.5">
                  <p className="flex items-center gap-1.5 text-[12.5px] font-medium text-ink-2"><ListChecks className="h-3.5 w-3.5" /> Before you send</p>
                  <ul className="mt-2 space-y-2">
                    {out.checklist.map((c) => (
                      <li key={c.label} className="text-[12px] leading-snug">
                        <span className={cn("flex items-center gap-1 font-medium", CHECK_STYLE[c.status].cls)}>{CHECK_STYLE[c.status].icon} {c.label}</span>
                        <span className="block pl-[18px] text-ink-3">{c.detail}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </motion.div>
        )}
        {stage === "done" && (
          <motion.div key="done" initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.5, ease: EASE }} className="grid place-items-center py-10 text-center">
            <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 300, damping: 18, delay: 0.1 }} className="grid h-14 w-14 place-items-center rounded-full bg-success-soft text-success">
              <CircleCheck className="h-7 w-7" />
            </motion.span>
            <p className="mt-5 text-[16px] font-medium">Sent to {project.organization.name}</p>
            <p className="mt-1 max-w-sm text-[13.5px] text-ink-2">You approved it, so it went out exactly as you saw it — letter, price and timeline.</p>
          </motion.div>
        )}
      </AnimatePresence>
    </Dialog>
  );
}
