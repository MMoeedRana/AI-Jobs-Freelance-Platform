"use client";

import { AnimatePresence, motion } from "motion/react";
import { Flag, Plus, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, SelectField, TextArea, toast } from "@/components/ui/kit";
import { monogram, orgTone } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { OrgPublic, Skill, SkillMatch } from "@/lib/types";
import { errorMessage } from "@/lib/use-api";
import { cn } from "@/lib/utils";

export function OrgAvatar({ org, size = "md" }: { org: Pick<OrgPublic, "name" | "id">; size?: "sm" | "md" | "lg" }) {
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center bg-gradient-to-br font-semibold text-surface shadow-(--shadow-soft)",
        orgTone(org.id),
        size === "sm" ? "h-9 w-9 rounded-xl text-[12px]" : size === "lg" ? "h-16 w-16 rounded-[20px] text-[19px]" : "h-12 w-12 rounded-2xl text-[14px]",
      )}
      aria-hidden
    >
      {monogram(org.name) || "·"}
    </span>
  );
}

/**
 * Explainable match: a ring showing the share of required skills the person lists,
 * with the exact matched / missing skills one tap away. Deterministic — no AI involved.
 */
export function MatchMeter({ match, size = 56, showDetail = true }: { match: SkillMatch; size?: number; showDetail?: boolean }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const r = size / 2 - 5;
  const c = 2 * Math.PI * r;
  const tone = match.score >= 75 ? "text-success" : match.score >= 40 ? "text-ember" : "text-ink-3";
  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => showDetail && setOpen((o) => !o)}
        onBlur={() => setOpen(false)}
        aria-expanded={showDetail ? open : undefined}
        aria-controls={showDetail ? id : undefined}
        aria-label={`Skill match ${match.score}%. ${match.explanation}`}
        className="group relative grid place-items-center rounded-full"
        style={{ width: size, height: size }}
      >
        <svg width={size} height={size} className="-rotate-90">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="currentColor" strokeWidth={4} className="text-ink/[0.07]" />
          <motion.circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="currentColor"
            strokeWidth={4}
            strokeLinecap="round"
            className={tone}
            strokeDasharray={c}
            initial={{ strokeDashoffset: c }}
            animate={{ strokeDashoffset: c * (1 - match.score / 100) }}
            transition={{ duration: 1.4, ease: [0.22, 1, 0.36, 1], delay: 0.2 }}
          />
        </svg>
        <span className="absolute text-[13px] font-semibold tabular-nums tracking-[-0.03em]">
          {match.score}
          <span className="text-[9px] text-ink-3">%</span>
        </span>
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            id={id}
            role="tooltip"
            initial={{ opacity: 0, y: -4, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.97 }}
            transition={{ duration: 0.22 }}
            className="absolute right-0 top-[calc(100%+8px)] z-40 w-64 rounded-3xl border border-line bg-surface p-4 text-left shadow-(--shadow-lift)"
          >
            <MatchDetail match={match} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function MatchDetail({ match }: { match: SkillMatch }) {
  return (
    <div>
      <p className="text-[13px] leading-snug text-ink-2">{match.explanation}</p>
      {match.matched.length > 0 && (
        <div className="mt-3">
          <p className="eyebrow text-[10px] text-success">You have</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {match.matched.map((s) => (
              <span key={s} className="rounded-full bg-success-soft px-2 py-0.5 text-[11.5px] text-success">{s}</span>
            ))}
            {match.nice_matched.map((s) => (
              <span key={s} className="rounded-full bg-dusk-200/70 px-2 py-0.5 text-[11.5px] text-tide">+ {s}</span>
            ))}
          </div>
        </div>
      )}
      {match.missing.length > 0 && (
        <div className="mt-3">
          <p className="eyebrow text-[10px] text-ink-3">To strengthen</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {match.missing.map((s) => (
              <span key={s} className="rounded-full border border-dashed border-line-strong px-2 py-0.5 text-[11.5px] text-ink-2">{s}</span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** Chip input with taxonomy autocomplete. Unknown skills are allowed (server normalises them). */
export function SkillInput({
  label,
  value,
  onChange,
  max = 20,
  placeholder = "Type a skill and press Enter",
  hint,
  tone = "ink",
}: {
  label: string;
  value: string[];
  onChange: (v: string[]) => void;
  max?: number;
  placeholder?: string;
  hint?: string;
  tone?: "ink" | "soft";
}) {
  const [text, setText] = useState("");
  const [suggestions, setSuggestions] = useState<Skill[]>([]);
  const [active, setActive] = useState(0);
  const [focused, setFocused] = useState(false);
  const inputId = useId();
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const q = text.trim();
    if (!q) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- clear stale suggestions when input empties
      setSuggestions([]);
      return;
    }
    const ctrl = new AbortController();
    const t = window.setTimeout(() => {
      marketApi
        .skills(q, ctrl.signal)
        .then((s) => {
          setSuggestions(s.filter((x) => !value.some((v) => v.toLowerCase() === x.name.toLowerCase())));
          setActive(0);
        })
        .catch(() => {});
    }, 160);
    return () => {
      ctrl.abort();
      window.clearTimeout(t);
    };
  }, [text, value]);

  const add = (name: string) => {
    const clean = name.trim().replace(/\s+/g, " ").slice(0, 80);
    if (!clean || value.length >= max || value.some((v) => v.toLowerCase() === clean.toLowerCase())) return;
    onChange([...value, clean]);
    setText("");
    setSuggestions([]);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" && suggestions.length) {
      e.preventDefault();
      setActive((a) => (a + 1) % suggestions.length);
    } else if (e.key === "ArrowUp" && suggestions.length) {
      e.preventDefault();
      setActive((a) => (a - 1 + suggestions.length) % suggestions.length);
    } else if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      add(suggestions[active]?.name ?? text);
    } else if (e.key === "Backspace" && !text && value.length) {
      onChange(value.slice(0, -1));
    }
  };

  const open = focused && suggestions.length > 0;
  return (
    <div>
      <label htmlFor={inputId} className="mb-1.5 flex items-baseline justify-between text-[13px] font-medium text-ink-2">
        <span>{label}</span>
        <span className="text-[11.5px] font-normal tabular-nums text-ink-4">
          {value.length}/{max}
        </span>
      </label>
      <div
        className="relative flex min-h-12 flex-wrap items-center gap-1.5 rounded-2xl border border-line bg-surface-2 px-2 py-2 transition-[border-color,box-shadow] focus-within:border-ember focus-within:bg-surface focus-within:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]"
        onClick={() => inputRef.current?.focus()}
      >
        <AnimatePresence initial={false}>
          {value.map((s) => (
            <motion.span
              key={s}
              layout
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.8 }}
              transition={{ type: "spring", stiffness: 500, damping: 32 }}
              className={cn(
                "inline-flex h-8 items-center gap-1 rounded-full pl-3 pr-1 text-[13px]",
                tone === "ink" ? "bg-ink text-surface" : "bg-dusk-200/70 text-ink",
              )}
            >
              {s}
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onChange(value.filter((v) => v !== s));
                }}
                aria-label={`Remove ${s}`}
                className="grid h-6 w-6 place-items-center rounded-full transition-colors hover:bg-surface/20"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </motion.span>
          ))}
        </AnimatePresence>
        <input
          ref={inputRef}
          id={inputId}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          onFocus={() => setFocused(true)}
          onBlur={() => window.setTimeout(() => setFocused(false), 120)}
          placeholder={value.length >= max ? "Limit reached" : value.length ? "" : placeholder}
          disabled={value.length >= max}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          className="h-8 min-w-[8rem] flex-1 bg-transparent px-2 text-[14.5px] outline-none placeholder:text-ink-4"
        />
        <AnimatePresence>
          {open && (
            <motion.ul
              id={listId}
              role="listbox"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              className="absolute inset-x-0 top-[calc(100%+6px)] z-40 max-h-64 overflow-y-auto rounded-3xl border border-line bg-surface p-1.5 shadow-(--shadow-lift)"
              data-lenis-prevent
            >
              {suggestions.map((s, i) => (
                <li key={s.id} role="option" aria-selected={i === active}>
                  <button
                    type="button"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => add(s.name)}
                    className={cn("flex w-full items-center justify-between rounded-2xl px-3 py-2 text-left text-[14px]", i === active ? "bg-surface-2" : "")}
                  >
                    {s.name}
                    <span className="text-[11px] capitalize text-ink-4">{s.category.replace("_", " ")}</span>
                  </button>
                </li>
              ))}
            </motion.ul>
          )}
        </AnimatePresence>
      </div>
      {hint && <p className="pt-1.5 text-[12.5px] text-ink-3">{hint}</p>}
      {text.trim() && !open && (
        <button type="button" onClick={() => add(text)} className="mt-1.5 inline-flex items-center gap-1 text-[12.5px] text-ember-600">
          <Plus className="h-3.5 w-3.5" /> Add “{text.trim()}”
        </button>
      )}
    </div>
  );
}

const REASONS = [
  { value: "scam", label: "Scam or asks for payment" },
  { value: "misleading", label: "Misleading details" },
  { value: "discrimination", label: "Discriminatory content" },
  { value: "spam", label: "Spam or duplicate" },
  { value: "harassment", label: "Harassment" },
  { value: "other", label: "Something else" },
];

export function ReportButton({ targetType, targetId, label = "Report" }: { targetType: "job" | "project" | "user" | "organization" | "message"; targetId: string; label?: string }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("scam");
  const [details, setDetails] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      await marketApi.report({ target_type: targetType, target_id: targetId, reason, details: details.trim() || undefined });
      toast("Thanks — our trust team will review this.");
      setOpen(false);
      setDetails("");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center gap-1.5 text-[12.5px] text-ink-3 transition-colors hover:text-danger">
        <Flag className="h-3.5 w-3.5" /> {label}
      </button>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title="Report this listing"
        description="Reports are confidential. A moderator reviews every one."
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button variant="primary" loading={busy} onClick={() => void submit()}>Send report</Button>
          </>
        }
      >
        <div className="space-y-4">
          <SelectField label="What's wrong?" value={reason} onChange={(e) => setReason(e.target.value)} options={REASONS} />
          <TextArea label="Details" optional maxLength={2000} count value={details} onChange={(e) => setDetails(e.target.value)} placeholder="Anything that helps us review quickly" />
        </div>
      </Dialog>
    </>
  );
}
