"use client";

import { motion, useScroll, useTransform, type MotionValue } from "motion/react";
import { Briefcase, Check, FileText, Search, Send, Sparkles, Users, Wand2, Handshake } from "lucide-react";
import { useRef, useState } from "react";
import { RevealText } from "@/components/motion/reveal";
import { cn } from "@/lib/utils";

type Track = "talent" | "employer";

const steps: Record<Track, { icon: React.ReactNode; title: string; body: string; detail: string[] }[]> = {
  talent: [
    {
      icon: <FileText className="h-5 w-5" />,
      title: "Bring your CV — or start blank",
      body: "Upload a PDF, DOCX or scan. Nuvra extracts your experience and skills, and you confirm or fix every field.",
      detail: ["Text & scanned PDFs", "You approve every edit", "Multiple CV versions"],
    },
    {
      icon: <Search className="h-5 w-5" />,
      title: "Discover work that actually fits",
      body: "Jobs and freelance projects ranked by real skill overlap, location and pay fit — each with a plain-language why.",
      detail: ["Matched vs. missing skills", "Saved searches & alerts", "Jobs + projects in one feed"],
    },
    {
      icon: <Wand2 className="h-5 w-5" />,
      title: "Apply with a copilot, not a ghostwriter",
      body: "Draft a tailored cover letter or proposal from verified facts in your profile. Edit it, then send it yourself.",
      detail: ["No invented credentials", "Version tracked per application", "Interview practice"],
    },
    {
      icon: <Send className="h-5 w-5" />,
      title: "Track every application",
      body: "See status changes, messages and interview slots in one timeline — with your data under your control.",
      detail: ["Live status timeline", "Interview scheduling", "Export or delete anytime"],
    },
  ],
  employer: [
    {
      icon: <Briefcase className="h-5 w-5" />,
      title: "Publish a clear role or project",
      body: "Structured briefs with skills, pay range and scope. Quality checks flag vague or risky listings before they go live.",
      detail: ["Jobs & freelance briefs", "Salary transparency nudges", "Draft → review → publish"],
    },
    {
      icon: <Users className="h-5 w-5" />,
      title: "Review applicants with evidence",
      body: "The recruiter copilot summarises each application against your published criteria — citing the profile, never guessing.",
      detail: ["Evidence-linked summaries", "Private team notes", "No automatic rejections"],
    },
    {
      icon: <Sparkles className="h-5 w-5" />,
      title: "Move your pipeline forward",
      body: "Custom stages, interview scheduling and messaging. Every stage change is a deliberate, logged human decision.",
      detail: ["Custom stages", "Audit trail", "Bulk actions with safeguards"],
    },
    {
      icon: <Handshake className="h-5 w-5" />,
      title: "Hire and collaborate",
      body: "Make offers, agree milestones and keep the whole team in one workspace with roles and permissions.",
      detail: ["Team roles", "Offers & milestones", "Workspace analytics"],
    },
  ],
};

export function HowItWorks() {
  const [track, setTrack] = useState<Track>("talent");
  const container = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: container, offset: ["start start", "end end"] });
  const list = steps[track];

  return (
    <section id="how" className="container-page scroll-mt-24 py-16 md:py-28" aria-labelledby="how-title">
      <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-end">
        <div>
          <p className="eyebrow text-ember">How it works</p>
          <RevealText
            id="how-title"
            as="h2"
            text={"Four steps.\nZero *guesswork*."}
            className="text-display mt-4 text-[clamp(2.2rem,5.6vw,4.75rem)]"
          />
        </div>
        <div role="tablist" aria-label="Choose your path" className="relative flex rounded-full bg-surface p-1 shadow-(--shadow-soft)">
          {(["talent", "employer"] as const).map((t) => (
            <button
              key={t}
              role="tab"
              aria-selected={track === t}
              onClick={() => setTrack(t)}
              className={cn(
                "relative z-10 h-11 rounded-full px-5 text-sm font-medium transition-colors duration-500",
                track === t ? "text-surface" : "text-ink-2 hover:text-ink",
              )}
            >
              {track === t && (
                <motion.span
                  layoutId="track-pill"
                  className="absolute inset-0 -z-10 rounded-full bg-ink"
                  transition={{ type: "spring", stiffness: 380, damping: 32 }}
                />
              )}
              {t === "talent" ? "For talent" : "For employers"}
            </button>
          ))}
        </div>
      </div>

      <div ref={container} className="relative mt-12 md:mt-16">
        {list.map((s, i) => (
          <StepCard key={`${track}-${i}`} index={i} total={list.length} progress={scrollYProgress} step={s} />
        ))}
      </div>
    </section>
  );
}

function StepCard({
  index,
  total,
  progress,
  step,
}: {
  index: number;
  total: number;
  progress: MotionValue<number>;
  step: (typeof steps)["talent"][number];
}) {
  const start = index / total;
  const scale = useTransform(progress, [start, 1], [1, 1 - (total - index - 1) * 0.045]);
  const dim = useTransform(progress, [start, Math.min(1, start + 1 / total)], [0, index === total - 1 ? 0 : 0.35]);
  const dark = index % 2 === 1;

  return (
    <div className="sticky pb-5 md:h-[72vh] md:min-h-[440px] md:pb-0" style={{ top: `calc(92px + ${index * 18}px)` }}>
      <motion.article
        style={{ scale }}
        initial={{ opacity: 0, y: 40 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-10%" }}
        transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
        data-surface={dark ? "dark" : undefined}
        className={cn(
          "relative grid min-h-[360px] origin-top md:h-[min(560px,100%)] overflow-hidden rounded-[28px] border p-6 md:grid-cols-[1.1fr_1fr] md:gap-10 md:p-10",
          dark ? "border-white/5 bg-ink text-surface" : "border-line bg-surface shadow-(--shadow-lift)",
        )}
      >
        <motion.div style={{ opacity: dim }} className="pointer-events-none absolute inset-0 z-10 bg-canvas-deep" />
        <div className="flex flex-col">
          <div className="flex items-center gap-3">
            <span className={cn("grid h-11 w-11 place-items-center rounded-2xl", dark ? "bg-ember text-white" : "bg-ink text-surface")}>
              {step.icon}
            </span>
            <span className={cn("font-mono text-xs tracking-[0.2em]", dark ? "text-surface/50" : "text-ink-3")}>
              STEP {String(index + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
            </span>
          </div>
          <h3 className="mt-6 max-w-md text-[clamp(1.6rem,3.4vw,2.6rem)] font-medium leading-[1.05] tracking-[-0.04em]">
            {step.title}
          </h3>
          <p className={cn("mt-4 max-w-md text-[15px] leading-relaxed md:text-base", dark ? "text-surface/65" : "text-ink-2")}>
            {step.body}
          </p>
          <ul className="mt-auto flex flex-wrap gap-2 pt-6 md:hidden">
            {step.detail.map((d) => (
              <li
                key={d}
                className={cn(
                  "rounded-full px-3 py-1.5 text-[12.5px]",
                  dark ? "bg-white/8 text-surface/80" : "bg-surface-2 text-ink-2",
                )}
              >
                {d}
              </li>
            ))}
          </ul>
        </div>
        <div className="relative hidden items-center justify-center md:flex" aria-hidden>
          <span
            className={cn(
              "select-none text-[16rem] leading-none tracking-[-0.08em] serif-accent",
              dark ? "text-white/[0.06]" : "text-ink/[0.05]",
            )}
          >
            {index + 1}
          </span>
          <div
            className={cn(
              "absolute h-48 w-48 rounded-full blur-3xl",
              dark ? "bg-ember/30" : "bg-peach/50",
            )}
          />
          <ul
            className={cn(
              "absolute w-[min(320px,90%)] space-y-2 rounded-[22px] p-3",
              dark ? "glass-ink" : "glass shadow-(--shadow-lift)",
            )}
          >
            {step.detail.map((d, i) => (
              <motion.li
                key={d}
                initial={{ opacity: 0, x: 24, filter: "blur(6px)" }}
                whileInView={{ opacity: 1, x: 0, filter: "blur(0px)" }}
                viewport={{ once: true, margin: "-15%" }}
                transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1], delay: 0.25 + i * 0.12 }}
                className={cn(
                  "flex items-center gap-3 rounded-2xl px-3 py-3 text-[14px]",
                  dark ? "bg-white/[0.06] text-surface" : "bg-surface text-ink shadow-(--shadow-soft)",
                )}
              >
                <span className={cn("grid h-6 w-6 shrink-0 place-items-center rounded-full", dark ? "bg-ember text-white" : "bg-ink text-surface")}>
                  <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
                </span>
                {d}
              </motion.li>
            ))}
          </ul>
        </div>
      </motion.article>
    </div>
  );
}
