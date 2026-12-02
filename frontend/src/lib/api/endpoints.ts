import { apiRequest, downloadFile } from "./client";
import type {
  AdminDocument,
  AdminEvaluation,
  AdminIngestionJob,
  AdminRule,
  AdminSource,
  AdminSystemHealth,
  Analysis,
  AuthResponse,
  CareSearchRequest,
  CareSearchResponse,
  CarePlan,
  CareRequest,
  ClarifyAction,
  ConsentType,
  ContextUpdateResponse,
  FamilyMember,
  FamilyMemberInput,
  Job,
  Membership,
  MembershipTier,
  Page,
  Profile,
  ProfileUpdate,
  PublicConfig,
  RegisterRequest,
  Report,
  ReportDetail,
  ReportListParams,
  ReviewRequest,
  TrendsResponse,
  WellnessLog,
} from "./types";

export const api = {
  // ---- config ----
  publicConfig: () => apiRequest<PublicConfig>("/config/public"),

  // ---- auth ----
  register: (body: RegisterRequest) => apiRequest<AuthResponse>("/auth/register", { method: "POST", json: body }),
  login: (email: string, password: string) =>
    apiRequest<AuthResponse>("/auth/login", { method: "POST", json: { email, password } }),
  logout: () => apiRequest<void>("/auth/logout", { method: "POST" }),
  me: (opts?: { redirectOnAuthFailure?: boolean }) =>
    apiRequest<AuthResponse>("/auth/me", { redirectOnAuthFailure: opts?.redirectOnAuthFailure ?? true }),
  forgotPassword: (email: string) =>
    apiRequest<{ status: string }>("/auth/forgot-password", { method: "POST", json: { email } }),
  resetPassword: (password: string, token?: string | null) =>
    apiRequest<{ status: string }>("/auth/reset-password", {
      method: "POST",
      json: token ? { token, password } : { password },
    }),
  verifyEmail: (token: string) => apiRequest<AuthResponse>("/auth/verify-email", { method: "POST", json: { token } }),
  resendVerification: (email: string) =>
    apiRequest<{ status: string }>("/auth/resend-verification", { method: "POST", json: { email } }),
  adoptSession: (access_token: string, refresh_token: string, expires_in: number) =>
    apiRequest<AuthResponse>("/auth/session", { method: "POST", json: { access_token, refresh_token, expires_in } }),
  googleOAuthUrl: () => apiRequest<{ url: string }>("/auth/oauth/google"),

  // ---- profile & privacy ----
  profile: (opts?: { redirectOnAuthFailure?: boolean }) =>
    apiRequest<Profile>("/profile", { redirectOnAuthFailure: opts?.redirectOnAuthFailure ?? true }),
  updateProfile: (body: ProfileUpdate, opts?: { redirectOnAuthFailure?: boolean }) =>
    apiRequest<Profile>("/profile", { method: "PATCH", json: body, redirectOnAuthFailure: opts?.redirectOnAuthFailure ?? true }),
  familyMembers: (includeArchived = false) =>
    apiRequest<FamilyMember[]>("/family-members", { query: { include_archived: includeArchived } }),
  createFamilyMember: (body: FamilyMemberInput) =>
    apiRequest<FamilyMember>("/family-members", { method: "POST", json: body }),
  updateFamilyMember: (id: string, body: FamilyMemberInput) =>
    apiRequest<FamilyMember>(`/family-members/${encodeURIComponent(id)}`, { method: "PATCH", json: body }),
  archiveFamilyMember: (id: string) =>
    apiRequest<FamilyMember>(`/family-members/${encodeURIComponent(id)}`, { method: "DELETE" }),
  restoreFamilyMember: (id: string) =>
    apiRequest<FamilyMember>(`/family-members/${encodeURIComponent(id)}/restore`, { method: "POST" }),
  consents: () => apiRequest<Partial<Record<ConsentType, boolean>>>("/consents"),
  setConsent: (consent_type: ConsentType, granted: boolean) =>
    apiRequest<Partial<Record<ConsentType, boolean>>>("/consents", { method: "POST", json: { consent_type, granted } }),
  deleteMedicalData: () =>
    apiRequest<{ deleted_reports: number }>("/medical-data", { method: "DELETE", json: { confirm: "DELETE" } }),
  deleteAccount: () => apiRequest<void>("/account", { method: "DELETE", json: { confirm: "DELETE" } }),

  // ---- reports ----
  reports: (params: ReportListParams) =>
    apiRequest<Page<Report>>("/reports", { query: params as Record<string, string | number | undefined> }),
  report: (id: string) => apiRequest<ReportDetail>(`/reports/${encodeURIComponent(id)}`),
  deleteReport: (id: string) => apiRequest<void>(`/reports/${encodeURIComponent(id)}`, { method: "DELETE" }),
  reanalyze: (id: string) => apiRequest<Job>(`/reports/${encodeURIComponent(id)}/analyze`, { method: "POST" }),
  analysis: (id: string) => apiRequest<Analysis>(`/reports/${encodeURIComponent(id)}/analysis`),
  originalFileLink: (id: string) =>
    apiRequest<{ url: string; expires_in: number }>(`/reports/${encodeURIComponent(id)}/file`),
  updateContext: (id: string, symptoms: string[]) =>
    apiRequest<ContextUpdateResponse>(`/reports/${encodeURIComponent(id)}/context`, {
      method: "POST",
      json: { symptoms, symptom_check_completed: true },
    }),
  downloadAnalysis: (id: string, format: "pdf" | "json") =>
    downloadFile(`/reports/${encodeURIComponent(id)}/analysis/download`, { format }, `healthlens-analysis.${format}`),

  // ---- jobs ----
  job: (id: string) => apiRequest<Job>(`/jobs/${encodeURIComponent(id)}`),
  retryJob: (id: string) => apiRequest<Job>(`/jobs/${encodeURIComponent(id)}/retry`, { method: "POST" }),
  cancelJob: (id: string) => apiRequest<Job>(`/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  clarifyJob: (id: string, items: ClarifyAction[], skip_remaining: boolean) =>
    apiRequest<Job>(`/jobs/${encodeURIComponent(id)}/clarify`, { method: "POST", json: { items, skip_remaining } }),

  // ---- trends & care ----
  trends: (analyte?: string, familyMemberId?: string | null) =>
    apiRequest<TrendsResponse>("/trends", { query: { analyte, family_member_id: familyMemberId } }),
  searchCare: (body: CareSearchRequest) =>
    apiRequest<CareSearchResponse>("/medical-care/search", { method: "POST", json: body }),

  // ---- membership and premium care preview ----
  membership: () => apiRequest<Membership>("/membership"),
  updateMembership: (tier: MembershipTier) => apiRequest<Membership>("/membership", { method: "PUT", json: { tier } }),
  careRequests: () => apiRequest<CareRequest[]>("/care/requests"),
  createCareRequest: (body: {
    request_type: "consultation" | "personal_care";
    provider_type?: "physician" | "dietitian";
    visit_mode?: "video" | "in_person";
    preferred_at?: string;
    family_member_id?: string | null;
    note?: string | null;
  }) => apiRequest<CareRequest>("/care/requests", { method: "POST", json: body }),
  cancelCareRequest: (id: string) =>
    apiRequest<CareRequest>(`/care/requests/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  carePlans: () => apiRequest<CarePlan[]>("/care/plans"),
  saveCarePlan: (body: {
    family_member_id?: string | null;
    title: string;
    focus: string;
    daily_calorie_target?: number | null;
    note?: string | null;
  }) => apiRequest<CarePlan>("/care/plans", { method: "PUT", json: body }),
  wellnessLogs: (familyMemberId?: string | null) =>
    apiRequest<WellnessLog[]>("/wellness/logs", { query: { family_member_id: familyMemberId } }),
  saveWellnessLog: (body: {
    family_member_id?: string | null;
    log_date: string;
    steps?: number | null;
    sleep_minutes?: number | null;
    water_ml?: number | null;
    mood?: number | null;
    note?: string | null;
  }) => apiRequest<WellnessLog>("/wellness/logs", { method: "PUT", json: body }),

  // ---- admin (aggregated, never patient data) ----
  admin: {
    sources: () => apiRequest<{ registry_version: string; sources: AdminSource[] }>("/admin/sources"),
    ingestionJobs: () => apiRequest<AdminIngestionJob[]>("/admin/ingestion-jobs"),
    triggerIngestion: (body: { source_id?: string | null; mode: "ingest" | "update_check" }) =>
      apiRequest<Record<string, unknown>>("/admin/ingestion", { method: "POST", json: body }),
    documents: (params?: { status?: string; source_id?: string }) =>
      apiRequest<AdminDocument[]>("/admin/documents", { query: params }),
    reviewDocument: (id: string, body: ReviewRequest) =>
      apiRequest<{ review_status: string; status: string }>(`/admin/documents/${encodeURIComponent(id)}/review`, {
        method: "POST",
        json: body,
      }),
    clinicalRules: () => apiRequest<AdminRule[]>("/admin/clinical-rules"),
    evaluations: () => apiRequest<AdminEvaluation[]>("/admin/evaluations"),
    systemHealth: () => apiRequest<AdminSystemHealth>("/admin/system-health"),
  },
};
