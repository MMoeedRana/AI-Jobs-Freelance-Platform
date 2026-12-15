"use client";

import { motion } from "motion/react";
import { BookOpen, FileText, Scale, ShieldAlert, Sparkles } from "lucide-react";
import Link from "next/link";
import { Fragment } from "react";
import { Badge, EASE } from "@/components/ui/kit";
import { type Passage, type RunBrief, SOURCE_LABEL, STATUS_LABEL, type Usage } from "@/lib/ai";
import type { Tone } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATUS_TONE: Record<RunBrief["status"], Tone> = {
  running: "dusk",
  awaiting_approval: "warning",
  awaiting_input: "dusk",
  completed: "success",
  failed: "danger",
  cancelled: "neutral",
};

export function RunStatusBadge({ status }: { status: RunBrief["status"] }) {
  return (
    <Badge tone={STATUS_TONE[status]} dot>
      {STATUS_LABEL[status]}
    </Badge>
  );
}

export function ModeBadge({ mode }: { mode: RunBrief["mode"] }) {
  if (!mode) return null;
  return mode === "llm" ? (
    <Badge tone="ember">
      <Sparkles className="h-3 w-3" /> AI model
    </Badge>
  ) : mode === "mixed" ? (
    <Badge tone="dusk">AI model + rules</Badge>
  ) : (
    <Badge>Rules only · no AI model</Badge>
  );
}

const SOURCE_ICON = { help: BookOpen, policy: Scale, career_guide: BookOpen, resume: FileText } as const;

/** Renders text with [S1] / [E2] markers as small chips that point at the matching source. */
export function CitedText({ text, prefix, onCite, className }: { text: string; prefix: "S" | "E"; onCite?: (id: string) => void; className?: string }) {
  const re = new RegExp(`\\[(${prefix}\\d+)\\]`, "g");
  const parts = text.split(re);
  return (
    <div className={cn("whitespace-pre-line", className)}>
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <button
            key={i}
            type="button"
            onClick={() => onCite?.(part)}
            className="mx-0.5 inline-flex h-5 -translate-y-px items-center rounded-full bg-ember-100 px-1.5 align-middle font-mono text-[10.5px] font-medium text-ember-600 transition-colors hover:bg-ember hover:text-white"
            aria-label={`Source ${part}`}
          >
            {part}
          </button>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </div>
  );
}

export function SourceCard({ passage, index = 0, highlighted }: { passage: Passage; index?: number; highlighted?: boolean }) {
  const Icon = SOURCE_ICON[passage.source_type] ?? BookOpen;
  const body = (
    <motion.div
      id={`src-${passage.chunk_id}`}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.05 * index, duration: 0.5, ease: EASE }}
      className={cn(
        "group h-full rounded-[20px] border bg-surface p-3.5 transition-[border-color,box-shadow,transform] duration-500 ease-(--ease-silk)",
        highlighted ? "border-ember shadow-(--shadow-ember)" : "border-line hover:-translate-y-0.5 hover:shadow-(--shadow-soft)",
      )}
    >
      <div className="flex items-center gap-2 text-[11.5px] text-ink-3">
        <span className="rounded-full bg-ember-100 px-1.5 font-mono text-[10.5px] font-medium text-ember-600">{passage.id}</span>
        <Icon className="h-3.5 w-3.5" />
        <span className="truncate">{SOURCE_LABEL[passage.source_type]}</span>
        {passage.flagged && (
          <span className="ml-auto inline-flex items-center gap-1 text-warning" title="This passage contains text that looks like instructions. It was treated as data only.">
            <ShieldAlert className="h-3.5 w-3.5" /> Flagged
          </span>
        )}
      </div>
      <p className="mt-1.5 line-clamp-2 text-[13.5px] font-medium leading-snug group-hover:text-ember-600">{passage.section}</p>
      {passage.content && <p className="mt-1 line-clamp-3 text-[12.5px] leading-relaxed text-ink-2">{passage.content}</p>}
    </motion.div>
  );
  return passage.link ? (
    <Link href={passage.link} className="block h-full rounded-[20px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember">
      {body}
    </Link>
  ) : (
    body
  );
}

export function UsageMeter({ usage, className }: { usage: Usage; className?: string }) {
  const pct = Math.min(100, Math.round((usage.runs / Math.max(1, usage.run_limit)) * 100));
  const left = Math.max(0, usage.run_limit - usage.runs);
  return (
    <div className={className}>
      <div className="flex items-baseline justify-between text-[12.5px]">
        <span className="text-ink-3">AI tasks today</span>
        <span className="tabular-nums text-ink-2">
          {usage.runs} / {usage.run_limit}
        </span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink/[0.06]">
        <motion.div
          className={cn("h-full rounded-full", pct > 85 ? "bg-warning" : "bg-gradient-to-r from-dusk via-peach to-ember")}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 1, ease: EASE }}
        />
      </div>
      <p className="mt-1.5 text-[11.5px] text-ink-4">
        {left} left · resets {new Date(usage.resets_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
      </p>
    </div>
  );
}

export function duration(ms: number | null | undefined) {
  if (ms === null || ms === undefined) return "—";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
