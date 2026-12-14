"use client";

import { motion } from "motion/react";
import { ArrowLeft, Building2, Globe, MapPin, Trash2, UserPlus } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Badge, Card, EASE, ErrorState, ListSkeleton, PageHeader, SelectField, TextArea, toast } from "@/components/ui/kit";
import { canAdmin, NoWorkspace, useWorkspace, WorkspaceSwitcher } from "@/components/hiring/workspace-context";
import { useAuth, useUser } from "@/lib/auth-context";
import { shortDate, workplaceLabel } from "@/lib/format";
import { marketApi } from "@/lib/market";
import type { Org } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { initials } from "@/lib/utils";

const ROLES = [
  { value: "owner", label: "Owner" },
  { value: "admin", label: "Admin" },
  { value: "recruiter", label: "Recruiter" },
  { value: "client_manager", label: "Client manager" },
  { value: "analyst", label: "Analyst (read-only)" },
];

export function WorkspaceSettings() {
  const ws = useWorkspace();
  const user = useUser();
  const { reload } = useAuth();
  const org = useApi(ws ? () => marketApi.org(ws.id) : null, [ws?.id]);
  const members = useApi(ws ? () => marketApi.members(ws.id) : null, [ws?.id]);
  const [draft, setDraft] = useState<Partial<Org> | null>(null);
  const [saving, setSaving] = useState(false);
  const [invite, setInvite] = useState({ email: "", role: "recruiter" });
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- editable copy of loaded org
    if (org.data) setDraft(org.data);
  }, [org.data]);

  if (!ws) return <NoWorkspace purpose="invite your team" />;
  const admin = canAdmin(ws.role);

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    try {
      const updated = await marketApi.updateOrg(ws.id, {
        name: draft.name,
        website: draft.website || null,
        description: draft.description || null,
        industry: draft.industry || null,
        size: draft.size || null,
        location: draft.location || null,
      });
      org.setData(updated);
      await reload();
      toast("Workspace saved.");
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setSaving(false);
    }
  };
  const add = async () => {
    setAdding(true);
    try {
      const m = await marketApi.addMember(ws.id, invite.email.trim(), invite.role);
      members.setData((d) => [...(d ?? []), m]);
      setInvite({ email: "", role: "recruiter" });
      toast(`${m.full_name} added.`);
    } catch (err) {
      toast(errorMessage(err), "danger");
    } finally {
      setAdding(false);
    }
  };
  const changeRole = async (memberId: string, role: string) => {
    try {
      const m = await marketApi.updateMember(ws.id, memberId, role);
      members.setData((d) => d?.map((x) => (x.id === m.id ? m : x)) ?? null);
      toast("Role updated.");
    } catch (err) {
      toast(errorMessage(err), "danger");
      void members.reload();
    }
  };
  const remove = async (memberId: string) => {
    try {
      await marketApi.removeMember(ws.id, memberId);
      members.setData((d) => d?.filter((x) => x.id !== memberId) ?? null);
      toast("Member removed.", "info");
    } catch (err) {
      toast(errorMessage(err), "danger");
    }
  };

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader eyebrow="Workspace" title={ws.name} description="Company profile shown on your listings, plus who on your team can do what.">
        <div className="mt-4"><WorkspaceSwitcher /></div>
      </PageHeader>
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Card className="p-5 sm:p-7">
          <h2 className="text-[17px] font-medium tracking-[-0.02em]">Company profile</h2>
          {!draft ? (
            <ListSkeleton rows={2} className="mt-4" />
          ) : (
            <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <TextField className="sm:col-span-2" label="Name" disabled={!admin} value={draft.name ?? ""} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
              <TextField label="Website" disabled={!admin} placeholder="https://" value={draft.website ?? ""} onChange={(e) => setDraft({ ...draft, website: e.target.value })} />
              <TextField label="Industry" disabled={!admin} value={draft.industry ?? ""} onChange={(e) => setDraft({ ...draft, industry: e.target.value })} />
              <SelectField label="Team size" disabled={!admin} value={draft.size ?? ""} onChange={(e) => setDraft({ ...draft, size: e.target.value || null })} options={[{ value: "", label: "Not set" }, ...["1-10", "11-50", "51-200", "201-1000", "1000+"].map((s) => ({ value: s, label: `${s} people` }))]} />
              <TextField label="Headquarters" disabled={!admin} value={draft.location ?? ""} onChange={(e) => setDraft({ ...draft, location: e.target.value })} />
              <TextArea className="sm:col-span-2" label="About" disabled={!admin} rows={5} maxLength={5000} count value={draft.description ?? ""} onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
              <div className="flex items-center justify-between gap-3 sm:col-span-2">
                <Badge tone={org.data?.verification_status === "verified" ? "success" : "neutral"}>Verification: {org.data?.verification_status}</Badge>
                {admin && <Button loading={saving} onClick={() => void save()}>Save</Button>}
              </div>
            </div>
          )}
        </Card>

        <Card className="p-5 sm:p-7">
          <h2 className="text-[17px] font-medium tracking-[-0.02em]">Team</h2>
          {admin && (
            <form
              className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-[minmax(0,1fr)_150px_auto] sm:items-end xl:grid-cols-1"
              onSubmit={(e) => {
                e.preventDefault();
                void add();
              }}
            >
              <TextField label="Add by email" type="email" placeholder="teammate@company.com" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} hint="They need a Nuvra account first." />
              <SelectField label="Role" value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value })} options={ROLES} />
              <Button type="submit" loading={adding} icon={<UserPlus className="h-4 w-4" />} disabled={!invite.email.includes("@")}>Add</Button>
            </form>
          )}
          {members.error && <ErrorState message={members.error.message} />}
          <ul className="mt-5 space-y-2">
            {(members.data ?? []).map((m, i) => (
              <motion.li key={m.id} initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.04, ease: EASE }} className="flex flex-wrap items-center gap-3 rounded-2xl bg-surface-2 p-3">
                <span className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-dusk via-peach to-ember text-[12px] font-semibold">{initials(m.full_name)}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[14px] font-medium">{m.full_name}{m.user_id === user?.id && <span className="text-ink-3"> (you)</span>}</p>
                  <p className="truncate text-[12px] text-ink-3">{m.email} · since {shortDate(m.joined_at)}</p>
                </div>
                {admin && m.user_id !== user?.id ? (
                  <div className="flex items-center gap-1">
                    <select aria-label={`Role for ${m.full_name}`} value={m.role} onChange={(e) => void changeRole(m.id, e.target.value)} className="h-9 rounded-full border border-line-strong bg-surface px-3 text-[12.5px]">
                      {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                    </select>
                    <button type="button" aria-label={`Remove ${m.full_name}`} onClick={() => void remove(m.id)} className="grid h-9 w-9 place-items-center rounded-full text-ink-3 hover:bg-danger-soft hover:text-danger"><Trash2 className="h-4 w-4" /></button>
                  </div>
                ) : (
                  <Badge tone={m.role === "owner" ? "ink" : "neutral"}>{ROLES.find((r) => r.value === m.role)?.label ?? m.role}</Badge>
                )}
              </motion.li>
            ))}
          </ul>
          <p className="mt-4 text-[12px] text-ink-3">Owners and admins manage the workspace. Recruiters run hiring. Client managers run freelance projects. Analysts can view but not change.</p>
        </Card>
      </div>
    </div>
  );
}

export function TalentView({ id }: { id: string }) {
  const res = useApi(() => marketApi.talent(id), [id]);
  if (res.error) return <ErrorState message={res.error.status === 404 ? "This profile is private or unavailable." : res.error.message} />;
  if (!res.data) return <ListSkeleton rows={3} />;
  const p = res.data;
  return (
    <div className="space-y-5">
      <button type="button" onClick={() => history.back()} className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink"><ArrowLeft className="h-4 w-4" /> Back</button>
      <Card className="grain relative overflow-hidden p-6 sm:p-9">
        <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-peach/40 blur-3xl" />
        <div className="relative flex flex-col gap-5 sm:flex-row sm:items-center">
          <span className="grid h-20 w-20 place-items-center rounded-[26px] bg-gradient-to-br from-dusk via-peach to-ember text-[24px] font-semibold">{initials(p.full_name)}</span>
          <div className="min-w-0">
            <h1 className="text-display text-[clamp(1.9rem,4vw,3rem)]">{p.full_name}</h1>
            {p.headline && <p className="mt-1 text-[15px] text-ink-2">{p.headline}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              {p.location && <Badge><MapPin className="h-3 w-3" /> {p.location}</Badge>}
              {p.years_experience != null && <Badge>{p.years_experience} yrs experience</Badge>}
              {p.workplace_preferences.map((w) => <Badge key={w}>{workplaceLabel[w]}</Badge>)}
              {p.open_to_freelance && <Badge tone="ember">Open to freelance</Badge>}
            </div>
          </div>
        </div>
      </Card>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-5">
          {p.summary && <Card className="p-6"><h2 className="eyebrow text-ink-3">About</h2><p className="mt-3 whitespace-pre-line text-[15px] leading-relaxed text-ink-2">{p.summary}</p></Card>}
          <Card className="p-6">
            <h2 className="eyebrow text-ink-3">Experience</h2>
            {p.experiences.length === 0 ? <p className="mt-3 text-[14px] text-ink-3">Not added yet.</p> : (
              <ul className="mt-4 space-y-5">
                {p.experiences.map((x) => (
                  <li key={x.id}>
                    <p className="text-[15px] font-medium">{x.title} · {x.company}</p>
                    <p className="text-[12.5px] text-ink-3">{shortDate(x.start_date)} – {x.end_date ? shortDate(x.end_date) : "Present"}{x.location ? ` · ${x.location}` : ""}</p>
                    {x.description && <p className="mt-2 whitespace-pre-line text-[14px] leading-relaxed text-ink-2">{x.description}</p>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card className="p-6">
            <h2 className="eyebrow text-ink-3">Education</h2>
            {p.educations.length === 0 ? <p className="mt-3 text-[14px] text-ink-3">Not added yet.</p> : (
              <ul className="mt-4 space-y-3">
                {p.educations.map((x) => (
                  <li key={x.id}><p className="text-[15px] font-medium">{x.degree}{x.field ? `, ${x.field}` : ""}</p><p className="text-[13px] text-ink-3">{x.institution}{x.end_year ? ` · ${x.end_year}` : ""}</p></li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="space-y-5">
          <Card className="p-6">
            <h2 className="eyebrow text-ink-3">Skills</h2>
            <ul className="mt-4 space-y-2">
              {p.skills.map((s) => (
                <li key={s.id} className="flex items-center justify-between text-[14px]">
                  {s.name}
                  <span className="flex gap-0.5" aria-label={`Level ${s.level} of 5`}>{[1, 2, 3, 4, 5].map((n) => <span key={n} className={n <= s.level ? "h-2 w-2 rounded-full bg-ember" : "h-2 w-2 rounded-full bg-ink/10"} />)}</span>
                </li>
              ))}
            </ul>
          </Card>
          {Object.keys(p.links).length > 0 && (
            <Card className="p-6">
              <h2 className="eyebrow text-ink-3">Links</h2>
              <ul className="mt-3 space-y-2">
                {Object.entries(p.links).map(([k, v]) => (
                  <li key={k}><a href={v} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-2 text-[14px] hover:text-ember-600"><Globe className="h-4 w-4 text-ink-3" />{k}</a></li>
                ))}
              </ul>
            </Card>
          )}
          <Card className="p-6 text-[12.5px] text-ink-3"><Building2 className="mb-2 h-4 w-4" /> Shared with your workspace because they applied or their visibility allows it. Please don&apos;t copy it outside Nuvra.</Card>
        </div>
      </div>
      <Link href="/app/hiring" className="sr-only">Back to hiring</Link>
    </div>
  );
}
