"use client";

import { AnimatePresence, motion } from "motion/react";
import { CircleAlert, CircleCheck, Info, X } from "lucide-react";
import Link from "next/link";
import { forwardRef, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { useLenis } from "@/components/motion/smooth-scroll";
import type { Tone } from "@/lib/format";
import { cn } from "@/lib/utils";

export const EASE = [0.22, 1, 0.36, 1] as const;

/* ── Surfaces ─────────────────────────────────────────────────────────────── */

export function Card({
  className,
  children,
  as: As = "section",
  ...rest
}: React.HTMLAttributes<HTMLElement> & { as?: "section" | "div" | "article" | "aside" }) {
  return (
    <As className={cn("rounded-[28px] border border-line bg-surface shadow-(--shadow-soft)", className)} {...rest}>
      {children}
    </As>
  );
}

export function PageHeader({
  eyebrow,
  title,
  accent,
  description,
  actions,
  children,
}: {
  eyebrow?: string;
  title: string;
  accent?: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        {eyebrow && <p className="eyebrow text-ember">{eyebrow}</p>}
        <motion.h1
          className="text-display mt-2 text-[clamp(2rem,4.6vw,3.4rem)]"
          initial={{ opacity: 0, y: 14, filter: "blur(8px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ duration: 0.9, ease: EASE }}
        >
          {title} {accent && <span className="serif-accent ember-text animate-sheen">{accent}</span>}
        </motion.h1>
        {description && (
          <motion.p
            className="mt-2 max-w-2xl text-[14.5px] leading-relaxed text-ink-2"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.25, duration: 0.8 }}
          >
            {description}
          </motion.p>
        )}
        {children}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

const toneClass: Record<Tone, string> = {
  neutral: "bg-ink/[0.06] text-ink-2",
  ember: "bg-ember-100 text-ember-600",
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  danger: "bg-danger-soft text-danger",
  dusk: "bg-dusk-200/70 text-tide",
  ink: "bg-ink text-surface",
};

export function Badge({
  tone = "neutral",
  children,
  dot,
  className,
}: {
  tone?: Tone;
  children: React.ReactNode;
  dot?: boolean;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-[11.5px] font-medium tracking-[-0.005em] whitespace-nowrap",
        toneClass[tone],
        className,
      )}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

export function DemoBadge() {
  return (
    <Badge tone="dusk" className="font-mono uppercase tracking-wider">
      Demo
    </Badge>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-2xl bg-ink/[0.06]", className)} aria-hidden />;
}

export function ListSkeleton({ rows = 4, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-3", className)} aria-busy="true" aria-live="polite">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-28 rounded-[24px]" />
      ))}
      <span className="sr-only">Loading</span>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  body,
  action,
  className,
}: {
  icon: React.ReactNode;
  title: string;
  body?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, ease: EASE }}
      className={cn(
        "grain relative grid place-items-center overflow-hidden rounded-[28px] border border-dashed border-line-strong bg-surface-2/60 px-6 py-14 text-center",
        className,
      )}
    >
      <div className="pointer-events-none absolute -right-16 -top-16 h-48 w-48 rounded-full bg-peach/30 blur-3xl" />
      <div className="relative max-w-sm">
        <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-ink text-surface shadow-(--shadow-ink)">{icon}</span>
        <h3 className="mt-5 text-[19px] font-medium tracking-[-0.02em]">{title}</h3>
        {body && <p className="mt-1.5 text-[14px] leading-relaxed text-ink-2">{body}</p>}
        {action && <div className="mt-5 flex justify-center">{action}</div>}
      </div>
    </motion.div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-start gap-3 rounded-[24px] bg-danger-soft px-5 py-4 text-[14px] text-danger sm:flex-row sm:items-center sm:justify-between">
      <span className="flex items-center gap-2">
        <CircleAlert className="h-4 w-4 shrink-0" /> {message}
      </span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="rounded-full bg-surface px-4 py-1.5 text-[13px] font-medium text-ink shadow-(--shadow-soft)">
          Try again
        </button>
      )}
    </div>
  );
}

export function StatTile({
  label,
  value,
  hint,
  href,
  tone = "neutral",
  index = 0,
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
  href?: string;
  tone?: "neutral" | "ember" | "ink";
  index?: number;
}) {
  const body = (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.08 * index, duration: 0.7, ease: EASE }}
      className={cn(
        "group relative h-full overflow-hidden rounded-[24px] border p-4 transition-[transform,box-shadow] duration-500 ease-(--ease-silk) sm:p-5",
        href && "hover:-translate-y-0.5 hover:shadow-(--shadow-lift)",
        tone === "ink" ? "border-transparent bg-ink text-surface shadow-(--shadow-ink)" : tone === "ember" ? "border-transparent bg-ember text-white shadow-(--shadow-ember)" : "border-line bg-surface shadow-(--shadow-soft)",
      )}
      data-surface={tone === "neutral" ? undefined : "dark"}
    >
      <p className={cn("text-[12.5px]", tone === "neutral" ? "text-ink-3" : "text-current/70")}>{label}</p>
      <p className="mt-2 text-[clamp(1.6rem,3vw,2.2rem)] font-medium leading-none tracking-[-0.04em] tabular-nums">{value}</p>
      {hint && <p className={cn("mt-2 text-[12px]", tone === "neutral" ? "text-ink-3" : "text-current/70")}>{hint}</p>}
    </motion.div>
  );
  return href ? (
    <Link href={href} className="block h-full rounded-[24px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember">
      {body}
    </Link>
  ) : (
    body
  );
}

/* ── Inputs ───────────────────────────────────────────────────────────────── */

const control =
  "w-full rounded-2xl border border-line bg-surface-2 px-4 text-[15px] text-ink outline-none transition-[border-color,background-color,box-shadow] duration-300 placeholder:text-ink-4 hover:border-line-strong focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)] disabled:opacity-60 aria-[invalid=true]:border-danger";

export function FieldLabel({ htmlFor, children, optional }: { htmlFor: string; children: React.ReactNode; optional?: boolean }) {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 flex items-baseline justify-between text-[13px] font-medium text-ink-2">
      <span>{children}</span>
      {optional && <span className="text-[11.5px] font-normal text-ink-4">Optional</span>}
    </label>
  );
}

export const SelectField = forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement> & { label: string; options: { value: string; label: string }[]; error?: string; optional?: boolean }
>(function SelectField({ label, options, error, className, id, optional, ...rest }, ref) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <div className={className}>
      <FieldLabel htmlFor={fid} optional={optional}>{label}</FieldLabel>
      <div className="relative">
        <select ref={ref} id={fid} aria-invalid={error ? true : undefined} className={cn(control, "h-12 appearance-none pr-10")} {...rest}>
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <svg className="pointer-events-none absolute right-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" viewBox="0 0 16 16" fill="none" aria-hidden>
          <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      {error && <p className="pt-1.5 text-[12.5px] text-danger">{error}</p>}
    </div>
  );
});

export const TextArea = forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; error?: string; hint?: string; optional?: boolean; count?: boolean }
>(function TextArea({ label, error, hint, className, id, optional, count, ...rest }, ref) {
  const auto = useId();
  const fid = id ?? auto;
  const len = typeof rest.value === "string" ? rest.value.length : null;
  return (
    <div className={className}>
      <FieldLabel htmlFor={fid} optional={optional}>{label}</FieldLabel>
      <textarea
        ref={ref}
        id={fid}
        aria-invalid={error ? true : undefined}
        className={cn(control, "min-h-32 resize-y py-3 leading-relaxed")}
        data-lenis-prevent
        {...rest}
      />
      <div className="flex justify-between gap-3 pt-1.5 text-[12.5px]">
        <span className={error ? "text-danger" : "text-ink-3"}>{error ?? hint}</span>
        {count && len !== null && rest.maxLength && (
          <span className="tabular-nums text-ink-4">
            {len}/{rest.maxLength}
          </span>
        )}
      </div>
    </div>
  );
});

/* ── Segmented control & filter chips ─────────────────────────────────────── */

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
  className,
}: {
  options: { value: T; label: string; count?: number }[];
  value: T;
  onChange: (v: T) => void;
  label: string;
  className?: string;
}) {
  const id = useId();
  return (
    <div role="tablist" aria-label={label} className={cn("flex max-w-full gap-1 overflow-x-auto rounded-full bg-ink/[0.05] p-1 scrollbar-none", className)}>
      {options.map((o) => {
        const active = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(o.value)}
            className={cn(
              "relative flex h-9 shrink-0 items-center gap-1.5 rounded-full px-4 text-[13px] font-medium transition-colors duration-300",
              active ? "text-surface" : "text-ink-2 hover:text-ink",
            )}
          >
            {active && (
              <motion.span
                layoutId={`seg-${id}`}
                className="absolute inset-0 rounded-full bg-ink shadow-(--shadow-ink)"
                transition={{ type: "spring", stiffness: 420, damping: 34 }}
              />
            )}
            <span className="relative">{o.label}</span>
            {o.count !== undefined && (
              <span className={cn("relative rounded-full px-1.5 text-[11px] tabular-nums", active ? "bg-surface/15" : "bg-ink/[0.06]")}>{o.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function Chip({
  active,
  onClick,
  children,
  className,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[13px] transition-[background-color,color,border-color,transform] duration-300 ease-(--ease-silk) active:scale-95",
        active ? "border-ink bg-ink text-surface" : "border-line-strong bg-surface text-ink-2 hover:border-ink/40 hover:text-ink",
        className,
      )}
    >
      {children}
    </button>
  );
}

/* ── Dialog: bottom sheet on phones, centred card from tablet up ──────────── */

export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  wide?: boolean;
}) {
  const lenis = useLenis();
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const mounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    lenis?.stop();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "Tab" && panel.current) {
        const nodes = panel.current.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])');
        if (!nodes.length) return;
        const first = nodes[0]!;
        const last = nodes[nodes.length - 1]!;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    const t = window.setTimeout(() => {
      panel.current?.querySelector<HTMLElement>("[data-autofocus], textarea, input, select, button")?.focus();
    }, 60);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
      lenis?.start();
      previous?.focus?.();
    };
  }, [open, onClose, lenis]);

  if (!mounted) return null;
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[80] flex items-end justify-center sm:items-center sm:p-6">
          <motion.div
            className="absolute inset-0 bg-ink/35 backdrop-blur-[6px]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.div
            ref={panel}
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            initial={{ opacity: 0, y: 60, scale: 0.98, filter: "blur(6px)" }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: 40, scale: 0.98, filter: "blur(6px)" }}
            transition={{ type: "spring", stiffness: 300, damping: 32 }}
            className={cn(
              "relative flex max-h-[92svh] w-full flex-col overflow-hidden rounded-t-[30px] bg-surface shadow-(--shadow-lift) sm:rounded-[30px]",
              wide ? "sm:max-w-2xl" : "sm:max-w-lg",
            )}
          >
            <div className="mx-auto mt-2.5 h-1 w-10 rounded-full bg-ink/15 sm:hidden" aria-hidden />
            <div className="flex items-start justify-between gap-4 px-5 pb-2 pt-4 sm:px-7 sm:pt-6">
              <div className="min-w-0">
                <h2 id={titleId} className="text-[21px] font-medium tracking-[-0.03em]">
                  {title}
                </h2>
                {description && <div className="mt-1 text-[13.5px] leading-relaxed text-ink-2">{description}</div>}
              </div>
              <button type="button" onClick={onClose} aria-label="Close" className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-surface-2 transition-colors hover:bg-surface-3">
                <X className="h-4.5 w-4.5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-5 pb-5 pt-2 sm:px-7" data-lenis-prevent>
              {children}
            </div>
            {footer && <div className="flex flex-col-reverse gap-2 border-t border-line bg-surface-2/60 px-5 py-4 sm:flex-row sm:justify-end sm:px-7">{footer}</div>}
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

/* ── Toasts ───────────────────────────────────────────────────────────────── */

type ToastItem = { id: number; message: string; tone: "success" | "danger" | "info" };
let toasts: ToastItem[] = [];
const listeners = new Set<() => void>();
let nextId = 1;
const emit = () => listeners.forEach((l) => l());

export function toast(message: string, tone: ToastItem["tone"] = "success") {
  const id = nextId++;
  toasts = [...toasts.slice(-2), { id, message, tone }];
  emit();
  window.setTimeout(() => {
    toasts = toasts.filter((t) => t.id !== id);
    emit();
  }, 4200);
}

export function Toaster() {
  const items = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => toasts,
    () => toasts,
  );
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-3 bottom-24 z-[90] flex flex-col items-center gap-2 md:bottom-6 md:left-auto md:right-6 md:items-end">
      <AnimatePresence initial={false}>
        {items.map((t) => {
          const Icon = t.tone === "success" ? CircleCheck : t.tone === "danger" ? CircleAlert : Info;
          return (
            <motion.div
              key={t.id}
              layout
              initial={{ opacity: 0, y: 24, scale: 0.95, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
              exit={{ opacity: 0, y: 10, scale: 0.97, filter: "blur(6px)" }}
              transition={{ type: "spring", stiffness: 380, damping: 30 }}
              className="glass-ink pointer-events-auto flex max-w-sm items-center gap-2.5 rounded-full py-2.5 pl-3.5 pr-5 text-[13.5px] text-surface shadow-(--shadow-lift)"
              data-surface="dark"
            >
              <Icon className={cn("h-4 w-4 shrink-0", t.tone === "success" ? "text-success-soft" : t.tone === "danger" ? "text-ember-300" : "text-dusk-200")} />
              {t.message}
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}

/* ── Popover menu ─────────────────────────────────────────────────────────── */

export function Popover({
  trigger,
  children,
  align = "right",
  className,
}: {
  trigger: (props: { open: boolean; toggle: () => void }) => React.ReactNode;
  children: (close: () => void) => React.ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      {trigger({ open, toggle: () => setOpen((o) => !o) })}
      <AnimatePresence>
        {open && (
          <motion.div
            role="menu"
            initial={{ opacity: 0, y: -6, scale: 0.97, filter: "blur(4px)" }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: -4, scale: 0.98, filter: "blur(4px)" }}
            transition={{ duration: 0.25, ease: EASE }}
            className={cn(
              "absolute top-[calc(100%+8px)] z-50 min-w-52 rounded-3xl border border-line bg-surface p-1.5 shadow-(--shadow-lift)",
              align === "right" ? "right-0 origin-top-right" : "left-0 origin-top-left",
              className,
            )}
          >
            {children(() => setOpen(false))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function MenuItem({
  onClick,
  children,
  danger,
  disabled,
}: {
  onClick: () => void;
  children: React.ReactNode;
  danger?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-2.5 rounded-2xl px-3 py-2.5 text-left text-[13.5px] transition-colors disabled:opacity-40",
        danger ? "text-danger hover:bg-danger-soft" : "hover:bg-surface-2",
      )}
    >
      {children}
    </button>
  );
}
