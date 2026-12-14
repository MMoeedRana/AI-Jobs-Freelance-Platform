"use client";

import Link from "next/link";
import { forwardRef, useRef } from "react";
import { cn } from "@/lib/utils";

type Variant = "primary" | "ember" | "secondary" | "ghost" | "light";
type Size = "sm" | "md" | "lg";

const base =
  "group/btn relative isolate inline-flex select-none items-center justify-center gap-2 overflow-hidden rounded-full font-medium tracking-[-0.01em] whitespace-nowrap transition-[box-shadow,transform,background-color,color,border-color] duration-500 ease-(--ease-silk) active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50";

const variants: Record<Variant, { root: string; fill: string; hoverText: string }> = {
  primary: {
    root: "bg-ink text-surface shadow-(--shadow-ink)",
    fill: "bg-ember",
    hoverText: "group-hover/btn:text-white",
  },
  ember: {
    root: "bg-ember text-white shadow-(--shadow-ember)",
    fill: "bg-ink",
    hoverText: "group-hover/btn:text-white",
  },
  secondary: {
    root: "bg-surface text-ink border border-line-strong shadow-(--shadow-soft)",
    fill: "bg-ink",
    hoverText: "group-hover/btn:text-surface",
  },
  ghost: {
    root: "bg-transparent text-ink",
    fill: "bg-ink/6",
    hoverText: "",
  },
  light: {
    root: "bg-surface text-ink shadow-(--shadow-soft)",
    fill: "bg-ember",
    hoverText: "group-hover/btn:text-white",
  },
};

const sizes: Record<Size, string> = {
  sm: "h-9 px-4 text-[13px]",
  md: "h-11 px-5 text-sm",
  lg: "h-14 px-7 text-[15px]",
};

/**
 * Directional ink fill: the hover fill grows from the exact point the pointer entered
 * and retreats toward the point it left. Label rolls to a fresh copy on hover.
 */
function useDirectionalFill() {
  const fill = useRef<HTMLSpanElement>(null);
  const place = (e: React.PointerEvent<HTMLElement>, enter: boolean) => {
    const el = e.currentTarget;
    const f = fill.current;
    if (!f) return;
    const b = el.getBoundingClientRect();
    const x = e.clientX - b.left;
    const y = e.clientY - b.top;
    const d = Math.hypot(Math.max(x, b.width - x), Math.max(y, b.height - y)) * 2;
    f.style.left = `${x}px`;
    f.style.top = `${y}px`;
    f.style.width = f.style.height = `${d}px`;
    f.style.transform = `translate(-50%, -50%) scale(${enter ? 1 : 0})`;
  };
  return {
    fill,
    handlers: {
      onPointerEnter: (e: React.PointerEvent<HTMLElement>) => place(e, true),
      onPointerLeave: (e: React.PointerEvent<HTMLElement>) => place(e, false),
    },
  };
}

interface CommonProps {
  variant?: Variant;
  size?: Size;
  icon?: React.ReactNode;
  iconRight?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
  loading?: boolean;
}

function Inner({ children, icon, iconRight, fill, variant, loading }: CommonProps & { fill: React.RefObject<HTMLSpanElement | null>; variant: Variant }) {
  const v = variants[variant];
  return (
    <>
      <span
        ref={fill}
        aria-hidden
        className={cn(
          "pointer-events-none absolute -z-10 h-0 w-0 rounded-full transition-transform duration-[650ms] ease-(--ease-silk)",
          v.fill,
        )}
        style={{ transform: "translate(-50%, -50%) scale(0)" }}
      />
      {loading ? (
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent" />
      ) : (
        icon
      )}
      <span className={cn("relative block overflow-hidden transition-colors duration-500", v.hoverText)}>
        <span className="block transition-transform duration-500 ease-(--ease-silk) group-hover/btn:-translate-y-full">
          {children}
        </span>
        <span
          aria-hidden
          className="absolute inset-0 block translate-y-full transition-transform duration-500 ease-(--ease-silk) group-hover/btn:translate-y-0"
        >
          {children}
        </span>
      </span>
      {iconRight && (
        <span className={cn("transition-[transform,color] duration-500 ease-(--ease-silk) group-hover/btn:translate-x-0.5", v.hoverText)}>
          {iconRight}
        </span>
      )}
    </>
  );
}

export const Button = forwardRef<
  HTMLButtonElement,
  CommonProps & React.ButtonHTMLAttributes<HTMLButtonElement>
>(function Button(
  { variant = "primary", size = "md", icon, iconRight, className, children, loading, disabled, ...rest },
  ref,
) {
  const { fill, handlers } = useDirectionalFill();
  return (
    <button
      ref={ref}
      className={cn(base, variants[variant].root, sizes[size], className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...handlers}
      {...rest}
    >
      <Inner icon={icon} iconRight={iconRight} fill={fill} variant={variant} loading={loading}>
        {children}
      </Inner>
    </button>
  );
});

export function ButtonLink({
  href,
  variant = "primary",
  size = "md",
  icon,
  iconRight,
  className,
  children,
  ...rest
}: CommonProps & { href: string } & Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  const { fill, handlers } = useDirectionalFill();
  return (
    <Link href={href} className={cn(base, variants[variant].root, sizes[size], className)} {...handlers} {...rest}>
      <Inner icon={icon} iconRight={iconRight} fill={fill} variant={variant}>
        {children}
      </Inner>
    </Link>
  );
}
