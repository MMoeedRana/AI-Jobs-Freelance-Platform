import { api, uploadWithProgress } from "@/lib/api";
import type {
  Application,
  ApplyResult,
  DocumentDetail,
  DocumentSummary,
  EntityValue,
  ExtractedEntity,
  ChatMessage,
  Conversation,
  Education,
  Experience,
  Job,
  JobInput,
  Member,
  Notification,
  Org,
  Overview,
  Page,
  Profile,
  Project,
  ProjectInput,
  Proposal,
  Report,
  ReviewItem,
  Skill,
  Stage,
} from "@/lib/types";

type Query = Record<string, string | number | boolean | string[] | null | undefined>;

export function qs(params: Query) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "" || v === false) continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, x));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", body });

export const marketApi = {
  // Profile
  profile: () => api<Profile>("/me/profile"),
  saveProfile: (body: unknown) => api<Profile>("/me/profile", { method: "PUT", body }),
  addExperience: (body: Omit<Experience, "id">) => post<Experience>("/me/experiences", body),
  updateExperience: (id: string, body: Omit<Experience, "id">) => api<Experience>(`/me/experiences/${id}`, { method: "PUT", body }),
  deleteExperience: (id: string) => api<null>(`/me/experiences/${id}`, { method: "DELETE" }),
  addEducation: (body: Omit<Education, "id">) => post<Education>("/me/educations", body),
  updateEducation: (id: string, body: Omit<Education, "id">) => api<Education>(`/me/educations/${id}`, { method: "PUT", body }),
  deleteEducation: (id: string) => api<null>(`/me/educations/${id}`, { method: "DELETE" }),
  talent: (userId: string) => api<Profile>(`/talent/${userId}`),
  skills: (q: string, signal?: AbortSignal) => api<Skill[]>(`/skills${qs({ q, limit: 8 })}`, { signal }),
  overview: () => api<Overview>("/me/overview"),

  // Jobs
  searchJobs: (params: Query, signal?: AbortSignal) => api<Page<Job>>(`/jobs${qs(params)}`, { signal }),
  job: (id: string) => api<Job>(`/jobs/${id}`),
  saveJob: (id: string) => api<null>(`/jobs/${id}/save`, { method: "PUT" }),
  unsaveJob: (id: string) => api<null>(`/jobs/${id}/save`, { method: "DELETE" }),
  savedJobs: () => api<Job[]>("/me/saved-jobs"),
  orgJobs: (orgId: string) => api<Job[]>(`/orgs/${orgId}/jobs`),
  createJob: (orgId: string, body: JobInput) => post<Job>(`/orgs/${orgId}/jobs`, body),
  updateJob: (id: string, body: Partial<JobInput>) => api<Job>(`/jobs/${id}`, { method: "PATCH", body }),
  publishJob: (id: string) => post<Job>(`/jobs/${id}/publish`),
  setJobStatus: (id: string, status: string, reason?: string) => post<Job>(`/jobs/${id}/status`, { status, reason }),

  // Applications
  apply: (jobId: string, body: { cover_letter: string | null; share_profile_consent: boolean; resume_document_id?: string | null }) =>
    post<Application>(`/jobs/${jobId}/applications`, body),
  myApplications: () => api<Application[]>("/me/applications"),
  application: (id: string) => api<Application>(`/applications/${id}`),
  withdraw: (id: string) => post<Application>(`/applications/${id}/withdraw`),
  jobApplications: (jobId: string, sort: "newest" | "match" = "newest") =>
    api<Application[]>(`/jobs/${jobId}/applications${qs({ sort })}`),
  moveStage: (id: string, stage: Stage, reason?: string) => post<Application>(`/applications/${id}/stage`, { stage, reason }),
  addNote: (id: string, body: string) => post<{ id: string; body: string; created_at: string; author_name: string | null }>(`/applications/${id}/notes`, { body }),

  // Projects
  searchProjects: (params: Query, signal?: AbortSignal) => api<Page<Project>>(`/projects${qs(params)}`, { signal }),
  project: (id: string) => api<Project>(`/projects/${id}`),
  orgProjects: (orgId: string) => api<Project[]>(`/orgs/${orgId}/projects`),
  createProject: (orgId: string, body: ProjectInput) => post<Project>(`/orgs/${orgId}/projects`, body),
  updateProject: (id: string, body: Partial<ProjectInput>) => api<Project>(`/projects/${id}`, { method: "PATCH", body }),
  publishProject: (id: string) => post<Project>(`/projects/${id}/publish`),
  setProjectStatus: (id: string, status: string, reason?: string) => post<Project>(`/projects/${id}/status`, { status, reason }),

  // Proposals
  propose: (projectId: string, body: { cover_letter: string; price: string; timeline_days: number; share_profile_consent: boolean }) =>
    post<Proposal>(`/projects/${projectId}/proposals`, body),
  myProposals: () => api<Proposal[]>("/me/proposals"),
  proposal: (id: string) => api<Proposal>(`/proposals/${id}`),
  withdrawProposal: (id: string) => post<Proposal>(`/proposals/${id}/withdraw`),
  projectProposals: (projectId: string, sort: "newest" | "match" | "price" = "newest") =>
    api<Proposal[]>(`/projects/${projectId}/proposals${qs({ sort })}`),
  decideProposal: (id: string, status: "shortlisted" | "accepted" | "declined", reason?: string) =>
    post<Proposal>(`/proposals/${id}/decision`, { status, reason }),

  // Workspace
  orgs: () => api<Org[]>("/orgs"),
  createOrg: (name: string, kind: string) => post<Org>("/orgs", { name, kind }),
  org: (id: string) => api<Org>(`/orgs/${id}`),
  updateOrg: (id: string, body: Partial<Org>) => api<Org>(`/orgs/${id}`, { method: "PATCH", body }),
  members: (id: string) => api<Member[]>(`/orgs/${id}/members`),
  addMember: (id: string, email: string, role: string) => post<Member>(`/orgs/${id}/members`, { email, role }),
  updateMember: (id: string, memberId: string, role: string) => api<Member>(`/orgs/${id}/members/${memberId}`, { method: "PATCH", body: { role } }),
  removeMember: (id: string, memberId: string) => api<null>(`/orgs/${id}/members/${memberId}`, { method: "DELETE" }),

  // Messaging & notifications
  conversations: () => api<Conversation[]>("/conversations"),
  conversation: (id: string) => api<Conversation>(`/conversations/${id}`),
  messages: (id: string, after?: string) => api<ChatMessage[]>(`/conversations/${id}/messages${qs({ after })}`),
  send: (id: string, body: string) => post<ChatMessage>(`/conversations/${id}/messages`, { body }),
  markConversationRead: (id: string) => post<null>(`/conversations/${id}/read`),
  notifications: () => api<Notification[]>("/notifications"),
  unreadCounts: () => api<{ notifications: number; messages: number }>("/notifications/unread-count"),
  markNotificationsRead: (ids?: string[]) => post<null>("/notifications/read", { ids: ids ?? null }),

  // Trust & safety
  report: (body: { target_type: string; target_id: string; reason: string; details?: string }) => post<Report>("/reports", body),
  adminReports: (status = "open") => api<Report[]>(`/admin/reports${qs({ status })}`),
  resolveReport: (id: string, body: { status: "actioned" | "dismissed"; resolution: string; unpublish: boolean }) =>
    post<Report>(`/admin/reports/${id}/resolve`, body),
  reviewQueue: () => api<ReviewItem[]>("/admin/review-queue"),
  review: (kind: "jobs" | "projects", id: string, decision: "approve" | "reject", note?: string) =>
    post<{ id: string; status: string }>(`/admin/${kind}/${id}/review`, { decision, note }),

  // Documents
  documents: () => api<DocumentSummary[]>("/documents"),
  document: (id: string) => api<DocumentDetail>(`/documents/${id}`),
  uploadDocument: (file: File, label: string | null, onProgress?: (f: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    form.append("processing_consent", "true");
    if (label) form.append("label", label);
    return uploadWithProgress<DocumentSummary>("/documents", form, onProgress);
  },
  updateDocument: (id: string, body: { label?: string; is_primary?: boolean }) =>
    api<DocumentSummary>(`/documents/${id}`, { method: "PATCH", body }),
  deleteDocument: (id: string) => api<null>(`/documents/${id}`, { method: "DELETE" }),
  reprocessDocument: (id: string) => post<DocumentSummary>(`/documents/${id}/reprocess`),
  reviewEntity: (docId: string, entityId: string, body: { status: "pending" | "accepted" | "rejected"; value?: EntityValue }) =>
    api<ExtractedEntity>(`/documents/${docId}/entities/${entityId}`, { method: "PATCH", body }),
  reviewAll: (docId: string, body: { status: "accepted" | "rejected" | "pending"; min_confidence?: number; entity_types?: string[] }) =>
    post<DocumentDetail>(`/documents/${docId}/entities/review`, body),
  applyDocument: (docId: string) => post<ApplyResult>(`/documents/${docId}/apply`),
  documentFileUrl: (id: string) => `/api/v1/documents/${id}/file`,
  applicationResumeUrl: (applicationId: string) => `/api/v1/applications/${applicationId}/resume`,
};
