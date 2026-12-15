"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, ArrowUp, Ban, ListTree, RotateCcw, Route, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { CitedText, ModeBadge, SourceCard, UsageMeter } from "@/components/ai/shared";
import { DiscoveryView, NarratorView, TriageView } from "@/components/ai/views";
import { canHire, useWorkspace } from "@/components/hiring/workspace-context";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, EASE, PageHeader } from "@/components/ui/kit";
import { type AdvisorOutput, aiApi, type AskOutput, type DiscoveryOutput, type NarratorOutput, type Run, type TriageOutput } from "@/lib/ai";
import { useUser } from "@/lib/auth-context";
import { errorMessage, useApi } from "@/lib/use-api";

interface Exchange {
  id: string;
  request: string;
  run?: Run<AskOutput>;
  error?: string;
}

export function AskNuvra() {
  const user = useUser();
  const ws = useWorkspace();
  const staff = !!user && ["moderator", "admin"].includes(user.platform_role);
  const hiring = !!ws && canHire(ws.role);
  const [items, setItems] = useState<Exchange[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const usage = useApi(() => aiApi.usage(), []);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const starters = useMemo(() => {
    const s: string[] = [];
    if (user?.account_type !== "employer") s.push("Find remote React jobs", "Freelance projects for a Python developer", "Help me prepare for an interview");
    s.push("How do I report a suspicious job?");
    if (hiring) s.push("How is our hiring going this month?");
    if (staff) s.push("What should moderators look at first?", "Give me a platform overview");
    return s.slice(0, 6);
  }, [user?.account_type, hiring, staff]);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [items.length, busy]);

  const ask = async (raw: string) => {
    const q = raw.trim();
    if (q.length < 3 || busy) return;
    const id = crypto.randomUUID();
    setItems((cur) => [...cur, { id, request: q }]);
    setText("");
    setBusy(true);
    try {
      const run = await aiApi.askNuvra({ request: q, organization_id: hiring ? ws!.id : null });
      setItems((cur) => cur.map((x) => (x.id === id ? { ...x, run } : x)));
    } catch (err) {
      setItems((cur) => cur.map((x) => (x.id === id ? { ...x, error: errorMessage(err) } : x)));
    } finally {
      setBusy(false);
      void usage.reload();
      input.current?.focus();
    }
  };

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow="Ask Nuvra AI"
        title="One question,"
        accent="the right specialist."
        description="Say what you need in plain words. Nuvra works out which assistant can help — search, coaching, insights — and only routes to the ones your account is allowed to use."
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        <Card className="grain relative flex h-[calc(100dvh-12rem)] min-h-[520px] flex-col overflow-hidden lg:h-[calc(100dvh-14rem)]">
          <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-peach/30 blur-3xl" />
          <div className="relative flex-1 space-y-6 overflow-y-auto p-4 sm:p-6" aria-live="polite" data-lenis-prevent>
            {items.length === 0 && (
              <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, ease: EASE }} className="mx-auto max-w-lg py-6 text-center">
                <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-ink text-surface shadow-(--shadow-ink)"><Sparkles className="h-6 w-6" /></span>
                <p className="mt-5 text-[17px] font-medium">What can I help with?</p>
                <p className="mt-1 text-[13.5px] text-ink-2">Try one of these, or ask your own.</p>
                <div className="mt-5 flex flex-wrap justify-center gap-2">
                  {starters.map((s, i) => (
                    <motion.button key={s} type="button" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 + 0.05 * i, duration: 0.5, ease: EASE }} onClick={() => void ask(s)} className="rounded-full border border-line bg-surface px-3.5 py-2 text-[13px] text-ink-2 transition-[border-color,color,box-shadow] duration-300 hover:border-line-strong hover:text-ink hover:shadow-(--shadow-soft)">
                      {s}
                    </motion.button>
                  ))}
                </div>
              </motion.div>
            )}
            <AnimatePresence initial={false}>
              {items.map((x) => <ExchangeView key={x.id} item={x} />)}
            </AnimatePresence>
            {busy && (
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-2 text-[13px] text-ink-3" role="status">
                <motion.span className="h-2 w-2 rounded-full bg-ember" animate={{ scale: [1, 1.6, 1], opacity: [1, 0.4, 1] }} transition={{ duration: 1.2, repeat: Infinity }} />
                Finding the right assistant…
              </motion.div>
            )}
            <div ref={end} />
          </div>
          <form
            className="relative border-t border-line bg-surface/80 p-3 backdrop-blur sm:p-4"
            onSubmit={(e) => {
              e.preventDefault();
              void ask(text);
            }}
          >
            <div className="flex items-end gap-2">
              <label htmlFor="ask-q" className="sr-only">Your request</label>
              <textarea
                id="ask-q"
                ref={input}
                rows={1}
                value={text}
                maxLength={500}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void ask(text);
                  }
                }}
                placeholder="Ask for jobs, practice, insights…"
                className="max-h-40 min-h-12 flex-1 resize-none rounded-2xl border border-line bg-surface-2 px-4 py-3 text-[15px] outline-none transition-[border-color,box-shadow] duration-300 placeholder:text-ink-4 focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]"
                data-lenis-prevent
              />
              <Button type="submit" variant="ember" className="h-12 w-12 shrink-0 px-0" disabled={busy || text.trim().length < 3} aria-label="Send">
                <ArrowUp className="h-5 w-5" />
              </Button>
            </div>
            <div className="mt-2 flex items-center justify-between text-[11.5px] text-ink-4">
              <span>Enter to send · each request is answered on its own</span>
              {items.length > 0 && (
                <button type="button" onClick={() => setItems([])} className="inline-flex items-center gap-1 hover:text-ink">
                  <RotateCcw className="h-3 w-3" /> Clear
                </button>
              )}
            </div>
          </form>
        </Card>
        <aside className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          {usage.data && <Card className="p-5"><UsageMeter usage={usage.data} /></Card>}
          <Card className="p-5">
            <p className="flex items-center gap-2 text-[15px] font-medium"><ShieldCheck className="h-4 w-4 text-ember" /> How routing works</p>
            <ul className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-ink-2">
              <li>Your request is matched to one specialist. Each one keeps its own rules and checks.</li>
              <li>Hiring insights need a hiring role in your workspace; moderation tools need staff access. Requests outside your access are declined.</li>
              <li>Nothing is sent or changed from here. Actions that change data happen on their own pages, with your approval.</li>
              <li>Each specialist run appears in your AI activity, linked to this request.</li>
            </ul>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function ExchangeView({ item }: { item: Exchange }) {
  const out = item.run?.output;
  return (
    <motion.div layout initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.6, ease: EASE }} className="space-y-3">
      <div className="flex justify-end">
        <p className="max-w-[85%] rounded-[22px] rounded-br-md bg-ink px-4 py-2.5 text-[14.5px] leading-relaxed text-surface shadow-(--shadow-ink)">{item.request}</p>
      </div>
      {item.error && <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-3 text-[13.5px] text-danger">{item.error}</p>}
      {item.run?.status === "failed" && <p role="alert" className="rounded-2xl bg-warning-soft px-4 py-3 text-[13.5px] text-warning">{item.run.error_message ?? "This request couldn't be handled right now."} Please try again.</p>}
      {out && item.run && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-[12px] text-ink-3">
            {out.refused ? <Ban className="h-3.5 w-3.5" /> : <Route className="h-3.5 w-3.5" />}
            <span>{out.refused ? "Not available for your account" : out.handoff && !out.child_workflow ? "Best done on its own page" : out.intent_label ? `Routed to ${out.intent_label}` : "Couldn't tell what you need"}</span>
            {out.route_source === "llm" && <ModeBadge mode="llm" />}
            <Link href={`/app/ai/runs/${item.run.id}`} className="ml-auto inline-flex items-center gap-1 hover:text-ink"><ListTree className="h-3.5 w-3.5" /> Trace</Link>
          </div>
          {out.message && <p className="max-w-[min(100%,46rem)] rounded-[22px] rounded-bl-md border border-line bg-surface px-4 py-3 text-[14px] leading-relaxed shadow-(--shadow-soft)">{out.message}</p>}
          {out.handoff && <ButtonLink href={out.handoff.href} variant="secondary" iconRight={<ArrowRight className="h-4 w-4" />}>{out.handoff.label}</ButtonLink>}
          <ChildView out={out} />
        </div>
      )}
    </motion.div>
  );
}

function ChildView({ out }: { out: AskOutput }) {
  if (!out.child_output) {
    return out.child_status === "failed" ? <p className="text-[13px] text-warning">The specialist couldn&apos;t finish. Please try again.</p> : null;
  }
  switch (out.child_workflow) {
    case "career_assistant":
      return <AdvisorAnswer out={out.child_output as AdvisorOutput} />;
    case "job_discovery":
      return <DiscoveryView out={out.child_output as DiscoveryOutput} />;
    case "analytics_narrator":
      return <NarratorView out={out.child_output as NarratorOutput} />;
    case "safety_triage":
      return <TriageView out={out.child_output as TriageOutput} />;
    default:
      return null;
  }
}

function AdvisorAnswer({ out }: { out: AdvisorOutput }) {
  const [focus, setFocus] = useState<string | null>(null);
  return (
    <div className="max-w-[min(100%,46rem)] space-y-3">
      <div className="rounded-[22px] rounded-bl-md border border-line bg-surface px-4 py-3.5 shadow-(--shadow-soft)">
        <CitedText text={out.answer ?? ""} prefix="S" onCite={setFocus} className="text-[14.5px] leading-[1.7]" />
        <div className="mt-3 flex items-center gap-2 border-t border-line pt-3">
          {out.mode === "extractive" ? <span className="text-[11.5px] text-ink-3">Quoted from the sources</span> : <ModeBadge mode="llm" />}
          <Link href="/app/coach" className="ml-auto text-[12px] font-medium text-ember-600 hover:underline">Continue in the career coach →</Link>
        </div>
      </div>
      {out.insufficient_evidence && <p className="text-[12.5px] text-ink-3">The sources don&apos;t fully cover this, so the answer stays cautious.</p>}
      {out.citations.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2">
          {out.citations.map((p, i) => <SourceCard key={p.chunk_id} passage={p} index={i} highlighted={focus === p.id} />)}
        </div>
      )}
    </div>
  );
}
