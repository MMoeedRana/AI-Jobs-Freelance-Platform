import Link from "next/link";
import { cn } from "@/lib/utils";
import { site } from "@/lib/site";

/** Nuvra mark: a silk fold — one continuous ribbon crossing a horizon. */
export function LogoMark({ className, tone = "ink" }: { className?: string; tone?: "ink" | "light" }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("h-8 w-8", className)} aria-hidden>
      <defs>
        <linearGradient id="nv-silk" x1="4" y1="24" x2="28" y2="8" gradientUnits="userSpaceOnUse">
          <stop stopColor="#A8A2DA" />
          <stop offset=".55" stopColor="#FF9D74" />
          <stop offset="1" stopColor="#FF5F2E" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="10" fill={tone === "ink" ? "#15120F" : "#FFFDF9"} />
      <path
        d="M6.5 21.5c3.2-9.5 6.8-9.5 9.5 0s6.3 9.5 9.5 0"
        fill="none"
        stroke="url(#nv-silk)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="25.5" cy="10" r="2" fill="#FF5F2E" />
    </svg>
  );
}

export function Logo({ className, tone = "ink" }: { className?: string; tone?: "ink" | "light" }) {
  return (
    <Link
      href="/"
      className={cn("group inline-flex items-center gap-2.5", className)}
      aria-label={`${site.name} home`}
    >
      <LogoMark tone={tone} className="transition-transform duration-700 ease-(--ease-spring) group-hover:rotate-[-8deg] group-hover:scale-105" />
      <span
        className={cn(
          "text-[1.35rem] font-semibold tracking-[-0.05em]",
          tone === "ink" ? "text-ink" : "text-surface",
        )}
      >
        {site.name.toLowerCase()}
      </span>
    </Link>
  );
}
