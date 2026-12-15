"use client";

import { motion } from "motion/react";
import { ArrowLeft, ArrowUpRight, Clock, Handshake, MessageSquare, Search, Send, Sparkles, Undo2, Users, Wallet } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { SpotlightCard } from "@/components/motion/spotlight-card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Checkbox, TextField } from "@/components/ui/field";
import {
  Badge,
  Card,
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
import { ProposalAssistantDialog } from "@/components/ai/proposal";
import { useUser } from "@/lib/auth-context";
import { money, plural, payRange, projectStatusLabel, projectStatusTone, proposalStatusLabel, proposalTone, timeAgo } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Project, Proposal } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

export function budgetLine(p: Pick<Project, "budget_min" | "budget_max" | "currency" | "budget_type">) {
  const range = payRange(p.budget_min, p.budget_max, p.currency);
  if (!range) return p.budget_type === "hourly" ? "Hourly · rate open" : "Fixed · budget open";
  return p.budget_type === "hourly" ? `${range} / hr` : `${range} fixed`;
}

export function ProjectCard({ project, index = 0, href }: { project: Project; index?: number; href?: string }) {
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
        className="group/p relative flex h-full flex-col rounded-[26px] border border-line bg-surface p-5 shadow-(--shadow-soft) transition-[background-color,color,box-shadow] duration-700 ease-(--ease-silk) hover:bg-ink hover:text-surface hover:shadow-(--shadow-ink)"
        data-cursor-label="Open"
      >
        <Link href={href ?? `/app/projects/${project.id}`} className="absolute inset-0 z-0 rounded-[26px]" aria-label={project.title} />
        <div className="pointer-events-none relative z-10 flex items-start gap-3">
          <OrgAvatar org={project.organization} size="sm" />
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-1.5 text-[13px] font-medium">
              <span className="truncate">{project.organization.name}</span>
              {project.is_demo && <DemoBadge />}
            </p>
            <p className="text-[12px] text-ink-3 transition-colors duration-700 group-hover/p:text-surface/60">{timeAgo(project.published_at ?? project.created_at)}</p>
          </div>
          {project.can_manage ? (
            <Badge tone={projectStatusTone[project.status]} dot>{projectStatusLabel[project.status]}</Badge>
          ) : project.match ? (
            <span className="rounded-full bg-surface">
              <MatchMeter match={project.match} size={44} showDetail={false} />
            </span>
          ) : null}
        </div>
        <h3 className="pointer-events-none relative z-10 mt-4 text-[1.2rem] font-medium leading-tight tracking-[-0.03em]">{project.title}</h3>
        <p className="pointer-events-none relative z-10 mt-2 line-clamp-2 text-[13.5px] leading-relaxed text-ink-2 transition-colors duration-700 group-hover/p:text-surface/70">{project.description}</p>
        <div className="pointer-events-none relative z-10 mt-4 flex flex-wrap gap-1.5">
          {project.skills.slice(0, 4).map((s) => (
            <span key={s.id} className="rounded-full border border-line-strong px-2.5 py-0.5 text-[12px] transition-colors duration-700 group-hover/p:border-white/15 group-hover/p:text-surface/80">{s.name}</span>
          ))}
        </div>
        <div className="pointer-events-none relative z-10 mt-auto flex flex-wrap items-center gap-x-4 gap-y-1 pt-5 text-[13px]">
          <span className="inline-flex items-center gap-1.5 font-medium"><Wallet className="h-3.5 w-3.5 opacity-60" />{budgetLine(project)}</span>
          {project.duration_weeks && <span className="inline-flex items-center gap-1.5 text-ink-3 group-hover/p:text-surface/60"><Clock className="h-3.5 w-3.5" />{project.duration_weeks} wk</span>}
          <span className="inline-flex items-center gap-1.5 text-ink-3 group-hover/p:text-surface/60"><Users className="h-3.5 w-3.5" />{plural(project.proposal_count, "proposal")}</span>
          {project.proposal_status && <Badge tone={proposalTone[project.proposal_status]} dot className="ml-auto">{proposalStatusLabel[project.proposal_status]}</Badge>}
        </div>
      </SpotlightCard>
    </motion.li>
  );
}

export function ProjectsBrowser() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const q = params.get("q") ?? "";
  const budget = (params.get("budget_type") as "fixed" | "hourly" | null) ?? "all";
  const sort = (params.get("sort") as "relevance" | "newest" | "budget" | null) ?? "relevance";
  const [text, setText] = useState(q);
  const [extra, setExtra] = useState<Project[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [more, setMore] = useState(false);

  const query = useMemo(() => ({ q, budget_type: budget === "all" ? [] : [budget], sort, limit: 12 }), [q, budget, sort]);
  const res = useApi(() => marketApi.searchProjects(query), [params.toString()]);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reset pagination for a new query
    setExtra([]);
    setCursor(res.data?.next_cursor ?? null);
  }, [res.data]);

  const update = (patch: Record<string, string>) => {
    const sp = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) {
      if (!v || v === "all" || (k === "sort" && v === "relevance")) sp.delete(k);
      else sp.set(k, v);
    }
    const s = sp.toString();
    router.replace(s ? `${pathname}?${s}` : pathname, { scroll: false });
  };
  const items = [...(res.data?.items ?? []), ...extra];

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader eyebrow="Freelance projects" title="Work that's" accent="worth your time." description="Clear scopes and budgets from clients. Send a proposal in minutes — your profile does the rest." />
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: text.trim() });
        }}
        className="flex flex-col gap-2 rounded-[28px] border border-line bg-surface p-2 shadow-(--shadow-soft) sm:flex-row"
      >
        <label className="relative flex-1">
          <span className="sr-only">Search projects</span>
          <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" />
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Skill, deliverable or keyword" className="h-12 w-full rounded-[22px] bg-surface-2 pl-11 pr-4 text-[15px] outline-none transition focus:bg-surface focus:shadow-[0_0_0_4px_rgb(255_95_46/0.12)]" />
        </label>
        <Button type="submit" size="lg" className="h-12">Search</Button>
      </form>
      <div className="flex flex-wrap items-center gap-3">
        <Segmented label="Budget type" value={budget} onChange={(v) => update({ budget_type: v })} options={[{ value: "all", label: "All" }, { value: "fixed", label: "Fixed" }, { value: "hourly", label: "Hourly" }]} />
        <Segmented className="ml-auto" label="Sort projects" value={sort} onChange={(v) => update({ sort: v })} options={[{ value: "relevance", label: "Best match" }, { value: "newest", label: "Newest" }, { value: "budget", label: "Budget" }]} />
      </div>
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {res.loading && !res.data ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-64 rounded-[26px]" />)}</div>
      ) : items.length === 0 ? (
        <EmptyState icon={<Handshake className="h-5 w-5" />} title="No open projects match" body="Try a broader keyword — new projects arrive regularly." />
      ) : (
        <ul className={cn("grid gap-4 md:grid-cols-2 xl:grid-cols-3", res.loading && "opacity-60")}>
          {items.map((p, i) => <ProjectCard key={p.id} project={p} index={i} />)}
        </ul>
      )}
      {cursor && (
        <div className="flex justify-center">
          <Button
            variant="secondary"
            loading={more}
            onClick={async () => {
              setMore(true);
              try {
                const page = await marketApi.searchProjects({ ...query, cursor });
                setExtra((e) => [...e, ...page.items]);
                setCursor(page.next_cursor);
              } finally {
                setMore(false);
              }
            }}
          >
            Load more
          </Button>
        </div>
      )}
    </div>
  );
}

export function ProjectDetail({ id }: { id: string }) {
  const user = useUser();
  const res = useApi(() => marketApi.project(id), [id]);
  const [open, setOpen] = useState(false);
  const [assist, setAssist] = useState(false);
  if (res.error) return <ErrorState message={res.error.status === 404 ? "This project isn't available." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const p = res.data;
  const canPropose = user?.account_type === "talent" && !p.can_manage && p.status === "open" && (!p.proposal_status || p.proposal_status === "withdrawn");

  return (
    <div className="space-y-5">
      <Link href="/app/projects" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
        <ArrowLeft className="h-4 w-4" /> All projects
      </Link>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card className="grain relative overflow-hidden p-5 sm:p-8">
          <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-dusk/30 blur-3xl" />
          <div className="relative">
            <div className="flex items-center gap-3">
              <OrgAvatar org={p.organization} />
              <div>
                <p className="flex items-center gap-2 text-[14px] font-medium">{p.organization.name} {p.is_demo && <DemoBadge />}</p>
                <p className="text-[12.5px] text-ink-3">Posted {timeAgo(p.published_at ?? p.created_at)}</p>
              </div>
              <Badge tone={projectStatusTone[p.status]} dot className="ml-auto">{projectStatusLabel[p.status]}</Badge>
            </div>
            <h1 className="text-display mt-6 text-[clamp(1.9rem,4vw,3rem)]">{p.title}</h1>
            <div className="mt-4 flex flex-wrap gap-2">
              <Badge tone="ember"><Wallet className="h-3 w-3" /> {budgetLine(p)}</Badge>
              {p.duration_weeks && <Badge><Clock className="h-3 w-3" /> About {p.duration_weeks} weeks</Badge>}
              <Badge><Users className="h-3 w-3" /> {plural(p.proposal_count, "proposal")}</Badge>
            </div>
            {p.is_demo && <p className="mt-4 rounded-2xl bg-dusk-200/50 px-4 py-3 text-[13px] text-ink-2">This is a sample project for demonstration — not a real engagement.</p>}
            <div className="mt-8 whitespace-pre-line text-[15px] leading-[1.75] text-ink-2">{p.description}</div>
            <p className="eyebrow mt-8 text-ink-3">Skills</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {p.skills.map((s) => (
                <span key={s.id} className={cn("rounded-full px-3 py-1 text-[13px]", p.match?.matched.includes(s.name) ? "bg-success-soft text-success" : "bg-ink text-surface")}>{s.name}</span>
              ))}
            </div>
            <div className="mt-8 flex justify-end border-t border-line pt-4"><ReportButton targetType="project" targetId={p.id} /></div>
          </div>
        </Card>
        <div className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
          <Card className="space-y-3 p-5">
            {p.can_manage ? (
              <>
                <p className="text-[15px] font-medium">You manage this project</p>
                <ButtonLink href={`/app/client/${p.id}`} className="w-full" iconRight={<ArrowUpRight className="h-4 w-4" />}>Review proposals</ButtonLink>
              </>
            ) : p.proposal_status && p.proposal_status !== "withdrawn" ? (
              <>
                <p className="text-[13px] text-ink-3">Your proposal</p>
                <Badge tone={proposalTone[p.proposal_status]} dot className="h-7 text-[13px]">{proposalStatusLabel[p.proposal_status]}</Badge>
                <ButtonLink href={`/app/proposals/${p.proposal_id}`} variant="secondary" className="w-full">View proposal</ButtonLink>
              </>
            ) : canPropose ? (
              <>
                <Button variant="ember" size="lg" className="w-full" icon={<Sparkles className="h-4 w-4" />} onClick={() => setAssist(true)}>
                  Draft with the assistant
                </Button>
                <Button variant="secondary" className="w-full" icon={<Send className="h-4 w-4" />} onClick={() => setOpen(true)}>
                  {p.proposal_status === "withdrawn" ? "Write a new proposal myself" : "Write it myself"}
                </Button>
                <p className="text-[12px] leading-snug text-ink-3">The assistant drafts from your profile and checks every claim. You set the price and approve before anything is sent.</p>
              </>
            ) : (
              <p className="text-[14px] text-ink-2">{p.status === "open" ? "Sign in with a talent account to send a proposal." : "This project isn't accepting proposals."}</p>
            )}
          </Card>
          {p.match && (
            <Card className="p-5">
              <div className="flex items-center gap-4">
                <MatchMeter match={p.match} size={60} showDetail={false} />
                <p className="text-[15px] font-medium">Skill match</p>
              </div>
              <div className="mt-4"><MatchDetail match={p.match} /></div>
            </Card>
          )}
        </div>
      </div>
      <ProposalDialog project={p} open={open} onClose={() => setOpen(false)} onSent={() => void res.reload()} />
      <ProposalAssistantDialog project={p} open={assist} onClose={() => setAssist(false)} onSent={() => void res.reload()} />
    </div>
  );
}

function ProposalDialog({ project, open, onClose, onSent }: { project: Project; open: boolean; onClose: () => void; onSent: () => void }) {
  const [letter, setLetter] = useState("");
  const [price, setPrice] = useState("");
  const [days, setDays] = useState("14");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const router = useRouter();

  const submit = async () => {
    const e: Record<string, string> = {};
    if (letter.trim().length < 50) e.letter = "Write at least 50 characters about your approach.";
    if (!(Number(price) > 0)) e.price = "Enter your price.";
    if (!(Number(days) >= 1)) e.days = "Enter a timeline in days.";
    if (!consent) e.consent = "Please confirm profile sharing.";
    setErrors(e);
    if (Object.keys(e).length) return;
    setBusy(true);
    try {
      const prop = await marketApi.propose(project.id, { cover_letter: letter.trim(), price: Number(price).toFixed(2), timeline_days: Number(days), share_profile_consent: true });
      toast("Proposal sent.");
      onSent();
      onClose();
      router.push(`/app/proposals/${prop.id}`);
    } catch (err) {
      setErrors({ form: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      wide
      title="Send a proposal"
      description={<>{project.title} · <span className="text-ink">{budgetLine(project)}</span></>}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="ember" loading={busy} onClick={() => void submit()}>Send proposal</Button>
        </>
      }
    >
      <div className="space-y-5">
        <TextArea label="Your approach" maxLength={6000} count rows={7} value={letter} onChange={(e) => setLetter(e.target.value)} error={errors.letter} placeholder="How you'd tackle it, relevant work you've shipped, and what you need from the client." />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={`Your ${project.budget_type === "hourly" ? "hourly rate" : "price"} (${project.currency})`} inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value.replace(/[^\d.]/g, ""))} error={errors.price} hint={project.budget_min ? `Client budget: ${budgetLine(project)}` : undefined} />
          <TextField label="Timeline (days)" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, ""))} error={errors.days} />
        </div>
        <Checkbox checked={consent} onChange={(e) => setConsent(e.target.checked)} label={<>Share my profile with {project.organization.name} for this proposal.</>} error={errors.consent} />
        {errors.form && <p role="alert" className="text-[13px] text-danger">{errors.form}</p>}
      </div>
    </Dialog>
  );
}

export function ProposalsList({ focus }: { focus?: string }) {
  const res = useApi(() => marketApi.myProposals(), []);
  const [tab, setTab] = useState<"open" | "closed">("open");
  const isOpen = (p: Proposal) => p.status === "submitted" || p.status === "shortlisted" || p.status === "accepted";
  const items = (res.data ?? []).filter((p) => (focus ? true : tab === "open" ? isOpen(p) : !isOpen(p)));
  const focused = focus ? items.find((p) => p.id === focus) : undefined;

  return (
    <div className="space-y-5 md:space-y-6">
      {focus && (
        <Link href="/app/proposals" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
          <ArrowLeft className="h-4 w-4" /> All proposals
        </Link>
      )}
      <PageHeader eyebrow="Proposals" title="Pitches you've" accent="sent." description="Track every proposal. Shortlists and decisions arrive here and in your notifications." actions={<ButtonLink href="/app/projects" variant="secondary" iconRight={<ArrowUpRight className="h-4 w-4" />}>Find projects</ButtonLink>} />
      {!focus && (
        <Segmented
          label="Filter proposals"
          value={tab}
          onChange={setTab}
          options={[
            { value: "open", label: "Active", count: res.data?.filter(isOpen).length ?? 0 },
            { value: "closed", label: "Closed", count: res.data?.filter((p) => !isOpen(p)).length ?? 0 },
          ]}
        />
      )}
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {res.loading && !res.data ? (
        <ListSkeleton />
      ) : (focus ? !focused : items.length === 0) ? (
        <EmptyState icon={<Send className="h-5 w-5" />} title={focus ? "Proposal not found" : "No proposals here"} body="Send a proposal on any open project to see it here." action={<ButtonLink href="/app/projects">Browse projects</ButtonLink>} />
      ) : (
        <ul className="space-y-3">
          {(focused ? [focused] : items).map((p, i) => (
            <ProposalRow key={p.id} proposal={p} index={i} expanded={!!focused} onChange={(np) => res.setData((d) => d?.map((x) => (x.id === np.id ? np : x)) ?? null)} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ProposalRow({ proposal: p, index, expanded, onChange }: { proposal: Proposal; index: number; expanded: boolean; onChange: (p: Proposal) => void }) {
  const [open, setOpen] = useState(expanded);
  const [busy, setBusy] = useState(false);
  const withdraw = async () => {
    setBusy(true);
    try {
      onChange(await marketApi.withdrawProposal(p.id));
      toast("Proposal withdrawn.", "info");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };
  return (
    <motion.li initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.05, duration: 0.6, ease: EASE }}>
      <Card as="article" className="overflow-hidden">
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full flex-col gap-3 p-4 text-left sm:flex-row sm:items-center sm:p-5">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <OrgAvatar org={p.project.organization} size="sm" />
            <div className="min-w-0">
              <p className="truncate text-[15px] font-medium tracking-[-0.02em]">{p.project.title}</p>
              <p className="truncate text-[12.5px] text-ink-3">{p.project.organization.name} · sent {timeAgo(p.created_at)}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-[14px] font-medium tabular-nums">{money(p.price, p.project.currency)}{p.project.budget_type === "hourly" ? "/hr" : ""}</span>
            <span className="text-[12.5px] text-ink-3">{p.timeline_days} days</span>
            <Badge tone={proposalTone[p.status]} dot>{proposalStatusLabel[p.status]}</Badge>
          </div>
        </button>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} transition={{ duration: 0.4, ease: EASE }} className="border-t border-line bg-surface-2/50 px-4 py-4 sm:px-5">
            {p.status_reason && <p className="mb-3 rounded-2xl bg-surface px-4 py-2.5 text-[13.5px] text-ink-2">{p.status_reason}</p>}
            <p className="whitespace-pre-line text-[14px] leading-relaxed text-ink-2">{p.cover_letter}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <ButtonLink href={`/app/projects/${p.project.id}`} variant="secondary" size="sm">View project</ButtonLink>
              {p.conversation_id && <ButtonLink href={`/app/messages?c=${p.conversation_id}`} size="sm" icon={<MessageSquare className="h-3.5 w-3.5" />}>Message client</ButtonLink>}
              {(p.status === "submitted" || p.status === "shortlisted") && (
                <Button variant="ghost" size="sm" className="text-danger" loading={busy} icon={<Undo2 className="h-3.5 w-3.5" />} onClick={() => void withdraw()}>Withdraw</Button>
              )}
            </div>
          </motion.div>
        )}
      </Card>
    </motion.li>
  );
}
