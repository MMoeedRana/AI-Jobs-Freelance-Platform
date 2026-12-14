"use client";

import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, LogOut, Mail, Menu, PanelLeftClose, PanelLeft, Search, Settings, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { Logo, LogoMark } from "@/components/brand/logo";
import { NotificationsBell, useUnreadCounts } from "@/components/market/messages";
import { Button, ButtonLink } from "@/components/ui/button";
import { Toaster } from "@/components/ui/kit";
import { AuthProvider, useAuth, useUser } from "@/lib/auth-context";
import { cn, initials } from "@/lib/utils";
import { isActive, mobileNav, navFor, type NavItem } from "./nav-items";

type Counts = { notifications: number; messages: number };
const CountsContext = createContext<{ counts: Counts | null; refresh: () => void }>({ counts: null, refresh: () => {} });

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <ShellFrame>{children}</ShellFrame>
    </AuthProvider>
  );
}

function ShellFrame({ children }: { children: React.ReactNode }) {
  const { state, reload } = useAuth();
  const unread = useUnreadCountsWhenReady(state.status === "authenticated");
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const pathname = usePathname();

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restore persisted UI preference
    setCollapsed(localStorage.getItem("nv:sidebar") === "collapsed");
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- close drawer on navigation
    setDrawer(false);
  }, [pathname]);

  const toggle = () => {
    setCollapsed((c) => {
      localStorage.setItem("nv:sidebar", c ? "expanded" : "collapsed");
      return !c;
    });
  };

  return (
    <CountsContext.Provider value={unread}>
    <div className="min-h-svh md:p-3 lg:p-4">
      <div className="flex min-h-[calc(100svh-2rem)] gap-3 lg:gap-4">
        <Sidebar collapsed={collapsed} onToggle={toggle} />
        <div className="flex min-w-0 flex-1 flex-col">
          <Topbar onMenu={() => setDrawer(true)} />
          <main id="main" className="flex-1 px-4 pb-28 pt-2 xs:px-5 md:px-2 md:pb-8 lg:px-4">
            <motion.div
              key={pathname}
              initial={{ opacity: 0, y: 14, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
              className="mx-auto w-full max-w-[1440px]"
            >
              {state.status === "loading" && <ShellSkeleton />}
              {state.status === "error" && <ShellError message={state.error.message} onRetry={() => void reload()} />}
              {/* Always mounted so routing can validate the segment; pages render nothing until a user is known. */}
              <div hidden={state.status !== "authenticated"}>{children}</div>
            </motion.div>
          </main>
        </div>
      </div>
      <MobileTabBar />
      <Drawer open={drawer} onClose={() => setDrawer(false)} />
      <Toaster />
    </div>
    </CountsContext.Provider>
  );
}

function useUnreadCountsWhenReady(ready: boolean) {
  const res = useUnreadCounts(ready);
  const pathname = usePathname();
  const { reload } = res;
  useEffect(() => {
    // Navigating (e.g. reading a thread) is the most common moment counts change.
    if (ready) void reload();
  }, [ready, pathname, reload]);
  return { counts: ready ? res.data : null, refresh: () => void reload() };
}

function NavBadge({ item, className }: { item: NavItem; className?: string }) {
  const { counts } = useContext(CountsContext);
  const n = item.badge === "messages" ? counts?.messages ?? 0 : 0;
  if (!n) return null;
  return (
    <span className={cn("grid h-5 min-w-5 place-items-center rounded-full bg-ember px-1 text-[10.5px] font-semibold text-white", className)}>
      {n > 9 ? "9+" : n}
    </span>
  );
}

function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const pathname = usePathname();
  const sections = navFor(useUser());
  return (
    <aside
      className={cn(
        "sticky top-3 hidden h-[calc(100svh-1.5rem)] shrink-0 flex-col rounded-[28px] border border-line bg-surface/80 p-3 shadow-(--shadow-soft) backdrop-blur-xl transition-[width] duration-700 ease-(--ease-silk) md:flex lg:top-4 lg:h-[calc(100svh-2rem)]",
        collapsed ? "w-[76px]" : "w-[76px] xl:w-[248px]",
      )}
      aria-label="App navigation"
    >
      <div className={cn("flex h-12 items-center px-2", collapsed ? "justify-center" : "justify-center xl:justify-between")}>
        <span className={cn(collapsed ? "block" : "block xl:hidden")}>
          <LogoMark />
        </span>
        <span className={cn(collapsed ? "hidden" : "hidden xl:block")}>
          <Logo />
        </span>
      </div>
      <nav className="mt-4 flex-1 overflow-y-auto scrollbar-none" data-lenis-prevent>
        {sections.map((section, si) => (
          <div key={section.label} className={cn(si > 0 && "mt-4")}>
            <p className={cn("eyebrow mb-1.5 px-3.5 text-[10px] text-ink-4", collapsed ? "hidden" : "hidden xl:block")}>{section.label}</p>
            {si > 0 && <div className={cn("mx-auto mb-3 h-px w-8 bg-line-strong", collapsed ? "block" : "block xl:hidden")} />}
            <ul className="space-y-1">
              {section.items.map((item) => {
                const active = isActive(pathname, item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      title={item.label}
                      className={cn(
                        "group relative flex h-11 items-center gap-3 rounded-2xl px-3.5 text-[14px] transition-colors duration-300",
                        active ? "text-surface" : "text-ink-2 hover:text-ink",
                        collapsed ? "justify-center" : "justify-center xl:justify-start",
                      )}
                    >
                      {active && (
                        <motion.span
                          layoutId="side-active"
                          className="absolute inset-0 -z-0 rounded-2xl bg-ink shadow-(--shadow-ink)"
                          transition={{ type: "spring", stiffness: 420, damping: 34 }}
                        />
                      )}
                      {!active && (
                        <span className="absolute inset-0 scale-90 rounded-2xl bg-ink/[0.05] opacity-0 transition-all duration-500 ease-(--ease-silk) group-hover:scale-100 group-hover:opacity-100" />
                      )}
                      <item.icon className={cn("relative h-[18px] w-[18px] shrink-0 transition-transform duration-500 ease-(--ease-spring) group-hover:scale-110", active && "text-ember-300")} />
                      <span className={cn("relative flex-1 truncate", collapsed ? "hidden" : "hidden xl:inline")}>{item.label}</span>
                      <NavBadge item={item} className={cn("relative", collapsed ? "absolute right-1 top-1 h-4 min-w-4 text-[9px]" : "absolute right-1 top-1 h-4 min-w-4 text-[9px] xl:static xl:h-5 xl:min-w-5 xl:text-[10.5px]")} />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
      <button
        type="button"
        onClick={onToggle}
        className="mt-3 hidden h-11 items-center justify-center gap-2 rounded-2xl text-[13px] text-ink-3 transition-colors hover:bg-ink/5 hover:text-ink xl:flex"
        aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
      >
        {collapsed ? <PanelLeft className="h-[18px] w-[18px]" /> : <><PanelLeftClose className="h-[18px] w-[18px]" /> Collapse</>}
      </button>
    </aside>
  );
}

function Topbar({ onMenu }: { onMenu: () => void }) {
  return (
    <header className="sticky top-0 z-30 flex h-[72px] items-center gap-3 bg-canvas/80 px-4 backdrop-blur-xl xs:px-5 md:h-20 md:bg-transparent md:px-2 md:backdrop-blur-none lg:px-4">
      <button
        type="button"
        onClick={onMenu}
        className="grid h-11 w-11 place-items-center rounded-full bg-surface shadow-(--shadow-soft) md:hidden"
        aria-label="Open navigation"
      >
        <Menu className="h-5 w-5" />
      </button>
      <div className="md:hidden">
        <LogoMark />
      </div>
      <TopSearch />
      <div className="ml-auto flex items-center gap-2">
        <MessagesButton />
        <BellWithCounts />
        <UserMenu />
      </div>
    </header>
  );
}

function TopSearch() {
  const router = useRouter();
  const user = useUser();
  const ref = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        ref.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const employer = user?.account_type === "employer";
  return (
    <form
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        const term = q.trim();
        router.push(employer ? `/app/projects${term ? `?q=${encodeURIComponent(term)}` : ""}` : `/app/jobs${term ? `?q=${encodeURIComponent(term)}` : ""}`);
        ref.current?.blur();
      }}
      className="group relative ml-auto hidden max-w-md flex-1 sm:block md:ml-0"
    >
      <label htmlFor="top-search" className="sr-only">Search</label>
      <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" />
      <input
        ref={ref}
        id="top-search"
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder={employer ? "Search freelance projects…" : "Search jobs by title or skill…"}
        className="h-12 w-full rounded-full border border-line bg-surface pl-11 pr-16 text-[14px] shadow-(--shadow-soft) outline-none transition-[box-shadow,border-color] placeholder:text-ink-4 focus:border-ember focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]"
      />
      <kbd className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg border border-line bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-3">⌘K</kbd>
    </form>
  );
}

function MessagesButton() {
  const { counts } = useContext(CountsContext);
  const n = counts?.messages ?? 0;
  return (
    <Link
      href="/app/messages"
      aria-label={n ? `Messages, ${n} unread` : "Messages"}
      className="relative hidden h-11 w-11 place-items-center rounded-full bg-surface text-ink shadow-(--shadow-soft) transition-transform duration-500 ease-(--ease-spring) hover:-translate-y-0.5 xs:grid"
    >
      <Mail className="h-[18px] w-[18px]" />
      {n > 0 && <span className="absolute right-2.5 top-2.5 h-2 w-2 rounded-full bg-ember ring-2 ring-surface" />}
    </Link>
  );
}

function BellWithCounts() {
  const { counts, refresh } = useContext(CountsContext);
  return <NotificationsBell counts={counts} onChange={refresh} />;
}

function UserMenu() {
  const { state, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, []);
  if (state.status !== "authenticated") return null;
  const u = state.user;
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="flex h-11 items-center gap-2 rounded-full bg-surface p-1 pr-1 shadow-(--shadow-soft) xl:pr-3"
      >
        <span className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-dusk via-peach to-ember text-[13px] font-semibold text-ink">
          {initials(u.full_name)}
        </span>
        <span className="hidden max-w-[120px] truncate text-[13.5px] font-medium xl:block">{u.full_name.split(" ")[0]}</span>
        <ChevronDown className={cn("hidden h-4 w-4 text-ink-3 transition-transform xl:block", open && "rotate-180")} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            role="menu"
            initial={{ opacity: 0, y: -8, scale: 0.97, filter: "blur(4px)" }}
            animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: -6, scale: 0.98, filter: "blur(4px)" }}
            transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            className="absolute right-0 top-[calc(100%+10px)] z-50 w-64 origin-top-right rounded-3xl border border-line bg-surface p-2 shadow-(--shadow-lift)"
          >
            <div className="px-3 py-2.5">
              <p className="truncate text-[14px] font-medium">{u.full_name}</p>
              <p className="truncate text-[12.5px] text-ink-3">{u.email}</p>
            </div>
            <div className="my-1 h-px bg-line" />
            <Link role="menuitem" href="/app/settings" onClick={() => setOpen(false)} className="flex items-center gap-2.5 rounded-2xl px-3 py-2.5 text-[14px] hover:bg-surface-2">
              <Settings className="h-4 w-4 text-ink-3" /> Settings & security
            </Link>
            <button role="menuitem" type="button" onClick={() => void signOut()} className="flex w-full items-center gap-2.5 rounded-2xl px-3 py-2.5 text-left text-[14px] text-danger hover:bg-danger-soft">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function MobileTabBar() {
  const pathname = usePathname();
  const items = mobileNav(useUser());
  return (
    <nav aria-label="Quick navigation" className="fixed inset-x-3 bottom-3 z-40 md:hidden">
      <ul className="glass-ink mx-auto flex max-w-md items-center justify-between rounded-full p-1.5 shadow-(--shadow-lift)" data-surface="dark">
        {items.map((item) => {
          const active = isActive(pathname, item.href);
          return (
            <li key={item.href} className="flex-1">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn("relative flex h-12 flex-col items-center justify-center gap-0.5 rounded-full text-[10px] transition-colors", active ? "text-ink" : "text-surface/70")}
              >
                {active && <motion.span layoutId="tab-active" className="absolute inset-0 rounded-full bg-surface" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                <span className="relative">
                  <item.icon className="h-[18px] w-[18px]" />
                  <NavBadge item={item} className="absolute -right-2.5 -top-1.5 h-4 min-w-4 text-[9px]" />
                </span>
                <span className="relative">{item.short}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function Drawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const pathname = usePathname();
  const items = navFor(useUser()).flatMap((sec) => sec.items);
  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div className="fixed inset-0 z-50 bg-ink/30 backdrop-blur-sm md:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <motion.aside
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="fixed inset-y-2 left-2 z-50 flex w-[min(300px,calc(100vw-1rem))] flex-col rounded-[28px] bg-surface p-4 shadow-(--shadow-lift) md:hidden"
            initial={{ x: "-110%" }}
            animate={{ x: 0 }}
            exit={{ x: "-110%" }}
            transition={{ type: "spring", stiffness: 320, damping: 34 }}
          >
            <div className="flex items-center justify-between">
              <Logo />
              <button type="button" onClick={onClose} aria-label="Close navigation" className="grid h-10 w-10 place-items-center rounded-full bg-surface-2">
                <X className="h-5 w-5" />
              </button>
            </div>
            <ul className="mt-6 space-y-1 overflow-y-auto" data-lenis-prevent>
              {items.map((item, i) => {
                const active = isActive(pathname, item.href);
                return (
                  <motion.li key={item.href} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.05 + i * 0.03 }}>
                    <Link
                      href={item.href}
                      className={cn("flex h-12 items-center gap-3 rounded-2xl px-4 text-[15px]", active ? "bg-ink text-surface" : "text-ink-2 hover:bg-surface-2")}
                    >
                      <item.icon className={cn("h-[18px] w-[18px]", active && "text-ember-300")} /> <span className="flex-1">{item.label}</span>
                      <NavBadge item={item} />
                    </Link>
                  </motion.li>
                );
              })}
            </ul>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

function ShellError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="grid min-h-[60svh] place-items-center p-6">
      <div className="max-w-sm text-center">
        <LogoMark className="mx-auto h-10 w-10" />
        <h1 className="mt-6 text-2xl font-medium tracking-[-0.03em]">We can&apos;t reach Nuvra right now</h1>
        <p className="mt-2 text-[14.5px] text-ink-2">{message}</p>
        <div className="mt-6 flex justify-center gap-2">
          <Button onClick={onRetry}>Try again</Button>
          <ButtonLink href="/login" variant="secondary">Sign in</ButtonLink>
        </div>
      </div>
    </div>
  );
}

function ShellSkeleton() {
  return (
    <div className="grid min-h-[60svh] place-items-center" aria-busy="true" aria-live="polite">
      <div className="flex flex-col items-center gap-5">
        <LogoMark className="h-12 w-12 animate-pulse" />
        <div className="h-1 w-40 overflow-hidden rounded-full bg-ink/8">
          <div className="h-full w-1/3 animate-[loader_1.2s_ease-in-out_infinite] rounded-full bg-ember" />
        </div>
        <span className="sr-only">Loading your workspace</span>
        <style>{`@keyframes loader { 0% { transform: translateX(-100%) } 100% { transform: translateX(300%) } }`}</style>
      </div>
    </div>
  );
}
