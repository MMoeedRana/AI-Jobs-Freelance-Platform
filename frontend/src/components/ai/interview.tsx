"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, BookOpen, CheckCircle2, CircleDashed, Flag, ListTree, Mic, RotateCcw, ShieldAlert, Sparkles, Target } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { ModeBadge, UsageMeter } from "@/components/ai/shared";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Badge, Card, EASE, ListSkeleton, PageHeader, Segmented, TextArea } from "@/components/ui/kit";
import { aiApi, type Feedback, type InterviewOutput, type Level, type Question, type Run } from "@/lib/ai";
import type { Tone } from "@/lib/format";
import { marketApi } from "@/lib/market";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const LEVEL: Record<Level, { label: string; tone: Tone }> = {
  needs_work: { label: "Needs work", tone: "warning" },
  developing: { label: "Developing", tone: "dusk" },
  strong: { label: "Strong", tone: "success" },
};
const KIND_LABEL: Record<Question["kind"], string> = { behavioural: "Behavioural", technical: "Technical", role: "About the role" };

type Focus = InterviewOutput["focus"];

export function InterviewCoach({ jobId }: { jobId?: string }) {
  const job = useApi(jobId ? () => marketApi.job(jobId) : null, [jobId]);
  const usage = useApi(() => aiApi.usage(), []);
  const [run, setRun] = useState<Run<InterviewOutput> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setRun(null);
    setError(null);
  };

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow="Interview coach"
        title="Practise until it"
        accent="flows."
        description="Role-specific practice questions, feedback scored against a visible rubric, and a study plan at the end. Everything here is simulated practice — it can't predict a real interview."
        actions={run ? <Button variant="secondary" icon={<RotateCcw className="h-4 w-4" />} onClick={reset}>New session</Button> : undefined}
      />
      <AnimatePresence mode="wait">
        {!run ? (
          <motion.div key="setup" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.5, ease: EASE }} className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
            {jobId && job.loading && !job.data ? <ListSkeleton rows={2} /> : <Setup
              job={job.data ? { id: job.data.id, title: job.data.title, organization: job.data.organization.name } : null}
              onStarted={(r) => {
                setRun(r);
                void usage.reload();
              }}
              error={error}
              setError={setError}
            />}
            <aside className="space-y-4">
              <Card className="p-5">
                <p className="text-[14px] font-medium">How feedback works</p>
                <ul className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-ink-2">
                  <li className="flex gap-2"><Target className="mt-0.5 h-4 w-4 shrink-0 text-ember" /> Scores come from a fixed rubric — structure, your own contribution, results, specifics — so the same answer always gets the same score.</li>
                  <li className="flex gap-2"><Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-ember" /> An AI model may add coaching notes. Notes that mention things you didn&apos;t say are removed.</li>
                  <li className="flex gap-2"><ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-ember" /> Simulated practice only — no employer sees it and it says nothing about your chances.</li>
                </ul>
              </Card>
              {usage.data && (
                <Card className="p-5">
                  <UsageMeter usage={usage.data} />
                </Card>
              )}
            </aside>
          </motion.div>
        ) : (
          <motion.div key="session" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.5, ease: EASE }}>
            <Session run={run} onRun={setRun} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Setup({
  job,
  onStarted,
  error,
  setError,
}: {
  job: { id: string; title: string; organization: string } | null;
  onStarted: (r: Run<InterviewOutput>) => void;
  error: string | null;
  setError: (e: string | null) => void;
}) {
  const [picked, setTarget] = useState<"job" | "role" | null>(null);
  const target = picked ?? (job ? "job" : "role");
  const [role, setRole] = useState("");
  const [skills, setSkills] = useState("");
  const [focus, setFocus] = useState<Focus>("mixed");
  const [count, setCount] = useState<"3" | "5" | "6">("5");
  const [busy, setBusy] = useState(false);
  const useJob = target === "job" && job;

  const start = async () => {
    if (!useJob && role.trim().length < 2) {
      setError("Type the role you're practising for.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await aiApi.startInterview({
        job_id: useJob ? job.id : null,
        role: useJob ? null : role.trim(),
        skills: useJob ? [] : skills.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 8),
        focus,
        count: Number(count),
      });
      if (r.status === "failed") setError(r.error_message ?? "The session couldn't start. Please try again.");
      else onStarted(r);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="grain relative overflow-hidden p-5 sm:p-7">
      <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-peach/30 blur-3xl" />
      <div className="relative space-y-5">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-ink text-surface shadow-(--shadow-ink)"><Mic className="h-5 w-5" /></span>
        {job && (
          <Segmented
            label="Practise for"
            value={target}
            onChange={setTarget}
            options={[
              { value: "job", label: "This job" },
              { value: "role", label: "Another role" },
            ]}
          />
        )}
        {useJob ? (
          <div className="rounded-2xl bg-surface-2 px-4 py-3">
            <p className="text-[12px] text-ink-3">Questions based on the published listing</p>
            <p className="mt-0.5 text-[15px] font-medium">{job.title} · {job.organization}</p>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Role" value={role} maxLength={80} onChange={(e) => setRole(e.target.value)} placeholder="e.g. Frontend developer" />
            <TextField label="Skills to cover (optional)" value={skills} maxLength={200} onChange={(e) => setSkills(e.target.value)} placeholder="React, TypeScript" hint="Comma separated. Leave empty to use your profile." />
          </div>
        )}
        <div className="flex flex-wrap gap-5">
          <div>
            <p className="mb-1.5 text-[13px] font-medium text-ink-2">Focus</p>
            <Segmented label="Question focus" value={focus} onChange={setFocus} options={[{ value: "mixed", label: "Mixed" }, { value: "behavioural", label: "Behavioural" }, { value: "technical", label: "Technical" }]} />
          </div>
          <div>
            <p className="mb-1.5 text-[13px] font-medium text-ink-2">Questions</p>
            <Segmented label="Number of questions" value={count} onChange={setCount} options={[{ value: "3", label: "3" }, { value: "5", label: "5" }, { value: "6", label: "6" }]} />
          </div>
        </div>
        {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
        <Button variant="ember" loading={busy} icon={<Sparkles className="h-4 w-4" />} onClick={() => void start()}>Start practice</Button>
      </div>
    </Card>
  );
}

function Session({ run, onRun }: { run: Run<InterviewOutput>; onRun: (r: Run<InterviewOutput>) => void }) {
  const out = run.output!;
  const latest = useMemo(() => {
    const m = new Map<string, Feedback>();
    for (const f of out.feedback) m.set(f.question_id, f);
    return m;
  }, [out.feedback]);
  const firstOpen = out.questions.find((q) => !latest.has(q.id))?.id ?? out.questions[0]?.id;
  const [active, setActive] = useState<string | undefined>(firstOpen);
  const q = out.questions.find((x) => x.id === active) ?? out.questions[0];
  const done = out.stage === "done";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="dusk"><ShieldAlert className="h-3 w-3" /> Simulated practice</Badge>
        {out.target && <span className="text-[13px] text-ink-2">{out.target.title}{out.target.organization ? ` · ${out.target.organization}` : ""}</span>}
        {out.questions_source === "bank" ? <span className="text-[12px] text-ink-3">Questions from Nuvra&apos;s question bank</span> : <ModeBadge mode={out.questions_source === "llm" ? "llm" : "mixed"} />}
        <Link href={`/app/ai/runs/${run.id}`} className="ml-auto inline-flex items-center gap-1 text-[12px] text-ink-3 hover:text-ink"><ListTree className="h-3.5 w-3.5" /> Trace</Link>
      </div>
      <p className="rounded-2xl bg-surface-2 px-4 py-2.5 text-[12.5px] leading-relaxed text-ink-2">{out.disclaimer}</p>

      {done ? (
        <StudyPlan out={out} latest={latest} />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
          <nav aria-label="Questions" className="flex gap-2 overflow-x-auto scrollbar-none lg:flex-col lg:overflow-visible">
            {out.questions.map((x, i) => {
              const f = latest.get(x.id);
              return (
                <button
                  key={x.id}
                  type="button"
                  onClick={() => setActive(x.id)}
                  aria-current={x.id === q?.id ? "step" : undefined}
                  className={cn(
                    "flex min-w-[200px] items-start gap-3 rounded-[20px] border px-3.5 py-3 text-left transition-[border-color,background-color,box-shadow] duration-300 lg:min-w-0",
                    x.id === q?.id ? "border-ember bg-surface shadow-(--shadow-soft)" : "border-line bg-surface-2/60 hover:border-line-strong",
                  )}
                >
                  <span className={cn("mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full text-[11px] font-medium", f ? "bg-success-soft text-success" : "bg-ink/[0.06] text-ink-3")}>
                    {f ? <CheckCircle2 className="h-3.5 w-3.5" /> : i + 1}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-[11.5px] text-ink-3">{KIND_LABEL[x.kind]}{x.skill ? ` · ${x.skill}` : ""}</span>
                    <span className="line-clamp-2 text-[13px] leading-snug">{x.text}</span>
                    {f && <span className="mt-1 block text-[11.5px] text-ink-3">{LEVEL[f.level].label} · {f.score}/{f.max_score}</span>}
                  </span>
                </button>
              );
            })}
          </nav>
          {q && <QuestionPanel key={q.id} run={run} question={q} feedback={out.feedback.filter((f) => f.question_id === q.id)} onRun={onRun} onNext={() => {
            const idx = out.questions.findIndex((x) => x.id === q.id);
            const next = out.questions.slice(idx + 1).find((x) => !latest.has(x.id)) ?? out.questions.find((x) => !latest.has(x.id));
            if (next) setActive(next.id);
          }} />}
        </div>
      )}
      {!done && <FinishBar run={run} onRun={onRun} answered={latest.size} total={out.questions.length} />}
    </div>
  );
}

function QuestionPanel({ run, question, feedback, onRun, onNext }: { run: Run<InterviewOutput>; question: Question; feedback: Feedback[]; onRun: (r: Run<InterviewOutput>) => void; onNext: () => void }) {
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const last = feedback[feedback.length - 1];
  const out = run.output!;
  const left = out.answers_max - out.answers_used;

  const submit = async () => {
    if (!answer.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const r = await aiApi.answer(run.id, { question_id: question.id, answer: answer.trim() });
      onRun(r);
      setAnswer("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const words = answer.trim() ? answer.trim().split(/\s+/).length : 0;

  return (
    <Card className="min-w-0 p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="ember">{question.id}</Badge>
        <span className="text-[12px] text-ink-3">{KIND_LABEL[question.kind]}{question.skill ? ` · ${question.skill}` : ""}</span>
      </div>
      <motion.h2 key={question.id} initial={{ opacity: 0, y: 8, filter: "blur(4px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={{ duration: 0.6, ease: EASE }} className="mt-3 text-[clamp(1.15rem,2.2vw,1.45rem)] font-medium leading-snug tracking-[-0.02em]">
        {question.text}
      </motion.h2>
      {question.good_answer.length > 0 && (
        <details className="mt-3 rounded-2xl bg-surface-2 px-4 py-2.5 text-[13px] text-ink-2">
          <summary className="cursor-pointer select-none font-medium text-ink">What a strong answer covers</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5">{question.good_answer.map((g) => <li key={g}>{g}</li>)}</ul>
        </details>
      )}
      <AnimatePresence>{last && <FeedbackCard key={`${last.question_id}-${last.attempt}`} f={last} />}</AnimatePresence>
      <div className="mt-5 space-y-3">
        <TextArea
          label={last ? "Try again" : "Your answer"}
          rows={7}
          maxLength={4000}
          count
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          hint={`${words} words · aim for 90–250 (one to two minutes spoken)`}
          placeholder="Write it the way you'd say it. Use a real example."
        />
        {error && <p role="alert" className="text-[13px] text-danger">{error}</p>}
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="ember" loading={busy} disabled={!answer.trim() || left <= 0} onClick={() => void submit()}>{last ? "Score my new answer" : "Score my answer"}</Button>
          {last && <Button variant="secondary" iconRight={<ArrowRight className="h-4 w-4" />} onClick={onNext}>Next question</Button>}
          <span className="ml-auto text-[12px] text-ink-3">{left} answer{left === 1 ? "" : "s"} left in this session</span>
        </div>
      </div>
    </Card>
  );
}

function FeedbackCard({ f }: { f: Feedback }) {
  return (
    <motion.div initial={{ opacity: 0, y: 10, height: 0 }} animate={{ opacity: 1, y: 0, height: "auto" }} exit={{ opacity: 0 }} transition={{ duration: 0.5, ease: EASE }} className="overflow-hidden">
      <div className="mt-5 rounded-[24px] border border-line bg-surface-2/50 p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={LEVEL[f.level].tone} dot>{LEVEL[f.level].label}</Badge>
          <span className="text-[13px] tabular-nums text-ink-2">{f.score}/{f.max_score} on the rubric</span>
          {f.attempt > 1 && <span className="text-[12px] text-ink-3">attempt {f.attempt}</span>}
          {f.notes_source === "llm" ? <ModeBadge mode="llm" /> : <span className="text-[12px] text-ink-3">Notes from the rubric</span>}
          {f.flagged && <Badge tone="warning"><Flag className="h-3 w-3" /> Scored by rules only</Badge>}
        </div>
        <ul className="mt-4 grid gap-2.5 sm:grid-cols-2">
          {f.criteria.map((c, i) => (
            <li key={c.key} className="rounded-2xl bg-surface px-3.5 py-2.5">
              <div className="flex items-center justify-between gap-2 text-[12.5px]">
                <span className="font-medium">{c.label}</span>
                <span className="tabular-nums text-ink-3">{c.score}/{c.max}</span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-ink/[0.06]">
                <motion.div className={cn("h-full rounded-full", c.score === c.max ? "bg-success" : c.score === 0 ? "bg-warning" : "bg-gradient-to-r from-dusk to-peach")} initial={{ width: 0 }} animate={{ width: `${(c.score / c.max) * 100}%` }} transition={{ delay: 0.05 * i, duration: 0.8, ease: EASE }} />
              </div>
              <p className="mt-1.5 text-[12px] leading-snug text-ink-3">{c.note}</p>
            </li>
          ))}
        </ul>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          <NoteList title="What worked" items={f.strengths} tone="success" />
          <NoteList title="To improve" items={f.improvements} tone="warning" />
          <NoteList title="A stronger outline" items={f.stronger_outline} tone="dusk" ordered />
        </div>
      </div>
    </motion.div>
  );
}

function NoteList({ title, items, tone, ordered }: { title: string; items: string[]; tone: "success" | "warning" | "dusk"; ordered?: boolean }) {
  if (!items.length) return null;
  const List = ordered ? "ol" : "ul";
  return (
    <div>
      <p className={cn("text-[12.5px] font-medium", tone === "success" ? "text-success" : tone === "warning" ? "text-warning" : "text-tide")}>{title}</p>
      <List className={cn("mt-1.5 space-y-1 pl-4 text-[13px] leading-snug text-ink-2", ordered ? "list-decimal" : "list-disc")}>
        {items.map((x) => <li key={x}>{x}</li>)}
      </List>
    </div>
  );
}

function FinishBar({ run, onRun, answered, total }: { run: Run<InterviewOutput>; onRun: (r: Run<InterviewOutput>) => void; answered: number; total: number }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const finish = async () => {
    setBusy(true);
    setError(null);
    try {
      onRun(await aiApi.finishInterview(run.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex flex-col gap-3 rounded-[24px] border border-line bg-surface p-4 sm:flex-row sm:items-center">
      <div className="flex-1">
        <p className="text-[13.5px] font-medium">{answered} of {total} answered</p>
        <p className="text-[12.5px] text-ink-3">Your study plan appears when you&apos;ve answered every question, or when you finish early.</p>
        {error && <p role="alert" className="mt-1 text-[12.5px] text-danger">{error}</p>}
      </div>
      <Button variant="secondary" loading={busy} disabled={answered === 0} onClick={() => void finish()}>Finish &amp; get my plan</Button>
    </div>
  );
}

function StudyPlan({ out, latest }: { out: InterviewOutput; latest: Map<string, Feedback> }) {
  const pct = out.practice_max ? Math.round((out.practice_score / out.practice_max) * 100) : 0;
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="space-y-4">
        <Card className="p-5 sm:p-6">
          <p className="eyebrow text-ember">Your study plan</p>
          <ol className="mt-4 space-y-4">
            {out.plan.map((p, i) => (
              <motion.li key={p.title} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.08 * i, duration: 0.6, ease: EASE }} className="flex gap-3">
                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-ink text-[12px] font-medium text-surface">{i + 1}</span>
                <div className="min-w-0">
                  <p className="text-[15px] font-medium">{p.title}</p>
                  <p className="text-[12.5px] text-ink-3">{p.why}</p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[13.5px] leading-relaxed text-ink-2">{p.actions.map((a) => <li key={a}>{a}</li>)}</ul>
                </div>
              </motion.li>
            ))}
          </ol>
        </Card>
        <Card className="p-5 sm:p-6">
          <p className="text-[14px] font-medium">Your answers</p>
          <ul className="mt-3 divide-y divide-line">
            {out.questions.map((q) => {
              const f = latest.get(q.id);
              return (
                <li key={q.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:gap-3">
                  <span className="min-w-0 flex-1 text-[13.5px]">{q.text}</span>
                  {f ? <Badge tone={LEVEL[f.level].tone}>{LEVEL[f.level].label} · {f.score}/{f.max_score}</Badge> : <Badge><CircleDashed className="h-3 w-3" /> Skipped</Badge>}
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
      <aside className="space-y-4">
        <Card className="p-5">
          <p className="text-[12.5px] text-ink-3">Practice score (simulated)</p>
          <p className="mt-1 text-[2rem] font-medium leading-none tracking-[-0.04em] tabular-nums">{out.practice_score}<span className="text-[1rem] text-ink-3">/{out.practice_max}</span></p>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-ink/[0.06]">
            <motion.div className="h-full rounded-full bg-gradient-to-r from-dusk via-peach to-ember" initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 1.1, ease: EASE }} />
          </div>
          <p className="mt-2 text-[12px] text-ink-3">A rubric score for practice, not a prediction.</p>
        </Card>
        {out.missing_skills.length > 0 && (
          <Card className="p-5">
            <p className="text-[13px] font-medium">Listed by the job, not on your profile</p>
            <div className="mt-2 flex flex-wrap gap-1.5">{out.missing_skills.map((s) => <span key={s} className="rounded-full border border-dashed border-line-strong px-2 py-0.5 text-[12px] text-ink-2">{s}</span>)}</div>
          </Card>
        )}
        {out.resources.length > 0 && (
          <Card className="p-5">
            <p className="text-[13px] font-medium">Further reading</p>
            <ul className="mt-2 space-y-2">
              {out.resources.map((r) => (
                <li key={`${r.title}-${r.section}`}>
                  {r.link ? (
                    <Link href={r.link} className="group flex gap-2 text-[13px] leading-snug">
                      <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-ember" />
                      <span><span className="font-medium group-hover:text-ember-600">{r.section}</span><span className="block text-[12px] text-ink-3">{r.title}</span></span>
                    </Link>
                  ) : (
                    <span className="text-[13px]">{r.section}</span>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </aside>
    </div>
  );
}
