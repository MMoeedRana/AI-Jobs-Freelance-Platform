"use client";

import { AnimatePresence, motion } from "motion/react";
import { Bot, Compass, FileText, Handshake, Mic, ShieldCheck, Users, Wand2 } from "lucide-react";
import { useState } from "react";
import { RevealText } from "@/components/motion/reveal";
import { cn } from "@/lib/utils";

const agents = [
  {
    id: "resume",
    icon: FileText,
    name: "Resume Intelligence",
    does: "Extracts skills and experience from your CV and suggests improvements.",
    boundary: "You approve every profile edit. It never invents experience.",
  },
  {
    id: "discovery",
    icon: Compass,
    name: "Job Discovery",
    does: "Finds jobs and projects from the platform and approved feeds.",
    boundary: "You confirm saves and applications. It never auto-applies.",
  },
  {
    id: "copilot",
    icon: Wand2,
    name: "Application Copilot",
    does: "Drafts tailored cover letters and answers from verified profile facts.",
    boundary: "You review, edit and submit. No invented credentials.",
  },
  {
    id: "coach",
    icon: Mic,
    name: "Interview Coach",
    does: "Generates role-specific practice questions and a study plan.",
    boundary: "Feedback is clearly labelled as simulated — no outcome guarantees.",
  },
  {
    id: "proposal",
    icon: Handshake,
    name: "Proposal Agent",
    does: "Turns a project brief into a proposal outline and scope questions.",
    boundary: "You set the price, timeline and decide when to send.",
  },
  {
    id: "recruiter",
    icon: Users,
    name: "Recruiter Copilot",
    does: "Summarises applications against the published criteria, citing evidence.",
    boundary: "No automatic rejection or ranking. The recruiter decides.",
  },
  {
    id: "trust",
    icon: ShieldCheck,
    name: "Trust & Safety Triage",
    does: "Prioritises suspicious listings and reports and explains the signals.",
    boundary: "A human moderator makes every enforcement decision.",
  },
] as const;

export function Agents() {
  const [active, setActive] = useState<string>(agents[0].id);
  const current = agents.find((a) => a.id === active)!;

  return (
    <section id="agents" className="scroll-mt-24 px-2 py-10 sm:px-3 md:px-5 md:py-16" aria-labelledby="agents-title">
      <div
        data-surface="dark"
        className="grain relative overflow-hidden rounded-[28px] bg-ink px-5 py-16 text-surface md:rounded-[36px] md:px-12 md:py-24"
      >
        <div className="pointer-events-none absolute -left-40 top-1/3 h-[480px] w-[480px] rounded-full bg-dusk/20 blur-[120px]" />
        <div className="pointer-events-none absolute -right-20 bottom-0 h-[420px] w-[420px] rounded-full bg-ember/25 blur-[120px]" />

        <div className="relative mx-auto grid max-w-[1280px] items-center gap-12 lg:grid-cols-[1fr_1.05fr] lg:gap-16">
          <div>
            <p className="eyebrow text-ember-300">AI studio · human in the loop</p>
            <RevealText
              id="agents-title"
              as="h2"
              text={"Agents that\n*ask* before they act."}
              className="text-display mt-4 text-[clamp(2.2rem,5.6vw,4.75rem)]"
            />
            <p className="mt-6 max-w-lg text-[15px] leading-relaxed text-surface/65 md:text-base">
              Specialist agents handle the busywork — reading, drafting, summarising, searching. Each one has
              narrow tools, a budget and a clear line it cannot cross without your confirmation.
            </p>

            <div className="mt-8 min-h-[150px] rounded-[22px] border border-white/10 bg-white/[0.04] p-5" aria-live="polite">
              <AnimatePresence mode="wait">
                <motion.div
                  key={current.id}
                  initial={{ opacity: 0, y: 12, filter: "blur(6px)" }}
                  animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  exit={{ opacity: 0, y: -10, filter: "blur(6px)" }}
                  transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
                >
                  <p className="flex items-center gap-2 text-[15px] font-medium">
                    <current.icon className="h-4 w-4 text-ember-300" /> {current.name}
                  </p>
                  <p className="mt-2 text-[14px] leading-relaxed text-surface/70">{current.does}</p>
                  <p className="mt-3 flex items-start gap-2 text-[13px] text-ember-300">
                    <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" /> {current.boundary}
                  </p>
                </motion.div>
              </AnimatePresence>
            </div>
          </div>

          <Orbit active={active} onSelect={setActive} />
        </div>
      </div>
    </section>
  );
}

function Orbit({ active, onSelect }: { active: string; onSelect: (id: string) => void }) {
  const inner = agents.slice(0, 3);
  const outer = agents.slice(3);
  return (
    <div className="group/orbit relative mx-auto aspect-square w-full max-w-[540px]">
      {/* rings */}
      <div className="absolute inset-[6%] rounded-full border border-white/10" />
      <div className="absolute inset-[24%] rounded-full border border-dashed border-white/12" />
      <div className="absolute inset-[40%] rounded-full bg-[radial-gradient(circle,rgb(255_95_46/0.35),transparent_70%)] blur-xl" />

      {/* core */}
      <div className="absolute left-1/2 top-1/2 grid h-[22%] w-[22%] -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-surface text-ink shadow-[0_0_80px_rgb(255_95_46/0.45)]">
        <div className="text-center">
          <Bot className="mx-auto h-[28%] min-h-5 w-[28%] min-w-5" />
          <p className="mt-1 hidden text-[10px] font-medium uppercase tracking-[0.14em] xs:block">Orchestrator</p>
        </div>
      </div>

      <Ring items={inner} radius={26} duration={46} active={active} onSelect={onSelect} />
      <Ring items={outer} radius={44} duration={70} reverse active={active} onSelect={onSelect} />
    </div>
  );
}

function Ring({
  items,
  radius,
  duration,
  reverse,
  active,
  onSelect,
}: {
  items: readonly (typeof agents)[number][];
  radius: number;
  duration: number;
  reverse?: boolean;
  active: string;
  onSelect: (id: string) => void;
}) {
  const spin = reverse ? "orbit-rev" : "orbit";
  return (
    <div
      className="absolute inset-0 group-hover/orbit:[animation-play-state:paused] motion-reduce:animate-none"
      style={{ animation: `${spin} ${duration}s linear infinite` }}
    >
      {items.map((a, i) => {
        const angle = (i / items.length) * Math.PI * 2 - Math.PI / 2;
        const x = 50 + Math.cos(angle) * radius;
        const y = 50 + Math.sin(angle) * radius;
        const isActive = a.id === active;
        return (
          <div key={a.id} className="absolute -translate-x-1/2 -translate-y-1/2" style={{ left: `${x}%`, top: `${y}%` }}>
            <button
              type="button"
              onPointerEnter={() => onSelect(a.id)}
              onFocus={() => onSelect(a.id)}
              onClick={() => onSelect(a.id)}
              aria-pressed={isActive}
              aria-label={a.name}
              className={cn(
                "group-hover/orbit:[animation-play-state:paused] flex items-center gap-2 rounded-full border px-2 py-2 text-[12px] font-medium transition-[background-color,border-color,box-shadow,transform] duration-500 ease-(--ease-silk) sm:px-3",
                isActive
                  ? "scale-110 border-ember bg-ember text-white shadow-(--shadow-ember)"
                  : "border-white/12 bg-white/[0.07] text-surface backdrop-blur-md hover:bg-white/15",
              )}
              style={{ animation: `${reverse ? "orbit" : "orbit-rev"} ${duration}s linear infinite` }}
            >
              <a.icon className="h-4 w-4" />
              <span className="hidden whitespace-nowrap sm:inline">{a.name}</span>
            </button>
          </div>
        );
      })}
      <style>{`
        @keyframes orbit { to { transform: rotate(360deg) } }
        @keyframes orbit-rev { to { transform: rotate(-360deg) } }
      `}</style>
    </div>
  );
}
