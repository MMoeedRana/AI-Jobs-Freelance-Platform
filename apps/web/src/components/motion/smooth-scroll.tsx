"use client";

import Lenis from "lenis";
import { createContext, useContext, useEffect, useState } from "react";
import { prefersReducedMotion } from "@/lib/utils";

const LenisContext = createContext<Lenis | null>(null);
export const useLenis = () => useContext(LenisContext);

/**
 * Inertial smooth scrolling (Lenis) with anchor-link support. Disabled for reduced motion,
 * and native scrolling is kept on touch devices (Lenis default) for platform-correct feel.
 */
export function SmoothScroll({ children }: { children: React.ReactNode }) {
  const [lenis, setLenis] = useState<Lenis | null>(null);

  useEffect(() => {
    if (prefersReducedMotion()) return;
    const instance = new Lenis({
      lerp: 0.085,
      wheelMultiplier: 0.95,
      anchors: { offset: -88 },
      autoRaf: true,
    });
    document.documentElement.style.setProperty("--scroll-velocity", "0");
    instance.on("scroll", (l: Lenis) => {
      document.documentElement.style.setProperty("--scroll-velocity", l.velocity.toFixed(2));
    });
    // eslint-disable-next-line react-hooks/set-state-in-effect -- expose instance to consumers once created
    setLenis(instance);
    return () => {
      instance.destroy();
      setLenis(null);
    };
  }, []);

  return <LenisContext.Provider value={lenis}>{children}</LenisContext.Provider>;
}
