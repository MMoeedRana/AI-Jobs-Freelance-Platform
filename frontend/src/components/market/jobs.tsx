"use client";

import { AnimatePresence, motion } from "motion/react";
import {
  ArrowLeft,
  ArrowUpRight,
  Bookmark,
  Briefcase,
  Building2,
  CalendarClock,
  CircleCheck,
  MapPin,
  Mic,
  Search,
  SlidersHorizontal,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { SpotlightCard } from "@/components/motion/spotlight-card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/field";
import {
  Badge,
  Card,
  Chip,
  DemoBadge,
  Dialog,
  EASE,
  EmptyState,
  ErrorState,
  ListSkeleton,
  PageHeader,
  Segmented,
  Skeleton,
  TextArea,
  toast,
} from "@/components/ui/kit";
import { MatchDetail, MatchMeter, OrgAvatar, ReportButton } from "@/components/market/shared";
import { useUser } from "@/lib/auth-context";
import {
  employmentLabel,
  payRange,
  seniorityLabel,
  shortDate,
  stageLabel,
  stageTone,
  timeAgo,
  workplaceLabel,
} from "@/lib/format";
import { marketApi } from "@/lib/market";
import { ResumePicker, useReadyResumes } from "@/components/market/resume";
import { ExternalResults, FitPanel, RecommendedRail } from "@/components/market/discover";
import { CopilotDialog } from "@/components/ai/copilot";
import type { EmploymentType, Job, Seniority, Workplace } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

/* ── Save toggle with a burst ─────────────────────────────────────────────── */

export function SaveButton({ job, onChange, className }: { job: Pick<Job, "id" | "title" | "saved">; onChange?: (saved: boolean) => void; className?: string }) {
  const [saved, setSaved] = useState(job.saved);
  const [busy, setBusy] = useState(false);
  const toggle = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy) return;
    const next = !saved;
    setSaved(next);
    setBusy(true);
    try {
      await (next ? marketApi.saveJob(job.id) : marketApi.unsaveJob(job.id));
      onChange?.(next);
      if (next) toast("Saved — find it under Saved jobs.");
    } catch (err) {
      setSaved(!next);
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button
      type="button"
      onClick={(e) => void toggle(e)}
      aria-pressed={saved}
      aria-label={saved ? `Remove ${job.title} from saved` : `Save ${job.title}`}
      className={cn(
        "relative grid h-11 w-11 shrink-0 place-items-center rounded-full border transition-colors duration-500",
        saved ? "border-ember bg-ember text-white" : "border-line-strong",
        className,
      )}
    >
      <motion.span key={String(saved)} initial={{ scale: 0.4, rotate: -20 }} animate={{ scale: 1, rotate: 0 }} transition={{ type: "spring", stiffness: 500, damping: 15 }}>
        <Bookmark className="h-4 w-4" fill={saved ? "currentColor" : "none"} />
      </motion.span>
      <AnimatePresence>
        {saved &&
          [0, 1, 2, 3, 4, 5].map((i) => (
            <motion.span
              key={i}
              className="pointer-events-none absolute h-1.5 w-1.5 rounded-full bg-ember"
              initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
              animate={{ x: Math.cos((i / 6) * Math.PI * 2) * 26, y: Math.sin((i / 6) * Math.PI * 2) * 26, opacity: 0, scale: 0.3 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.6, ease: EASE }}
            />
          ))}
      </AnimatePresence>
    </button>
  );
}

/* ── Card ─────────────────────────────────────────────────────────────────── */

export function JobCard({ job, index = 0, onSavedChange }: { job: Job; index?: number; onSavedChange?: (saved: boolean) => void }) {
  const pay = payRange(job.salary_min, job.salary_max, job.currency, job.pay_period);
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
        <Link href={`/app/jobs/${job.id}`} className="absolute inset-0 z-0 rounded-[26px]" aria-label={`${job.title} at ${job.organization.name}`} />
        <div className="pointer-events-none relative z-10 flex items-start gap-3">
          <OrgAvatar org={job.organization} />
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-1.5 text-[13.5px] font-medium">
              <span className="truncate">{job.organization.name}</span>
              {job.is_demo && <DemoBadge />}
            </p>
            <p className="text-[12px] text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">{timeAgo(job.published_at)}</p>
          </div>
          <div className="pointer-events-auto flex items-center gap-2">
            {job.match && (
              <span className="hidden rounded-full bg-surface xs:block">
                <MatchMeter match={job.match} size={46} showDetail={false} />
              </span>
            )}
            <SaveButton job={job} onChange={onSavedChange} className="bg-surface text-ink group-hover/job:border-white/20" />
          </div>
        </div>
        <h3 className="pointer-events-none relative z-10 mt-4 text-[1.25rem] font-medium leading-tight tracking-[-0.03em]">{job.title}</h3>
        <p className="pointer-events-none relative z-10 mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-[13px] text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">
          <span>{employmentLabel[job.employment_type]}</span>
          <span>{workplaceLabel[job.workplace]}</span>
          <span>{seniorityLabel[job.seniority]}</span>
          {job.location && <span className="inline-flex items-center gap-1"><MapPin className="h-3 w-3" />{job.location}</span>}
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
        <div className="pointer-events-none relative z-10 mt-auto flex items-center gap-3 pt-5 text-[13px]">
          {job.application_stage ? (
            <Badge tone={stageTone[job.application_stage]} dot>
              {stageLabel[job.application_stage]}
            </Badge>
          ) : job.match ? (
            <span className="truncate text-ink-3 transition-colors duration-700 group-hover/job:text-surface/60">{job.match.matched.length}/{job.match.matched.length + job.match.missing.length} required skills</span>
          ) : null}
          <span className="ml-auto inline-flex h-10 items-center gap-1 rounded-full bg-ink px-4 text-[13px] font-medium text-surface transition-colors duration-700 group-hover/job:bg-surface group-hover/job:text-ink">
            Details <ArrowUpRight className="h-3.5 w-3.5" />
          </span>
        </div>
      </SpotlightCard>
    </motion.li>
  );
}

/* ── Browser ──────────────────────────────────────────────────────────────── */

const WORKPLACES: Workplace[] = ["remote", "hybrid", "onsite"];
const EMPLOYMENT: EmploymentType[] = ["full_time", "part_time", "contract", "internship", "temporary"];
const SENIORITY: Seniority[] = ["intern", "junior", "mid", "senior", "lead", "executive"];

type Sort = "relevance" | "newest" | "salary";

function toggle<T>(list: T[], v: T) {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

export function JobsBrowser() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const filters = useMemo(
    () => ({
      q: params.get("q") ?? "",
      location: params.get("location") ?? "",
      workplace: params.getAll("workplace") as Workplace[],
      employment_type: params.getAll("employment_type") as EmploymentType[],
      seniority: params.getAll("seniority") as Seniority[],
      sort: (params.get("sort") as Sort) ?? "relevance",
      src: (params.get("src") === "partners" ? "partners" : "platform") as "partners" | "platform",
    }),
    [params],
  );
  const [q, setQ] = useState(filters.q);
  const [loc, setLoc] = useState(filters.location);
  const [sheet, setSheet] = useState(false);
  const [extra, setExtra] = useState<Job[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const update = (patch: Partial<typeof filters>) => {
    const next = { ...filters, ...patch };
    const sp = new URLSearchParams();
    if (next.q) sp.set("q", next.q);
    if (next.location) sp.set("location", next.location);
    next.workplace.forEach((w) => sp.append("workplace", w));
    next.employment_type.forEach((w) => sp.append("employment_type", w));
    next.seniority.forEach((w) => sp.append("seniority", w));
    if (next.sort !== "relevance") sp.set("sort", next.sort);
    if (next.src === "partners") sp.set("src", "partners");
    const s = sp.toString();
    router.replace(s ? `${pathname}?${s}` : pathname, { scroll: false });
  };

  const key = params.toString();
  const partners = filters.src === "partners";
  const res = useApi(partners ? null : () => marketApi.searchJobs({ ...filters, src: undefined, limit: 12 }), [key]);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reset pagination for a new query
    setExtra([]);
    setCursor(res.data?.next_cursor ?? null);
  }, [res.data]);

  const loadMore = async () => {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const page = await marketApi.searchJobs({ ...filters, src: undefined, limit: 12, cursor });
      setExtra((e) => [...e, ...page.items]);
      setCursor(page.next_cursor);
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setLoadingMore(false);
    }
  };

  const activeCount = filters.workplace.length + filters.employment_type.length + filters.seniority.length;
  const items = [...(res.data?.items ?? []), ...extra];

  const filterPanel = (
    <div className="space-y-6">
      <FilterGroup label="Workplace">
        {WORKPLACES.map((w) => (
          <Chip key={w} active={filters.workplace.includes(w)} onClick={() => update({ workplace: toggle(filters.workplace, w) })}>
            {workplaceLabel[w]}
          </Chip>
        ))}
      </FilterGroup>
      {!partners && (<>
      <FilterGroup label="Job type">
        {EMPLOYMENT.map((w) => (
          <Chip key={w} active={filters.employment_type.includes(w)} onClick={() => update({ employment_type: toggle(filters.employment_type, w) })}>
            {employmentLabel[w]}
          </Chip>
        ))}
      </FilterGroup>
      <FilterGroup label="Seniority">
        {SENIORITY.map((w) => (
          <Chip key={w} active={filters.seniority.includes(w)} onClick={() => update({ seniority: toggle(filters.seniority, w) })}>
            {seniorityLabel[w]}
          </Chip>
        ))}
      </FilterGroup>
      </>)}
      {activeCount > 0 && (
        <button type="button" onClick={() => update({ workplace: [], employment_type: [], seniority: [] })} className="inline-flex items-center gap-1.5 text-[13px] text-ink-3 hover:text-ink">
          <X className="h-3.5 w-3.5" /> Clear filters
        </button>
      )}
    </div>
  );

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader eyebrow="Jobs marketplace" title="Find roles that" accent="fit you." description="Every listing shows pay up-front when the employer provides it, and your match is explained skill by skill — no black boxes." />

      <form
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: q.trim(), location: loc.trim() });
        }}
        className="grain relative overflow-hidden rounded-[28px] bg-ink p-2 shadow-(--shadow-ink)"
        data-surface="dark"
        role="search"
      >
        <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-ember/40 blur-3xl" />
        <div className="relative grid gap-2 sm:grid-cols-[1.4fr_1fr_auto]">
          <label className="relative block">
            <span className="sr-only">Keywords</span>
            <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-surface/50" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title, skill or keyword" className="h-13 w-full rounded-[22px] bg-surface/8 pl-11 pr-4 text-[15px] text-surface outline-none ring-ember/60 transition placeholder:text-surface/45 focus:bg-surface/12 focus:ring-2" />
          </label>
          <label className="relative block">
            <span className="sr-only">Location</span>
            <MapPin className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-surface/50" />
            <input value={loc} onChange={(e) => setLoc(e.target.value)} placeholder="City or country" className="h-13 w-full rounded-[22px] bg-surface/8 pl-11 pr-4 text-[15px] text-surface outline-none ring-ember/60 transition placeholder:text-surface/45 focus:bg-surface/12 focus:ring-2" />
          </label>
          <Button type="submit" variant="ember" size="lg" className="h-13" icon={<Search className="h-4 w-4" />}>
            Search
          </Button>
        </div>
      </form>

      {!partners && !filters.q && activeCount === 0 && <RecommendedRail />}

      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[280px_minmax(0,1fr)]">
        <Card as="aside" className="hidden h-fit p-5 lg:sticky lg:top-24 lg:block" aria-label="Filters">
          <p className="mb-4 flex items-center gap-2 text-[15px] font-medium"><SlidersHorizontal className="h-4 w-4" /> Filters</p>
          {filterPanel}
        </Card>

        <div className="min-w-0 space-y-4">
          <Segmented
            label="Listing source"
            value={filters.src}
            onChange={(src) => update({ src, sort: "relevance", employment_type: [], seniority: [] })}
            options={[
              { value: "platform", label: "On Nuvra" },
              { value: "partners", label: "Partner listings" },
            ]}
          />
          {partners ? (
            <>
              <div className="flex lg:hidden">
                <button type="button" onClick={() => setSheet(true)} className="inline-flex h-9 items-center gap-2 rounded-full border border-line-strong bg-surface px-3.5 text-[13px]">
                  <SlidersHorizontal className="h-3.5 w-3.5" /> Filters {activeCount > 0 && <span className="grid h-5 min-w-5 place-items-center rounded-full bg-ember px-1 text-[11px] text-white">{activeCount}</span>}
                </button>
              </div>
              <ExternalResults q={filters.q} workplace={filters.workplace} />
            </>
          ) : (<>
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-[13.5px] text-ink-2" aria-live="polite">
              {res.loading && !res.data ? "Searching…" : `${res.data?.total ?? 0} ${res.data?.total === 1 ? "job" : "jobs"}`}
              {filters.q && <> for “<span className="font-medium text-ink">{filters.q}</span>”</>}
            </p>
            <button type="button" onClick={() => setSheet(true)} className="inline-flex h-9 items-center gap-2 rounded-full border border-line-strong bg-surface px-3.5 text-[13px] lg:hidden">
              <SlidersHorizontal className="h-3.5 w-3.5" /> Filters {activeCount > 0 && <span className="grid h-5 min-w-5 place-items-center rounded-full bg-ember px-1 text-[11px] text-white">{activeCount}</span>}
            </button>
            <Segmented
              className="ml-auto"
              label="Sort jobs"
              value={filters.sort}
              onChange={(sort) => update({ sort })}
              options={[
                { value: "relevance", label: "Best match" },
                { value: "newest", label: "Newest" },
                { value: "salary", label: "Pay" },
              ]}
            />
          </div>

          {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
          {res.loading && !res.data ? (
            <div className="grid gap-4 md:grid-cols-2">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-64 rounded-[26px]" />
              ))}
            </div>
          ) : items.length === 0 && !res.error ? (
            <EmptyState
              icon={<Search className="h-5 w-5" />}
              title="No jobs match yet"
              body="Try fewer filters or a broader keyword. New roles are published every day."
              action={<Button variant="secondary" onClick={() => router.replace(pathname)}>Reset search</Button>}
            />
          ) : (
            <ul className={cn("grid gap-4 md:grid-cols-2 2xl:grid-cols-3 transition-opacity", res.loading && "opacity-60")}>
              {items.map((job, i) => (
                <JobCard key={job.id} job={job} index={i} />
              ))}
            </ul>
          )}
          {cursor && (
            <div className="flex justify-center pt-2">
              <Button variant="secondary" loading={loadingMore} onClick={() => void loadMore()}>
                Load more
              </Button>
            </div>
          )}
          </>)}
        </div>
      </div>

      <Dialog open={sheet} onClose={() => setSheet(false)} title="Filters" footer={<Button onClick={() => setSheet(false)}>{partners ? "Show listings" : `Show ${res.data?.total ?? 0} jobs`}</Button>}>
        {filterPanel}
      </Dialog>
    </div>
  );
}

function FilterGroup({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <fieldset>
      <legend className="eyebrow mb-2.5 text-ink-3">{label}</legend>
      <div className="flex flex-wrap gap-2">{children}</div>
    </fieldset>
  );
}

/* ── Detail ───────────────────────────────────────────────────────────────── */

export function JobDetail({ id }: { id: string }) {
  const user = useUser();
  const res = useApi(() => marketApi.job(id), [id]);
  const [applyOpen, setApplyOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);

  if (res.error) return <ErrorState message={res.error.status === 404 ? "This job isn't available any more." : res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const job = res.data;
  const pay = payRange(job.salary_min, job.salary_max, job.currency, job.pay_period);
  const required = job.skills.filter((s) => s.required);
  const nice = job.skills.filter((s) => !s.required);
  const isTalent = user?.account_type === "talent" && !job.can_manage;

  return (
    <div className="space-y-5">
      <Link href="/app/jobs" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> All jobs
      </Link>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card className="grain relative overflow-hidden p-5 sm:p-8">
          <div className="pointer-events-none absolute -right-24 -top-28 h-72 w-72 rounded-full bg-peach/40 blur-3xl" />
          <div className="relative">
            <div className="flex items-start gap-4">
              <OrgAvatar org={job.organization} size="lg" />
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 text-[14px] font-medium">
                  {job.organization.name}
                  {job.organization.verification_status === "verified" && <Badge tone="success"><CircleCheck className="h-3 w-3" /> Verified</Badge>}
                  {job.is_demo && <DemoBadge />}
                </p>
                <p className="text-[12.5px] text-ink-3">Posted {timeAgo(job.published_at ?? job.created_at)}</p>
              </div>
            </div>
            <motion.h1
              className="text-display mt-6 text-[clamp(1.9rem,4vw,3rem)]"
              initial={{ opacity: 0, y: 12, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              transition={{ duration: 0.8, ease: EASE }}
            >
              {job.title}
            </motion.h1>
            <div className="mt-4 flex flex-wrap gap-2">
              <Badge><Briefcase className="h-3 w-3" /> {employmentLabel[job.employment_type]}</Badge>
              <Badge><Building2 className="h-3 w-3" /> {workplaceLabel[job.workplace]}</Badge>
              <Badge>{seniorityLabel[job.seniority]}</Badge>
              {job.location && <Badge><MapPin className="h-3 w-3" /> {job.location}</Badge>}
              {pay && <Badge tone="ember"><Wallet className="h-3 w-3" /> {pay}</Badge>}
              {job.closes_at && <Badge tone="warning"><CalendarClock className="h-3 w-3" /> Closes {shortDate(job.closes_at)}</Badge>}
            </div>
            {job.is_demo && (
              <p className="mt-4 rounded-2xl bg-dusk-200/50 px-4 py-3 text-[13px] text-ink-2">
                This is a sample listing for demonstration. It isn&apos;t a real vacancy.
              </p>
            )}
            <div className="mt-8 whitespace-pre-line text-[15px] leading-[1.75] text-ink-2">{job.description}</div>

            <div className="mt-8 grid gap-6 sm:grid-cols-2">
              <div>
                <p className="eyebrow text-ink-3">Required skills</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {required.map((s) => (
                    <span key={s.id} className={cn("rounded-full px-3 py-1 text-[13px]", job.match?.matched.includes(s.name) ? "bg-success-soft text-success" : "bg-ink text-surface")}>
                      {s.name}
                    </span>
                  ))}
                </div>
              </div>
              {nice.length > 0 && (
                <div>
                  <p className="eyebrow text-ink-3">Nice to have</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {nice.map((s) => (
                      <span key={s.id} className="rounded-full border border-line-strong px-3 py-1 text-[13px] text-ink-2">{s.name}</span>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="mt-8 flex justify-end border-t border-line pt-4">
              <ReportButton targetType="job" targetId={job.id} />
            </div>
          </div>
        </Card>

        <div className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          {job.can_manage ? (
            <Card className="p-5">
              <p className="text-[15px] font-medium">You manage this job</p>
              <p className="mt-1 text-[13.5px] text-ink-2">Review applicants and edit the posting from your hiring workspace.</p>
              <ButtonLink href={`/app/hiring/${job.id}`} className="mt-4 w-full" iconRight={<ArrowUpRight className="h-4 w-4" />}>Open pipeline</ButtonLink>
            </Card>
          ) : (
            <Card className="p-5">
              {job.application_stage ? (
                <div>
                  <p className="text-[13px] text-ink-3">Your application</p>
                  <div className="mt-2 flex items-center justify-between gap-3">
                    <Badge tone={stageTone[job.application_stage]} dot className="h-7 text-[13px]">{stageLabel[job.application_stage]}</Badge>
                    {job.application_id && <Link href={`/app/applications/${job.application_id}`} className="text-[13px] font-medium text-ember-600 hover:underline">Track →</Link>}
                  </div>
                  {job.application_stage === "withdrawn" && job.status === "published" && (
                    <Button className="mt-4 w-full" variant="secondary" onClick={() => setApplyOpen(true)}>Apply again</Button>
                  )}
                </div>
              ) : job.status !== "published" ? (
                <p className="text-[14px] text-ink-2">This job is no longer accepting applications.</p>
              ) : isTalent ? (
                <div className="space-y-3">
                  <Button variant="ember" size="lg" className="w-full" onClick={() => setApplyOpen(true)} iconRight={<ArrowUpRight className="h-4 w-4" />}>
                    Apply now
                  </Button>
                  <Button variant="secondary" className="w-full" onClick={() => setCopilotOpen(true)} icon={<Sparkles className="h-4 w-4" />}>
                    Draft with the copilot
                  </Button>
                  <div className="flex items-center gap-2">
                    <SaveButton job={job} />
                    <span className="text-[13px] text-ink-3">{job.saved ? "Saved to your list" : "Save for later"}</span>
                  </div>
                </div>
              ) : (
                <p className="text-[14px] text-ink-2">Sign in with a talent account to apply.</p>
              )}
            </Card>
          )}
          {isTalent && job.status === "published" && (
            <Link href={`/app/interview?job=${job.id}`} className="group flex items-center gap-3 rounded-[24px] border border-line bg-surface px-4 py-3.5 transition-[border-color,box-shadow] duration-300 hover:border-line-strong hover:shadow-(--shadow-soft)">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-ink text-surface"><Mic className="h-4 w-4" /></span>
              <span className="min-w-0 flex-1">
                <span className="block text-[14px] font-medium">Practise for this job</span>
                <span className="block text-[12px] text-ink-3">Simulated interview questions with rubric feedback</span>
              </span>
              <ArrowUpRight className="h-4 w-4 text-ink-3 transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
            </Link>
          )}
          {isTalent && job.status === "published" && <FitPanel kind="job" id={job.id} title={job.title} />}
          {job.match && (
            <Card className="p-5">
              <div className="flex items-center gap-4">
                <MatchMeter match={job.match} size={64} showDetail={false} />
                <div>
                  <p className="text-[15px] font-medium">Skill match</p>
                  <p className="text-[12.5px] text-ink-3">Based on the skills in your profile</p>
                </div>
              </div>
              <div className="mt-4">
                <MatchDetail match={job.match} />
              </div>
              <Link href="/app/profile" className="mt-4 inline-block text-[13px] font-medium text-ember-600 hover:underline">Update your skills →</Link>
            </Card>
          )}
        </div>
      </div>
      <ApplyDialog job={job} open={applyOpen} onClose={() => setApplyOpen(false)} onApplied={() => void res.reload()} />
      {isTalent && job.status === "published" && <CopilotDialog job={job} open={copilotOpen} onClose={() => setCopilotOpen(false)} onApplied={() => void res.reload()} />}
    </div>
  );
}

function ApplyDialog({ job, open, onClose, onApplied }: { job: Job; open: boolean; onClose: () => void; onApplied: () => void }) {
  const [letter, setLetter] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const resumes = useReadyResumes();
  // undefined = not touched yet → the primary CV; null = the candidate chose not to attach one.
  const [choice, setChoice] = useState<string | null | undefined>(undefined);
  const resumeId = choice === undefined ? resumes.primaryId : choice;
  const router = useRouter();
  const submit = async () => {
    if (!consent) {
      setError("Please confirm you're happy to share your profile.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const app = await marketApi.apply(job.id, {
        cover_letter: letter.trim() || null,
        share_profile_consent: true,
        resume_document_id: resumeId,
      });
      toast("Application sent. Good luck!");
      onApplied();
      onClose();
      router.push(`/app/applications/${app.id}`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Apply to ${job.organization.name}`}
      description={job.title}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="ember" loading={busy} onClick={() => void submit()}>Send application</Button>
        </>
      }
    >
      <div className="space-y-5">
        {job.match && job.match.missing.length > 0 && (
          <p className="rounded-2xl bg-surface-2 px-4 py-3 text-[13px] text-ink-2">
            Tip: mention any experience with <strong className="font-medium text-ink">{job.match.missing.join(", ")}</strong> — it isn&apos;t on your profile yet.
          </p>
        )}
        <ResumePicker resumes={resumes} value={resumeId} onChange={setChoice} />
        <TextArea
          label="Short note to the hiring team"
          optional
          maxLength={6000}
          count
          rows={6}
          value={letter}
          onChange={(e) => setLetter(e.target.value)}
          placeholder="Why this role, and one thing you're proud of that's relevant."
        />
        <Checkbox
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
          label={<>Share my profile (headline, skills, experience and education){resumeId ? " and the selected CV" : ""} with {job.organization.name} for this application.</>}
          error={error && !consent ? error : undefined}
        />
        {error && consent && <p role="alert" className="text-[13px] text-danger">{error}</p>}
      </div>
    </Dialog>
  );
}
