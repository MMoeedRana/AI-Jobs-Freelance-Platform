"use client";

/**
 * Silk Cursor — Nuvra's signature pointer.
 *
 *  1. Silk ribbon: a tapered ember→dusk ribbon drawn from recent pointer history on a
 *     canvas, echoing the silk horizon of the hero. It dissolves ~380ms behind the pointer.
 *  2. Lens ring: follows with spring physics and squash-and-stretches along the velocity
 *     vector, rotating to face the direction of travel.
 *  3. Context morphs (event delegation, zero React re-renders per frame):
 *       a, button, [data-cursor="magnet"]  → ring wraps the element's exact shape
 *       [data-cursor-label="View"]         → ring blooms into an ink bubble with a label
 *       input, textarea, [contenteditable] → ring collapses into a caret
 *       [data-cursor="hide"]               → cursor fades out
 *  4. Press: the lens compresses, then releases with a spring.
 *
 * Only mounts on fine pointers without reduced-motion; touch users get native behaviour.
 */

import { useEffect, useRef, useState } from "react";
import { canUseRichPointer } from "@/lib/utils";

type Mode = "default" | "magnet" | "label" | "text" | "hidden";

interface TrailPoint {
  x: number;
  y: number;
  t: number;
}

const TRAIL_LIFE = 380; // ms
const RING = 34;

export function SilkCursor() {
  const [enabled, setEnabled] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const dotRef = useRef<HTMLDivElement>(null);
  const ringRef = useRef<HTMLDivElement>(null);
  const labelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const mq = window.matchMedia("(pointer: fine)");
    const update = () => setEnabled(canUseRichPointer());
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    if (!enabled) return;
    const canvas = canvasRef.current!;
    const dot = dotRef.current!;
    const ring = ringRef.current!;
    const label = labelRef.current!;
    const ctx = canvas.getContext("2d")!;
    document.documentElement.classList.add("has-silk-cursor");

    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = window.innerWidth * dpr;
      canvas.height = window.innerHeight * dpr;
    };
    resize();

    const pointer = { x: -100, y: -100, seen: false };
    // Ring state (spring-integrated)
    const r = { x: -100, y: -100, vx: 0, vy: 0, w: RING, h: RING, radius: RING / 2, sx: 1, sy: 1, rot: 0 };
    let target: HTMLElement | null = null;
    let mode: Mode = "default";
    let pressed = false;
    let visible = 0; // fades in on first move
    const trail: TrailPoint[] = [];
    let raf = 0;
    let lastMove = performance.now();

    const setMode = (next: Mode, el: HTMLElement | null) => {
      mode = next;
      target = el;
      ring.dataset.mode = next;
      if (next === "label" && el) {
        label.textContent = el.dataset.cursorLabel ?? "";
      }
    };

    const resolveMode = (el: Element | null) => {
      if (!el || !(el instanceof HTMLElement)) return setMode("default", null);
      ring.dataset.theme = el.closest('[data-surface="dark"]') ? "dark" : "light";
      const hidden = el.closest<HTMLElement>('[data-cursor="hide"]');
      if (hidden) return setMode("hidden", hidden);
      const labelled = el.closest<HTMLElement>("[data-cursor-label]");
      if (labelled) return setMode("label", labelled);
      const text = el.closest<HTMLElement>(
        'input:not([type="checkbox"]):not([type="radio"]):not([type="submit"]):not([type="range"]), textarea, [contenteditable="true"]',
      );
      if (text) return setMode("text", text);
      const magnet = el.closest<HTMLElement>('a, button, [role="button"], [data-cursor="magnet"], label[for], summary, select');
      if (magnet && !magnet.hasAttribute("disabled")) return setMode("magnet", magnet);
      setMode("default", null);
    };

    const onMove = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      if (!pointer.seen) {
        pointer.seen = true;
        r.x = e.clientX;
        r.y = e.clientY;
      }
      const now = performance.now();
      trail.push({ x: e.clientX, y: e.clientY, t: now });
      if (trail.length > 48) trail.shift();
      lastMove = now;
      if (!raf) raf = requestAnimationFrame(tick);
    };
    const onOver = (e: PointerEvent) => resolveMode(e.target as Element);
    const onDown = () => {
      pressed = true;
      if (!raf) raf = requestAnimationFrame(tick);
    };
    const onUp = () => {
      pressed = false;
      if (!raf) raf = requestAnimationFrame(tick);
    };
    const onLeaveWindow = () => {
      pointer.seen = false;
      visible = 0;
      dot.style.opacity = "0";
      ring.style.opacity = "0";
    };
    // Re-resolve after scroll: the element under a resting pointer changes.
    const onScroll = () => {
      if (!pointer.seen) return;
      resolveMode(document.elementFromPoint(pointer.x, pointer.y));
      if (!raf) raf = requestAnimationFrame(tick);
    };

    let prev = performance.now();
    const tick = (now: number) => {
      const dt = Math.min((now - prev) / 1000, 1 / 30);
      prev = now;
      visible = Math.min(1, visible + dt * 4);

      // ── target geometry for the ring ────────────────────────────────────
      let tx = pointer.x;
      let ty = pointer.y;
      let tw = RING;
      let th = RING;
      let tr = RING / 2;
      let stretchAllowed = true;

      if (mode === "magnet" && target && target.isConnected) {
        const b = target.getBoundingClientRect();
        const pad = 7;
        const cs = getComputedStyle(target);
        const br = parseFloat(cs.borderTopLeftRadius) || 10;
        // Wrap the element, drifting 18% toward the pointer for a magnetic feel.
        const cx = b.left + b.width / 2;
        const cy = b.top + b.height / 2;
        tx = cx + (pointer.x - cx) * 0.18;
        ty = cy + (pointer.y - cy) * 0.18;
        tw = b.width + pad * 2;
        th = b.height + pad * 2;
        tr = Math.min(br + pad, th / 2);
        // Huge targets (cards) → keep a lens instead of a giant outline.
        if (b.width * b.height > 90000) {
          tx = pointer.x;
          ty = pointer.y;
          tw = th = 54;
          tr = 27;
        } else stretchAllowed = false;
      } else if (mode === "label") {
        tw = th = 86;
        tr = 43;
      } else if (mode === "text") {
        tw = 3;
        th = 26;
        tr = 2;
        stretchAllowed = false;
      } else if (mode === "hidden") {
        tw = th = 0;
        tr = 0;
      }

      // ── spring integration (critically-damped-ish) ──────────────────────
      const k = mode === "magnet" ? 260 : 340;
      const d = mode === "magnet" ? 26 : 30;
      const ax = (tx - r.x) * k - r.vx * d;
      const ay = (ty - r.y) * k - r.vy * d;
      r.vx += ax * dt;
      r.vy += ay * dt;
      r.x += r.vx * dt;
      r.y += r.vy * dt;
      const ease = 1 - Math.pow(0.0008, dt);
      r.w += (tw - r.w) * ease;
      r.h += (th - r.h) * ease;
      r.radius += (tr - r.radius) * ease;

      // Squash & stretch along velocity.
      const speed = Math.hypot(r.vx, r.vy);
      const stretch = stretchAllowed ? Math.min(speed / 2600, 0.55) : 0;
      const targetSx = (1 + stretch) * (pressed ? 0.82 : 1);
      const targetSy = (1 - stretch * 0.55) * (pressed ? 0.82 : 1);
      r.sx += (targetSx - r.sx) * Math.min(1, dt * 18);
      r.sy += (targetSy - r.sy) * Math.min(1, dt * 18);
      if (speed > 40 && stretchAllowed) {
        const targetRot = Math.atan2(r.vy, r.vx);
        let delta = targetRot - r.rot;
        delta = Math.atan2(Math.sin(delta), Math.cos(delta));
        r.rot += delta * Math.min(1, dt * 14);
      } else if (!stretchAllowed) {
        r.rot += (0 - r.rot) * Math.min(1, dt * 14);
      }

      ring.style.opacity = String(pointer.seen ? visible : 0);
      ring.style.width = `${r.w}px`;
      ring.style.height = `${r.h}px`;
      ring.style.borderRadius = `${r.radius}px`;
      ring.style.transform = `translate3d(${r.x - r.w / 2}px, ${r.y - r.h / 2}px, 0) rotate(${r.rot}rad) scale(${r.sx}, ${r.sy})`;

      const dotScale = mode === "magnet" || mode === "label" || mode === "text" || mode === "hidden" ? 0 : pressed ? 1.6 : 1;
      dot.style.opacity = String(pointer.seen ? visible : 0);
      dot.style.transform = `translate3d(${pointer.x - 3}px, ${pointer.y - 3}px, 0) scale(${dotScale})`;

      // ── silk ribbon ─────────────────────────────────────────────────────
      while (trail.length && now - trail[0]!.t > TRAIL_LIFE) trail.shift();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (trail.length > 2 && mode !== "text" && mode !== "hidden") drawRibbon(ctx, trail, now);

      const settled =
        Math.abs(tx - r.x) < 0.1 &&
        Math.abs(ty - r.y) < 0.1 &&
        Math.abs(r.vx) + Math.abs(r.vy) < 0.5 &&
        Math.abs(tw - r.w) < 0.1 &&
        trail.length === 0 &&
        now - lastMove > 120 &&
        visible >= 1;
      // Keep animating while wrapping a magnet (elements can move/animate under us).
      raf = settled && mode !== "magnet" ? 0 : requestAnimationFrame(tick);
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("pointerover", onOver, { passive: true });
    window.addEventListener("pointerdown", onDown, { passive: true });
    window.addEventListener("pointerup", onUp, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", resize);
    document.documentElement.addEventListener("pointerleave", onLeaveWindow);

    return () => {
      cancelAnimationFrame(raf);
      document.documentElement.classList.remove("has-silk-cursor");
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerover", onOver);
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", resize);
      document.documentElement.removeEventListener("pointerleave", onLeaveWindow);
    };
  }, [enabled]);

  if (!enabled) return null;

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-[9999]">
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
      <div
        ref={ringRef}
        data-mode="default"
        className="silk-ring absolute left-0 top-0 opacity-0 will-change-transform"
      >
        <div ref={labelRef} className="silk-label" />
      </div>
      <div
        ref={dotRef}
        className="absolute left-0 top-0 h-1.5 w-1.5 rounded-full bg-ember opacity-0 transition-[scale] will-change-transform"
      />
      <style>{`
        .silk-ring {
          border: 1.5px solid rgb(21 18 15 / 0.55);
          background: rgb(255 253 249 / 0.04);
          backdrop-filter: blur(0.5px);
          transition: background-color .35s var(--ease-silk), border-color .35s var(--ease-silk);
          display: grid; place-items: center;
          transform-origin: center;
        }
        .silk-ring[data-mode="magnet"] {
          border-color: rgb(255 95 46 / 0.65);
          background: rgb(255 95 46 / 0.06);
        }
        .silk-ring[data-mode="label"] {
          border-color: transparent;
          background: var(--color-ink);
          box-shadow: var(--shadow-ink);
        }
        .silk-ring[data-mode="text"] { border-color: transparent; background: var(--color-ember); }
        .silk-label {
          font: 500 11px/1 var(--font-mono); letter-spacing: .16em; text-transform: uppercase;
          color: #fff; opacity: 0; transform: scale(.6);
          transition: opacity .3s var(--ease-silk), transform .45s var(--ease-spring);
          white-space: nowrap;
        }
        .silk-ring[data-mode="label"] .silk-label { opacity: 1; transform: scale(1); }
        .silk-ring[data-theme="dark"][data-mode="default"] { border-color: rgb(255 255 255 / 0.75); }
        .silk-ring[data-theme="dark"][data-mode="label"] { background: var(--color-ember); box-shadow: var(--shadow-ember); }
      `}</style>
    </div>
  );
}

/** Tapered, gradient silk ribbon through the trail using quadratic mid-point smoothing. */
function drawRibbon(ctx: CanvasRenderingContext2D, pts: TrailPoint[], now: number) {
  const n = pts.length;
  const left: [number, number][] = [];
  const right: [number, number][] = [];
  for (let i = 0; i < n; i++) {
    const p = pts[i]!;
    const a = pts[Math.max(0, i - 1)]!;
    const b = pts[Math.min(n - 1, i + 1)]!;
    let nx = -(b.y - a.y);
    let ny = b.x - a.x;
    const len = Math.hypot(nx, ny) || 1;
    nx /= len;
    ny /= len;
    const age = 1 - (now - p.t) / TRAIL_LIFE; // 1 at head → 0 at tail
    const along = i / (n - 1);
    const w = Math.max(0, 5.5 * Math.pow(along, 1.4) * age);
    left.push([p.x + nx * w, p.y + ny * w]);
    right.push([p.x - nx * w, p.y - ny * w]);
  }
  const head = pts[n - 1]!;
  const tail = pts[0]!;
  const grad = ctx.createLinearGradient(tail.x, tail.y, head.x, head.y);
  grad.addColorStop(0, "rgba(168,162,218,0)");
  grad.addColorStop(0.45, "rgba(168,162,218,0.35)");
  grad.addColorStop(1, "rgba(255,95,46,0.7)");

  ctx.beginPath();
  ctx.moveTo(left[0]![0], left[0]![1]);
  for (let i = 1; i < n - 1; i++) {
    const mx = (left[i]![0] + left[i + 1]![0]) / 2;
    const my = (left[i]![1] + left[i + 1]![1]) / 2;
    ctx.quadraticCurveTo(left[i]![0], left[i]![1], mx, my);
  }
  ctx.lineTo(head.x, head.y);
  for (let i = n - 1; i > 0; i--) {
    const mx = (right[i]![0] + right[i - 1]![0]) / 2;
    const my = (right[i]![1] + right[i - 1]![1]) / 2;
    ctx.quadraticCurveTo(right[i]![0], right[i]![1], mx, my);
  }
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();
}
