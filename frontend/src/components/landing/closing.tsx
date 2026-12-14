"use client";

import { LayoutGroup, motion } from "motion/react";
import { ArrowUpRight, Eye, Fingerprint, Scale, Zap } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { LogoMark } from "@/components/brand/logo";
import { ButtonLink } from "@/components/ui/button";
import { Magnetic } from "@/components/motion/magnetic";
import { FadeIn, RevealText } from "@/components/motion/reveal";
import { cn, prefersReducedMotion } from "@/lib/utils";

/* ── Employers: live pipeline preview ────────────────────────────────── */

const STAGES = ["New", "In review", "Shortlisted", "Interview"] as const;
type Candidate = { id: string; name: string; role: string; stage: number; hue: string };

const START: Candidate[] = [
  { id: "a", name: "Hira S.", role: "Product designer", stage: 0, hue: "bg-dusk" },
  { id: "b", name: "Omar F.", role: "Backend engineer", stage: 0, hue: "bg-peach" },
  { id: "c", name: "Sana K.", role: "Data analyst", stage: 1, hue: "bg-ember-300" },
  { id: "d", name: "Bilal A.", role: "iOS developer", stage: 2, hue: "bg-tide" },
  { id: "e", name: "Zara M.", role: "Content lead", stage: 3, hue: "bg-ember" },
];

export function Employers() {
  const [cands, setCands] = useState(START);

  useEffect(() => {
    if (prefersReducedMotion()) return;
    const id = setInterval(() => {
      setCands((prev) => {
        const movable = prev.filter((c) => c.stage < STAGES.length - 1);
        if (!movable.length) return START;
        const pick = movable[Math.floor(Math.random() * movable.length)]!;
        return prev.map((c) => (c.id === pick.id ? { ...c, stage: c.stage + 1 } : c));
      });
    }, 2200);
    return () => clearInterval(id);
  }, []);

  return (
    <section id="employers" className="container-page scroll-mt-24 py-16 md:py-28" aria-labelledby="employers-title">
      <div className="grid items-center gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:gap-16">
        <div>
          <p className="eyebrow text-ember">For employers & clients</p>
          <RevealText
            id="employers-title"
            as="h2"
            text={"Hire with *evidence*,\nnot instinct."}
            className="text-display mt-4 text-[clamp(2.2rem,5.6vw,4.75rem)]"
          />
          <p className="mt-6 max-w-lg text-[15px] leading-relaxed text-ink-2 md:text-base">
            A multi-tenant workspace for your whole team: publish roles and projects, collaborate on
            applicants with private notes, and move candidates through a pipeline where every decision stays
            human — and auditable.
          </p>
          <ul className="mt-8 grid gap-3 xs:grid-cols-2">
            {["Team roles & permissions", "Custom pipeline stages", "Evidence-linked AI summaries", "Full audit trail"].map((t) => (
              <li key={t} className="flex items-center gap-2.5 text-[14px]">
                <span className="h-1.5 w-1.5 rounded-full bg-ember" /> {t}
              </li>
            ))}
          </ul>
          <div className="mt-9">
            <Magnetic>
              <ButtonLink href="/register?type=employer" size="lg" iconRight={<ArrowUpRight className="h-[18px] w-[18px]" />}>
                Open a hiring workspace
              </ButtonLink>
            </Magnetic>
          </div>
        </div>

        <FadeIn>
          <div className="rounded-[28px] border border-line bg-surface p-3 shadow-(--shadow-lift) sm:p-4" data-cursor-label="Demo">
            <div className="flex items-center justify-between px-2 pb-3 pt-1">
              <p className="text-[13px] font-medium">Senior Product Designer · pipeline</p>
              <span className="rounded-full bg-surface-2 px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-ink-3">
                Sample data
              </span>
            </div>
            <LayoutGroup>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {STAGES.map((stage, si) => (
                  <div key={stage} className="min-h-[150px] rounded-[18px] bg-surface-2 p-2 sm:min-h-[280px]">
                    <p className="flex items-center justify-between px-1.5 pb-2 pt-1 text-[11.5px] font-medium text-ink-2">
                      {stage}
                      <span className="text-ink-4">{cands.filter((c) => c.stage === si).length}</span>
                    </p>
                    <div className="space-y-2">
                      {cands
                        .filter((c) => c.stage === si)
                        .map((c) => (
                          <motion.div
                            layout
                            layoutId={c.id}
                            key={c.id}
                            transition={{ type: "spring", stiffness: 260, damping: 28 }}
                            className="rounded-xl bg-surface p-2.5 shadow-(--shadow-soft)"
                          >
                            <div className="flex items-center gap-2">
                              <span className={cn("h-6 w-6 shrink-0 rounded-full", c.hue)} />
                              <div className="min-w-0">
                                <p className="truncate text-[12px] font-medium">{c.name}</p>
                                <p className="truncate text-[10.5px] text-ink-3">{c.role}</p>
                              </div>
                            </div>
                          </motion.div>
                        ))}
                    </div>
                  </div>
                ))}
              </div>
            </LayoutGroup>
          </div>
        </FadeIn>
      </div>
    </section>
  );
}

/* ── Principles ──────────────────────────────────────────────────────── */

const principles = [
  { icon: Scale, title: "Humans decide", body: "No automated hiring, rejection or ranking without meaningful human review." },
  { icon: Eye, title: "No black boxes", body: "Scores come with factors, uncertainty and a way to correct them." },
  { icon: Fingerprint, title: "Your data, your call", body: "Granular consent, export and deletion. No sensitive-trait inference — ever." },
  { icon: Zap, title: "Works without AI", body: "If an AI provider is down, search, apply and hire keep working." },
];

export function Principles() {
  return (
    <section className="container-page py-10 md:py-16" aria-labelledby="principles-title">
      <div className="rounded-[28px] border border-line bg-surface-2/70 p-6 md:p-10">
        <h2 id="principles-title" className="eyebrow text-ink-3">
          Our AI principles
        </h2>
        <ul className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-4 lg:gap-8">
          {principles.map((p, i) => (
            <FadeIn as="li" key={p.title} delay={i * 0.06}>
              <p.icon className="h-5 w-5 text-ember" />
              <h3 className="mt-4 text-[1.15rem] font-medium tracking-[-0.03em]">{p.title}</h3>
              <p className="mt-2 text-[14px] leading-relaxed text-ink-2">{p.body}</p>
            </FadeIn>
          ))}
        </ul>
      </div>
    </section>
  );
}

/* ── Final CTA ───────────────────────────────────────────────────────── */

export function FinalCta() {
  return (
    <section className="px-2 py-10 sm:px-3 md:px-5 md:py-16" aria-labelledby="cta-title">
      <div className="grain relative isolate overflow-hidden rounded-[28px] px-6 py-20 text-center md:rounded-[36px] md:py-32">
        <div className="absolute inset-0 -z-10 bg-[radial-gradient(70%_90%_at_50%_120%,#ff5f2e_0%,#ffb58a_38%,transparent_70%),radial-gradient(60%_60%_at_10%_10%,#dcd9f2_0%,transparent_60%),linear-gradient(180deg,#fbf6ef,#f6e4d6)]" />
        <div className="absolute left-1/2 top-[62%] -z-10 h-px w-[90%] -translate-x-1/2 bg-gradient-to-r from-transparent via-ink/20 to-transparent" />
        <p className="eyebrow text-ink-2">The next chapter</p>
        <RevealText
          id="cta-title"
          as="h2"
          text={"Let's build\n*what's next.*"}
          className="text-display mt-5 text-[clamp(2.6rem,8vw,6.5rem)]"
        />
        <p className="mx-auto mt-6 max-w-md text-[15px] leading-relaxed text-ink-2 md:text-base">
          Free for talent. Simple for teams. Create your account in under a minute.
        </p>
        <div className="mt-10 flex flex-col items-center justify-center gap-3 xs:flex-row">
          <Magnetic>
            <ButtonLink href="/register" size="lg" iconRight={<ArrowUpRight className="h-[18px] w-[18px]" />}>
              Create free account
            </ButtonLink>
          </Magnetic>
          <ButtonLink href="/login" size="lg" variant="light">
            Sign in
          </ButtonLink>
        </div>
      </div>
    </section>
  );
}

/* ── Footer ──────────────────────────────────────────────────────────── */

const footer = [
  { title: "Platform", links: [["Find work", "/#features"], ["Hire talent", "/#employers"], ["AI studio", "/#agents"], ["How it works", "/#how"]] },
  { title: "Account", links: [["Create account", "/register"], ["Sign in", "/login"], ["Reset password", "/forgot-password"]] },
  { title: "Trust", links: [["AI principles", "/#agents"], ["Privacy (draft)", "/#"], ["Terms (draft)", "/#"]] },
] as const;

export function SiteFooter() {
  return (
    <footer className="container-page pb-10 pt-10 md:pt-16">
      <div className="grid gap-10 border-t border-line pt-10 md:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div>
          <Link href="/" className="inline-flex items-center gap-2.5" aria-label="Nuvra home">
            <LogoMark />
            <span className="text-[1.35rem] font-semibold tracking-[-0.05em]">nuvra</span>
          </Link>
          <p className="mt-4 max-w-xs text-[13.5px] leading-relaxed text-ink-3">
            An AI-powered jobs & freelancing platform. Working title — product in active development.
          </p>
        </div>
        {footer.map((col) => (
          <div key={col.title}>
            <p className="eyebrow text-ink-3">{col.title}</p>
            <ul className="mt-4 space-y-2.5">
              {col.links.map(([label, href]) => (
                <li key={label}>
                  <Link href={href} className="group inline-flex items-center gap-1 text-[14px] text-ink-2 transition-colors hover:text-ink">
                    <span className="bg-[linear-gradient(currentColor,currentColor)] bg-[length:0%_1px] bg-left-bottom bg-no-repeat pb-0.5 transition-[background-size] duration-500 ease-(--ease-silk) group-hover:bg-[length:100%_1px]">
                      {label}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="mt-12 flex flex-col gap-2 text-[12.5px] text-ink-3 sm:flex-row sm:items-center sm:justify-between">
        <p>© 2026 Nuvra. All rights reserved.</p>
        <p className="font-mono text-[11px] uppercase tracking-[0.16em]">Phase 1 · Foundation build</p>
      </div>
    </footer>
  );
}
