"use client";

import { motion } from "motion/react";
import { ArrowRight, ArrowUpRight, Check, CircleAlert, Mic, Sparkles } from "lucide-react";
import Link from "next/link";
import { ButtonLink } from "@/components/ui/button";
import { Magnetic } from "@/components/motion/magnetic";
import { RevealText } from "@/components/motion/reveal";
import { SilkHorizon } from "./silk-horizon";

const EASE = [0.22, 1, 0.36, 1] as const;

const principles = ["Explainable matches", "Human-approved AI", "Your data, your call", "Free for talent"];

export function Hero() {
  return (
    <section className="px-2 pt-2 sm:px-3 sm:pt-3 md:px-5 md:pt-5" aria-label="Introduction">
      <div className="grain relative isolate flex min-h-[max(680px,calc(100svh-1rem))] flex-col overflow-hidden rounded-[28px] md:min-h-[max(760px,calc(100svh-2.5rem))] md:rounded-[36px]">
        <SilkHorizon className="-z-10" />
        {/* Reading veil: keeps copy crisp wherever the silk drifts */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(62%_42%_at_50%_34%,rgb(251_246_239/0.82),rgb(251_246_239/0.35)_55%,transparent_75%)]"
        />

        <div className="container-page flex flex-1 flex-col items-center pb-8 pt-28 text-center md:pt-36 xl:pt-40">
          <motion.div
            initial={{ opacity: 0, y: 14, filter: "blur(6px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 0.9, ease: EASE, delay: 0.1 }}
          >
            <Link
              href="#how"
              className="glass group inline-flex items-center gap-2 rounded-full py-1.5 pl-1.5 pr-3.5 text-[12.5px] text-ink-2 shadow-(--shadow-soft)"
            >
              <span className="inline-flex items-center gap-1 rounded-full bg-ink px-2.5 py-1 text-[11px] font-medium text-surface">
                <Sparkles className="h-3 w-3 text-ember-300" /> New
              </span>
              AI matching that explains itself
              <ArrowRight className="h-3.5 w-3.5 transition-transform duration-500 ease-(--ease-silk) group-hover:translate-x-1" />
            </Link>
          </motion.div>

          <RevealText
            as="h1"
            text={"Careers that *flow*\nwith you."}
            delay={0.2}
            stagger={0.08}
            className="text-display mt-7 text-[clamp(2.9rem,min(10.5vw,15.5vh),8.25rem)] text-ink"
          />

          <motion.p
            className="mt-6 max-w-[34rem] text-balance text-[15px] leading-relaxed text-ink-2 sm:text-[17px]"
            initial={{ opacity: 0, y: 16, filter: "blur(6px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 1, ease: EASE, delay: 0.75 }}
          >
            One home for jobs and freelance work. Nuvra reads your CV, explains every match, coaches your
            interviews — and never acts without your approval.
          </motion.p>

          <motion.div
            className="mt-9 flex w-full flex-col items-center justify-center gap-3 xs:w-auto xs:flex-row"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 1, ease: EASE, delay: 0.95 }}
          >
            <Magnetic strength={0.25} className="w-full xs:w-auto">
              <ButtonLink
                href="/register"
                size="lg"
                className="w-full xs:w-auto"
                iconRight={<ArrowUpRight className="h-[18px] w-[18px]" />}
              >
                Start for free
              </ButtonLink>
            </Magnetic>
            <ButtonLink href="/register?type=employer" size="lg" variant="ghost" className="w-full xs:w-auto">
              I&apos;m hiring
            </ButtonLink>
          </motion.div>

          {/* Floating product previews (clearly marked as illustrative) */}
          <div className="relative mt-auto hidden w-full max-w-6xl pt-14 xl:block">
            <MatchPreview />
            <CoachPreview />
          </div>

          <motion.ul
            className="mt-auto flex flex-wrap items-center justify-center gap-2 pt-12 md:mt-10 md:pt-0"
            initial="hidden"
            animate="show"
            variants={{ show: { transition: { staggerChildren: 0.08, delayChildren: 1.4 } } }}
          >
            {principles.map((p) => (
              <motion.li
                key={p}
                variants={{ hidden: { opacity: 0, y: 8 }, show: { opacity: 1, y: 0, transition: { duration: 0.7, ease: EASE } } }}
                className="glass flex items-center gap-2 rounded-full py-1.5 pl-1.5 pr-3 text-[12px] text-ink-2 shadow-(--shadow-soft)"
              >
                <span className="grid h-4 w-4 place-items-center rounded-full bg-ink text-surface">
                  <Check className="h-2.5 w-2.5" strokeWidth={3} />
                </span>
                {p}
              </motion.li>
            ))}
          </motion.ul>
        </div>
      </div>
    </section>
  );
}

function MatchPreview() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 40, rotate: -2, filter: "blur(10px)" }}
      animate={{ opacity: 1, y: 0, rotate: -2, filter: "blur(0px)" }}
      transition={{ duration: 1.2, ease: EASE, delay: 1.15 }}
      className="absolute bottom-6 left-0 w-[310px] lg:left-6"
    >
      <div className="glass animate-float rounded-[22px] p-4 text-left shadow-(--shadow-lift)" data-cursor-label="Demo">
        <div className="flex items-center justify-between">
          <span className="eyebrow text-ink-3">Match insight</span>
          <span className="rounded-full bg-success-soft px-2 py-0.5 text-[11px] font-medium text-success">Strong fit</span>
        </div>
        <p className="mt-2 text-[15px] font-medium tracking-[-0.02em]">Frontend Engineer · Remote</p>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {["React", "TypeScript", "Accessibility"].map((s) => (
            <span key={s} className="inline-flex items-center gap-1 rounded-full bg-ink px-2.5 py-1 text-[11px] text-surface">
              <Check className="h-3 w-3 text-ember-300" /> {s}
            </span>
          ))}
          <span className="inline-flex items-center gap-1 rounded-full border border-dashed border-ink-4 px-2.5 py-1 text-[11px] text-ink-2">
            <CircleAlert className="h-3 w-3 text-warning" /> GraphQL
          </span>
        </div>
        <p className="mt-3 text-[12px] leading-snug text-ink-3">
          3 of 4 required skills matched from your CV. GraphQL is listed as required — consider the 2-hour primer.
        </p>
      </div>
    </motion.div>
  );
}

function CoachPreview() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 40, rotate: 2.5, filter: "blur(10px)" }}
      animate={{ opacity: 1, y: 0, rotate: 2.5, filter: "blur(0px)" }}
      transition={{ duration: 1.2, ease: EASE, delay: 1.3 }}
      className="absolute bottom-10 right-0 w-[280px] lg:right-6"
    >
      <div
        className="glass-ink animate-float rounded-[22px] p-4 text-left text-surface shadow-(--shadow-lift) [animation-delay:-3s]"
        data-surface="dark"
        data-cursor-label="Demo"
      >
        <div className="flex items-center gap-2">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-ember">
            <Mic className="h-4 w-4" />
          </span>
          <div>
            <p className="text-[13px] font-medium">Interview coach</p>
            <p className="text-[11px] text-surface/60">Practice round · 4 questions</p>
          </div>
        </div>
        <div className="mt-4 flex h-9 items-center gap-[3px]">
          {Array.from({ length: 34 }).map((_, i) => (
            <span
              key={i}
              className="w-[3px] animate-[wave_1.6s_ease-in-out_infinite_alternate] rounded-full bg-surface/80"
              style={{
                height: `${(20 + Math.abs(Math.sin(i * 0.9)) * 80).toFixed(1)}%`,
                animationDelay: `${(i * 0.05).toFixed(2)}s`,
              }}
            />
          ))}
        </div>
        <p className="mt-3 text-[12px] leading-snug text-surface/70">
          &ldquo;Walk me through a component you made accessible.&rdquo;
        </p>
        <style>{`@keyframes wave { from { transform: scaleY(.35) } to { transform: scaleY(1) } }`}</style>
      </div>
    </motion.div>
  );
}
