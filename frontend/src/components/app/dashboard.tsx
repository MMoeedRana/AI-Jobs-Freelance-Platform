"use client";

import { AnimatePresence, motion } from "motion/react";
import {
  ArrowUpRight,
  Bookmark,
  CircleCheck,
  ListChecks,
  Loader2,
  MapPin,
  Search,
  Send,
  Sparkles,
  Upload,
  Users,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/field";
import { SpotlightCard } from "@/components/motion/spotlight-card";
import { ApiError, authApi, systemApi, type AssistResponse, type Health, type ProviderStatus } from "@/lib/api";
import { useUser } from "@/lib/auth-context";
import { cn } from "@/lib/utils";

const EASE = [0.22, 1, 0.36, 1] as const;

/** Sample listings — clearly labelled. Real jobs arrive with the Phase 2 marketplace. */
const sampleJobs = [
  { company: "Indus Robotics", mono: "IR", tone: "from-ink to-ink-2", date: "Dec 12", title: "Senior UI Designer", tags: ["Full time", "Hybrid", "Senior"], pay: "PKR 450k – 600k / mo", applicants: 94, match: 92 },
  { company: "Lumen Health", mono: "LH", tone: "from-dusk to-tide", date: "Dec 11", title: "Product Designer", tags: ["Part time", "Remote"], pay: "$30k – $48k / yr", applicants: 34, match: 88 },
  { company: "Kestrel Labs", mono: "KL", tone: "from-ember to-peach", date: "Dec 10", title: "UX Researcher", tags: ["Full time", "Remote", "Mid level"], pay: "$60k – $85k / yr", applicants: 109, match: 81 },
  { company: "Monsoon Studio", mono: "MS", tone: "from-peach to-dusk", date: "Dec 9", title: "Frontend Developer", tags: ["Contract", "On-site"], pay: "PKR 300k – 420k / mo", applicants: 98, match: 79 },
  { company: "Orchard Analytics", mono: "OA", tone: "from-success to-tide", date: "Dec 8", title: "Data Visualisation Engineer", tags: ["Full time", "Hybrid"], pay: "$55k – $80k / yr", applicants: 41, match: 74 },
  { company: "Atlas Freight", mono: "AF", tone: "from-tide to-ink", date: "Dec 6", title: "Customer Success Specialist", tags: ["Part time", "Shift-based"], pay: "$18 – $24 / hr", applicants: 24, match: 68 },
];

export function Dashboard() {
  const user = useUser();
  const params = useSearchParams();
  if (!user) return null;
  const first = user.full_name.split(" ")[0];
  const welcome = params.get("welcome") === "1";
  const org = user.organizations[0];

  return (
    <div className="space-y-5 md:space-y-6">
      <section>
        <motion.h1
          className="text-display text-[clamp(2.1rem,5vw,3.9rem)]"
          initial={{ opacity: 0, y: 18, filter: "blur(8px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ duration: 0.9, ease: EASE }}
        >
          {welcome ? "Welcome" : "Welcome back"}, <span className="serif-accent ember-text animate-sheen">{first}</span>
        </motion.h1>
        <motion.ul
          className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[13.5px] text-ink-3"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.8 }}
        >
          <li>{user.account_type === "employer" ? "Hiring workspace" : "Talent account"}</li>
          {org && <li>{org.name} · {org.role}</li>}
          <li>Profile completeness: arrives in Phase 2</li>
        </motion.ul>
      </section>

      {!user.email_verified && <VerifyBanner />}

      <SearchPanel />

      <div className="grid gap-5 lg:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[320px_minmax(0,1fr)]">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-1 lg:content-start">
          <UploadCard />
          <AssistantCard />
          <div className="sm:col-span-2 lg:col-span-1">
            <StatusCard />
          </div>
        </div>
        <section aria-labelledby="matches-title">
          <div className="mb-3 flex items-end justify-between gap-3">
            <h2 id="matches-title" className="text-[1.25rem] font-medium tracking-[-0.03em]">Recommended for you</h2>
            <span className="rounded-full bg-surface px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.14em] text-ink-3 shadow-(--shadow-soft)">
              Sample listings
            </span>
          </div>
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 2xl:grid-cols-3">
            {sampleJobs.map((job, i) => (
              <JobCard key={job.title} job={job} index={i} />
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}

function VerifyBanner() {
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  return (
    <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-col gap-3 rounded-3xl border border-warning/20 bg-warning-soft px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-[14px] text-ink-2">
        <span className="font-medium text-ink">Verify your email</span> to apply and message employers. We sent a link when you signed up.
      </p>
      <Button
        size="sm"
        variant="secondary"
        loading={state === "sending"}
        disabled={state === "sent"}
        onClick={async () => {
          setState("sending");
          try {
            await authApi.resendVerification();
          } finally {
            setState("sent");
          }
        }}
      >
        {state === "sent" ? "Link sent" : "Resend link"}
      </Button>
    </motion.div>
  );
}

function SearchPanel() {
  const fields = [
    { label: "Job title / keywords", placeholder: "e.g. UI Designer, Backend Developer", icon: Search },
    { label: "Location", placeholder: "e.g. Remote, Lahore, Berlin", icon: MapPin },
  ];
  return (
    <form
      role="search"
      onSubmit={(e) => e.preventDefault()}
      className="grid gap-3 rounded-[28px] border border-line bg-surface p-4 shadow-(--shadow-soft) sm:grid-cols-2 md:p-5 xl:grid-cols-[1.3fr_1.1fr_1fr_1fr_auto] xl:items-end"
    >
      {fields.map((f) => (
        <label key={f.label} className="block">
          <span className="mb-1.5 block text-[13px] font-medium text-ink-2">{f.label}</span>
          <span className="relative block">
            <f.icon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-4" />
            <input placeholder={f.placeholder} className="h-12 w-full rounded-2xl border border-transparent bg-surface-2 pl-10 pr-3 text-[14px] outline-none transition-[border-color,box-shadow] placeholder:text-ink-4 focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]" />
          </span>
        </label>
      ))}
      <SelectField label="Experience level" options={["Any level", "Entry", "Mid", "Senior", "Lead"]} />
      <SelectField label="Job type" options={["Any type", "Full time", "Part time", "Contract", "Freelance", "Internship"]} />
      <Button type="submit" size="lg" className="h-12 sm:col-span-2 xl:col-span-1 xl:px-8" icon={<Search className="h-4 w-4" />}>
        Search
      </Button>
    </form>
  );
}

function SelectField({ label, options }: { label: string; options: string[] }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-medium text-ink-2">{label}</span>
      <select className="h-12 w-full appearance-none rounded-2xl border border-transparent bg-surface-2 bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%23857b70%22 stroke-width=%222%22><path d=%22m7 15 5 5 5-5M7 9l5-5 5 5%22/></svg>')] bg-[length:14px] bg-[right_14px_center] bg-no-repeat px-3.5 text-[14px] outline-none transition-[border-color,box-shadow] focus:border-ember focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]">
        {options.map((o) => (
          <option key={o}>{o}</option>
        ))}
      </select>
    </label>
  );
}

function JobCard({ job, index }: { job: (typeof sampleJobs)[number]; index: number }) {
  const [saved, setSaved] = useState(false);
  return (
    <motion.li
      initial={{ opacity: 0, y: 24, filter: "blur(6px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      transition={{ duration: 0.8, ease: EASE, delay: 0.15 + index * 0.06 }}
    >
      <SpotlightCard
        tilt={4}
        as="article"
        className="group/job flex h-full flex-col rounded-[26px] border border-line bg-surface p-5 shadow-(--shadow-soft) transition-[background-color,color,box-shadow,transform] duration-700 ease-(--ease-silk) hover:bg-ink hover:text-surface hover:shadow-(--shadow-ink)"
      >
        <div className="flex items-center gap-3">
          <span className={cn("grid h-12 w-12 shrink-0 place-items-center rounded-full bg-gradient-to-br text-[13px] font-semibold text-white", job.tone)}>
            {job.mono}
          </span>
          <span className="rounded-full border border-line-strong px-3 py-1 text-[12px] transition-colors duration-700 group-hover/job:border-white/15 group-hover/job:bg-surface group-hover/job:text-ink">
            {job.date}
          </span>
          <button
            type="button"
            onClick={() => setSaved((s) => !s)}
            aria-pressed={saved}
            aria-label={saved ? `Remove ${job.title} from saved` : `Save ${job.title}`}
            className={cn(
              "relative ml-auto grid h-11 w-11 place-items-center rounded-full border transition-colors duration-500",
              saved ? "border-ember bg-ember text-white" : "border-line-strong group-hover/job:border-white/20 group-hover/job:bg-surface group-hover/job:text-ink",
            )}
          >
            <motion.span key={String(saved)} initial={{ scale: 0.4, rotate: -20 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: "spring", stiffness: 500, damping: 15 }}>
              <Bookmark className="h-4 w-4" fill={saved ? "currentColor" : "none"} />
            </motion.span>
            <AnimatePresence>
              {saved &&
                [0, 1, 2, 3, 4, 5].map((i) => (
                  <motion.span
                    key={i}
                    className="absolute h-1.5 w-1.5 rounded-full bg-ember"
                    initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
                    animate={{ x: Math.cos((i / 6) * Math.PI * 2) * 26, y: Math.sin((i / 6) * Math.PI * 2) * 26, opacity: 0, scale: 0.3 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.6, ease: EASE }}
                  />
                ))}
            </AnimatePresence>
          </button>
        </div>
        <p className="mt-5 flex items-center gap-1.5 text-[14px] font-medium">
          {job.company}
          <span className="rounded-full bg-surface-2 px-1.5 py-px font-mono text-[9.5px] uppercase tracking-wider text-ink-3 transition-colors duration-700 group-hover/job:bg-white/10 group-hover/job:text-surface/70">
            sample
          </span>
        </p>
        <h3 className="mt-1.5 text-[1.3rem] font-medium leading-tight tracking-[-0.03em]">{job.title}</h3>
        <p className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-[13px] text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">
          {job.tags.map((t) => (
            <span key={t}>{t}</span>
          ))}
        </p>
        <p className="mt-1 text-[13px] text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">{job.pay}</p>
        <div className="mt-auto flex items-center gap-4 pt-5 text-[13px]">
          <span className="flex items-center gap-1.5" title="Applicants"><Users className="h-4 w-4 opacity-60" /> {job.applicants}</span>
          <span className="flex items-center gap-1.5" title="Skill match"><ListChecks className="h-4 w-4 opacity-60" /> {job.match}%</span>
          <span className="ml-auto inline-flex h-10 items-center gap-1 rounded-full bg-ink px-4 text-[13px] font-medium text-surface transition-colors duration-700 group-hover/job:bg-surface group-hover/job:text-ink">
            Details <ArrowUpRight className="h-3.5 w-3.5" />
          </span>
        </div>
      </SpotlightCard>
    </motion.li>
  );
}

function UploadCard() {
  return (
    <section className="rounded-[28px] border border-line bg-surface p-5 text-center shadow-(--shadow-soft)" aria-labelledby="upload-title">
      <h2 id="upload-title" className="text-[1.2rem] font-medium tracking-[-0.03em]">Let AI find your ideal job</h2>
      <p className="mt-1 text-[13px] text-ink-3">Upload your CV and get matched instantly</p>
      <div className="group mt-4 grid place-items-center rounded-3xl border-2 border-dashed border-line-strong bg-surface-2 px-4 py-8 transition-colors duration-500 hover:border-ember/50 hover:bg-ember-100/40">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-surface shadow-(--shadow-soft) transition-transform duration-500 ease-(--ease-spring) group-hover:-translate-y-1">
          <Upload className="h-5 w-5 text-ink-2" />
        </span>
        <p className="mt-3 text-[12.5px] text-ink-3">PDF, DOCX or scanned image · up to 10 MB</p>
        <span className="mt-3 rounded-full bg-dusk-200/60 px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-wider text-ink-2">Phase 3</span>
      </div>
      <Button className="mt-4 w-full" disabled>
        Get matched
      </Button>
    </section>
  );
}

function AssistantCard() {
  const [prompt, setPrompt] = useState("How can I make my product designer CV stand out?");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AssistResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const ask = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    setRes(null);
    try {
      setRes(await systemApi.assist(prompt));
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "AI is unavailable right now.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section data-surface="dark" className="grain overflow-hidden rounded-[28px] bg-ink p-5 text-surface shadow-(--shadow-ink)" aria-labelledby="assist-title">
      <div className="flex items-center gap-2">
        <span className="grid h-8 w-8 place-items-center rounded-xl bg-ember"><Sparkles className="h-4 w-4" /></span>
        <h2 id="assist-title" className="text-[15px] font-medium">Career assistant</h2>
      </div>
      <form onSubmit={ask} className="mt-4">
        <label htmlFor="assist-prompt" className="sr-only">Ask the career assistant</label>
        <textarea
          id="assist-prompt"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          rows={3}
          maxLength={4000}
          className="w-full resize-none rounded-2xl border border-white/10 bg-white/[0.06] p-3 text-[13.5px] text-surface outline-none placeholder:text-surface/40 focus:border-ember"
        />
        <Button type="submit" variant="ember" size="sm" className="mt-2 w-full" loading={busy} icon={<Send className="h-3.5 w-3.5" />}>
          Ask
        </Button>
      </form>
      <div aria-live="polite">
        {err && <p className="mt-3 rounded-2xl bg-white/[0.06] p-3 text-[12.5px] leading-snug text-surface/70">{err}</p>}
        {res && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-3 rounded-2xl bg-white/[0.06] p-3 text-[13px]">
            <p className="font-medium">{res.result.headline}</p>
            <ul className="mt-2 space-y-1.5 text-surface/75">
              {res.result.tips.map((t) => (
                <li key={t} className="flex gap-2"><CircleCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ember-300" /> {t}</li>
              ))}
            </ul>
            <p className="mt-2 font-mono text-[10px] uppercase tracking-wider text-surface/40">
              {res.provider} · {res.model} · {res.latency_ms}ms — {res.disclaimer}
            </p>
          </motion.div>
        )}
      </div>
    </section>
  );
}

const statusTone: Record<string, string> = {
  ok: "bg-success",
  degraded: "bg-warning",
  down: "bg-danger",
  not_configured: "bg-ink-4",
};

const componentLabel: Record<string, string> = { database: "PostgreSQL", pgvector: "pgvector", redis: "Redis", ai: "AI providers" };

function StatusCard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [providers, setProviders] = useState<ProviderStatus[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all([systemApi.ready().catch(() => null), systemApi.providers().catch(() => null)]).then(([h, p]) => {
      if (!alive) return;
      setHealth(h);
      setProviders(p);
      setFailed(!h);
    });
    return () => {
      alive = false;
    };
  }, []);

  return (
    <section className="rounded-[28px] border border-line bg-surface p-5 shadow-(--shadow-soft)" aria-labelledby="status-title">
      <div className="flex items-center justify-between">
        <h2 id="status-title" className="text-[15px] font-medium">Platform status</h2>
        {health && (
          <span className="flex items-center gap-1.5 text-[12px] capitalize text-ink-3">
            <span className={cn("h-2 w-2 rounded-full", statusTone[health.status], health.status === "ok" && "animate-pulse-dot")} />
            {health.status}
          </span>
        )}
      </div>
      {!health && !failed && <p className="mt-3 flex items-center gap-2 text-[13px] text-ink-3"><Loader2 className="h-4 w-4 animate-spin" /> Checking…</p>}
      {failed && <Alert tone="warning" className="mt-3">Status unavailable.</Alert>}
      {health && (
        <ul className="mt-3 space-y-2">
          {Object.entries(health.components).map(([name, c]) => (
            <li key={name} className="flex items-center justify-between gap-3 rounded-2xl bg-surface-2 px-3 py-2 text-[12.5px]">
              <span className="flex items-center gap-2"><span className={cn("h-1.5 w-1.5 rounded-full", statusTone[c.status])} />{componentLabel[name] ?? name}</span>
              <span className="truncate text-ink-3">{c.detail ?? (c.latency_ms != null ? `${c.latency_ms} ms` : c.status)}</span>
            </li>
          ))}
        </ul>
      )}
      {providers && (
        <div className="mt-4">
          <p className="eyebrow text-[10px] text-ink-3">AI fallback chain</p>
          <ol className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px]">
            {providers.map((p, i) => (
              <li key={p.name} className="flex items-center gap-1.5">
                <span className={cn("rounded-full px-2.5 py-1", p.configured ? "bg-ink text-surface" : "bg-surface-2 text-ink-3")} title={p.model}>
                  {p.name}
                </span>
                {i < providers.length - 1 && <span className="text-ink-4">→</span>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
