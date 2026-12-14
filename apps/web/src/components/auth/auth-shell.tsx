"use client";

import { motion } from "motion/react";
import { ShieldCheck, Sparkles, Fingerprint } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { SilkHorizon } from "@/components/landing/silk-horizon";

const points = [
  { icon: Sparkles, text: "Explainable job & project matches" },
  { icon: ShieldCheck, text: "AI that asks before it acts" },
  { icon: Fingerprint, text: "Your documents, your consent" },
];

export function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <div className="flex flex-col px-5 py-6 xs:px-8 md:px-14 md:py-10">
        <div className="flex items-center justify-between">
          <Logo />
          <Link href="/" className="text-[13px] text-ink-3 transition-colors hover:text-ink">
            ← Back to site
          </Link>
        </div>
        <main id="main" className="flex flex-1 items-center justify-center py-10">
          <motion.div
            className="w-full max-w-[440px]"
            initial={{ opacity: 0, y: 18, filter: "blur(8px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
          >
            {children}
          </motion.div>
        </main>
        <p className="text-center text-[12px] text-ink-4">
          Protected by Argon2id hashing, HttpOnly sessions and CSRF tokens.
        </p>
      </div>

      <aside className="relative hidden p-4 lg:block" aria-hidden>
        <div className="grain sticky top-4 h-[calc(100svh-2rem)] overflow-hidden rounded-[32px]">
          <SilkHorizon />
          <div className="absolute inset-0 flex flex-col justify-between p-10 xl:p-14">
            <p className="eyebrow text-ink-2">Nuvra · careers that flow</p>
            <div>
              <p className="text-display max-w-md text-[clamp(2.4rem,3.6vw,3.6rem)] text-ink">
                Work that <span className="serif-accent ember-text animate-sheen">finds</span> you,
                <br /> on your terms.
              </p>
              <ul className="mt-8 space-y-2.5">
                {points.map((p, i) => (
                  <motion.li
                    key={p.text}
                    initial={{ opacity: 0, x: 18 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.5 + i * 0.1, duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
                    className="glass flex w-fit items-center gap-2.5 rounded-full py-2 pl-2 pr-4 text-[13.5px] shadow-(--shadow-soft)"
                  >
                    <span className="grid h-7 w-7 place-items-center rounded-full bg-ink text-surface">
                      <p.icon className="h-3.5 w-3.5" />
                    </span>
                    {p.text}
                  </motion.li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}

export function AuthHeading({ eyebrow, title, sub }: { eyebrow: string; title: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="mb-8">
      <p className="eyebrow text-ember">{eyebrow}</p>
      <h1 className="text-display mt-3 text-[clamp(2.1rem,6vw,2.9rem)]">{title}</h1>
      {sub && <p className="mt-3 text-[15px] leading-relaxed text-ink-2">{sub}</p>}
    </div>
  );
}
