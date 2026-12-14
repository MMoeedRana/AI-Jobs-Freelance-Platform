import type { EmploymentType, JobStatus, PayPeriod, ProjectStatus, ProposalStatus, Seniority, Stage, Workplace } from "@/lib/types";

export const workplaceLabel: Record<Workplace, string> = { remote: "Remote", hybrid: "Hybrid", onsite: "On-site" };
export const employmentLabel: Record<EmploymentType, string> = {
  full_time: "Full time",
  part_time: "Part time",
  contract: "Contract",
  internship: "Internship",
  temporary: "Temporary",
};
export const seniorityLabel: Record<Seniority, string> = {
  intern: "Intern",
  junior: "Junior",
  mid: "Mid level",
  senior: "Senior",
  lead: "Lead",
  executive: "Executive",
};
export const periodLabel: Record<PayPeriod, string> = { hour: "hr", month: "mo", year: "yr" };

export const stageLabel: Record<Stage, string> = {
  applied: "Applied",
  in_review: "In review",
  shortlisted: "Shortlisted",
  interview: "Interview",
  offer: "Offer",
  hired: "Hired",
  rejected: "Not selected",
  withdrawn: "Withdrawn",
};
export const PIPELINE: Stage[] = ["applied", "in_review", "shortlisted", "interview", "offer", "hired"];

export const jobStatusLabel: Record<JobStatus, string> = {
  draft: "Draft",
  pending_review: "In review",
  published: "Live",
  paused: "Paused",
  closed: "Closed",
  rejected: "Needs changes",
};
export const projectStatusLabel: Record<ProjectStatus, string> = {
  draft: "Draft",
  pending_review: "In review",
  open: "Open",
  in_progress: "In progress",
  completed: "Completed",
  cancelled: "Cancelled",
  rejected: "Needs changes",
};
export const proposalStatusLabel: Record<ProposalStatus, string> = {
  submitted: "Submitted",
  shortlisted: "Shortlisted",
  accepted: "Accepted",
  declined: "Declined",
  withdrawn: "Withdrawn",
};

export type Tone = "neutral" | "ember" | "success" | "warning" | "danger" | "dusk" | "ink";

export const stageTone: Record<Stage, Tone> = {
  applied: "neutral",
  in_review: "dusk",
  shortlisted: "ember",
  interview: "ember",
  offer: "success",
  hired: "success",
  rejected: "danger",
  withdrawn: "neutral",
};
export const jobStatusTone: Record<JobStatus, Tone> = {
  draft: "neutral",
  pending_review: "warning",
  published: "success",
  paused: "dusk",
  closed: "neutral",
  rejected: "danger",
};
export const projectStatusTone: Record<ProjectStatus, Tone> = {
  draft: "neutral",
  pending_review: "warning",
  open: "success",
  in_progress: "ember",
  completed: "ink",
  cancelled: "neutral",
  rejected: "danger",
};
export const proposalTone: Record<ProposalStatus, Tone> = {
  submitted: "neutral",
  shortlisted: "ember",
  accepted: "success",
  declined: "danger",
  withdrawn: "neutral",
};

function compact(n: number) {
  if (n >= 1_000_000) return `${+(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${Math.round(n / 1000)}k`;
  if (n >= 1000) return `${+(n / 1000).toFixed(1)}k`;
  return `${+n.toFixed(2)}`;
}

const SYMBOL: Record<string, string> = { USD: "$", EUR: "€", GBP: "£", PKR: "PKR ", INR: "₹", AED: "AED " };

export function money(value: string | number | null | undefined, currency = "USD") {
  if (value === null || value === undefined || value === "") return null;
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return null;
  return `${SYMBOL[currency] ?? `${currency} `}${compact(n)}`;
}

export function payRange(min: string | null, max: string | null, currency: string, period?: PayPeriod) {
  const lo = money(min, currency);
  const hi = money(max, currency);
  const suffix = period ? ` / ${periodLabel[period]}` : "";
  if (lo && hi) return `${lo} – ${hi.replace(SYMBOL[currency] ?? `${currency} `, "")}${suffix}`;
  if (lo) return `From ${lo}${suffix}`;
  if (hi) return `Up to ${hi}${suffix}`;
  return null;
}

const rtf = typeof Intl !== "undefined" ? new Intl.RelativeTimeFormat("en", { numeric: "auto" }) : null;

export function timeAgo(iso: string | null | undefined, now = Date.now()) {
  if (!iso || !rtf) return "";
  const diff = (new Date(iso).getTime() - now) / 1000;
  const abs = Math.abs(diff);
  if (abs < 45) return "just now";
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["minute", 60],
    ["hour", 3600],
    ["day", 86400],
    ["week", 604800],
    ["month", 2592000],
    ["year", 31536000],
  ];
  let unit: [Intl.RelativeTimeFormatUnit, number] = units[0]!;
  for (const u of units) if (abs >= u[1]) unit = u;
  return rtf.format(Math.round(diff / unit[1]), unit[0]);
}

export function shortDate(iso: string | null | undefined) {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString("en", { month: "short", day: "numeric", year: "numeric" });
}

export function monogram(name: string) {
  return name
    .replace(/[^A-Za-z0-9 ]/g, "")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join("");
}

/** Stable warm gradient per organisation, drawn from Dawnlight tokens. */
const TONES = ["from-ink to-ink-2", "from-dusk to-tide", "from-ember to-peach", "from-peach to-dusk", "from-tide to-ink", "from-success to-tide"];
export function orgTone(seed: string) {
  let h = 0;
  for (const c of seed) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return TONES[h % TONES.length]!;
}

/** "1 proposal", "3 proposals". */
export function plural(n: number, word: string, many = `${word}s`): string {
  return `${n} ${n === 1 ? word : many}`;
}
