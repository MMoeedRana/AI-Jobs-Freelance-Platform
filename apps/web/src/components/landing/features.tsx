"use client";

import { motion, useInView } from "motion/react";
import { Brain, FileText, Handshake, Lock, Mic } from "lucide-react";
import { useRef } from "react";
import { FadeIn, RevealText } from "@/components/motion/reveal";
import { SpotlightCard } from "@/components/motion/spotlight-card";
import { VelocityMarquee } from "@/components/motion/marquee";
import { cn } from "@/lib/utils";

const EASE = [0.22, 1, 0.36, 1] as const;

const roles = [
  "Product Designers",
  "Backend Engineers",
  "Data Analysts",
  "Content Writers",
  "Recruiters",
  "Mobile Developers",
  "Video Editors",
  "ML Engineers",
  "Customer Success",
  "Brand Strategists",
];

export function RoleMarquee() {
  return (
    <section aria-label="Who Nuvra is for" className="py-14 md:py-20">
      <p className="eyebrow mb-6 text-center text-ink-3">Built for every kind of work</p>
      <VelocityMarquee className="[mask-image:linear-gradient(90deg,transparent,#000_8%,#000_92%,transparent)]">
        {roles.map((r, i) => (
          <span key={r} className="flex items-center">
            <span
              className={cn(
                "px-5 text-[clamp(2rem,5vw,4.25rem)] leading-none tracking-[-0.045em] md:px-8",
                i % 2 ? "serif-accent text-ember" : "font-medium text-ink",
              )}
            >
              {r}
            </span>
            <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0 text-ink-4 md:h-7 md:w-7" aria-hidden>
              <path d="M12 0c.6 6.4 5.6 11.4 12 12-6.4.6-11.4 5.6-12 12-.6-6.4-5.6-11.4-12-12C6.4 11.4 11.4 6.4 12 0Z" fill="currentColor" />
            </svg>
          </span>
        ))}
      </VelocityMarquee>
    </section>
  );
}

export function Features() {
  return (
    <section id="features" className="container-page scroll-mt-24 py-16 md:py-28" aria-labelledby="features-title">
      <div className="grid gap-6 md:grid-cols-[1.1fr_1fr] md:items-end">
        <div>
          <p className="eyebrow text-ember">One platform · two marketplaces</p>
          <RevealText
            as="h2"
            text={"Find the work.\nWin it with *clarity*."}
            id="features-title"
            className="text-display mt-4 text-[clamp(2.2rem,5.6vw,4.75rem)]"
          />
        </div>
        <FadeIn delay={0.1}>
          <p className="max-w-md text-[15px] leading-relaxed text-ink-2 md:ml-auto md:text-base">
            Jobs and freelance projects share one identity, one skills profile and one AI layer — so
            everything you build once keeps working for you, whichever way you want to work.
          </p>
        </FadeIn>
      </div>

      <div className="mt-12 grid grid-cols-1 gap-4 sm:grid-cols-2 md:mt-16 lg:grid-cols-6 lg:gap-5">
        <Tile className="sm:col-span-2 lg:col-span-4" delay={0}>
          <MatchingVisual />
        </Tile>
        <Tile className="lg:col-span-2" delay={0.05}>
          <CvVisual />
        </Tile>
        <Tile className="lg:col-span-2" delay={0.1} dark>
          <InterviewVisual />
        </Tile>
        <Tile className="lg:col-span-2" delay={0.15}>
          <SimpleFeature
            icon={<Handshake className="h-5 w-5" />}
            title="Freelance proposals"
            body="Turn a project brief into a structured proposal with scope questions, milestones and a price you approve."
            tags={["Fixed price", "Hourly", "Milestones"]}
          />
        </Tile>
        <Tile className="sm:col-span-2 lg:col-span-2" delay={0.2}>
          <PrivacyVisual />
        </Tile>
      </div>
    </section>
  );
}

function Tile({
  children,
  className,
  delay,
  dark,
}: {
  children: React.ReactNode;
  className?: string;
  delay: number;
  dark?: boolean;
}) {
  return (
    <FadeIn delay={delay} className={className}>
      <SpotlightCard
        tilt={3}
        data-surface={dark ? "dark" : undefined}
        className={cn(
          "h-full overflow-hidden rounded-[26px] border p-6 md:p-7",
          dark ? "border-white/5 bg-ink text-surface" : "border-line bg-surface shadow-(--shadow-soft)",
        )}
      >
        {children}
      </SpotlightCard>
    </FadeIn>
  );
}

function FeatureHead({ icon, title, body, dark }: { icon: React.ReactNode; title: string; body: string; dark?: boolean }) {
  return (
    <div>
      <span className={cn("grid h-10 w-10 place-items-center rounded-2xl", dark ? "bg-ember text-white" : "bg-ink text-surface")}>
        {icon}
      </span>
      <h3 className="mt-5 text-[1.35rem] font-medium tracking-[-0.03em]">{title}</h3>
      <p className={cn("mt-2 text-[14.5px] leading-relaxed", dark ? "text-surface/65" : "text-ink-2")}>{body}</p>
    </div>
  );
}

function MatchingVisual() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-15%" });
  const rows = [
    { skill: "React & Next.js", you: 92, need: 80, ok: true },
    { skill: "TypeScript", you: 85, need: 70, ok: true },
    { skill: "Design systems", you: 74, need: 60, ok: true },
    { skill: "GraphQL", you: 28, need: 60, ok: false },
  ];
  return (
    <div ref={ref} className="grid h-full gap-8 md:grid-cols-[0.9fr_1.1fr]">
      <FeatureHead
        icon={<Brain className="h-5 w-5" />}
        title="Explainable matching"
        body="Every recommendation shows which skills matched, what's missing and why it ranked — no mystery scores. Edit your profile and watch the explanation update."
      />
      <div className="rounded-[20px] bg-surface-2 p-4 md:p-5" data-cursor-label="Demo">
        <div className="flex items-center justify-between text-[12px] text-ink-3">
          <span className="eyebrow">Skill fit · sample</span>
          <span className="flex items-center gap-3">
            <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-ink" /> You</span>
            <span className="flex items-center gap-1"><i className="h-2 w-0.5 bg-ember" /> Required</span>
          </span>
        </div>
        <ul className="mt-4 space-y-4">
          {rows.map((r, i) => (
            <li key={r.skill}>
              <div className="flex items-center justify-between text-[13px]">
                <span className="font-medium">{r.skill}</span>
                <span className={cn("text-[11.5px]", r.ok ? "text-success" : "text-warning")}>
                  {r.ok ? "Matched" : "Gap to close"}
                </span>
              </div>
              <div className="relative mt-2 h-2.5 rounded-full bg-ink/[0.06]">
                <motion.div
                  className={cn("absolute inset-y-0 left-0 rounded-full", r.ok ? "bg-ink" : "bg-ink-4")}
                  initial={{ width: 0 }}
                  animate={{ width: inView ? `${r.you}%` : 0 }}
                  transition={{ duration: 1.4, ease: EASE, delay: 0.2 + i * 0.12 }}
                />
                <span className="absolute -top-1 h-[18px] w-0.5 rounded bg-ember" style={{ left: `${r.need}%` }} />
              </div>
            </li>
          ))}
        </ul>
        <p className="mt-5 rounded-xl bg-surface px-3 py-2.5 text-[12.5px] leading-snug text-ink-2">
          <span className="font-medium text-ink">Why this ranked #2:</span> strong overlap on 3 required skills;
          salary and timezone fit. GraphQL is the only blocking gap.
        </p>
      </div>
    </div>
  );
}

function CvVisual() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-15%" });
  const C = 2 * Math.PI * 42;
  return (
    <div ref={ref} className="flex h-full flex-col">
      <FeatureHead
        icon={<FileText className="h-5 w-5" />}
        title="AI CV analysis"
        body="Upload a PDF or scan. We extract your experience, flag weak spots and let you correct every field."
      />
      <div className="mt-6 flex items-center gap-5 rounded-[20px] bg-surface-2 p-4" data-cursor-label="Demo">
        <svg viewBox="0 0 100 100" className="h-24 w-24 -rotate-90">
          <circle cx="50" cy="50" r="42" fill="none" stroke="rgb(21 18 15 / .07)" strokeWidth="9" />
          <motion.circle
            cx="50"
            cy="50"
            r="42"
            fill="none"
            stroke="url(#cvg)"
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={C}
            initial={{ strokeDashoffset: C }}
            animate={{ strokeDashoffset: inView ? C * (1 - 0.82) : C }}
            transition={{ duration: 1.8, ease: EASE, delay: 0.2 }}
          />
          <defs>
            <linearGradient id="cvg" x1="0" x2="1">
              <stop stopColor="#A8A2DA" />
              <stop offset="1" stopColor="#FF5F2E" />
            </linearGradient>
          </defs>
        </svg>
        <div className="text-[12.5px] leading-relaxed text-ink-2">
          <p className="text-[1.6rem] font-medium leading-none tracking-[-0.04em] text-ink">
            82<span className="text-sm text-ink-3">/100</span>
          </p>
          <p className="mt-1.5">Clarity · sample score</p>
          <p className="text-warning">2 suggestions</p>
        </div>
      </div>
    </div>
  );
}

function InterviewVisual() {
  return (
    <div className="flex h-full flex-col">
      <FeatureHead
        dark
        icon={<Mic className="h-5 w-5" />}
        title="Mock interviews"
        body="Practise role-specific questions with a coach that gives structured, clearly-labelled feedback."
      />
      <div className="mt-auto pt-6">
        <div className="flex h-16 items-center gap-[3px]">
          {Array.from({ length: 44 }).map((_, i) => (
            <span
              key={i}
              className="w-full animate-[bars_1.4s_ease-in-out_infinite_alternate] rounded-full bg-gradient-to-t from-ember to-peach"
              style={{
                height: `${(18 + Math.abs(Math.sin(i * 0.55) * Math.cos(i * 0.21)) * 82).toFixed(1)}%`,
                animationDelay: `${(i * 0.04).toFixed(2)}s`,
              }}
            />
          ))}
        </div>
        <style>{`@keyframes bars { from { transform: scaleY(.3) } to { transform: scaleY(1) } }`}</style>
      </div>
    </div>
  );
}

function SimpleFeature({ icon, title, body, tags }: { icon: React.ReactNode; title: string; body: string; tags: string[] }) {
  return (
    <div className="flex h-full flex-col">
      <FeatureHead icon={icon} title={title} body={body} />
      <div className="mt-auto flex flex-wrap gap-2 pt-6">
        {tags.map((t) => (
          <span key={t} className="rounded-full border border-line-strong px-3 py-1 text-[12px] text-ink-2">
            {t}
          </span>
        ))}
      </div>
    </div>
  );
}

function PrivacyVisual() {
  const items = [
    { label: "Use my CV for matching", on: true },
    { label: "AI drafting assistance", on: true },
    { label: "Use data to improve models", on: false },
  ];
  return (
    <div className="flex h-full flex-col">
      <FeatureHead
        icon={<Lock className="h-5 w-5" />}
        title="Privacy-first AI"
        body="You choose which documents are processed, and can withdraw consent or delete them anytime."
      />
      <ul className="mt-6 space-y-2.5">
        {items.map((it) => (
          <li key={it.label} className="flex items-center justify-between rounded-xl bg-surface-2 px-3 py-2.5 text-[13px]">
            {it.label}
            <span className={cn("relative h-5 w-9 rounded-full transition-colors", it.on ? "bg-ink" : "bg-ink/15")}>
              <span className={cn("absolute top-0.5 h-4 w-4 rounded-full bg-surface shadow transition-all", it.on ? "left-[18px]" : "left-0.5")} />
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

