"use client";

import { motion } from "motion/react";
import { Check } from "lucide-react";
import { ButtonLink } from "@/components/ui/button";

const EASE = [0.22, 1, 0.36, 1] as const;

export function ComingSoon({
  eyebrow,
  title,
  accent,
  body,
  phase,
  items,
  icon,
}: {
  eyebrow: string;
  title: string;
  accent: string;
  body: string;
  phase: string;
  items: string[];
  icon: React.ReactNode;
}) {
  return (
    <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
      <section className="grain relative overflow-hidden rounded-[28px] border border-line bg-surface p-6 shadow-(--shadow-soft) md:p-10">
        <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-peach/40 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-10 h-60 w-60 rounded-full bg-dusk/30 blur-3xl" />
        <div className="relative">
          <span className="grid h-12 w-12 place-items-center rounded-2xl bg-ink text-surface">{icon}</span>
          <p className="eyebrow mt-6 text-ember">{eyebrow}</p>
          <motion.h1
            className="text-display mt-3 text-[clamp(2rem,4.6vw,3.6rem)]"
            initial={{ opacity: 0, y: 14, filter: "blur(8px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 0.9, ease: EASE }}
          >
            {title} <span className="serif-accent ember-text animate-sheen">{accent}</span>
          </motion.h1>
          <p className="mt-4 max-w-lg text-[15px] leading-relaxed text-ink-2">{body}</p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <ButtonLink href="/app" variant="secondary">Back to dashboard</ButtonLink>
            <span className="rounded-full bg-dusk-200/60 px-3 py-1.5 font-mono text-[11px] uppercase tracking-wider text-ink-2">
              Ships in {phase}
            </span>
          </div>
        </div>
      </section>
      <section className="rounded-[28px] border border-line bg-surface-2/70 p-6 md:p-8" aria-label="What's coming">
        <p className="eyebrow text-ink-3">What you&apos;ll be able to do</p>
        <ul className="mt-5 space-y-2.5">
          {items.map((it, i) => (
            <motion.li
              key={it}
              initial={{ opacity: 0, x: 16 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.15 + i * 0.07, duration: 0.7, ease: EASE }}
              className="flex items-start gap-3 rounded-2xl bg-surface px-4 py-3.5 text-[14px] shadow-(--shadow-soft)"
            >
              <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-ink text-surface">
                <Check className="h-3 w-3" strokeWidth={3} />
              </span>
              {it}
            </motion.li>
          ))}
        </ul>
      </section>
    </div>
  );
}
