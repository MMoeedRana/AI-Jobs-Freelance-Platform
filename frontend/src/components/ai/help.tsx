"use client";

import { motion } from "motion/react";
import { ArrowLeft, ArrowUpRight, BookOpen, Compass, LifeBuoy, Scale, Search } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useMemo, useState } from "react";
import { SpotlightCard } from "@/components/motion/spotlight-card";
import { ButtonLink } from "@/components/ui/button";
import { Badge, Card, EASE, EmptyState, ErrorState, ListSkeleton, PageHeader } from "@/components/ui/kit";
import { type ArticleBrief, aiApi } from "@/lib/ai";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const GROUPS: { type: ArticleBrief["source_type"]; label: string; blurb: string; icon: typeof BookOpen }[] = [
  { type: "help", label: "Using Nuvra", blurb: "Accounts, CVs, applying, hiring and messages.", icon: LifeBuoy },
  { type: "career_guide", label: "Career guides", blurb: "CVs, cover letters, interviews, pay and staying safe.", icon: BookOpen },
  { type: "policy", label: "Policies", blurb: "Community guidelines, moderation and privacy.", icon: Scale },
];

export function HelpCentre() {
  const res = useApi(() => aiApi.articles(), []);
  const [q, setQ] = useState("");
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const all = res.data ?? [];
    return needle ? all.filter((a) => `${a.title} ${a.summary}`.toLowerCase().includes(needle)) : all;
  }, [res.data, q]);

  return (
    <div className="space-y-6 md:space-y-8">
      <PageHeader
        eyebrow="Help centre"
        title="Clear answers,"
        accent="written down."
        description="How Nuvra works, practical career guides and the rules everyone plays by. The career coach answers from these same pages."
        actions={<ButtonLink href="/app/coach" variant="ember" icon={<Compass className="h-4 w-4" />}>Ask the coach</ButtonLink>}
      />
      <div className="relative max-w-xl">
        <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" />
        <label htmlFor="help-q" className="sr-only">Filter articles</label>
        <input
          id="help-q"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Filter articles — e.g. CV, interview, report"
          className="h-12 w-full rounded-full border border-line bg-surface pl-11 pr-4 text-[15px] shadow-(--shadow-soft) outline-none transition-[border-color,box-shadow] duration-300 placeholder:text-ink-4 focus:border-ember focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]"
        />
      </div>
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {!res.data ? (
        <ListSkeleton rows={3} />
      ) : filtered.length === 0 ? (
        <EmptyState icon={<Search className="h-5 w-5" />} title="No articles match" body="Try a shorter word, or ask the career coach." action={<ButtonLink href="/app/coach">Ask the coach</ButtonLink>} />
      ) : (
        GROUPS.map((g) => {
          const items = filtered.filter((a) => a.source_type === g.type);
          if (!items.length) return null;
          return (
            <section key={g.type} aria-labelledby={`grp-${g.type}`}>
              <div className="mb-3 flex items-end gap-3">
                <span className="grid h-9 w-9 place-items-center rounded-xl bg-ink text-surface"><g.icon className="h-4 w-4" /></span>
                <div>
                  <h2 id={`grp-${g.type}`} className="text-[18px] font-medium tracking-[-0.02em]">{g.label}</h2>
                  <p className="text-[12.5px] text-ink-3">{g.blurb}</p>
                </div>
              </div>
              <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {items.map((a, i) => (
                  <motion.li key={a.slug} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 8) * 0.04, duration: 0.6, ease: EASE }}>
                    <Link href={`/app/help/${a.slug}`} className="block h-full rounded-[24px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember">
                      <SpotlightCard className="group h-full rounded-[24px] border border-line bg-surface p-5 shadow-(--shadow-soft) transition-[transform,box-shadow] duration-500 ease-(--ease-silk) hover:-translate-y-0.5 hover:shadow-(--shadow-lift)">
                        <p className="flex items-start justify-between gap-3 text-[15.5px] font-medium tracking-[-0.015em] group-hover:text-ember-600">
                          {a.title}
                          <ArrowUpRight className="mt-0.5 h-4 w-4 shrink-0 text-ink-4 transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-ember" />
                        </p>
                        <p className="mt-1.5 text-[13px] leading-relaxed text-ink-2">{a.summary}</p>
                      </SpotlightCard>
                    </Link>
                  </motion.li>
                ))}
              </ul>
            </section>
          );
        })
      )}
    </div>
  );
}

/** Paragraphs with **bold** runs; the article files use nothing richer. */
function Prose({ text }: { text: string }) {
  return (
    <>
      {text.split(/\n{2,}/).map((para, i) => (
        <p key={i} className="mt-3 text-[15px] leading-[1.8] text-ink-2 first:mt-0">
          {para.split(/\*\*(.+?)\*\*/g).map((part, j) => (j % 2 ? <strong key={j} className="font-medium text-ink">{part}</strong> : <Fragment key={j}>{part}</Fragment>))}
        </p>
      ))}
    </>
  );
}

export function HelpArticle({ slug }: { slug: string }) {
  const res = useApi(() => aiApi.article(slug), [slug]);
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    if (!res.data) return;
    const hash = decodeURIComponent(window.location.hash.slice(1));
    if (hash) {
      const el = document.getElementById(hash);
      if (el) window.setTimeout(() => el.scrollIntoView({ behavior: "smooth", block: "start" }), 120);
    }
    const obs = new IntersectionObserver(
      (entries) => {
        const top = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
        if (top) setActive(top.target.id);
      },
      { rootMargin: "-20% 0px -65% 0px" },
    );
    res.data.sections.forEach((s) => {
      const el = document.getElementById(s.anchor);
      if (el) obs.observe(el);
    });
    return () => obs.disconnect();
  }, [res.data]);

  if (res.error) return <ErrorState message={res.error.status === 404 ? "This article doesn't exist." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const a = res.data;

  return (
    <div className="space-y-5">
      <Link href="/app/help" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> Help centre
      </Link>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_260px]">
        <Card as="article" className="grain relative overflow-hidden p-5 sm:p-8 lg:p-10">
          <div className="pointer-events-none absolute -right-24 -top-28 h-72 w-72 rounded-full bg-peach/40 blur-3xl" />
          <div className="relative max-w-2xl">
            <Badge tone={a.source_type === "policy" ? "dusk" : a.source_type === "career_guide" ? "ember" : "neutral"}>{a.source_label}</Badge>
            <motion.h1
              className="text-display mt-4 text-[clamp(1.9rem,4vw,3rem)]"
              initial={{ opacity: 0, y: 12, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              transition={{ duration: 0.8, ease: EASE }}
            >
              {a.title}
            </motion.h1>
            <p className="mt-3 text-[16px] leading-relaxed text-ink-2">{a.summary}</p>
            <div className="mt-8 space-y-9">
              {a.sections.map((s, i) => (
                <motion.section key={s.anchor} id={s.anchor} className="scroll-mt-28" initial={{ opacity: 0, y: 12 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-40px" }} transition={{ duration: 0.6, delay: i === 0 ? 0.2 : 0, ease: EASE }}>
                  <h2 className="group text-[20px] font-medium tracking-[-0.02em]">
                    <a href={`#${s.anchor}`} className="hover:text-ember-600">
                      {s.heading}
                      <span className="ml-2 text-ink-4 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden>#</span>
                    </a>
                  </h2>
                  <div className="mt-3">
                    <Prose text={s.text} />
                  </div>
                </motion.section>
              ))}
            </div>
          </div>
        </Card>
        <aside className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          <Card className="hidden p-5 lg:block">
            <p className="eyebrow text-ink-3">On this page</p>
            <nav className="mt-3" aria-label="Sections">
              <ul className="space-y-0.5 border-l border-line">
                {a.sections.map((s) => (
                  <li key={s.anchor}>
                    <a
                      href={`#${s.anchor}`}
                      className={cn(
                        "-ml-px block border-l-2 py-1.5 pl-3 text-[13px] transition-colors duration-300",
                        active === s.anchor ? "border-ember font-medium text-ink" : "border-transparent text-ink-3 hover:text-ink",
                      )}
                    >
                      {s.heading}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
          </Card>
          <Card className="p-5">
            <p className="text-[15px] font-medium">Still unsure?</p>
            <p className="mt-1 text-[13px] text-ink-2">Ask the career coach — it answers from these pages and links back to them.</p>
            <ButtonLink href="/app/coach" size="sm" variant="ember" className="mt-3 w-full" icon={<Compass className="h-3.5 w-3.5" />}>Ask the coach</ButtonLink>
          </Card>
          {a.related.length > 0 && (
            <Card className="p-5">
              <p className="eyebrow text-ink-3">Related</p>
              <ul className="mt-3 space-y-2">
                {a.related.map((r) => (
                  <li key={r.slug}>
                    <Link href={`/app/help/${r.slug}`} className="group block rounded-2xl px-3 py-2 -mx-3 transition-colors hover:bg-surface-2">
                      <span className="text-[13.5px] font-medium group-hover:text-ember-600">{r.title}</span>
                      <span className="block text-[12px] text-ink-3">{r.source_label}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </aside>
      </div>
    </div>
  );
}
