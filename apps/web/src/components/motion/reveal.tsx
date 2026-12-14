"use client";

import { motion, useInView, type Variants } from "motion/react";
import { useRef } from "react";
import { cn } from "@/lib/utils";

const EASE = [0.22, 1, 0.36, 1] as const;

/**
 * "Focus pull" headline: each word rises out of a soft blur, like a lens finding focus.
 * Wrap a word in *asterisks* to render it as the serif-italic ember accent.
 */
export function RevealText({
  text,
  as: Tag = "h2",
  className,
  delay = 0,
  stagger = 0.06,
  once = true,
  id,
}: {
  id?: string;
  text: string;
  as?: "h1" | "h2" | "h3" | "p" | "span";
  className?: string;
  delay?: number;
  stagger?: number;
  once?: boolean;
}) {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once, margin: "0px 0px -10% 0px" });
  const lines = text.split("\n");
  let index = 0;

  const word: Variants = {
    hidden: { y: "0.55em", opacity: 0, filter: "blur(10px)" },
    show: (i: number) => ({
      y: "0em",
      opacity: 1,
      filter: "blur(0px)",
      transition: { duration: 1.05, ease: EASE, delay: delay + i * stagger },
    }),
  };

  const MotionTag = motion[Tag];
  return (
    <MotionTag
      ref={ref as never}
      id={id}
      className={className}
      initial="hidden"
      animate={inView ? "show" : "hidden"}
      aria-label={text.replace(/\*/g, "").replace(/\n/g, " ")}
    >
      {lines.map((line, li) => (
        <span key={li} className="block" aria-hidden>
          {line.split(" ").map((raw, wi) => {
            const accent = raw.startsWith("*") && raw.replace(/[.,!?]$/, "").endsWith("*");
            const clean = raw.replace(/\*/g, "");
            const i = index++;
            return (
              <span key={wi} className="inline-block overflow-visible pb-[0.08em] align-bottom">
                <motion.span
                  custom={i}
                  variants={word}
                  className={cn(
                    "inline-block will-change-[transform,filter]",
                    accent && "serif-accent ember-text animate-sheen pr-[0.06em]",
                  )}
                >
                  {clean}
                </motion.span>
                {wi < line.split(" ").length - 1 ? " " : ""}
              </span>
            );
          })}
        </span>
      ))}
    </MotionTag>
  );
}

/** Generic fade/rise on enter-viewport. */
export function FadeIn({
  children,
  className,
  delay = 0,
  y = 28,
  as = "div",
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
  y?: number;
  as?: "div" | "section" | "li" | "article";
}) {
  const Comp = motion[as];
  return (
    <Comp
      className={className}
      initial={{ opacity: 0, y, filter: "blur(6px)" }}
      whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      viewport={{ once: true, margin: "0px 0px -8% 0px" }}
      transition={{ duration: 0.9, ease: EASE, delay }}
    >
      {children}
    </Comp>
  );
}
