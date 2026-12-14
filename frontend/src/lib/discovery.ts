import { api } from "@/lib/api";
import { qs } from "@/lib/market";
import type {
  ExternalJob,
  FeedbackAction,
  FitResponse,
  IngestionRun,
  IngestionSource,
  Insights,
  ModelVersion,
  ModelVersionDetail,
  Page,
  Recommendations,
} from "@/lib/types";

const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", body });

export const discoveryApi = {
  recommendations: (limit = 8) => api<Recommendations>(`/me/recommendations${qs({ limit })}`),
  jobFit: (id: string) => api<FitResponse>(`/jobs/${id}/fit`),
  externalFit: (id: string) => api<FitResponse>(`/external-jobs/${id}/fit`),
  feedback: (kind: "job" | "external_job", item_id: string, action: FeedbackAction) =>
    post<null>("/recommendations/feedback", { kind, item_id, action }),
  searchExternal: (params: Record<string, string | number | string[] | undefined>, signal?: AbortSignal) =>
    api<Page<ExternalJob>>(`/external-jobs${qs(params)}`, { signal }),
  externalJob: (id: string) => api<ExternalJob>(`/external-jobs/${id}`),
};

export const dataAdminApi = {
  sources: () => api<IngestionSource[]>("/admin/ingestion/sources"),
  approve: (id: string, note?: string) => post<IngestionSource>(`/admin/ingestion/sources/${id}/approve`, { terms_reviewed: true, note: note || null }),
  pause: (id: string, reason: string) => post<IngestionSource>(`/admin/ingestion/sources/${id}/pause`, { reason }),
  run: (id: string) => post<IngestionRun>(`/admin/ingestion/sources/${id}/run`),
  runs: (sourceId?: string) => api<IngestionRun[]>(`/admin/ingestion/runs${qs({ source_id: sourceId, limit: 40 })}`),
  run_detail: (id: string) => api<IngestionRun>(`/admin/ingestion/runs/${id}`),
  models: () => api<ModelVersion[]>("/admin/ml/models"),
  model: (id: string) => api<ModelVersionDetail>(`/admin/ml/models/${id}`),
  train: (source: "synthetic" | "platform") => post<ModelVersion>("/admin/ml/models/train", { source }),
  activate: (id: string) => post<ModelVersion>(`/admin/ml/models/${id}/activate`),
  insights: () => api<Insights>("/admin/insights"),
};
