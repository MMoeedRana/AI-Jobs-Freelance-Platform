"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowDown, ArrowLeft, ArrowUp, ArrowUpRight, Info, MapPin, Sparkles, Wallet, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { SpotlightCard } from "@/components/motion/spotlight-card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Card, DemoBadge, Dialog, EASE, EmptyState, ErrorState, ListSkeleton, Skeleton, toast } from "@/components/ui/kit";
import { OrgAvatar } from "@/components/market/shared";
import { useUser } from "@/lib/auth-context";
import { discoveryApi } from "@/lib/discovery";
import { employmentLabel, payRange, seniorityLabel, timeAgo, workplaceLabel } from "@/lib/format";
import type { ExternalJob, Fit, FitBand, ModelRef, Recommendation } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

/* ── Fit band: four ordered steps instead of a falsely precise percentage ──── */

const BAND_STEPS: Record<FitBand, number> = { strong: 4, good: 3, partial: 2, low: 1 };

export function FitMeter({ band, label, className, dark }: { band: FitBand; label: string; className?: string; dark?: boolean }) {
  const steps = BAND_STEPS[band];
  return (
    <span className={cn("inline-flex items-center gap-2", className)} aria-label={`${label}: ${steps} of 4`}>
      <span className="flex items-end gap-[3px]" aria-hidden>
        {[1, 2, 3, 4].map((i) => (
          <motion.span
            key={i}
            initial={{ scaleY: 0.2, opacity: 0 }}
            animate={{ scaleY: 1, opacity: 1 }}
            transition={{ delay: 0.08 * i, duration: 0.5, ease: EASE }}
            className={cn(
              "block w-[5px] origin-bottom rounded-full",
              i <= steps ? "bg-ember" : dark ? "bg-surface/20" : "bg-ink/10",
            )}
            style={{ height: 6 + i * 3 }}
          />
        ))}
      </span>
      <span className="text-[13px] font-medium tracking-[-0.01em]">{label}</span>
    </span>
  );
}

function ModelNote({ model, className }: { model: ModelRef; className?: string }) {
  return (
    <p className={cn("flex items-start gap-2 text-[12.5px] leading-relaxed text-ink-3", className)}>
      <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <span>
        {model.notice}
        {model.version && <span className="font-mono text-[11px] text-ink-4"> · {model.version}</span>}
      </span>
    </p>
  );
}

/* ── “Why this?” — exact factors from the model, plus the skills behind them ─ */

export function FitDialog({
  fit,
  title,
  open,
  onClose,
  onDismiss,
}: {
  fit: Fit;
  title: string;
  open: boolean;
  onClose: () => void;
  onDismiss?: () => void;
}) {
  const max = Math.max(0.1, ...fit.reasons.map((r) => Math.abs(r.contribution)));
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Why this suggestion"
      description={title}
      footer={
        <>
          {onDismiss && (
            <Button variant="secondary" onClick={onDismiss} icon={<X className="h-4 w-4" />}>
              Not for me
            </Button>
          )}
          <Button onClick={onClose}>Got it</Button>
        </>
      }
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[22px] bg-surface-2 px-4 py-3.5">
          <FitMeter band={fit.band} label={fit.band_label} />
          <span className="text-[12px] tabular-nums text-ink-3">
            {fit.model.fallback ? "rule score" : "model score"} {fit.score.toFixed(2)}
          </span>
        </div>

        {fit.reasons.length > 0 && (
          <section aria-labelledby="fit-factors">
            <h3 id="fit-factors" className="eyebrow text-ink-3">
              What moved it
            </h3>
            <ul className="mt-3 space-y-2.5">
              {fit.reasons.map((r, i) => (
                <motion.li
                  key={r.key}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.05 * i, duration: 0.5, ease: EASE }}
                  className="grid grid-cols-[22px_minmax(0,1fr)] items-start gap-2.5"
                >
                  <span
                    className={cn("mt-0.5 grid h-[22px] w-[22px] place-items-center rounded-full", r.impact === "up" ? "bg-dusk-200 text-tide" : "bg-ember-100 text-ember-600")}
                    aria-label={r.impact === "up" ? "Raises the fit" : "Lowers the fit"}
                  >
                    {r.impact === "up" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />}
                  </span>
                  <div className="min-w-0">
                    <p className="text-[14px] leading-snug">{r.text}</p>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-ink/[0.05]" aria-hidden>
                      <motion.div
                        className={cn("h-full rounded-full", r.impact === "up" ? "bg-tide" : "bg-ember")}
                        initial={{ width: 0 }}
                        animate={{ width: `${(Math.abs(r.contribution) / max) * 100}%` }}
                        transition={{ duration: 0.9, ease: EASE, delay: 0.1 + 0.05 * i }}
                      />
                    </div>
                  </div>
                </motion.li>
              ))}
            </ul>
          </section>
        )}

        <section aria-labelledby="fit-skills" className="space-y-3">
          <h3 id="fit-skills" className="eyebrow text-ink-3">
            Skills
          </h3>
          {fit.matched.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {fit.matched.map((s) => (
                <span key={s} className="rounded-full bg-success-soft px-2.5 py-0.5 text-[12.5px] text-success">
                  ✓ {s}
                </span>
              ))}
              {fit.nice_matched.map((s) => (
                <span key={s} className="rounded-full bg-dusk-200/70 px-2.5 py-0.5 text-[12.5px] text-tide">
                  + {s}
                </span>
              ))}
            </div>
          )}
          {fit.missing.length > 0 && (
            <div>
              <p className="text-[12.5px] text-ink-3">Not on your profile yet</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {fit.missing.map((s) => (
                  <span key={s} className="rounded-full border border-dashed border-line-strong px-2.5 py-0.5 text-[12.5px] text-ink-2">
                    {s}
                  </span>
                ))}
              </div>
            </div>
          )}
        </section>

        <div className="space-y-2 border-t border-line pt-4">
          <ModelNote model={fit.model} />
          <p className="text-[12.5px] leading-relaxed text-ink-3">
            Only job-relevant signals are used: skills, experience, workplace, location and pay. Nothing about who you are. If a skill is
            missing, <Link href="/app/profile" className="font-medium text-ember-600 hover:underline">add it to your profile</Link>.
          </p>
        </div>
      </div>
    </Dialog>
  );
}

/* ── Fit panel on a job page ───────────────────────────────────────────────── */

export function FitPanel({ kind, id, title }: { kind: "job" | "external_job"; id: string; title: string }) {
  const user = useUser();
  const talent = user?.account_type === "talent";
  const res = useApi(talent ? () => (kind === "job" ? discoveryApi.jobFit(id) : discoveryApi.externalFit(id)) : null, [kind, id, talent]);
  const [open, setOpen] = useState(false);
  if (!talent) return null;
  if (res.error) return null; // the skill match card still explains the basics
  if (!res.data) return <Skeleton className="h-40 rounded-[26px]" />;
  const { fit } = res.data;
  return (
    <Card className="p-5">
      <p className="flex items-center gap-2 text-[15px] font-medium">
        <Sparkles className="h-4 w-4 text-ember" /> Your fit
      </p>
      {fit ? (
        <>
          <FitMeter band={fit.band} label={fit.band_label} className="mt-3" />
          <ul className="mt-3 space-y-1.5 text-[13.5px] text-ink-2">
            {fit.reasons.slice(0, 2).map((r) => (
              <li key={r.key} className="flex gap-2">
                {r.impact === "up" ? <ArrowUp className="mt-0.5 h-3.5 w-3.5 shrink-0 text-tide" /> : <ArrowDown className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ember" />}
                {r.text}
              </li>
            ))}
          </ul>
          <button type="button" onClick={() => setOpen(true)} className="mt-3 text-[13px] font-medium text-ember-600 hover:underline">
            See why →
          </button>
          <FitDialog fit={fit} title={title} open={open} onClose={() => setOpen(false)} />
        </>
      ) : (
        <>
          <p className="mt-2 text-[13.5px] text-ink-2">{res.data.reason ?? "We can't estimate a fit for this listing yet."}</p>
          <Link href="/app/profile" className="mt-3 inline-block text-[13px] font-medium text-ember-600 hover:underline">
            Update your skills →
          </Link>
        </>
      )}
    </Card>
  );
}

/* ── Suggested for you ─────────────────────────────────────────────────────── */

function itemTitle(r: Recommendation) {
  return r.job ? r.job.title : (r.external_job?.title ?? "");
}
function itemId(r: Recommendation) {
  return (r.job?.id ?? r.external_job?.id) as string;
}
function itemHref(r: Recommendation) {
  return r.kind === "job" ? `/app/jobs/${itemId(r)}` : `/app/jobs/partner/${itemId(r)}`;
}

export function RecommendedRail() {
  const user = useUser();
  const talent = user?.account_type === "talent";
  const res = useApi(talent ? () => discoveryApi.recommendations(6) : null, [talent]);
  const [why, setWhy] = useState<Recommendation | null>(null);
  if (!talent) return null;

  const dismiss = async (r: Recommendation) => {
    res.setData((d) => (d ? { ...d, items: d.items.filter((x) => itemId(x) !== itemId(r)) } : d));
    setWhy(null);
    try {
      await discoveryApi.feedback(r.kind, itemId(r), "dismiss");
      toast("Got it — we won't suggest that one again.");
    } catch (err) {
      toast(errorMessage(err), "danger");
    }
  };

  return (
    <section aria-labelledby="suggested-title" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="suggested-title" className="flex items-center gap-2 text-[1.15rem] font-medium tracking-[-0.03em]">
            <Sparkles className="h-4 w-4 text-ember" /> Suggested for you
          </h2>
          {res.data && <ModelNote model={res.data.model} className="mt-1 max-w-2xl" />}
        </div>
      </div>
      {res.error ? (
        <ErrorState message={res.error.message} onRetry={() => void res.reload()} />
      ) : !res.data ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className={cn("h-44 rounded-[24px]", i > 0 && "hidden md:block", i > 1 && "md:hidden xl:block")} />
          ))}
        </div>
      ) : !res.data.profile_ready ? (
        <Card className="flex flex-wrap items-center gap-4 p-5">
          <p className="min-w-0 flex-1 text-[14px] text-ink-2">Add a few skills to your profile — or upload a CV — and we&apos;ll suggest roles that fit, with the reasons.</p>
          <div className="flex gap-2">
            <ButtonLink href="/app/cv" variant="secondary" size="sm">Upload CV</ButtonLink>
            <ButtonLink href="/app/profile" size="sm">Add skills</ButtonLink>
          </div>
        </Card>
      ) : res.data.items.length === 0 ? (
        <Card className="p-5 text-[14px] text-ink-2">No suggestions right now. New listings arrive every day — check back soon.</Card>
      ) : (
        <ul className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-2 md:mx-0 md:grid md:grid-cols-2 md:overflow-visible md:px-0 md:pb-0 xl:grid-cols-3" data-lenis-prevent>
          <AnimatePresence initial={false}>
            {res.data.items.map((r, i) => (
              <motion.li
                key={itemId(r)}
                layout
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.94, filter: "blur(4px)" }}
                transition={{ duration: 0.55, ease: EASE, delay: Math.min(i, 5) * 0.05 }}
                className="w-[82%] shrink-0 snap-start xs:w-[70%] sm:w-[55%] md:w-auto"
              >
                <SuggestionCard rec={r} onWhy={() => setWhy(r)} onDismiss={() => void dismiss(r)} />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
      {why && <FitDialog fit={why.fit} title={itemTitle(why)} open onClose={() => setWhy(null)} onDismiss={() => void dismiss(why)} />}
    </section>
  );
}

function SuggestionCard({ rec, onWhy, onDismiss }: { rec: Recommendation; onWhy: () => void; onDismiss: () => void }) {
  const job = rec.job;
  const ext = rec.external_job;
  const company = job ? job.organization.name : (ext?.company_name ?? "");
  const required = rec.fit.matched.length + rec.fit.missing.length;
  const lead = rec.fit.reasons.find((r) => r.impact === "up") ?? rec.fit.reasons[0];
  return (
    <SpotlightCard as="article" tilt={2} className="relative flex h-full flex-col rounded-[24px] border border-line bg-surface p-4 shadow-(--shadow-soft) sm:p-5" data-cursor-label="Open">
      <Link
        href={itemHref(rec)}
        className="absolute inset-0 z-0 rounded-[24px]"
        aria-label={`${itemTitle(rec)} at ${company}`}
        onClick={() => void discoveryApi.feedback(rec.kind, itemId(rec), "open").catch(() => undefined)}
      />
      <div className="pointer-events-none relative z-10 flex items-start gap-3">
        {job ? <OrgAvatar org={job.organization} size="sm" /> : <OrgAvatar org={{ id: ext!.id, name: company }} size="sm" />}
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-1.5 text-[13px] font-medium">
            <span className="truncate">{company}</span>
            {(job?.is_demo || ext?.is_demo) && <DemoBadge />}
          </p>
          <p className="truncate text-[12px] text-ink-3">{ext ? `via ${ext.source.name}` : timeAgo(job?.published_at)}</p>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          className="pointer-events-auto grid h-9 w-9 shrink-0 place-items-center rounded-full text-ink-3 transition-colors hover:bg-ink/5 hover:text-ink"
          aria-label={`Not for me: ${itemTitle(rec)}`}
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      <h3 className="pointer-events-none relative z-10 mt-3 line-clamp-2 text-[1.05rem] font-medium leading-tight tracking-[-0.025em]">{itemTitle(rec)}</h3>
      <FitMeter band={rec.fit.band} label={rec.fit.band_label} className="pointer-events-none relative z-10 mt-3" />
      {lead && <p className="pointer-events-none relative z-10 mt-2 line-clamp-2 text-[13px] text-ink-2">{lead.text}</p>}
      <div className="relative z-10 mt-auto flex items-center gap-2 pt-4 text-[12.5px] text-ink-3">
        <span className="pointer-events-none">
          {rec.fit.matched.length}/{required} required skills
        </span>
        <button type="button" onClick={onWhy} className="ml-auto inline-flex h-9 items-center rounded-full border border-line-strong px-3.5 text-[12.5px] font-medium text-ink transition-colors hover:bg-ink hover:text-surface">
          Why this?
        </button>
      </div>
    </SpotlightCard>
  );
}

/* ── Partner listings ──────────────────────────────────────────────────────── */

export function ExternalJobCard({ job, index = 0 }: { job: ExternalJob; index?: number }) {
  const pay = job.salary_min || job.salary_max ? payRange(job.salary_min, job.salary_max, job.currency ?? "USD", job.pay_period ?? undefined) : null;
  return (
    <motion.li
      initial={{ opacity: 0, y: 22, filter: "blur(6px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      transition={{ duration: 0.75, ease: EASE, delay: Math.min(index, 8) * 0.05 }}
      className="list-none"
    >
      <SpotlightCard
        tilt={3}
        as="article"
        className="group/job relative flex h-full flex-col rounded-[26px] border border-line bg-surface p-5 shadow-(--shadow-soft) transition-[background-color,color,box-shadow] duration-700 ease-(--ease-silk) hover:bg-ink hover:text-surface hover:shadow-(--shadow-ink)"
        data-cursor-label="Open"
      >
        <Link href={`/app/jobs/partner/${job.id}`} className="absolute inset-0 z-0 rounded-[26px]" aria-label={`${job.title} at ${job.company_name}`} />
        <div className="pointer-events-none relative z-10 flex items-start gap-3">
          <OrgAvatar org={{ id: job.id, name: job.company_name }} />
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-1.5 text-[13.5px] font-medium">
              <span className="truncate">{job.company_name}</span>
              {job.is_demo && <DemoBadge />}
            </p>
            <p className="text-[12px] text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">
              {job.source.attribution} · {timeAgo(job.posted_at ?? job.first_seen_at)}
            </p>
          </div>
        </div>
        <h3 className="pointer-events-none relative z-10 mt-4 text-[1.2rem] font-medium leading-tight tracking-[-0.03em]">{job.title}</h3>
        <p className="pointer-events-none relative z-10 mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-[13px] text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">
          {job.employment_type && <span>{employmentLabel[job.employment_type]}</span>}
          <span>{workplaceLabel[job.workplace]}</span>
          {job.seniority && <span>{seniorityLabel[job.seniority]}</span>}
          {job.location && (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" />
              {job.location}
            </span>
          )}
        </p>
        {pay && <p className="pointer-events-none relative z-10 mt-1 text-[13.5px] font-medium">{pay}</p>}
        <div className="pointer-events-none relative z-10 mt-4 flex flex-wrap gap-1.5">
          {job.skills.slice(0, 4).map((s) => (
            <span key={s.id} className="rounded-full border border-line-strong px-2.5 py-0.5 text-[12px] transition-colors duration-700 group-hover/job:border-white/15 group-hover/job:text-surface/80">
              {s.name}
            </span>
          ))}
          {job.skills.length > 4 && <span className="px-1 text-[12px] text-ink-3 group-hover/job:text-surface/60">+{job.skills.length - 4}</span>}
        </div>
        <div className="pointer-events-none relative z-10 mt-auto flex items-center pt-5">
          <span className="ml-auto inline-flex h-10 items-center gap-1 rounded-full bg-ink px-4 text-[13px] font-medium text-surface transition-colors duration-700 group-hover/job:bg-surface group-hover/job:text-ink">
            Details <ArrowUpRight className="h-3.5 w-3.5" />
          </span>
        </div>
      </SpotlightCard>
    </motion.li>
  );
}

export function ExternalJobDetail({ id }: { id: string }) {
  const res = useApi(() => discoveryApi.externalJob(id), [id]);
  const user = useUser();
  if (res.error) return <ErrorState message={res.error.status === 404 ? "This listing isn't available any more." : res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const job = res.data;
  const pay = job.salary_min || job.salary_max ? payRange(job.salary_min, job.salary_max, job.currency ?? "USD", job.pay_period ?? undefined) : null;
  const expired = job.status === "expired";
  const open = () => {
    if (user?.account_type === "talent") void discoveryApi.feedback("external_job", job.id, "open").catch(() => undefined);
  };
  return (
    <div className="space-y-5">
      <Link href="/app/jobs?src=partners" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> Partner listings
      </Link>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card className="grain relative overflow-hidden p-5 sm:p-8">
          <div className="pointer-events-none absolute -right-24 -top-28 h-72 w-72 rounded-full bg-dusk/30 blur-3xl" />
          <div className="relative">
            <div className="flex items-start gap-4">
              <OrgAvatar org={{ id: job.id, name: job.company_name }} size="lg" />
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-[14px] font-medium">
                  {job.company_name}
                  {job.is_demo && <DemoBadge />}
                </p>
                <p className="text-[12.5px] text-ink-3">
                  {job.source.attribution} · posted {timeAgo(job.posted_at ?? job.first_seen_at)}
                </p>
              </div>
            </div>
            <motion.h1 className="text-display mt-6 text-[clamp(1.9rem,4vw,3rem)]" initial={{ opacity: 0, y: 12, filter: "blur(6px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={{ duration: 0.8, ease: EASE }}>
              {job.title}
            </motion.h1>
            <div className="mt-4 flex flex-wrap gap-2">
              {job.employment_type && <Badge>{employmentLabel[job.employment_type]}</Badge>}
              <Badge>{workplaceLabel[job.workplace]}</Badge>
              {job.seniority && <Badge>{seniorityLabel[job.seniority]}</Badge>}
              {job.location && (
                <Badge>
                  <MapPin className="h-3 w-3" /> {job.location}
                </Badge>
              )}
              {pay && (
                <Badge tone="ember">
                  <Wallet className="h-3 w-3" /> {pay}
                </Badge>
              )}
              {expired && <Badge tone="warning">No longer listed at the source</Badge>}
            </div>
            <p className="mt-4 rounded-2xl bg-dusk-200/50 px-4 py-3 text-[13px] text-ink-2">
              {job.is_demo
                ? "This is a sample listing from the built-in demo feed. It isn't a real vacancy."
                : `This listing comes from ${job.source.name}. You apply on their site; we don't see or store that application.`}
            </p>
            <div className="mt-8 whitespace-pre-line text-[15px] leading-[1.75] text-ink-2">{job.description}</div>
            {job.skills.length > 0 && (
              <div className="mt-8">
                <p className="eyebrow text-ink-3">Skills mentioned</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {job.skills.map((s) => (
                    <span key={s.id} className="rounded-full bg-ink px-3 py-1 text-[13px] text-surface">
                      {s.name}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </Card>
        <div className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          <Card className="p-5">
            {expired ? (
              <p className="text-[14px] text-ink-2">The source no longer lists this role.</p>
            ) : job.is_demo ? (
              <p className="text-[14px] text-ink-2">Demo listing — there is nothing to apply to.</p>
            ) : (
              <a
                href={job.url}
                target="_blank"
                rel="noopener noreferrer nofollow"
                onClick={open}
                className="inline-flex h-14 w-full items-center justify-center gap-2 rounded-full bg-ember px-7 text-[15px] font-medium text-white shadow-(--shadow-ember) transition-transform hover:-translate-y-0.5"
              >
                Apply on {job.source.name} <ArrowUpRight className="h-4 w-4" />
              </a>
            )}
            <p className="mt-3 text-[12.5px] text-ink-3">
              Source:{" "}
              <a href={job.source.homepage_url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium text-ink-2 hover:underline">
                {job.source.name}
              </a>
            </p>
          </Card>
          <FitPanel kind="external_job" id={job.id} title={job.title} />
        </div>
      </div>
    </div>
  );
}

export function ExternalResults({ q, workplace }: { q: string; workplace: string[] }) {
  const key = `${q}|${workplace.join(",")}`;
  const res = useApi(() => discoveryApi.searchExternal({ q: q || undefined, workplace, limit: 24 }), [key]);
  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) {
    return (
      <div className="grid gap-4 md:grid-cols-2">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-64 rounded-[26px]" />
        ))}
      </div>
    );
  }
  if (res.data.items.length === 0) {
    return <EmptyState icon={<Sparkles className="h-5 w-5" />} title="No partner listings match" body="Partner listings come from approved sources only, so there may be none yet. Try a broader search." />;
  }
  return (
    <div className="space-y-3">
      <p className="text-[13.5px] text-ink-2" aria-live="polite">
        {res.data.total} partner {res.data.total === 1 ? "listing" : "listings"} · you apply on the source&apos;s site
      </p>
      <ul className={cn("grid gap-4 md:grid-cols-2 2xl:grid-cols-3 transition-opacity", res.loading && "opacity-60")}>
        {res.data.items.map((job, i) => (
          <ExternalJobCard key={job.id} job={job} index={i} />
        ))}
      </ul>
    </div>
  );
}
