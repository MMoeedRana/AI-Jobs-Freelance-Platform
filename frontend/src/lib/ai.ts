/** Phase 4 AI surface: help centre, career assistant, application copilot, shortlist assistant,
 * run traces and approvals. Types mirror backend/app/schemas/agents.py and each workflow's
 * `public()` output. */

import { api } from "@/lib/api";
import type { Stage } from "@/lib/types";

export type Source = "help" | "guides" | "mine";
export type Tone = "professional" | "warm" | "concise";
export type RunStatus = "running" | "awaiting_approval" | "completed" | "failed" | "cancelled";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired" | "executed" | "failed";

export interface Turn {
  role: "user" | "assistant";
  content: string;
}

export interface Passage {
  id: string;
  chunk_id: string;
  source_type: "help" | "policy" | "career_guide" | "resume";
  title: string;
  section: string;
  link: string | null;
  content?: string;
  flagged: boolean;
}

export interface AdvisorOutput {
  answer: string | null;
  mode: "llm" | "extractive" | null;
  insufficient_evidence: boolean;
  needs_human: boolean;
  citations: Passage[];
  sources: Passage[];
}

export interface Fact {
  id: string;
  kind: string;
  text: string;
  source: string;
  skill_slug: string | null;
}

export interface Claim {
  sentence: string;
  fact_ids: string[];
}

export interface DraftCheck {
  unsupported_claims: string[];
  unknown_fact_ids: string[];
  unverified_skills: string[];
  unverified_numbers: string[];
  uncovered_requirements: string[];
}

export interface CopilotOutput {
  job: { id: string; title: string; organization: string; required: string[]; nice: string[] } | null;
  fit: { band: string; band_label: string; matched: string[]; missing: string[]; fallback: boolean } | null;
  facts: Fact[];
  draft: string | null;
  draft_source: "llm" | "template" | null;
  claims: Claim[];
  check: DraftCheck;
  outcome: "submitted" | "rejected" | "failed" | null;
  outcome_message: string | null;
  application_id: string | null;
}

export interface Evidence {
  id: string;
  kind: string;
  text: string;
  source: string;
  skill_slug: string | null;
}

export interface Review {
  application_id: string;
  name: string;
  stage: Stage;
  allowed_stages: Stage[];
  resume_label: string | null;
  evidence: Evidence[];
  matched_required: string[];
  missing_required: string[];
  matched_nice: string[];
  summary: string | null;
  summary_source: "llm" | "rules" | null;
  removed_citations: number;
  signals: string[];
}

export interface ShortlistOutput {
  job: { id: string; title: string; required: string[]; nice: string[] } | null;
  reviews: Review[];
  last_action: { status: "executed" | "rejected" | "failed"; application_id?: string; stage?: string; message?: string; approval_id?: string } | null;
}

export interface Step {
  seq: number;
  node: string;
  status: string;
  started_at: string;
  duration_ms: number;
  summary: Record<string, unknown>;
  error: string | null;
}

export interface ToolCall {
  step_seq: number | null;
  tool: string;
  kind: "read" | "write";
  status: "ok" | "denied" | "invalid" | "error" | "timeout";
  args: Record<string, unknown>;
  result: Record<string, unknown>;
  error: string | null;
  duration_ms: number;
  created_at: string;
}

export interface Approval {
  id: string;
  action: string;
  summary: string;
  status: ApprovalStatus;
  payload: Record<string, unknown> | null;
  payload_sha256: string;
  expires_at: string;
  decided_at: string | null;
  result: Record<string, unknown>;
  error: string | null;
  created_at: string;
}

export interface ModelCall {
  purpose: string;
  operation: string;
  provider: string;
  model: string;
  status: string;
  latency_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  prompt: string | null;
  error: string | null;
  created_at: string;
}

export interface RunBrief {
  id: string;
  workflow: "career_assistant" | "application_copilot" | "shortlist_assistant";
  workflow_label: string;
  status: RunStatus;
  mode: "llm" | "fallback" | "mixed" | null;
  subject_type: string | null;
  subject_id: string | null;
  title: string | null;
  steps_used: number;
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  duration_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface Run<O = unknown> extends RunBrief {
  nodes: string[];
  prompts: string[];
  output: O | null;
  steps: Step[];
  tool_calls: ToolCall[];
  approvals: Approval[];
  llm: ModelCall[];
}

export interface Usage {
  runs: number;
  run_limit: number;
  tokens: number;
  token_limit: number;
  resets_at: string;
}

export interface ArticleBrief {
  slug: string;
  title: string;
  summary: string;
  source_type: "help" | "policy" | "career_guide";
  source_label: string;
}

export interface Article extends ArticleBrief {
  sections: { heading: string; anchor: string; text: string }[];
  related: ArticleBrief[];
}

export interface AIOverview {
  runs_by_workflow: { workflow: string; label: string; status: RunStatus; mode: string | null; runs: number; avg_ms: number; avg_steps: number }[];
  llm_by_provider: { provider: string; model: string; operation: string; status: string; calls: number; avg_ms: number; input_tokens: number; output_tokens: number }[];
  approvals: Record<string, Partial<Record<ApprovalStatus, number>>>;
  tools: { tool: string; kind: string; status: string; calls: number; avg_ms: number }[];
  knowledge: { by_source: { source_type: string; label: string; documents: number; chunks: number; embedded: number }[] };
  providers: { name: string; priority: number; model: string; configured: boolean; circuit_open: boolean }[];
  evals: { passed: boolean; suites: Record<string, Record<string, number | boolean>> } | null;
}

export interface DecisionBody {
  decision: "approve" | "reject";
  payload_sha256: string;
  cover_letter?: string;
  resume_document_id?: string | null;
  clear_resume?: boolean;
  share_profile_consent?: boolean;
}

const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", body });

export const aiApi = {
  articles: () => api<ArticleBrief[]>("/help/articles"),
  article: (slug: string) => api<Article>(`/help/articles/${slug}`),
  ask: (body: { question: string; history: Turn[]; sources: Source[] }) => post<Run<AdvisorOutput>>("/ai/assistant", body),
  draftApplication: (body: { job_id: string; resume_document_id?: string | null; tone: Tone; highlights?: string | null }) =>
    post<Run<CopilotOutput>>("/ai/copilot/applications", body),
  shortlist: (jobId: string) => post<Run<ShortlistOutput>>("/ai/shortlist", { job_id: jobId }),
  proposeMove: (runId: string, body: { application_id: string; stage: Stage; reason?: string | null }) =>
    post<Approval>(`/ai/runs/${runId}/proposals`, body),
  decide: <O>(runId: string, approvalId: string, body: DecisionBody) => post<Run<O>>(`/ai/runs/${runId}/approvals/${approvalId}`, body),
  runs: (workflow?: string) => api<RunBrief[]>(`/ai/runs${workflow ? `?workflow=${workflow}` : ""}`),
  run: <O = unknown>(id: string) => api<Run<O>>(`/ai/runs/${id}`),
  usage: () => api<Usage>("/ai/usage"),
  setAssistant: (documentId: string, enabled: boolean) => api<null>(`/documents/${documentId}/assistant`, { method: "PUT", body: { enabled } }),
  overview: () => api<AIOverview>("/admin/ai/overview"),
  adminRuns: (workflow?: string) => api<RunBrief[]>(`/admin/ai/runs${workflow ? `?workflow=${workflow}` : ""}`),
  syncKnowledge: () => post<{ created: number; updated: number; unchanged: number; removed: number; chunks: number; embedded: number; prompts: number }>("/admin/ai/knowledge/sync"),
};

export const SOURCE_LABEL: Record<Passage["source_type"], string> = {
  help: "Help centre",
  policy: "Policy",
  career_guide: "Career guide",
  resume: "Your CV",
};

export const STATUS_LABEL: Record<RunStatus, string> = {
  running: "Running",
  awaiting_approval: "Waiting for you",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const NODE_LABEL: Record<string, string> = {
  guard: "Check the question",
  plan: "Plan searches",
  retrieve: "Search sources",
  answer: "Write the answer",
  verify: "Check citations",
  load_job: "Read the job",
  load_facts: "Gather your facts",
  fit: "Compare skills",
  draft: "Draft the letter",
  propose: "Ask for approval",
  execute: "Carry out your decision",
  applicants: "List applicants",
  evidence: "Collect evidence",
  summarise: "Summarise",
};

/** Node label, with the few that read differently per workflow. */
export function nodeLabel(node: string, workflow?: RunBrief["workflow"]) {
  if (node === "verify" && workflow === "application_copilot") return "Check claims against your facts";
  if (node === "verify" && workflow === "shortlist_assistant") return "Check summary citations";
  return NODE_LABEL[node] ?? node;
}
