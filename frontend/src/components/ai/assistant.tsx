"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowUp, BookOpen, Compass, FileText, LifeBuoy, ListTree, RotateCcw, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { CitedText, ModeBadge, SourceCard, UsageMeter } from "@/components/ai/shared";
import { Button } from "@/components/ui/button";
import { Card, Chip, EASE, PageHeader } from "@/components/ui/kit";
import { type AdvisorOutput, aiApi, NODE_LABEL, type Run, type Source, type Turn } from "@/lib/ai";
import { marketApi } from "@/lib/market";
import { errorMessage, useApi } from "@/lib/use-api";

interface Exchange {
  id: string;
  question: string;
  run?: Run<AdvisorOutput>;
  error?: string;
}

const STARTERS = [
  "How big can my CV file be?",
  "How do suggested jobs work?",
  "How should I answer salary expectation questions?",
  "What are the warning signs of a job scam?",
];

const SOURCES: { value: Source; label: string; icon: typeof BookOpen }[] = [
  { value: "help", label: "Help centre", icon: LifeBuoy },
  { value: "guides", label: "Career guides", icon: BookOpen },
  { value: "mine", label: "My CV", icon: FileText },
];

export function CareerAssistant() {
  const [items, setItems] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [sources, setSources] = useState<Source[]>(["help", "guides"]);
  const [busy, setBusy] = useState(false);
  const usage = useApi(() => aiApi.usage(), []);
  const docs = useApi(() => marketApi.documents(), []);
  const cvEnabled = (docs.data ?? []).some((d) => d.assistant_enabled);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [items.length, busy]);

  const toggle = (s: Source) => setSources((cur) => (cur.includes(s) ? (cur.length > 1 ? cur.filter((x) => x !== s) : cur) : [...cur, s]));

  const ask = async (text: string) => {
    const q = text.trim();
    if (q.length < 3 || busy) return;
    const history: Turn[] = items
      .filter((x) => x.run?.output?.answer)
      .slice(-4)
      .flatMap((x) => [
        { role: "user" as const, content: x.question.slice(0, 2000) },
        { role: "assistant" as const, content: (x.run!.output!.answer ?? "").slice(0, 2000) },
      ]);
    const id = crypto.randomUUID();
    setItems((cur) => [...cur, { id, question: q }]);
    setQuestion("");
    setBusy(true);
    try {
      const run = await aiApi.ask({ question: q, history, sources: sources.filter((s) => s !== "mine" || cvEnabled) });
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
        eyebrow="Career coach"
        title="Answers with"
        accent="sources."
        description="Ask about Nuvra or your job search. Answers come only from the help centre, career guides and — if you switch it on — your own CV, and every claim links to where it came from."
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        <Card className="grain relative flex h-[calc(100dvh-12rem)] min-h-[520px] flex-col overflow-hidden lg:h-[calc(100dvh-14rem)]">
          <div className="pointer-events-none absolute -left-24 -top-24 h-64 w-64 rounded-full bg-dusk-200/50 blur-3xl" />
          <div className="relative flex-1 space-y-6 overflow-y-auto p-4 sm:p-6" aria-live="polite" data-lenis-prevent>
            {items.length === 0 && <Welcome onPick={(q) => void ask(q)} />}
            <AnimatePresence initial={false}>
              {items.map((x) => (
                <ExchangeView key={x.id} item={x} />
              ))}
            </AnimatePresence>
            {busy && <Thinking />}
            <div ref={end} />
          </div>
          <form
            className="relative border-t border-line bg-surface/80 p-3 backdrop-blur sm:p-4"
            onSubmit={(e) => {
              e.preventDefault();
              void ask(question);
            }}
          >
            <div className="mb-2.5 flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[12px] text-ink-3">Search in</span>
              {SOURCES.map((s) => {
                const disabled = s.value === "mine" && !cvEnabled;
                return disabled ? (
                  <Link key={s.value} href="/app/cv" className="inline-flex h-9 items-center gap-1.5 rounded-full border border-dashed border-line-strong px-3.5 text-[13px] text-ink-3 hover:text-ink" title="Switch on a CV for the assistant in the Resume centre">
                    <s.icon className="h-3.5 w-3.5" /> {s.label} · off
                  </Link>
                ) : (
                  <Chip key={s.value} active={sources.includes(s.value)} onClick={() => toggle(s.value)}>
                    <s.icon className="h-3.5 w-3.5" /> {s.label}
                  </Chip>
                );
              })}
            </div>
            <div className="flex items-end gap-2">
              <label htmlFor="coach-q" className="sr-only">Your question</label>
              <textarea
                id="coach-q"
                ref={input}
                rows={1}
                value={question}
                maxLength={800}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void ask(question);
                  }
                }}
                placeholder="Ask a question…"
                className="max-h-40 min-h-12 flex-1 resize-none rounded-2xl border border-line bg-surface-2 px-4 py-3 text-[15px] outline-none transition-[border-color,box-shadow] duration-300 placeholder:text-ink-4 focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]"
                data-lenis-prevent
              />
              <Button type="submit" variant="ember" className="h-12 w-12 shrink-0 px-0" disabled={busy || question.trim().length < 3} aria-label="Send question">
                <ArrowUp className="h-5 w-5" />
              </Button>
            </div>
            <div className="mt-2 flex items-center justify-between text-[11.5px] text-ink-4">
              <span>Enter to send · Shift + Enter for a new line</span>
              {items.length > 0 && (
                <button type="button" onClick={() => setItems([])} className="inline-flex items-center gap-1 hover:text-ink">
                  <RotateCcw className="h-3 w-3" /> New conversation
                </button>
              )}
            </div>
          </form>
        </Card>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          {usage.data && (
            <Card className="p-5">
              <UsageMeter usage={usage.data} />
            </Card>
          )}
          <Card className="p-5">
            <p className="flex items-center gap-2 text-[15px] font-medium">
              <ShieldCheck className="h-4 w-4 text-ember" /> How answers are made
            </p>
            <ul className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-ink-2">
              <li>It searches only the sources you pick, then answers from what it found.</li>
              <li>Every claim cites a source. Citations that don&apos;t match a source are removed.</li>
              <li>If the sources don&apos;t cover your question, it says so instead of guessing.</li>
              <li>It can&apos;t change your account, apply for jobs or contact anyone.</li>
              <li>Account problems, payments and safety issues are handed to a person.</li>
            </ul>
            <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[13px] font-medium">
              <Link href="/app/help" className="text-ember-600 hover:underline">Browse the help centre</Link>
              <Link href="/app/ai/runs" className="text-ember-600 hover:underline">Your AI activity</Link>
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function Welcome({ onPick }: { onPick: (q: string) => void }) {
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, ease: EASE }} className="mx-auto max-w-lg py-8 text-center">
      <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-ink text-surface shadow-(--shadow-ink)">
        <Compass className="h-5 w-5" />
      </span>
      <h2 className="mt-5 text-[20px] font-medium tracking-[-0.02em]">What would you like to know?</h2>
      <p className="mt-1.5 text-[14px] text-ink-2">Try one of these, or ask your own.</p>
      <div className="mt-5 grid gap-2 sm:grid-cols-2">
        {STARTERS.map((q, i) => (
          <motion.button
            key={q}
            type="button"
            onClick={() => onPick(q)}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.15 + i * 0.06, duration: 0.6, ease: EASE }}
            className="rounded-2xl border border-line bg-surface px-4 py-3 text-left text-[13.5px] text-ink-2 transition-[border-color,transform,color] duration-300 hover:-translate-y-0.5 hover:border-ember/40 hover:text-ink"
          >
            {q}
          </motion.button>
        ))}
      </div>
    </motion.div>
  );
}

function Thinking() {
  const steps = ["guard", "plan", "retrieve", "answer", "verify"];
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = window.setInterval(() => setI((n) => Math.min(n + 1, steps.length - 1)), 900);
    return () => window.clearInterval(t);
  }, [steps.length]);
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-3 text-[13px] text-ink-3" role="status">
      <span className="flex gap-1">
        {[0, 1, 2].map((d) => (
          <motion.span key={d} className="h-1.5 w-1.5 rounded-full bg-ember" animate={{ opacity: [0.25, 1, 0.25] }} transition={{ duration: 1.1, repeat: Infinity, delay: d * 0.18 }} />
        ))}
      </span>
      <AnimatePresence mode="wait">
        <motion.span key={steps[i]} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.3 }}>
          {NODE_LABEL[steps[i]!]}…
        </motion.span>
      </AnimatePresence>
    </motion.div>
  );
}

function ExchangeView({ item }: { item: Exchange }) {
  const [focus, setFocus] = useState<string | null>(null);
  const out = item.run?.output;
  const cited = out?.citations ?? [];
  return (
    <motion.div layout initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.6, ease: EASE }} className="space-y-3">
      <div className="flex justify-end">
        <p className="max-w-[85%] rounded-[22px] rounded-br-md bg-ink px-4 py-2.5 text-[14.5px] leading-relaxed text-surface shadow-(--shadow-ink)">{item.question}</p>
      </div>
      {item.error && <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-3 text-[13.5px] text-danger">{item.error}</p>}
      {item.run && item.run.status === "failed" && (
        <p role="alert" className="rounded-2xl bg-warning-soft px-4 py-3 text-[13.5px] text-warning">
          {item.run.error_message ?? "This question couldn't be answered right now."} Please try again.
        </p>
      )}
      {out && (
        <div className="max-w-[min(100%,46rem)] space-y-3">
          <div className="rounded-[22px] rounded-bl-md border border-line bg-surface px-4 py-3.5 shadow-(--shadow-soft)">
            <CitedText text={out.answer ?? ""} prefix="S" onCite={setFocus} className="text-[14.5px] leading-[1.7] text-ink" />
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
              {out.mode === "extractive" ? (
                <span className="text-[11.5px] text-ink-3">Quoted from the sources{item.run?.mode === "fallback" ? " (AI model unavailable)" : ""}</span>
              ) : (
                <ModeBadge mode="llm" />
              )}
              <Link href={`/app/ai/runs/${item.run!.id}`} className="ml-auto inline-flex items-center gap-1 text-[12px] text-ink-3 hover:text-ink">
                <ListTree className="h-3.5 w-3.5" /> How this was answered
              </Link>
            </div>
          </div>
          {out.needs_human && (
            <div className="flex flex-col gap-2 rounded-[20px] bg-dusk-200/50 px-4 py-3 text-[13.5px] text-ink sm:flex-row sm:items-center sm:justify-between">
              <span className="flex items-center gap-2"><LifeBuoy className="h-4 w-4 shrink-0 text-tide" /> This sounds like something a person should look at.</span>
              <Link href="/app/help/reporting-and-moderation" className="font-medium text-ember-600 hover:underline">How to reach the team →</Link>
            </div>
          )}
          {out.insufficient_evidence && !out.needs_human && (
            <p className="text-[12.5px] text-ink-3">The sources don&apos;t fully cover this, so the answer stays cautious.</p>
          )}
          {cited.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-2">
              {cited.map((p, i) => (
                <SourceCard key={p.chunk_id} passage={p} index={i} highlighted={focus === p.id} />
              ))}
            </div>
          )}
        </div>
      )}
    </motion.div>
  );
}
