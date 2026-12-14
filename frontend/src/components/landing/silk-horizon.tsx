"use client";

/**
 * Silk Horizon — a hand-written WebGL fragment shader (no 3D library).
 * Layered silk dunes over a still-water horizon with a mirrored reflection.
 *  · The pointer creates a soft "gravity well" that lifts the silk beneath it.
 *  · Scrolling advances the light from dawn toward a warmer dusk.
 *  · Pauses off-screen / in background tabs; static single frame for reduced motion.
 *  · A CSS gradient underneath is the graceful fallback when WebGL is unavailable.
 */

import { useEffect, useRef } from "react";
import { cn, prefersReducedMotion } from "@/lib/utils";

const VERT = `
attribute vec2 aPos;
void main() { gl_Position = vec4(aPos, 0.0, 1.0); }
`;

const FRAG = `
precision highp float;
uniform vec2 uRes;
uniform float uTime;
uniform vec2 uMouse;      // 0..1, y up
uniform float uMouseAmt;  // 0..1 eased presence
uniform float uScroll;    // 0..1

const float H = 0.21;     // horizon

float g(float x, float c, float w) { float d = (x - c) / w; return exp(-d * d); }

float ridge(float x, float k, float t) {
  float drift = sin(t * 0.13 + k * 1.9) * 0.05;
  float a = 0.0;
  if (k < 0.5) {         // far haze
    a = 0.16 * g(x, 0.62 + drift, 0.34) + 0.07 * g(x, 0.12 - drift, 0.22);
  } else if (k < 1.5) {  // mid veil
    a = 0.20 * g(x, 0.70 + drift, 0.22) + 0.10 * g(x, 0.30 + drift * 0.5, 0.2);
  } else if (k < 2.5) {  // peach silk
    a = 0.13 * g(x, 0.58 - drift, 0.20) + 0.09 * g(x, 0.22 + drift, 0.17) + 0.05 * g(x, 0.95, 0.15);
  } else {               // ember foreground
    a = 0.075 * g(x, 0.26 + drift * 0.6, 0.16) + 0.05 * g(x, 0.80 - drift, 0.2);
  }
  a += 0.006 * sin(x * 9.0 + t * 0.55 + k * 2.3) + 0.003 * sin(x * 23.0 - t * 0.8 + k);
  float lift = 0.085 * uMouseAmt * g(x, uMouse.x, 0.11 + 0.03 * k)
             * (0.55 + 0.45 * k / 3.0) * smoothstep(0.0, 0.7, uMouse.y);
  return H + a + lift + uScroll * 0.03 * (3.0 - k) / 3.0;
}

vec3 sky(vec2 p, float warm) {
  vec3 top   = vec3(0.985, 0.965, 0.935);
  vec3 haze  = vec3(0.80, 0.78, 0.90);
  vec3 glow  = vec3(1.0, 0.86, 0.74);
  vec3 c = mix(haze, top, smoothstep(0.25, 0.95, p.y));
  c = mix(c, glow, g(p.x, 0.78, 0.35) * smoothstep(0.95, 0.3, p.y) * (0.55 + 0.35 * warm));
  c = mix(c, vec3(0.86, 0.84, 0.95), g(p.x, 0.05, 0.25) * 0.5 * smoothstep(0.9, 0.35, p.y));
  return c;
}

vec3 layerColor(float k, float d, float warm) {
  // d = distance below the ridge crest (>= 0)
  vec3 c;
  if (k < 0.5)      c = mix(vec3(0.90, 0.88, 0.95), vec3(0.84, 0.81, 0.92), d * 4.0);
  else if (k < 1.5) c = mix(vec3(0.99, 0.93, 0.89), vec3(0.93, 0.85, 0.86), d * 3.0);
  else if (k < 2.5) c = mix(vec3(1.0, 0.86, 0.70), vec3(0.98, 0.70, 0.52), d * 3.5);
  else              c = mix(vec3(1.0, 0.62, 0.40), vec3(0.95, 0.38, 0.26), d * 4.0);
  return mix(c, c * vec3(1.03, 0.95, 0.9), warm * 0.6);
}

vec3 scene(vec2 p, float t, float px, float warm) {
  vec3 col = sky(p, warm);
  for (int i = 0; i < 4; i++) {
    float k = float(i);
    float h = ridge(p.x, k, t);
    float d = h - p.y;
    float mask = smoothstep(-px, px, d);
    // Fake silk lighting from the slope.
    float slope = (ridge(p.x + 0.004, k, t) - h) / 0.004;
    float light = clamp(0.5 + slope * 0.9, 0.0, 1.0);
    vec3 lc = layerColor(k, max(d, 0.0), warm);
    lc *= 0.9 + 0.22 * light;
    lc += vec3(1.0, 0.95, 0.9) * pow(light, 6.0) * 0.18;
    // translucent silk: back layers let light through
    float alpha = k < 1.5 ? 0.78 : 0.94;
    col = mix(col, lc, mask * alpha);
    // fine silk rim (ink hairline on front layers, light edge on back)
    float rim = 1.0 - smoothstep(0.0, px * 1.6, abs(d));
    vec3 rimCol = k > 1.5 ? vec3(0.25, 0.15, 0.12) : vec3(1.0);
    col = mix(col, rimCol, rim * (k > 1.5 ? 0.55 : 0.35));
  }
  return col;
}

void main() {
  vec2 uv = gl_FragCoord.xy / uRes;
  float aspect = uRes.x / uRes.y;
  float scale = clamp(aspect / 1.7, 0.55, 1.4);
  vec2 p = vec2((uv.x - 0.5) * scale + 0.5, uv.y);
  float px = 1.5 / uRes.y;
  float t = uTime;
  float warm = uScroll;

  vec3 col;
  if (p.y >= H) {
    col = scene(p, t, px, warm);
  } else {
    // Reflection on still water with gentle ripples.
    float depth = (H - p.y) / H;
    float ripple = sin(p.y * 160.0 - t * 1.4) * 0.0025 * depth + sin(p.x * 40.0 + t) * 0.0012;
    vec2 q = vec2(p.x + ripple, 2.0 * H - p.y);
    col = scene(q, t, px * (1.0 + depth * 6.0), warm);
    vec3 water = mix(vec3(0.99, 0.70, 0.55), vec3(0.83, 0.64, 0.80), g(p.x, 0.1, 0.5));
    col = mix(col, water, 0.25 + depth * 0.55);
    // horizon sheen
    col += vec3(1.0, 0.85, 0.75) * (1.0 - smoothstep(0.0, 0.012, H - p.y)) * 0.25;
  }
  // soft vignette + film grain
  float vig = smoothstep(1.25, 0.35, length((uv - vec2(0.5, 0.55)) * vec2(1.0, 1.25)));
  col *= 0.9 + 0.1 * vig;
  float n = fract(sin(dot(gl_FragCoord.xy + t, vec2(12.9898, 78.233))) * 43758.5453);
  col += (n - 0.5) * 0.018;
  gl_FragColor = vec4(col, 1.0);
}
`;

function compile(gl: WebGLRenderingContext, type: number, src: string) {
  const s = gl.createShader(type)!;
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    console.warn("[silk-horizon] shader compile failed", gl.getShaderInfoLog(s));
    return null;
  }
  return s;
}

export function SilkHorizon({ className }: { className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
    if (!gl) return;
    const vs = compile(gl, gl.VERTEX_SHADER, VERT);
    const fs = compile(gl, gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return;
    const prog = gl.createProgram()!;
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog);

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "aPos");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);

    const u = {
      res: gl.getUniformLocation(prog, "uRes"),
      time: gl.getUniformLocation(prog, "uTime"),
      mouse: gl.getUniformLocation(prog, "uMouse"),
      amt: gl.getUniformLocation(prog, "uMouseAmt"),
      scroll: gl.getUniformLocation(prog, "uScroll"),
    };

    const reduced = prefersReducedMotion();
    const mouse = { x: 0.7, y: 0.4, tx: 0.7, ty: 0.4, amt: 0, tamt: 0 };
    let scroll = 0;
    let raf = 0;
    let running = false;
    let start = performance.now();
    let width = 0;
    let height = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, window.innerWidth < 768 ? 1 : 1.5);
      const b = canvas.getBoundingClientRect();
      width = Math.max(1, Math.floor(b.width * dpr));
      height = Math.max(1, Math.floor(b.height * dpr));
      canvas.width = width;
      canvas.height = height;
      gl.viewport(0, 0, width, height);
      if (!running) draw(performance.now());
    };

    const draw = (now: number) => {
      const t = reduced ? 8 : (now - start) / 1000;
      mouse.x += (mouse.tx - mouse.x) * 0.06;
      mouse.y += (mouse.ty - mouse.y) * 0.06;
      mouse.amt += (mouse.tamt - mouse.amt) * 0.04;
      gl.uniform2f(u.res, width, height);
      gl.uniform1f(u.time, t);
      gl.uniform2f(u.mouse, mouse.x, mouse.y);
      gl.uniform1f(u.amt, mouse.amt);
      gl.uniform1f(u.scroll, scroll);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      canvas.dataset.ready = "1";
    };

    const loop = (now: number) => {
      draw(now);
      raf = requestAnimationFrame(loop);
    };
    const play = () => {
      if (running || reduced) return;
      running = true;
      raf = requestAnimationFrame(loop);
    };
    const pause = () => {
      running = false;
      cancelAnimationFrame(raf);
    };

    const onPointer = (e: PointerEvent) => {
      const b = canvas.getBoundingClientRect();
      const x = (e.clientX - b.left) / b.width;
      const y = 1 - (e.clientY - b.top) / b.height;
      const inside = x >= 0 && x <= 1 && y >= 0 && y <= 1;
      const aspect = b.width / b.height;
      const scale = Math.min(1.4, Math.max(0.55, aspect / 1.7));
      mouse.tx = (x - 0.5) * scale + 0.5;
      mouse.ty = y;
      mouse.tamt = inside && e.pointerType === "mouse" ? 1 : 0;
    };
    const onScroll = () => {
      const b = canvas.getBoundingClientRect();
      scroll = Math.min(1, Math.max(0, -b.top / Math.max(1, b.height)));
      if (reduced) draw(performance.now());
    };

    const io = new IntersectionObserver(([entry]) => (entry?.isIntersecting ? play() : pause()), {
      threshold: 0,
    });
    io.observe(canvas);
    const onVis = () => (document.hidden ? pause() : play());
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    window.addEventListener("pointermove", onPointer, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener("visibilitychange", onVis);
    resize();
    start = performance.now();

    return () => {
      pause();
      io.disconnect();
      ro.disconnect();
      window.removeEventListener("pointermove", onPointer);
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("visibilitychange", onVis);
      // Do not force-lose the context: React may re-run this effect on the same canvas.
      gl.deleteBuffer(buf);
      gl.deleteProgram(prog);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
    };
  }, []);

  return (
    <div className={cn("absolute inset-0 overflow-hidden", className)} aria-hidden>
      {/* Fallback / pre-paint gradient that matches the shader palette */}
      <div className="absolute inset-0 bg-[radial-gradient(120%_80%_at_78%_70%,#ffd9bd_0%,transparent_55%),radial-gradient(90%_70%_at_8%_65%,#d6d2ec_0%,transparent_60%),linear-gradient(180deg,#fbf6ef_0%,#f6e6da_55%,#f2b89a_78%,#e8a9b4_100%)]" />
      <canvas
        ref={canvasRef}
        className="absolute inset-0 h-full w-full opacity-0 transition-opacity duration-[1400ms] ease-(--ease-silk) data-[ready=1]:opacity-100"
      />
    </div>
  );
}
