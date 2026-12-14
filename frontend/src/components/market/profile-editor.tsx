"use client";

import { motion } from "motion/react";
import { Briefcase, GraduationCap, Link2, Pencil, Plus, Trash2, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/field";
import { Card, Chip, Dialog, EASE, ErrorState, ListSkeleton, PageHeader, SelectField, TextArea, toast } from "@/components/ui/kit";
import { SkillInput } from "@/components/market/shared";
import { shortDate, workplaceLabel } from "@/lib/format";
import { ApiError } from "@/lib/api";
import { marketApi } from "@/lib/market";
import type { Education, Experience, Profile, Workplace } from "@/lib/types";
import { errorMessage, useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

type Draft = Omit<Profile, "user_id" | "full_name" | "skills" | "experiences" | "educations" | "completeness" | "exists"> & {
  skills: { name: string; level: number }[];
};

const LEVELS = ["Learning", "Basic", "Comfortable", "Strong", "Expert"];

function toDraft(p: Profile): Draft {
  return {
    headline: p.headline,
    summary: p.summary,
    location: p.location,
    timezone: p.timezone,
    workplace_preferences: p.workplace_preferences,
    open_to_freelance: p.open_to_freelance,
    open_to_jobs: p.open_to_jobs,
    availability: p.availability,
    years_experience: p.years_experience,
    expected_pay_min: p.expected_pay_min,
    expected_pay_max: p.expected_pay_max,
    currency: p.currency,
    pay_period: p.pay_period,
    visibility: p.visibility,
    links: p.links,
    skills: p.skills.map((s) => ({ name: s.name, level: s.level })),
  };
}

export function ProfileEditor() {
  const res = useApi(() => marketApi.profile(), []);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initialise the editable copy once loaded
    if (res.data && !draft) setDraft(toDraft(res.data));
  }, [res.data, draft]);

  if (res.error) return <ErrorState message={res.error.message} onRetry={() => void res.reload()} />;
  if (!res.data || !draft) return <ListSkeleton rows={4} />;
  const profile = res.data;
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));

  const save = async () => {
    setSaving(true);
    setErrors({});
    try {
      const body = {
        ...draft,
        headline: draft.headline?.trim() || null,
        summary: draft.summary?.trim() || null,
        location: draft.location?.trim() || null,
        timezone: draft.timezone?.trim() || null,
        expected_pay_min: draft.expected_pay_min || null,
        expected_pay_max: draft.expected_pay_max || null,
        years_experience: draft.years_experience ?? null,
      };
      const updated = await marketApi.saveProfile(body);
      res.setData(updated);
      setDraft(toDraft(updated));
      toast("Profile saved.");
    } catch (err) {
      setErrors(err instanceof ApiError ? err.fieldErrors() : {});
      toast(errorMessage(err), "danger");
    } finally {
      setSaving(false);
    }
  };

  const checklist = [
    { ok: !!profile.headline, label: "Headline" },
    { ok: (profile.summary?.length ?? 0) >= 80, label: "Summary (80+ characters)" },
    { ok: profile.skills.length >= 6, label: "Six or more skills" },
    { ok: profile.experiences.length > 0, label: "Experience" },
    { ok: profile.educations.length > 0, label: "Education" },
    { ok: !!(profile.expected_pay_min || profile.expected_pay_max), label: "Pay expectations" },
  ];

  return (
    <div className="space-y-5 md:space-y-6">
      <PageHeader
        eyebrow="Your profile"
        title="Show the work,"
        accent="not the buzzwords."
        description="Employers see this when you apply. Skills drive your explainable match scores across jobs and projects."
        actions={<Button variant="ember" loading={saving} onClick={() => void save()}>Save profile</Button>}
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-5">
          <Section icon={<UserRound className="h-4 w-4" />} title="Basics">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField className="sm:col-span-2" label="Headline" maxLength={160} placeholder="e.g. Frontend engineer · React, accessibility, design systems" value={draft.headline ?? ""} onChange={(e) => set("headline", e.target.value)} error={errors.headline} />
              <TextField label="Location" maxLength={120} placeholder="City, country" value={draft.location ?? ""} onChange={(e) => set("location", e.target.value)} />
              <TextField label="Time zone" maxLength={60} placeholder="e.g. UTC+5" value={draft.timezone ?? ""} onChange={(e) => set("timezone", e.target.value)} />
              <TextField label="Years of experience" inputMode="numeric" value={draft.years_experience?.toString() ?? ""} onChange={(e) => set("years_experience", e.target.value ? Math.min(60, Number(e.target.value.replace(/\D/g, ""))) : null)} error={errors.years_experience} />
              <SelectField label="Who can see your profile" value={draft.visibility} onChange={(e) => set("visibility", e.target.value as Draft["visibility"])} options={[
                { value: "employers", label: "Employers on Nuvra" },
                { value: "registered", label: "Any signed-in member" },
                { value: "public", label: "Public" },
                { value: "private", label: "Only employers I apply to" },
              ]} />
              <TextArea className="sm:col-span-2" label="Summary" rows={6} maxLength={5000} count value={draft.summary ?? ""} onChange={(e) => set("summary", e.target.value)} placeholder="What you do best, what you're looking for, and the impact you've had." />
            </div>
          </Section>

          <Section icon={<Briefcase className="h-4 w-4" />} title="What you're looking for">
            <div className="space-y-5">
              <div className="flex flex-wrap gap-2">
                <Chip active={draft.open_to_jobs} onClick={() => set("open_to_jobs", !draft.open_to_jobs)}>Open to jobs</Chip>
                <Chip active={draft.open_to_freelance} onClick={() => set("open_to_freelance", !draft.open_to_freelance)}>Open to freelance</Chip>
              </div>
              <fieldset>
                <legend className="mb-2 text-[13px] font-medium text-ink-2">Workplace</legend>
                <div className="flex flex-wrap gap-2">
                  {(["remote", "hybrid", "onsite"] as Workplace[]).map((w) => (
                    <Chip key={w} active={draft.workplace_preferences.includes(w)} onClick={() => set("workplace_preferences", draft.workplace_preferences.includes(w) ? draft.workplace_preferences.filter((x) => x !== w) : [...draft.workplace_preferences, w])}>
                      {workplaceLabel[w]}
                    </Chip>
                  ))}
                </div>
              </fieldset>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <SelectField label="Availability" value={draft.availability} onChange={(e) => set("availability", e.target.value as Draft["availability"])} options={[
                  { value: "immediately", label: "Immediately" },
                  { value: "two_weeks", label: "In 2 weeks" },
                  { value: "one_month", label: "In a month" },
                  { value: "not_looking", label: "Not looking" },
                ]} />
                <TextField label="Pay from" inputMode="decimal" value={draft.expected_pay_min ?? ""} onChange={(e) => set("expected_pay_min", e.target.value.replace(/[^\d.]/g, ""))} error={errors.expected_pay_min} />
                <TextField label="Pay to" inputMode="decimal" value={draft.expected_pay_max ?? ""} onChange={(e) => set("expected_pay_max", e.target.value.replace(/[^\d.]/g, ""))} />
                <div className="grid grid-cols-2 gap-2">
                  <SelectField label="Currency" value={draft.currency} onChange={(e) => set("currency", e.target.value)} options={["USD", "PKR", "EUR", "GBP", "AED", "INR"].map((c) => ({ value: c, label: c }))} />
                  <SelectField label="Per" value={draft.pay_period} onChange={(e) => set("pay_period", e.target.value as Draft["pay_period"])} options={[{ value: "hour", label: "Hour" }, { value: "month", label: "Month" }, { value: "year", label: "Year" }]} />
                </div>
              </div>
            </div>
          </Section>

          <Section icon={<span className="text-[13px] font-semibold">★</span>} title="Skills" hint="Order doesn't matter — proficiency does. Aliases like “JS” are recognised.">
            <SkillInput
              label="Skills"
              max={40}
              value={draft.skills.map((s) => s.name)}
              onChange={(names) => set("skills", names.map((n) => draft.skills.find((s) => s.name === n) ?? { name: n, level: 3 }))}
            />
            {draft.skills.length > 0 && (
              <ul className="mt-5 grid gap-2 sm:grid-cols-2">
                {draft.skills.map((s) => (
                  <li key={s.name} className="flex items-center justify-between gap-3 rounded-2xl bg-surface-2 px-3.5 py-2.5">
                    <span className="truncate text-[14px]">{s.name}</span>
                    <div className="flex items-center gap-1" role="radiogroup" aria-label={`${s.name} proficiency`}>
                      {LEVELS.map((label, i) => (
                        <button
                          key={label}
                          type="button"
                          role="radio"
                          aria-checked={s.level === i + 1}
                          aria-label={label}
                          title={label}
                          onClick={() => set("skills", draft.skills.map((x) => (x.name === s.name ? { ...x, level: i + 1 } : x)))}
                          className={cn("h-3 w-3 rounded-full transition-[background-color,transform] duration-300 hover:scale-125", i < s.level ? "bg-ember" : "bg-ink/12")}
                        />
                      ))}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section icon={<Link2 className="h-4 w-4" />} title="Links" hint="Portfolio, GitHub, LinkedIn — full https:// URLs.">
            <LinksEditor value={draft.links} onChange={(v) => set("links", v)} error={errors.links} />
          </Section>

          <ExperienceSection items={profile.experiences} onChange={() => void res.reload()} />
          <EducationSection items={profile.educations} onChange={() => void res.reload()} />

          <div className="flex justify-end">
            <Button variant="ember" size="lg" loading={saving} onClick={() => void save()}>Save profile</Button>
          </div>
        </div>

        <aside className="lg:sticky lg:top-24 lg:h-fit">
          <Card className="grain relative overflow-hidden bg-ink p-6 text-surface shadow-(--shadow-ink)" data-surface="dark">
            <div className="pointer-events-none absolute -right-16 -top-16 h-48 w-48 rounded-full bg-ember/40 blur-3xl" />
            <div className="relative">
              <p className="text-[13px] text-surface/60">Profile strength</p>
              <p className="mt-1 text-[3rem] font-medium leading-none tracking-[-0.05em] tabular-nums">{profile.completeness}%</p>
              <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-surface/15">
                <motion.div className="h-full rounded-full bg-gradient-to-r from-peach to-ember" initial={{ width: 0 }} animate={{ width: `${profile.completeness}%` }} transition={{ duration: 1.2, ease: EASE }} />
              </div>
              <ul className="mt-5 space-y-2">
                {checklist.map((c) => (
                  <li key={c.label} className={cn("flex items-center gap-2 text-[13px]", c.ok ? "text-surface" : "text-surface/50")}>
                    <span className={cn("grid h-4 w-4 place-items-center rounded-full text-[10px]", c.ok ? "bg-success text-white" : "border border-surface/30")}>{c.ok ? "✓" : ""}</span>
                    {c.label}
                  </li>
                ))}
              </ul>
              <p className="mt-5 text-[12px] text-surface/50">Strength counts only what you add — no guesswork. Save to refresh it.</p>
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function Section({ icon, title, hint, children, action }: { icon: React.ReactNode; title: string; hint?: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <Card className="p-5 sm:p-6">
      <div className="mb-5 flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-ink text-surface">{icon}</span>
          <div>
            <h2 className="text-[17px] font-medium tracking-[-0.02em]">{title}</h2>
            {hint && <p className="text-[12.5px] text-ink-3">{hint}</p>}
          </div>
        </div>
        {action}
      </div>
      {children}
    </Card>
  );
}

function LinksEditor({ value, onChange, error }: { value: Record<string, string>; onChange: (v: Record<string, string>) => void; error?: string }) {
  const entries = Object.entries(value);
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const add = () => {
    if (!label.trim() || !/^https?:\/\//.test(url.trim()) || entries.length >= 8) return;
    onChange({ ...value, [label.trim().slice(0, 30)]: url.trim() });
    setLabel("");
    setUrl("");
  };
  return (
    <div className="space-y-3">
      {entries.map(([k, v]) => (
        <div key={k} className="flex items-center gap-3 rounded-2xl bg-surface-2 px-4 py-2.5 text-[14px]">
          <span className="w-24 shrink-0 truncate font-medium">{k}</span>
          <a href={v} target="_blank" rel="noreferrer noopener" className="min-w-0 flex-1 truncate text-ink-2 hover:text-ember-600">{v}</a>
          <button type="button" aria-label={`Remove ${k}`} onClick={() => onChange(Object.fromEntries(entries.filter(([x]) => x !== k)))} className="grid h-8 w-8 place-items-center rounded-full text-ink-3 hover:bg-danger-soft hover:text-danger">
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      ))}
      {entries.length < 8 && (
        <div className="grid gap-2 sm:grid-cols-[140px_1fr_auto]">
          <TextField label="Label" placeholder="GitHub" value={label} onChange={(e) => setLabel(e.target.value)} />
          <TextField label="URL" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} />
          <Button variant="secondary" className="self-end" onClick={add} disabled={!label.trim() || !/^https?:\/\//.test(url.trim())}>Add</Button>
        </div>
      )}
      {error && <p className="text-[13px] text-danger">{error}</p>}
    </div>
  );
}

const emptyExp = { title: "", company: "", location: "", start_date: "", end_date: "", description: "" };

function ExperienceSection({ items, onChange }: { items: Experience[]; onChange: () => void }) {
  const [editing, setEditing] = useState<(typeof emptyExp & { id?: string }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    if (!editing) return;
    setBusy(true);
    setError(null);
    const body = {
      title: editing.title.trim(),
      company: editing.company.trim(),
      location: editing.location.trim() || null,
      start_date: editing.start_date,
      end_date: editing.end_date || null,
      description: editing.description.trim() || null,
    };
    try {
      await (editing.id ? marketApi.updateExperience(editing.id, body) : marketApi.addExperience(body));
      setEditing(null);
      onChange();
      toast("Experience saved.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const remove = async (id: string) => {
    try {
      await marketApi.deleteExperience(id);
      onChange();
    } catch (err) {
      toast(errorMessage(err), "danger");
    }
  };
  return (
    <Section icon={<Briefcase className="h-4 w-4" />} title="Experience" action={<Button size="sm" variant="secondary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setEditing({ ...emptyExp })}>Add</Button>}>
      {items.length === 0 ? (
        <p className="text-[14px] text-ink-3">Add roles, internships or significant freelance work.</p>
      ) : (
        <ul className="space-y-3">
          {items.map((x) => (
            <li key={x.id} className="group flex gap-4 rounded-2xl bg-surface-2 p-4">
              <div className="min-w-0 flex-1">
                <p className="text-[15px] font-medium">{x.title}</p>
                <p className="text-[13px] text-ink-2">{x.company}{x.location ? ` · ${x.location}` : ""}</p>
                <p className="text-[12.5px] text-ink-3">{shortDate(x.start_date)} – {x.end_date ? shortDate(x.end_date) : "Present"}</p>
                {x.description && <p className="mt-2 whitespace-pre-line text-[13.5px] leading-relaxed text-ink-2">{x.description}</p>}
              </div>
              <div className="flex shrink-0 gap-1">
                <IconAction label="Edit" onClick={() => setEditing({ id: x.id, title: x.title, company: x.company, location: x.location ?? "", start_date: x.start_date, end_date: x.end_date ?? "", description: x.description ?? "" })}><Pencil className="h-4 w-4" /></IconAction>
                <IconAction label="Delete" danger onClick={() => void remove(x.id)}><Trash2 className="h-4 w-4" /></IconAction>
              </div>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={!!editing} onClose={() => setEditing(null)} title={editing?.id ? "Edit experience" : "Add experience"} wide footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button loading={busy} onClick={() => void save()}>Save</Button></>}>
        {editing && (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Title" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
            <TextField label="Company" value={editing.company} onChange={(e) => setEditing({ ...editing, company: e.target.value })} />
            <TextField label="Start date" type="date" value={editing.start_date} onChange={(e) => setEditing({ ...editing, start_date: e.target.value })} />
            <TextField label="End date" type="date" hint="Leave empty if current" value={editing.end_date} onChange={(e) => setEditing({ ...editing, end_date: e.target.value })} />
            <TextField className="sm:col-span-2" label="Location" value={editing.location} onChange={(e) => setEditing({ ...editing, location: e.target.value })} />
            <TextArea className="sm:col-span-2" label="What you did" optional rows={5} maxLength={4000} count value={editing.description} onChange={(e) => setEditing({ ...editing, description: e.target.value })} />
            {error && <p role="alert" className="text-[13px] text-danger sm:col-span-2">{error}</p>}
          </div>
        )}
      </Dialog>
    </Section>
  );
}

const emptyEdu = { institution: "", degree: "", field: "", start_year: "", end_year: "" };

function EducationSection({ items, onChange }: { items: Education[]; onChange: () => void }) {
  const [editing, setEditing] = useState<(typeof emptyEdu & { id?: string }) | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    if (!editing) return;
    setBusy(true);
    setError(null);
    const body = {
      institution: editing.institution.trim(),
      degree: editing.degree.trim(),
      field: editing.field.trim() || null,
      start_year: editing.start_year ? Number(editing.start_year) : null,
      end_year: editing.end_year ? Number(editing.end_year) : null,
    };
    try {
      await (editing.id ? marketApi.updateEducation(editing.id, body) : marketApi.addEducation(body));
      setEditing(null);
      onChange();
      toast("Education saved.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Section icon={<GraduationCap className="h-4 w-4" />} title="Education" action={<Button size="sm" variant="secondary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setEditing({ ...emptyEdu })}>Add</Button>}>
      {items.length === 0 ? (
        <p className="text-[14px] text-ink-3">Degrees, diplomas, bootcamps or certificates.</p>
      ) : (
        <ul className="space-y-3">
          {items.map((x) => (
            <li key={x.id} className="flex gap-4 rounded-2xl bg-surface-2 p-4">
              <div className="min-w-0 flex-1">
                <p className="text-[15px] font-medium">{x.degree}{x.field ? `, ${x.field}` : ""}</p>
                <p className="text-[13px] text-ink-2">{x.institution}</p>
                {(x.start_year || x.end_year) && <p className="text-[12.5px] text-ink-3">{x.start_year ?? "?"} – {x.end_year ?? "Present"}</p>}
              </div>
              <div className="flex shrink-0 gap-1">
                <IconAction label="Edit" onClick={() => setEditing({ id: x.id, institution: x.institution, degree: x.degree, field: x.field ?? "", start_year: x.start_year?.toString() ?? "", end_year: x.end_year?.toString() ?? "" })}><Pencil className="h-4 w-4" /></IconAction>
                <IconAction label="Delete" danger onClick={() => void marketApi.deleteEducation(x.id).then(onChange)}><Trash2 className="h-4 w-4" /></IconAction>
              </div>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={!!editing} onClose={() => setEditing(null)} title={editing?.id ? "Edit education" : "Add education"} footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button loading={busy} onClick={() => void save()}>Save</Button></>}>
        {editing && (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField className="sm:col-span-2" label="Institution" value={editing.institution} onChange={(e) => setEditing({ ...editing, institution: e.target.value })} />
            <TextField label="Degree / certificate" value={editing.degree} onChange={(e) => setEditing({ ...editing, degree: e.target.value })} />
            <TextField label="Field of study" value={editing.field} onChange={(e) => setEditing({ ...editing, field: e.target.value })} />
            <TextField label="Start year" inputMode="numeric" value={editing.start_year} onChange={(e) => setEditing({ ...editing, start_year: e.target.value.replace(/\D/g, "").slice(0, 4) })} />
            <TextField label="End year" inputMode="numeric" value={editing.end_year} onChange={(e) => setEditing({ ...editing, end_year: e.target.value.replace(/\D/g, "").slice(0, 4) })} />
            {error && <p role="alert" className="text-[13px] text-danger sm:col-span-2">{error}</p>}
          </div>
        )}
      </Dialog>
    </Section>
  );
}

function IconAction({ label, onClick, danger, children }: { label: string; onClick: () => void; danger?: boolean; children: React.ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} className={cn("grid h-9 w-9 place-items-center rounded-full text-ink-3 transition-colors", danger ? "hover:bg-danger-soft hover:text-danger" : "hover:bg-surface hover:text-ink")}>
      {children}
    </button>
  );
}
