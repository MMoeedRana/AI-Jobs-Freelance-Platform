"use client";

import { useRef } from "react";
import { canUseRichPointer, cn } from "@/lib/utils";

/**
 * Spotlight + tilt surface. The pointer projects a warm light onto the card and
 * tilts it a few degrees in 3D. Pure CSS variables — no re-renders while moving.
 */
export function SpotlightCard({
  children,
  className,
  tilt = 5,
  as: Tag = "div",
  ...rest
}: {
  children: React.ReactNode;
  className?: string;
  tilt?: number;
  as?: "div" | "article" | "li";
} & React.HTMLAttributes<HTMLElement>) {
  const ref = useRef<HTMLElement>(null);
  const frame = useRef(0);

  const onMove = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType !== "mouse" || !canUseRichPointer()) return;
    const el = ref.current;
    if (!el) return;
    const { clientX, clientY } = e;
    cancelAnimationFrame(frame.current);
    frame.current = requestAnimationFrame(() => {
      const b = el.getBoundingClientRect();
      const px = (clientX - b.left) / b.width;
      const py = (clientY - b.top) / b.height;
      el.style.setProperty("--mx", `${px * 100}%`);
      el.style.setProperty("--my", `${py * 100}%`);
      el.style.setProperty("--spot-o", "1");
      el.style.setProperty("--rx", `${(0.5 - py) * tilt}deg`);
      el.style.setProperty("--ry", `${(px - 0.5) * tilt}deg`);
    });
  };
  const onLeave = () => {
    const el = ref.current;
    if (!el) return;
    cancelAnimationFrame(frame.current);
    el.style.setProperty("--spot-o", "0");
    el.style.setProperty("--rx", "0deg");
    el.style.setProperty("--ry", "0deg");
  };

  return (
    <Tag
      ref={ref as never}
      onPointerMove={onMove}
      onPointerLeave={onLeave}
      className={cn(
        "spotlight [transform:perspective(1100px)_rotateX(var(--rx,0deg))_rotateY(var(--ry,0deg))] transition-transform duration-500 ease-(--ease-silk) will-change-transform",
        className,
      )}
      {...rest}
    >
      {children}
    </Tag>
  );
}
