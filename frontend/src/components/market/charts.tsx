"use client";

import { motion } from "motion/react";
import { useId, useState } from "react";
import { EASE } from "@/components/ui/kit";
import { cn } from "@/lib/utils";

/*
 * Small, dependency-free SVG charts in the Dawnlight palette.
 * Magnitude = one hue (tide). Polarity = tide (raises) vs ember (lowers) around a neutral axis.
 * Values are printed or shown on hover; every chart has a text alternative.
 */

const fmt = (v: number, digits = 2) => (Number.isInteger(v) ? String(v) : v.toFixed(digits));

/* Horizontal bars with direct value labels. */
export function BarList({
  rows,
  max,
  format = (v) => fmt(v),
  label,
}: {
  rows: { label: string; value: number; note?: string; emphasis?: boolean }[];
  max?: number;
  format?: (v: number) => string;
  label: string;
}) {
  const top = max ?? Math.max(1e-9, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2.5" aria-label={label}>
      {rows.map((r, i) => (
        <li key={r.label} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 text-[13px] sm:grid-cols-[minmax(84px,34%)_minmax(0,1fr)_auto]">
          <span className={cn("col-span-2 truncate sm:col-span-1", r.emphasis ? "font-medium text-ink" : "text-ink-2")} title={r.label}>
            {r.label}
          </span>
          <span className="relative h-2.5 overflow-hidden rounded-full bg-ink/[0.05]">
            <motion.span
              className={cn("absolute inset-y-0 left-0 rounded-full", r.emphasis ? "bg-ink" : "bg-tide")}
              initial={{ width: 0 }}
              animate={{ width: `${Math.max(1.5, (r.value / top) * 100)}%` }}
              transition={{ duration: 0.9, ease: EASE, delay: 0.04 * i }}
            />
          </span>
          <span className="min-w-[3.2rem] text-right tabular-nums text-ink-2">
            {format(r.value)}
            {r.note && <span className="ml-1 text-[11px] text-ink-3">{r.note}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

/* Signed weights around a zero axis. */
export function DivergingBars({ rows, label }: { rows: { label: string; value: number }[]; label: string }) {
  const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value)));
  return (
    <ul className="space-y-2" aria-label={label}>
      {rows.map((r, i) => {
        const w = (Math.abs(r.value) / max) * 50;
        const up = r.value >= 0;
        return (
          <li key={r.label} className="grid grid-cols-[minmax(0,1fr)_3.2rem] items-center gap-x-3 gap-y-1 text-[12.5px] sm:grid-cols-[minmax(0,42%)_minmax(0,1fr)_3.2rem]">
            <span className="col-span-2 truncate text-ink-2 sm:col-span-1" title={r.label}>
              {r.label}
            </span>
            <span className="relative h-3">
              <span className="absolute inset-y-[-3px] left-1/2 w-px bg-ink/20" aria-hidden />
              <motion.span
                className={cn("absolute inset-y-0 rounded-full", up ? "bg-tide" : "bg-ember")}
                style={up ? { left: "50%" } : { right: "50%" }}
                initial={{ width: 0 }}
                animate={{ width: `${Math.max(1, w)}%` }}
                transition={{ duration: 0.8, ease: EASE, delay: 0.04 * i }}
              />
            </span>
            <span className="text-right tabular-nums text-ink-2">
              {up ? "+" : "−"}
              {Math.abs(r.value).toFixed(2)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

type Pt = [number, number];

/* Unit-square curve (PR or ROC) with a hover crosshair. */
export function CurveChart({
  points,
  xLabel,
  yLabel,
  diagonal,
  title,
}: {
  points: Pt[];
  xLabel: string;
  yLabel: string;
  diagonal?: boolean;
  title: string;
}) {
  const W = 320;
  const H = 220;
  const pad = { l: 34, r: 10, t: 10, b: 30 };
  const iw = W - pad.l - pad.r;
  const ih = H - pad.t - pad.b;
  const x = (v: number) => pad.l + v * iw;
  const y = (v: number) => pad.t + (1 - v) * ih;
  const sorted = [...points].sort((a, b) => a[0] - b[0]);
  const d = sorted.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
  const [hover, setHover] = useState<Pt | null>(null);
  const id = useId();
  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const vx = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    let best = sorted[0];
    for (const p of sorted) if (Math.abs(p[0] - vx) < Math.abs(best[0] - vx)) best = p;
    setHover(best);
  };
  return (
    <figure className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-labelledby={id}>
        <title id={id}>{title}</title>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={x(0)} x2={x(1)} y1={y(t)} y2={y(t)} stroke="currentColor" className="text-ink/[0.07]" />
            <text x={pad.l - 6} y={y(t) + 3.5} textAnchor="end" className="fill-ink-3 text-[9px] tabular-nums">
              {t}
            </text>
            <text x={x(t)} y={H - 14} textAnchor="middle" className="fill-ink-3 text-[9px] tabular-nums">
              {t}
            </text>
          </g>
        ))}
        {diagonal && <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="currentColor" strokeDasharray="3 4" className="text-ink/25" />}
        <motion.path d={d} fill="none" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" className="text-tide" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.2, ease: EASE }} />
        <text x={pad.l + iw / 2} y={H - 2} textAnchor="middle" className="fill-ink-3 text-[9.5px]">
          {xLabel}
        </text>
        <text x={10} y={pad.t + ih / 2} textAnchor="middle" transform={`rotate(-90 10 ${pad.t + ih / 2})`} className="fill-ink-3 text-[9.5px]">
          {yLabel}
        </text>
        {hover && (
          <g pointerEvents="none">
            <line x1={x(hover[0])} x2={x(hover[0])} y1={y(0)} y2={y(1)} stroke="currentColor" className="text-ink/30" />
            <circle cx={x(hover[0])} cy={y(hover[1])} r={4.5} className="fill-tide stroke-surface" strokeWidth={2} />
          </g>
        )}
        <rect x={pad.l} y={pad.t} width={iw} height={ih} fill="transparent" onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
      </svg>
      {hover && (
        <div className="pointer-events-none absolute right-2 top-1 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-[11.5px] tabular-nums shadow-(--shadow-soft)">
          {xLabel} {hover[0].toFixed(2)} · {yLabel} {hover[1].toFixed(2)}
        </div>
      )}
    </figure>
  );
}

/* Reliability diagram: predicted vs observed rate per bin. */
export function CalibrationChart({ bins, title }: { bins: { predicted: number; observed: number; count: number }[]; title: string }) {
  const W = 320;
  const H = 220;
  const pad = { l: 34, r: 10, t: 10, b: 30 };
  const iw = W - pad.l - pad.r;
  const ih = H - pad.t - pad.b;
  const x = (v: number) => pad.l + v * iw;
  const y = (v: number) => pad.t + (1 - v) * ih;
  const [hover, setHover] = useState<number | null>(null);
  const id = useId();
  const d = bins.map((b, i) => `${i ? "L" : "M"}${x(b.predicted).toFixed(1)},${y(b.observed).toFixed(1)}`).join(" ");
  const h = hover !== null ? bins[hover] : null;
  return (
    <figure className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-labelledby={id}>
        <title id={id}>{title}</title>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={x(0)} x2={x(1)} y1={y(t)} y2={y(t)} stroke="currentColor" className="text-ink/[0.07]" />
            <text x={pad.l - 6} y={y(t) + 3.5} textAnchor="end" className="fill-ink-3 text-[9px]">
              {t}
            </text>
            <text x={x(t)} y={H - 14} textAnchor="middle" className="fill-ink-3 text-[9px]">
              {t}
            </text>
          </g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="currentColor" strokeDasharray="3 4" className="text-ink/25" />
        <path d={d} fill="none" stroke="currentColor" strokeWidth={2} className="text-tide/60" />
        {bins.map((b, i) => (
          <g key={i}>
            <circle cx={x(b.predicted)} cy={y(b.observed)} r={hover === i ? 6 : 4.5} className="fill-tide stroke-surface" strokeWidth={2} />
            <circle cx={x(b.predicted)} cy={y(b.observed)} r={14} fill="transparent" onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)} />
          </g>
        ))}
        <text x={pad.l + iw / 2} y={H - 2} textAnchor="middle" className="fill-ink-3 text-[9.5px]">
          predicted probability
        </text>
        <text x={10} y={pad.t + ih / 2} textAnchor="middle" transform={`rotate(-90 10 ${pad.t + ih / 2})`} className="fill-ink-3 text-[9.5px]">
          observed rate
        </text>
      </svg>
      {h && (
        <div className="pointer-events-none absolute right-2 top-1 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-[11.5px] tabular-nums shadow-(--shadow-soft)">
          predicted {h.predicted.toFixed(2)} · observed {h.observed.toFixed(2)} · n={h.count}
        </div>
      )}
    </figure>
  );
}

/* Vertical columns (counts over time) with hover values. */
export function Columns({ rows, label }: { rows: { label: string; value: number }[]; label: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  const [hover, setHover] = useState<number | null>(null);
  return (
    <div aria-label={label} role="img" className="relative">
      <div className="flex h-36 items-end gap-1.5">
        {rows.map((r, i) => (
          <div key={r.label} className="relative flex h-full flex-1 items-end" onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
            <motion.div
              className={cn("w-full rounded-t-[4px]", hover === i ? "bg-ink" : "bg-tide")}
              initial={{ height: 0 }}
              animate={{ height: `${Math.max(2, (r.value / max) * 100)}%` }}
              transition={{ duration: 0.8, ease: EASE, delay: 0.04 * i }}
            />
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-[10.5px] text-ink-3">
        <span>{rows[0]?.label}</span>
        <span>{rows[rows.length - 1]?.label}</span>
      </div>
      {hover !== null && (
        <div className="pointer-events-none absolute left-1/2 top-0 -translate-x-1/2 rounded-xl border border-line bg-surface px-2.5 py-1 text-[11.5px] tabular-nums shadow-(--shadow-soft)">
          week of {rows[hover].label}: {rows[hover].value}
        </div>
      )}
    </div>
  );
}
