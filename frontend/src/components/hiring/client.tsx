"use client";

import { motion } from "motion/react";
import { ArrowLeft, Check, CircleAlert, Eye, Handshake, MessageSquare, MoreHorizontal, Plus, Rocket, Square, Star, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, ButtonLink } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import {
  Badge,
  Card,
  Dialog,
  EASE,
  EmptyState,
  ErrorState,
  ListSkeleton,
  MenuItem,
  PageHeader,
  Popover,
  Segmented,
  SelectField,
  TextArea,
  toast,
} from "@/components/ui/kit";
import { MatchMeter, SkillInput } from "@/components/market/shared";
import { budgetLine, ProjectCard } from "@/components/market/projects";
import { QualityPanel } from "@/components/hiring/hiring";
import { canClient, NoWorkspace, useWorkspace, WorkspaceSwitcher } from "@/components/hiring/workspace-context";
import { money, plural, projectStatusLabel, projectStatusTone, proposalStatusLabel, proposalTone, timeAgo } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Project, ProjectInput, Proposal } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

export function ClientProjects() {
  const ws = useWorkspace();
  const res = useApi(ws ? () => marketApi.orgProjects(ws.id) : null, [ws?.id]);
  const [tab, setTab] = useState<"open" | "drafts" | "done">("open");
  if (!ws) return <NoWorkspace purpose="post freelance projects" />;
  const groups = {
    open: ["open", "in_progress", "pending_review"],
    drafts: ["draft", "rejected"],
    done: ["completed", "cancelled"],
  } as const;
  const all = res.data ?? [];
  const items = all.filter((p) => (groups[tab] as readonly string[]).includes(p.status));
  const allowed = canClient(ws.role);
  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow={`Client projects · ${ws.name}`}
        title="Hire freelancers"
        accent="for the work."
        description="Describe the outcome, set a budget, and compare proposals side by side with explainable skill matches."
        actions={allowed ? <ButtonLink href="/app/client/new" variant="ember" icon={<Plus className="h-4 w-4" />}>Post a project</ButtonLink> : undefined}
      >
        <div className="mt-4"><WorkspaceSwitcher /></div>
      </PageHeader>
      <Segmented
        label="Filter projects"
        value={tab}
        onChange={setTab}
        options={[
          { value: "open", label: "Active", count: all.filter((p) => (groups.open as readonly string[]).includes(p.status)).length },
          { value: "drafts", label: "Drafts", count: all.filter((p) => (groups.drafts as readonly string[]).includes(p.status)).length },
          { value: "done", label: "Finished", count: all.filter((p) => (groups.done as readonly string[]).includes(p.status)).length },
        ]}
      />
      {res.error && <ErrorState message={res.error.message} onRetry={() => void res.reload()} />}
      {res.loading && !res.data ? (
        <ListSkeleton />
      ) : items.length === 0 ? (
        <EmptyState icon={<Handshake className="h-5 w-5" />} title="No projects here" body="Post a project — it stays a draft until you publish." action={allowed ? <ButtonLink href="/app/client/new">Post a project</ButtonLink> : undefined} />
      ) : (
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((p, i) => <ProjectCard key={p.id} project={p} index={i} href={`/app/client/${p.id}`} />)}
        </ul>
      )}
    </div>
  );
}

const blank: ProjectInput = { title: "", description: "", budget_type: "fixed", budget_min: "", budget_max: "", currency: "USD", duration_weeks: null, skills: [] };

export function ProjectForm({ project, onSaved }: { project?: Project; onSaved?: (p: Project) => void }) {
  const ws = useWorkspace();
  const router = useRouter();
  const [v, setV] = useState<ProjectInput>(
    project
      ? {
          title: project.title,
          description: project.description,
          budget_type: project.budget_type,
          budget_min: project.budget_min ? String(Number(project.budget_min)) : "",
          budget_max: project.budget_max ? String(Number(project.budget_max)) : "",
          currency: project.currency,
          duration_weeks: project.duration_weeks,
          skills: project.skills.map((s) => s.name),
        }
      : blank,
  );
  const [busy, setBusy] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = <K extends keyof ProjectInput>(k: K, val: ProjectInput[K]) => setV((x) => ({ ...x, [k]: val }));
  if (!ws) return <NoWorkspace purpose="post freelance projects" />;
  if (!canClient(ws.role)) return <ErrorState message="Your workspace role can't post projects." />;

  const submit = async (publish: boolean) => {
    const e: Record<string, string> = {};
    if (v.title.trim().length < 4) e.title = "Add a clear title.";
    if (v.description.trim().length < 30) e.description = "Describe the deliverables (30+ characters).";
    if (v.budget_min && v.budget_max && Number(v.budget_min) > Number(v.budget_max)) e.budget_max = "Maximum must be at least the minimum.";
    if (publish && v.skills.length === 0) e.skills = "Tag at least one skill before publishing.";
    setErrors(e);
    if (Object.keys(e).length) return;
    setBusy(publish ? "publish" : "save");
    const body = { ...v, title: v.title.trim(), description: v.description.trim(), budget_min: v.budget_min || null, budget_max: v.budget_max || null };
    try {
      let saved = project ? await marketApi.updateProject(project.id, body) : await marketApi.createProject(ws.id, body);
      if (publish && ["draft", "rejected"].includes(saved.status)) saved = await marketApi.publishProject(saved.id);
      toast(saved.status === "pending_review" ? "Saved — sent for a quick safety review." : saved.status === "open" ? "Project is live." : "Draft saved.", saved.status === "pending_review" ? "info" : "success");
      if (onSaved) onSaved(saved);
      else router.push(`/app/client/${saved.id}`);
    } catch (err) {
      setErrors({ form: errorMessage(err) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
      <Card className="space-y-5 p-5 sm:p-7">
        <TextField label="Project title" maxLength={140} placeholder="e.g. Build a Power BI sales dashboard" value={v.title} onChange={(e) => set("title", e.target.value)} error={errors.title} />
        <TextArea label="Scope & deliverables" rows={10} maxLength={20000} count value={v.description} onChange={(e) => set("description", e.target.value)} error={errors.description} hint="What should exist when it's done? Mention acceptance criteria and handover." />
        <div className="grid gap-3 sm:grid-cols-4">
          <SelectField label="Budget type" value={v.budget_type} onChange={(e) => set("budget_type", e.target.value as ProjectInput["budget_type"])} options={[{ value: "fixed", label: "Fixed price" }, { value: "hourly", label: "Hourly" }]} />
          <TextField label="From" inputMode="decimal" value={v.budget_min ?? ""} onChange={(e) => set("budget_min", e.target.value.replace(/[^\d.]/g, ""))} />
          <TextField label="To" inputMode="decimal" value={v.budget_max ?? ""} onChange={(e) => set("budget_max", e.target.value.replace(/[^\d.]/g, ""))} error={errors.budget_max} />
          <SelectField label="Currency" value={v.currency} onChange={(e) => set("currency", e.target.value)} options={["USD", "PKR", "EUR", "GBP", "AED", "INR"].map((c) => ({ value: c, label: c }))} />
        </div>
        <TextField label="Expected duration (weeks)" inputMode="numeric" value={v.duration_weeks?.toString() ?? ""} onChange={(e) => set("duration_weeks", e.target.value ? Math.min(260, Number(e.target.value.replace(/\D/g, "")) || 1) : null)} />
        <SkillInput label="Skills needed" max={20} value={v.skills} onChange={(s) => set("skills", s)} hint={errors.skills} />
        {errors.form && <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-3 text-[13.5px] text-danger">{errors.form}</p>}
        <div className="flex flex-col-reverse gap-2 border-t border-line pt-5 sm:flex-row sm:justify-end">
          <Button variant="secondary" loading={busy === "save"} onClick={() => void submit(false)}>{project ? "Save changes" : "Save draft"}</Button>
          {(!project || ["draft", "rejected"].includes(project.status)) && <Button variant="ember" loading={busy === "publish"} icon={<Rocket className="h-4 w-4" />} onClick={() => void submit(true)}>Save & publish</Button>}
        </div>
      </Card>
      <aside className="space-y-4 lg:sticky lg:top-24 lg:h-fit">
        {project?.moderation_note && (
          <Card className="bg-danger-soft p-5">
            <p className="flex items-center gap-2 text-[14px] font-medium text-danger"><CircleAlert className="h-4 w-4" /> Moderator note</p>
            <p className="mt-2 text-[13.5px] text-ink-2">{project.moderation_note}</p>
          </Card>
        )}
        <QualityPanel flags={project?.quality_flags ?? []} saved={!!project} />
      </aside>
    </div>
  );
}

export function ClientProject({ id }: { id: string }) {
  const res = useApi(() => marketApi.project(id), [id]);
  const router = useRouter();
  const [tab, setTab] = useState<"proposals" | "edit">("proposals");
  if (res.error) return <ErrorState message={res.error.status === 404 ? "Project not found." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const p = res.data;
  const editable = ["draft", "pending_review", "open", "rejected"].includes(p.status);

  const setStatus = async (status: string) => {
    try {
      res.setData(await marketApi.setProjectStatus(p.id, status));
      toast("Project updated.");
    } catch (err) {
      toast(errorMessage(err), "danger");
    }
  };

  return (
    <div className="space-y-5">
      <Link href="/app/client" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink"><ArrowLeft className="h-4 w-4" /> All projects</Link>
      <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <Badge tone={projectStatusTone[p.status]} dot>{projectStatusLabel[p.status]}</Badge>
          <h1 className="text-display mt-2 text-[clamp(1.8rem,4vw,3rem)]">{p.title}</h1>
          <p className="mt-1 text-[13.5px] text-ink-3">{budgetLine(p)}{p.duration_weeks ? ` · ~${p.duration_weeks} weeks` : ""} · {plural(p.proposal_count, "proposal")}</p>
        </div>
        <div className="flex items-center gap-2">
          <Segmented label="Project view" value={tab} onChange={setTab} options={[{ value: "proposals", label: "Proposals" }, { value: "edit", label: "Details" }]} />
          <Popover trigger={({ toggle, open }) => (
            <button type="button" onClick={toggle} aria-expanded={open} aria-label="Project actions" className="grid h-10 w-10 place-items-center rounded-full border border-line-strong bg-surface"><MoreHorizontal className="h-4 w-4" /></button>
          )}>
            {(close) => (
              <>
                <MenuItem onClick={() => { close(); router.push(`/app/projects/${p.id}`); }}><Eye className="h-4 w-4 text-ink-3" /> View as freelancer</MenuItem>
                {["draft", "rejected"].includes(p.status) && <MenuItem onClick={() => { close(); void marketApi.publishProject(p.id).then((x) => { res.setData(x); toast(x.status === "open" ? "Project is live." : "Sent for review.", "info"); }).catch((e) => toast(errorMessage(e), "danger")); }}><Rocket className="h-4 w-4 text-ink-3" /> Publish</MenuItem>}
                {p.status === "in_progress" && <MenuItem onClick={() => { close(); void setStatus("completed"); }}><Check className="h-4 w-4 text-ink-3" /> Mark completed</MenuItem>}
                {["open", "draft", "rejected", "in_progress"].includes(p.status) && <MenuItem danger onClick={() => { close(); void setStatus("cancelled"); }}><Square className="h-4 w-4" /> Cancel project</MenuItem>}
              </>
            )}
          </Popover>
        </div>
      </header>
      {p.status === "pending_review" && <p className="rounded-2xl bg-warning-soft px-4 py-3 text-[13.5px] text-warning">Waiting for a human safety review before freelancers can see it.</p>}
      {tab === "proposals" ? (
        <ProposalsReview project={p} onProjectChange={() => void res.reload()} />
      ) : editable ? (
        <ProjectForm project={p} onSaved={(x) => { res.setData(x); setTab("proposals"); }} />
      ) : (
        <Card className="p-6 text-[14px] text-ink-2">This project can no longer be edited.</Card>
      )}
    </div>
  );
}

function ProposalsReview({ project, onProjectChange }: { project: Project; onProjectChange: () => void }) {
  const ws = useWorkspace();
  const [sort, setSort] = useState<"newest" | "match" | "price">("match");
  const res = useApi(() => marketApi.projectProposals(project.id, sort), [project.id, sort]);
  const [confirm, setConfirm] = useState<Proposal | null>(null);
  const [busy, setBusy] = useState(false);
  const allowed = canClient(ws?.role);

  const decide = async (prop: Proposal, status: "shortlisted" | "accepted" | "declined") => {
    setBusy(true);
    try {
      const updated = await marketApi.decideProposal(prop.id, status);
      res.setData((d) => d?.map((x) => (x.id === updated.id ? updated : x)) ?? null);
      if (status === "accepted") {
        await res.reload();
        onProjectChange();
      }
      toast(status === "accepted" ? `Hired ${prop.freelancer?.full_name ?? "freelancer"}. Others were notified.` : `Proposal ${proposalStatusLabel[status].toLowerCase()}.`);
      setConfirm(null);
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setBusy(false);
    }
  };

  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data) return <ListSkeleton />;
  if (res.data.length === 0)
    return <EmptyState icon={<Handshake className="h-5 w-5" />} title="No proposals yet" body={project.status === "open" ? "Freelancers' proposals will appear here." : "Publish the project to receive proposals."} />;

  return (
    <div className="space-y-4">
      <Segmented label="Sort proposals" value={sort} onChange={setSort} options={[{ value: "match", label: "Skill match" }, { value: "price", label: "Price" }, { value: "newest", label: "Newest" }]} />
      <ul className="grid gap-4 lg:grid-cols-2">
        {res.data.map((p, i) => (
          <motion.li key={p.id} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05, duration: 0.6, ease: EASE }}>
            <Card as="article" className={cn("flex h-full flex-col p-5", p.status === "accepted" && "ring-2 ring-success")}>
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <p className="text-[16px] font-medium tracking-[-0.02em]">{p.freelancer?.full_name}</p>
                  <p className="truncate text-[12.5px] text-ink-3">{p.freelancer?.headline ?? "No headline"} · {timeAgo(p.created_at)}</p>
                </div>
                {p.match && <MatchMeter match={{ ...p.match, explanation: p.match.explanation.replace("You list", "They list") }} size={48} />}
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-ink px-3 py-1 text-[13px] font-medium text-surface tabular-nums">{money(p.price, project.currency)}{project.budget_type === "hourly" ? "/hr" : ""}</span>
                <Badge>{p.timeline_days} days</Badge>
                <Badge tone={proposalTone[p.status]} dot>{proposalStatusLabel[p.status]}</Badge>
              </div>
              <p className="mt-4 line-clamp-5 whitespace-pre-line text-[13.5px] leading-relaxed text-ink-2">{p.cover_letter}</p>
              {p.freelancer?.skills.length ? (
                <div className="mt-3 flex flex-wrap gap-1.5">{p.freelancer.skills.slice(0, 6).map((s) => <span key={s} className="rounded-full bg-surface-2 px-2.5 py-0.5 text-[12px]">{s}</span>)}</div>
              ) : null}
              <div className="mt-auto flex flex-wrap gap-2 pt-5">
                {p.freelancer && <ButtonLink href={`/app/talent/${p.freelancer.user_id}`} variant="secondary" size="sm" icon={<Eye className="h-3.5 w-3.5" />}>Profile</ButtonLink>}
                {p.conversation_id && <ButtonLink href={`/app/messages?c=${p.conversation_id}`} variant="secondary" size="sm" icon={<MessageSquare className="h-3.5 w-3.5" />}>Message</ButtonLink>}
                {allowed && p.status === "submitted" && <Button size="sm" variant="ghost" icon={<Star className="h-3.5 w-3.5" />} onClick={() => void decide(p, "shortlisted")}>Shortlist</Button>}
                {allowed && (p.status === "submitted" || p.status === "shortlisted") && project.status === "open" && (
                  <>
                    <Button size="sm" variant="ember" icon={<Check className="h-3.5 w-3.5" />} onClick={() => setConfirm(p)}>Hire</Button>
                    <Button size="sm" variant="ghost" className="text-danger" icon={<X className="h-3.5 w-3.5" />} onClick={() => void decide(p, "declined")}>Decline</Button>
                  </>
                )}
              </div>
            </Card>
          </motion.li>
        ))}
      </ul>
      <Dialog
        open={!!confirm}
        onClose={() => setConfirm(null)}
        title={`Hire ${confirm?.freelancer?.full_name ?? "this freelancer"}?`}
        description="The project moves to In progress and other open proposals are declined with a polite note."
        footer={<><Button variant="secondary" onClick={() => setConfirm(null)}>Not yet</Button><Button variant="ember" loading={busy} onClick={() => confirm && void decide(confirm, "accepted")}>Confirm hire</Button></>}
      >
        {confirm && <p className="text-[14px] text-ink-2">{money(confirm.price, project.currency)} · {confirm.timeline_days} days</p>}
      </Dialog>
    </div>
  );
}
