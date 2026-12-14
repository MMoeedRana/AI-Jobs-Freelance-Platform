"use client";

import { useEffect, useRef } from "react";
import { cn, prefersReducedMotion } from "@/lib/utils";

/**
 * Velocity marquee: drifts on its own, accelerates and leans (skew) with scroll velocity,
 * and reverses direction when you scroll back up — the strip "feels" your scrolling.
 */
export function VelocityMarquee({
  children,
  className,
  baseSpeed = 38,
  reverse = false,
}: {
  children: React.ReactNode;
  className?: string;
  baseSpeed?: number;
  reverse?: boolean;
}) {
  const track = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = track.current;
    if (!el || prefersReducedMotion()) return;
    let x = 0;
    let dir = reverse ? 1 : -1;
    let skew = 0;
    let lastY = window.scrollY;
    let lastT = performance.now();
    let raf = 0;
    let visible = true;
    const io = new IntersectionObserver(([e]) => (visible = !!e?.isIntersecting));
    io.observe(el);

    const tick = (t: number) => {
      const dt = Math.min((t - lastT) / 1000, 0.05);
      lastT = t;
      const y = window.scrollY;
      const v = (y - lastY) / Math.max(dt, 0.001);
      lastY = y;
      if (Math.abs(v) > 30) dir = (v > 0 ? -1 : 1) * (reverse ? -1 : 1);
      const boost = 1 + Math.min(Math.abs(v) / 450, 6);
      if (visible) {
        const half = el.scrollWidth / 2;
        x += dir * baseSpeed * boost * dt;
        if (x <= -half) x += half;
        if (x > 0) x -= half;
        skew += (Math.max(-8, Math.min(8, -v / 160)) - skew) * Math.min(1, dt * 8);
        el.style.transform = `translate3d(${x}px,0,0) skewX(${skew}deg)`;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
    };
  }, [baseSpeed, reverse]);

  return (
    <div className={cn("relative overflow-hidden", className)}>
      <div ref={track} className="flex w-max will-change-transform">
        <div className="flex shrink-0 items-center">{children}</div>
        <div className="flex shrink-0 items-center" aria-hidden>
          {children}
        </div>
      </div>
    </div>
  );
}
