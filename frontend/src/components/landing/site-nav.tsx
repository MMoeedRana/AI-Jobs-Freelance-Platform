"use client";

import { AnimatePresence, motion } from "motion/react";
import { Menu, X, ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/brand/logo";
import { ButtonLink } from "@/components/ui/button";
import { Magnetic } from "@/components/motion/magnetic";
import { site } from "@/lib/site";
import { cn } from "@/lib/utils";

/**
 * Floating navigation: transparent over the hero, condenses into a glass capsule on scroll,
 * tucks away while scrolling down and returns the moment you scroll up.
 */
export function SiteNav() {
  const [scrolled, setScrolled] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let last = window.scrollY;
    const onScroll = () => {
      const y = window.scrollY;
      setScrolled(y > 24);
      setHidden(y > 320 && y > last + 2);
      if (y < last - 2) setHidden(false);
      last = y;
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    document.documentElement.style.overflow = open ? "hidden" : "";
    return () => {
      document.documentElement.style.overflow = "";
    };
  }, [open]);

  return (
    <>
      <header
        className={cn(
          "fixed inset-x-0 top-0 z-50 transition-transform duration-700 ease-(--ease-silk)",
          hidden && !open ? "-translate-y-[120%]" : "translate-y-0",
        )}
      >
        <div className="container-page pt-3 md:pt-5">
          <nav
            aria-label="Main"
            className={cn(
              "mx-auto flex h-14 items-center justify-between rounded-full pl-4 pr-2 transition-all duration-700 ease-(--ease-silk) md:h-16 md:pl-6",
              scrolled ? "glass max-w-6xl shadow-(--shadow-soft)" : "max-w-[1400px] border border-transparent",
            )}
          >
            <Logo />
            <ul className="hidden items-center gap-1 md:flex">
              {site.nav.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="group relative block rounded-full px-3.5 py-2 text-[13.5px] text-ink-2 transition-colors duration-300 hover:text-ink lg:px-4"
                  >
                    <span className="absolute inset-0 scale-75 rounded-full bg-ink/[0.05] opacity-0 transition-all duration-500 ease-(--ease-silk) group-hover:scale-100 group-hover:opacity-100" />
                    <span className="relative">{item.label}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <div className="flex items-center gap-1.5">
              <Link
                href="/login"
                className="hidden rounded-full px-4 py-2 text-[13.5px] font-medium text-ink-2 transition-colors hover:text-ink sm:block"
              >
                Sign in
              </Link>
              <Magnetic strength={0.22} className="hidden sm:inline-flex">
                <ButtonLink href="/register" size="sm" className="h-10 px-5" iconRight={<ArrowUpRight className="h-4 w-4" />}>
                  Get started
                </ButtonLink>
              </Magnetic>
              <button
                type="button"
                onClick={() => setOpen((o) => !o)}
                aria-expanded={open}
                aria-controls="mobile-menu"
                aria-label={open ? "Close menu" : "Open menu"}
                className="grid h-11 w-11 place-items-center rounded-full bg-ink text-surface md:hidden"
              >
                {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
              </button>
            </div>
          </nav>
        </div>
      </header>

      <AnimatePresence>
        {open && (
          <motion.div
            id="mobile-menu"
            className="fixed inset-0 z-40 bg-canvas md:hidden"
            initial={{ clipPath: "circle(0% at calc(100% - 44px) 44px)" }}
            animate={{ clipPath: "circle(150% at calc(100% - 44px) 44px)" }}
            exit={{ clipPath: "circle(0% at calc(100% - 44px) 44px)" }}
            transition={{ duration: 0.75, ease: [0.65, 0, 0.35, 1] }}
          >
            <div className="flex h-full flex-col justify-between px-6 pb-10 pt-28">
              <ul className="space-y-1">
                {site.nav.map((item, i) => (
                  <motion.li
                    key={item.href}
                    initial={{ opacity: 0, y: 30, filter: "blur(8px)" }}
                    animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                    transition={{ delay: 0.25 + i * 0.07, duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                  >
                    <Link
                      href={item.href}
                      onClick={() => setOpen(false)}
                      className="flex items-baseline justify-between border-b border-line py-4 text-[2rem] font-medium tracking-[-0.04em]"
                    >
                      {item.label}
                      <span className="font-mono text-xs text-ink-3">0{i + 1}</span>
                    </Link>
                  </motion.li>
                ))}
              </ul>
              <motion.div
                className="grid gap-3"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.55, duration: 0.6 }}
              >
                <ButtonLink href="/register" size="lg" className="w-full" onClick={() => setOpen(false)}>
                  Create free account
                </ButtonLink>
                <ButtonLink href="/login" variant="secondary" size="lg" className="w-full" onClick={() => setOpen(false)}>
                  Sign in
                </ButtonLink>
              </motion.div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
