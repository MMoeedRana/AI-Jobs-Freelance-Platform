"use client";

import { AnimatePresence, motion } from "motion/react";
import { Check, CircleAlert, Eye, EyeOff, Info, TriangleAlert } from "lucide-react";
import { forwardRef, useId, useState } from "react";
import { cn } from "@/lib/utils";

const fieldBase =
  "peer h-12 w-full rounded-2xl border bg-surface-2 px-4 text-[15px] text-ink outline-none transition-[border-color,background-color,box-shadow] duration-300 placeholder:text-ink-4 hover:border-line-strong focus:border-ember focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)] disabled:opacity-60 aria-[invalid=true]:border-danger aria-[invalid=true]:shadow-[0_0_0_4px_rgb(207_58_38/0.1)]";

export function FieldError({ id, message }: { id: string; message?: string }) {
  return (
    <AnimatePresence initial={false}>
      {message && (
        <motion.p
          id={id}
          role="alert"
          initial={{ opacity: 0, height: 0, y: -4 }}
          animate={{ opacity: 1, height: "auto", y: 0 }}
          exit={{ opacity: 0, height: 0, y: -4 }}
          transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
          className="flex items-center gap-1.5 overflow-hidden pt-1.5 text-[12.5px] text-danger"
        >
          <CircleAlert className="h-3.5 w-3.5 shrink-0" /> {message}
        </motion.p>
      )}
    </AnimatePresence>
  );
}

type InputProps = React.InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  error?: string;
  hint?: string;
  trailing?: React.ReactNode;
};

export const TextField = forwardRef<HTMLInputElement, InputProps>(function TextField(
  { label, error, hint, className, id, trailing, ...rest },
  ref,
) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <div className={className}>
      <label htmlFor={fid} className="mb-1.5 block text-[13px] font-medium text-ink-2">
        {label}
      </label>
      <div className="relative">
        <input
          ref={ref}
          id={fid}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${fid}-err` : hint ? `${fid}-hint` : undefined}
          className={cn(fieldBase, trailing && "pr-12")}
          {...rest}
        />
        {trailing && <div className="absolute inset-y-0 right-1.5 flex items-center">{trailing}</div>}
      </div>
      {hint && !error && (
        <p id={`${fid}-hint`} className="pt-1.5 text-[12.5px] text-ink-3">
          {hint}
        </p>
      )}
      <FieldError id={`${fid}-err`} message={error} />
    </div>
  );
});

export const PasswordField = forwardRef<HTMLInputElement, InputProps & { showStrength?: boolean; value?: string }>(
  function PasswordField({ showStrength, value, ...props }, ref) {
    const [visible, setVisible] = useState(false);
    return (
      <div>
        <TextField
          ref={ref}
          type={visible ? "text" : "password"}
          value={value}
          trailing={
            <button
              type="button"
              onClick={() => setVisible((v) => !v)}
              className="grid h-9 w-9 place-items-center rounded-xl text-ink-3 transition-colors hover:bg-ink/5 hover:text-ink"
              aria-label={visible ? "Hide password" : "Show password"}
            >
              {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          }
          {...props}
        />
        {showStrength && <StrengthMeter value={value ?? ""} />}
      </div>
    );
  },
);

function StrengthMeter({ value }: { value: string }) {
  const checks = [
    { ok: value.length >= 10, label: "10+ characters" },
    { ok: /[A-Za-z]/.test(value) && /\d/.test(value), label: "Letters & numbers" },
    { ok: /[^A-Za-z0-9]/.test(value) || value.length >= 14, label: "Symbol or 14+ chars" },
  ];
  const score = checks.filter((c) => c.ok).length;
  return (
    <div className="pt-2.5" aria-live="polite">
      <div className="flex gap-1.5">
        {[0, 1, 2].map((i) => (
          <span key={i} className="h-1 flex-1 overflow-hidden rounded-full bg-ink/8">
            <span
              className={cn(
                "block h-full origin-left rounded-full transition-[transform,background-color] duration-500 ease-(--ease-silk)",
                score === 3 ? "bg-success" : score === 2 ? "bg-ember" : "bg-warning",
              )}
              style={{ transform: `scaleX(${i < score ? 1 : 0})` }}
            />
          </span>
        ))}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
        {checks.map((c) => (
          <li key={c.label} className={cn("flex items-center gap-1 text-[11.5px] transition-colors", c.ok ? "text-success" : "text-ink-3")}>
            <Check className={cn("h-3 w-3 transition-opacity", c.ok ? "opacity-100" : "opacity-30")} /> {c.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

export const Checkbox = forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement> & { label: React.ReactNode; error?: string }
>(function Checkbox({ label, error, id, className, ...rest }, ref) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <div className={className}>
      <label htmlFor={fid} className="group flex cursor-pointer items-start gap-3 text-[13.5px] leading-snug text-ink-2">
        <span className="relative mt-0.5 grid h-5 w-5 shrink-0 place-items-center">
          <input
            ref={ref}
            id={fid}
            type="checkbox"
            aria-invalid={error ? true : undefined}
            className="peer absolute inset-0 appearance-none rounded-md border border-line-strong bg-surface transition-colors checked:border-ink checked:bg-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember aria-[invalid=true]:border-danger"
            {...rest}
          />
          <Check className="pointer-events-none relative h-3.5 w-3.5 scale-50 text-surface opacity-0 transition-all duration-300 ease-(--ease-spring) peer-checked:scale-100 peer-checked:opacity-100" strokeWidth={3} />
        </span>
        <span>{label}</span>
      </label>
      <FieldError id={`${fid}-err`} message={error} />
    </div>
  );
});

export function Alert({
  tone = "info",
  children,
  className,
}: {
  tone?: "info" | "success" | "warning" | "danger";
  children: React.ReactNode;
  className?: string;
}) {
  const styles = {
    info: "bg-dusk-200/50 text-ink",
    success: "bg-success-soft text-success",
    warning: "bg-warning-soft text-warning",
    danger: "bg-danger-soft text-danger",
  }[tone];
  const Icon = { info: Info, success: Check, warning: TriangleAlert, danger: CircleAlert }[tone];
  return (
    <motion.div
      role={tone === "danger" ? "alert" : "status"}
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      className={cn("flex items-start gap-2.5 rounded-2xl px-4 py-3 text-[13.5px] leading-snug", styles, className)}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div>{children}</div>
    </motion.div>
  );
}
