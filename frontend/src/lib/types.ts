/** Marketplace contracts — mirror backend/app/schemas/marketplace.py. Money arrives as decimal strings. */

export type Workplace = "remote" | "hybrid" | "onsite";
export type PayPeriod = "hour" | "month" | "year";
export type EmploymentType = "full_time" | "part_time" | "contract" | "internship" | "temporary";
export type Seniority = "intern" | "junior" | "mid" | "senior" | "lead" | "executive";
export type JobStatus = "draft" | "pending_review" | "published" | "paused" | "closed" | "rejected";
export type Stage = "applied" | "in_review" | "shortlisted" | "interview" | "offer" | "hired" | "rejected" | "withdrawn";
export type ProjectStatus = "draft" | "pending_review" | "open" | "in_progress" | "completed" | "cancelled" | "rejected";
export type ProposalStatus = "submitted" | "shortlisted" | "accepted" | "declined" | "withdrawn";

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
  total: number | null;
}

export interface Skill {
  id: string;
  name: string;
  slug: string;
  category: string;
}
export interface ProfileSkill extends Skill {
  level: number;
}
export interface JobSkill extends Skill {
  required: boolean;
}

export interface OrgPublic {
  id: string;
  name: string;
  slug: string;
  kind: string;
  verification_status: string;
  website: string | null;
  industry: string | null;
  size: string | null;
  location: string | null;
}
export interface Org extends OrgPublic {
  description: string | null;
  role: string | null;
}
export interface Member {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  joined_at: string;
}

export interface QualityFlag {
  code: string;
  severity: "block" | "warn";
  message: string;
}

export interface SkillMatch {
  matched: string[];
  missing: string[];
  nice_matched: string[];
  score: number;
  explanation: string;
}

export interface Job {
  id: string;
  title: string;
  description: string;
  employment_type: EmploymentType;
  workplace: Workplace;
  location: string | null;
  seniority: Seniority;
  salary_min: string | null;
  salary_max: string | null;
  currency: string;
  pay_period: PayPeriod;
  status: JobStatus;
  is_demo: boolean;
  published_at: string | null;
  closes_at: string | null;
  created_at: string;
  organization: OrgPublic;
  skills: JobSkill[];
  saved: boolean;
  application_stage: Stage | null;
  application_id: string | null;
  match: SkillMatch | null;
  quality_flags: QualityFlag[] | null;
  moderation_note: string | null;
  applicant_count: number | null;
  stage_counts: Partial<Record<Stage, number>> | null;
  can_manage: boolean;
}

export interface JobInput {
  title: string;
  description: string;
  employment_type: EmploymentType;
  workplace: Workplace;
  location: string | null;
  seniority: Seniority;
  salary_min: string | null;
  salary_max: string | null;
  currency: string;
  pay_period: PayPeriod;
  closes_at: string | null;
  skills: string[];
  nice_to_have: string[];
}

export interface ApplicantSummary {
  user_id: string;
  full_name: string;
  headline: string | null;
  location: string | null;
  years_experience: number | null;
  skills: string[];
}

export interface StageEvent {
  id: string;
  from_stage: Stage | null;
  to_stage: Stage;
  reason: string | null;
  created_at: string;
  actor_name: string | null;
}
export interface Note {
  id: string;
  body: string;
  created_at: string;
  author_name: string | null;
}

export interface Application {
  id: string;
  stage: Stage;
  cover_letter: string | null;
  /** The CV version sent. id is null once the candidate has deleted the file. */
  resume: { id: string | null; label: string } | null;
  created_at: string;
  stage_changed_at: string;
  job: { id: string; title: string; status: JobStatus; organization: OrgPublic };
  applicant: ApplicantSummary | null;
  match: SkillMatch | null;
  conversation_id: string | null;
  events: StageEvent[];
  notes: Note[] | null;
  allowed_stages: Stage[];
}

export interface Project {
  id: string;
  title: string;
  description: string;
  budget_type: "fixed" | "hourly";
  budget_min: string | null;
  budget_max: string | null;
  currency: string;
  duration_weeks: number | null;
  status: ProjectStatus;
  is_demo: boolean;
  published_at: string | null;
  created_at: string;
  organization: OrgPublic;
  skills: Skill[];
  proposal_count: number;
  proposal_status: ProposalStatus | null;
  proposal_id: string | null;
  match: SkillMatch | null;
  quality_flags: QualityFlag[] | null;
  moderation_note: string | null;
  can_manage: boolean;
}

export interface ProjectInput {
  title: string;
  description: string;
  budget_type: "fixed" | "hourly";
  budget_min: string | null;
  budget_max: string | null;
  currency: string;
  duration_weeks: number | null;
  skills: string[];
}

export interface Proposal {
  id: string;
  status: ProposalStatus;
  status_reason: string | null;
  cover_letter: string;
  price: string;
  timeline_days: number;
  created_at: string;
  updated_at: string;
  project: { id: string; title: string; status: ProjectStatus; budget_type: string; currency: string; organization: OrgPublic };
  freelancer: ApplicantSummary | null;
  match: SkillMatch | null;
  conversation_id: string | null;
}

export interface Experience {
  id: string;
  title: string;
  company: string;
  location: string | null;
  start_date: string;
  end_date: string | null;
  description: string | null;
}
export interface Education {
  id: string;
  institution: string;
  degree: string;
  field: string | null;
  start_year: number | null;
  end_year: number | null;
}

export interface Profile {
  user_id: string;
  full_name: string;
  headline: string | null;
  summary: string | null;
  location: string | null;
  timezone: string | null;
  workplace_preferences: Workplace[];
  open_to_freelance: boolean;
  open_to_jobs: boolean;
  availability: "immediately" | "two_weeks" | "one_month" | "not_looking";
  years_experience: number | null;
  expected_pay_min: string | null;
  expected_pay_max: string | null;
  currency: string;
  pay_period: PayPeriod;
  visibility: "public" | "registered" | "employers" | "private";
  links: Record<string, string>;
  skills: ProfileSkill[];
  experiences: Experience[];
  educations: Education[];
  completeness: number;
  exists: boolean;
}

export interface Conversation {
  id: string;
  subject: string;
  context: "application" | "proposal";
  context_id: string;
  organization: OrgPublic;
  counterpart: string;
  last_message: string | null;
  last_message_at: string;
  unread: number;
}
export interface ChatMessage {
  id: string;
  body: string;
  created_at: string;
  sender_id: string | null;
  sender_name: string | null;
  mine: boolean;
}
export interface Notification {
  id: string;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  read_at: string | null;
  created_at: string;
}

export interface Report {
  id: string;
  target_type: string;
  target_id: string;
  reason: string;
  details: string | null;
  status: "open" | "actioned" | "dismissed";
  resolution: string | null;
  created_at: string;
  resolved_at: string | null;
  target_label: string | null;
}
export interface ReviewItem {
  kind: "job" | "project";
  id: string;
  title: string;
  organization: OrgPublic;
  quality_flags: QualityFlag[];
  created_at: string;
  description: string;
}

export interface Overview {
  applications: Partial<Record<Stage, number>>;
  proposals: Partial<Record<ProposalStatus, number>>;
  saved_jobs: number;
  unread_messages: number;
  unread_notifications: number;
  profile_completeness: number;
  open_jobs: number | null;
  open_projects: number | null;
  new_applicants: number | null;
  pending_proposals: number | null;
  open_reports: number | null;
  review_queue: number | null;
}

// ── Documents (Phase 3) ───────────────────────────────────────────────────────

export type DocumentStatus = "uploaded" | "processing" | "ready" | "quarantined" | "failed";
export type EntityType =
  | "name"
  | "email"
  | "phone"
  | "location"
  | "link"
  | "headline"
  | "summary"
  | "skill"
  | "experience"
  | "education"
  | "years_experience";
export type EntityStatus = "pending" | "accepted" | "edited" | "rejected" | "applied";

export interface PageInfo {
  page: number;
  method: "text" | "ocr" | "docx";
  chars: number;
  ocr_confidence: number | null;
  quality: { width?: number; height?: number; sharpness?: number; contrast?: number; skew_degrees?: number };
  flags: string[];
}

export interface EntityCounts {
  total: number;
  pending: number;
  accepted: number;
  rejected: number;
  applied: number;
}

export interface DocumentSummary {
  id: string;
  label: string;
  is_primary: boolean;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: DocumentStatus;
  scan_status: "pending" | "clean" | "infected";
  error_code: string | null;
  error_message: string | null;
  page_count: number | null;
  pages: PageInfo[];
  counts: EntityCounts;
  created_at: string;
  processed_at: string | null;
}

export interface ParsedSection {
  id: string;
  kind: string;
  heading: string | null;
  content: string;
  page: number | null;
}

/** Values by type: name{name} email{email} phone{phone} location{location} link{kind,url} headline{headline}
 * summary{summary} skill{name,skill_id,mentions} experience{title,company,location,start,end,current,description}
 * education{institution,degree,field,start_year,end_year} years_experience{years,basis} */
export type EntityValue = Record<string, string | number | boolean | null>;

export interface ExtractedEntity {
  id: string;
  entity_type: EntityType;
  value: EntityValue;
  corrected_value: EntityValue | null;
  evidence: string | null;
  confidence: number;
  page: number | null;
  status: EntityStatus;
  section_id: string | null;
}

export interface ProcessingRun {
  id: string;
  status: "queued" | "running" | "succeeded" | "failed";
  attempt: number;
  error_code: string | null;
  started_at: string | null;
  finished_at: string | null;
  metrics: Record<string, unknown>;
}

export interface DocumentDetail extends DocumentSummary {
  scan_engine: string | null;
  scan_findings: string[];
  parser_version: string | null;
  sections: ParsedSection[];
  entities: ExtractedEntity[];
  runs: ProcessingRun[];
}

export interface ApplyResult {
  applied: Partial<Record<EntityType, number>>;
  skipped: { id: string; type: EntityType; reason: string }[];
}
