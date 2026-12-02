/**
 * TypeScript shapes of the HealthLens AI REST API (snake_case, as returned by FastAPI).
 * Source of truth: backend/app/schemas/api.py, backend/app/services/analysis_view.py,
 * backend/app/schemas/domain.py and backend/app/education/engine.py.
 */

export type Urgency =
  | "lower_apparent_urgency"
  | "non_emergency_review"
  | "urgent_review"
  | "potential_emergency"
  | "unable_to_assess";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown> & { fields?: { field: string; message: string }[] };
    correlation_id?: string;
  };
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

// ---- config ----------------------------------------------------------------------------
export interface PublicConfig {
  app_name: string;
  demo_mode: boolean;
  auth_provider: "local" | "supabase";
  google_oauth_enabled: boolean;
  max_upload_bytes: number;
  max_pdf_pages: number;
  accepted_mime_types: string[];
  facility_search_configured: boolean;
  ai_provider: string;
  clinical_rules_mode: string;
  emergency_number: string;
  languages: string[];
}

// ---- auth ------------------------------------------------------------------------------
export interface UserOut {
  id: string;
  email: string | null;
  role: "user" | "admin" | "clinical_reviewer" | string;
}

export interface AuthResponse {
  user: UserOut | null;
  requires_email_verification: boolean;
  csrf_token: string | null;
}

export interface RegisterRequest {
  email: string;
  password: string;
  display_name?: string | null;
  accept_terms: boolean;
  accept_privacy: boolean;
  acknowledge_research_prototype: boolean;
  language: "en" | "hi";
}

// ---- profile ---------------------------------------------------------------------------
export type Sex = "female" | "male" | "intersex" | "prefer_not_to_say";
export type PregnancyStatus = "pregnant" | "not_pregnant" | "unknown" | "not_applicable";
export type ThemePreference = "system" | "light" | "dark";
export type FamilyRelationship = "parent" | "partner" | "child" | "sibling" | "grandparent" | "other";

export type ConsentType =
  | "terms_of_use"
  | "privacy_policy"
  | "medical_data_processing"
  | "ai_processing"
  | "location_use"
  | "research_prototype_acknowledgement";

export interface Profile {
  id: string;
  email: string | null;
  display_name: string | null;
  date_of_birth: string | null;
  sex: Sex | null;
  pregnancy_status: PregnancyStatus;
  known_conditions: string[];
  role: string;
  language: "en" | "hi";
  theme: ThemePreference;
  reduced_motion: boolean;
  consents: Partial<Record<ConsentType, boolean>>;
}

export type ProfileUpdate = Partial<{
  display_name: string | null;
  date_of_birth: string | null;
  sex: Sex | null;
  pregnancy_status: PregnancyStatus | null;
  known_conditions: string[];
  language: "en" | "hi";
  theme: ThemePreference;
  reduced_motion: boolean;
}>;

export interface FamilyMember {
  id: string;
  display_name: string;
  relationship: FamilyRelationship;
  date_of_birth: string | null;
  sex: Sex | null;
  pregnancy_status: PregnancyStatus;
  known_conditions: string[];
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export type FamilyMemberInput = Pick<FamilyMember, "display_name" | "relationship"> &
  Partial<Pick<FamilyMember, "date_of_birth" | "sex" | "pregnancy_status" | "known_conditions">>;

// ---- memberships and care -------------------------------------------------------------
export type MembershipTier = "free" | "premium" | "personal";

export interface Membership {
  tier: MembershipTier;
  preview: boolean;
}

export interface CareRequest {
  id: string;
  request_type: "consultation" | "personal_care" | string;
  provider_type: "physician" | "dietitian" | null;
  visit_mode: "video" | "in_person" | null;
  preferred_at: string | null;
  family_member_id: string | null;
  family_member_name: string | null;
  note: string | null;
  status: "requested" | "cancelled" | string;
  created_at: string;
}

export interface CarePlan {
  id: string;
  family_member_id: string | null;
  family_member_name: string | null;
  title: string;
  focus: string;
  daily_calorie_target: number | null;
  note: string | null;
  updated_at: string;
}

export interface WellnessLog {
  id: string;
  family_member_id: string | null;
  family_member_name: string | null;
  log_date: string;
  steps: number | null;
  sleep_minutes: number | null;
  water_ml: number | null;
  mood: number | null;
  note: string | null;
  updated_at: string;
}

// ---- jobs ------------------------------------------------------------------------------
export type JobStatus = "queued" | "processing" | "requires_clarification" | "completed" | "failed" | "cancelled";
export type StageStatus = "pending" | "running" | "done" | "failed" | "skipped" | string;
export type StageLabel =
  | "uploading"
  | "extracting"
  | "verifying_results"
  | "checking_safety"
  | "retrieving_evidence"
  | "generating_explanations"
  | "checking_citations"
  | "saving";

export interface JobStage {
  key: string;
  label: StageLabel | string;
  status: StageStatus;
  duration_ms: number | null;
  error_code: string | null;
}

export interface ClarificationItem {
  id: string;
  kind: "confirm_value" | "missing_context" | string;
  result_id: string | null;
  analyte_code: string | null;
  test_name: string | null;
  read_value: string | null;
  candidate_value: string | null;
  unit: string | null;
  page_number: number | null;
  reason: string;
  safety_relevant: boolean;
}

export interface Job {
  id: string;
  report_id: string;
  status: JobStatus;
  current_stage: string;
  stages: JobStage[];
  preliminary_urgency: Urgency | null;
  clarification_items: ClarificationItem[];
  error_code: string | null;
  error_message: string | null;
  orchestrator: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface ClarifyAction {
  result_id: string;
  action: "confirm" | "correct" | "exclude";
  value?: string;
}

// ---- reports ---------------------------------------------------------------------------
export type ReportStatus = "uploaded" | "processing" | "requires_clarification" | "analyzed" | "failed" | string;

export interface Report {
  id: string;
  display_name: string;
  mime_type: string;
  file_size_bytes: number;
  page_count: number | null;
  upload_source: "file" | "camera" | string;
  report_date: string | null;
  report_type: string | null;
  lab_name: string | null;
  extraction_method: string | null;
  status: ReportStatus;
  is_demo: boolean;
  created_at: string;
  family_member_id?: string | null;
  family_member_name?: string | null;
  urgency_level: Urgency | null;
  latest_job: Job | null;
}

export interface UploadResponse {
  report: Report;
  job: Job | null;
  duplicate: boolean;
}

export interface ReportResultRow {
  id: string;
  analyte_code: string | null;
  normalized_name: string | null;
  original_name: string;
  raw_value_text: string;
  unit_original: string | null;
  reference_range_text: string | null;
  interpretation: string;
  verification_status: VerificationStatus;
  is_calculated: boolean;
  page_number: number | null;
  lab_flag: string | null;
  category: string | null;
}

export interface ReportDetail {
  report: Report;
  results: ReportResultRow[];
  quality_flags: unknown[];
}

export type ReportSort = "created_desc" | "created_asc" | "report_date_desc";

export interface ReportListParams {
  page?: number;
  page_size?: number;
  q?: string;
  report_type?: string;
  status?: string;
  date_from?: string;
  date_to?: string;
  sort?: ReportSort;
  family_member_id?: string;
  subject_is_account_holder?: boolean;
}

// ---- safety ----------------------------------------------------------------------------
export interface SafetyReason {
  rule_id?: string;
  urgency?: Urgency;
  message: string;
  kind: "value_rule" | "symptom" | "context" | "report_age" | "coverage" | "verification" | string;
  value_display: string | null;
  analyte_code?: string | null;
  result_id?: string | null;
}

export interface SafetyAssessment {
  urgency: Urgency;
  state_number: 1 | 2 | 3 | 4 | 5 | number;
  headline: string;
  recommended_action: string;
  reasons: SafetyReason[];
  emergency_instructions: string[];
  offer_facility_search: boolean;
  facility_search_type: CareType | null;
  unverified_safety_values: ClarificationItem[];
  limitations: string[];
  missing_information: string[];
  symptom_check_recommended: boolean;
  ruleset_version: string;
  rules_review_status: string;
  language?: string;
}

// ---- analysis view ---------------------------------------------------------------------
export type VerificationStatus = "verified" | "user_confirmed" | "unverified" | "conflict" | "excluded" | string;
export type Comparison =
  | "above_range"
  | "below_range"
  | "within_range"
  | "no_reference"
  | "not_numeric"
  | "qualitative"
  | "unknown"
  | string;

export interface ViewResult {
  id: string | null;
  short_id?: string | null;
  analyte_code?: string | null;
  name: string;
  original_name: string;
  category: string | null;
  value: string;
  unit: string | null;
  reference_interval: string | null;
  comparison: Comparison;
  comparison_label: string;
  lab_flag: string | null;
  verification_status: VerificationStatus;
  is_calculated: boolean;
  calculation: Record<string, unknown> | null;
  page_number: number | null;
  explanation: string | null;
  evidence_keys: string[];
  notes: string[];
  issues: string[];
}

export interface ImportantFinding {
  type: "critical_value" | "abnormal_value" | "inconsistency" | string;
  title: string;
  explanation: string | null;
  evidence_keys: string[];
  evidence_status: "supported" | "insufficient" | "not_required" | string;
}

export interface Citation {
  key: string;
  title: string;
  section: string | null;
  organization: string;
  url: string | null;
  excerpt: string | null;
  review_status: "source_verified" | "clinician_approved" | string;
  evidence_category: string | null;
  last_reviewed: string | null;
}

export interface AnalysisView {
  view_version?: string;
  language?: string;
  report?: {
    id: string;
    display_name: string;
    report_type: string | null;
    report_date: string | null;
    lab_name: string | null;
    extraction_method: string | null;
    page_count: number | null;
  };
  generation: {
    mode: "llm" | "extractive" | string | null;
    provider?: string | null;
    model?: string | null;
    is_demo: boolean;
    translation_status: string | null;
    translation_unavailable?: boolean;
  };
  summary: { overall: string; plain_language: string };
  next_action: string;
  important_findings: ImportantFinding[];
  results: ViewResult[];
  relationships: { result_refs: string[]; explanation: string; evidence_keys: string[] }[];
  possible_significance: { statement: string; evidence_keys: string[] }[];
  follow_up: { text: string; evidence_keys: string[] }[];
  education_labels?: Record<string, string>;
  questions_for_clinician: string[];
  missing_information: string[];
  limitations: string[];
  citations: Citation[];
  verification: {
    statements_checked: number | null;
    statements_removed: number | null;
    requires_professional_review: boolean | null;
    [key: string]: number | boolean | null | undefined;
  };
}

export type EducationCategory =
  | "what_findings_mean"
  | "discuss"
  | "precautions"
  | "foods_to_consider"
  | "foods_to_limit"
  | "lifestyle"
  | "follow_up"
  | "warning_signs";

export interface EducationItem {
  text: string;
  title?: string;
  citations: { key: string; title: string; organization: string }[];
  kind?: string;
}

export interface EducationPlan {
  sections: Partial<Record<EducationCategory, EducationItem[]>>;
  show_diet_lifestyle: boolean;
  note: string | null;
}

export type AnalysisStatus = "preliminary" | "completed" | "failed_safe";

export interface Analysis {
  id: string;
  report_id: string;
  family_member_name?: string | null;
  version: number;
  status: AnalysisStatus;
  urgency_level: Urgency;
  safety: SafetyAssessment | Record<string, never>;
  view: AnalysisView | null;
  education: EducationPlan | null;
  generation_mode: "llm" | "extractive" | string | null;
  is_demo: boolean;
  requires_professional_review: boolean;
  versions: Record<string, string | null>;
  created_at: string;
  job: Job | null;
}

export interface ContextUpdateResponse {
  safety: SafetyAssessment;
  job_id: string | null;
}

// ---- trends ----------------------------------------------------------------------------
export interface TrendPoint {
  date: string;
  date_source?: "report" | "upload";
  value: number;
  original_value: string;
  original_unit: string | null;
  ref_low: number | null;
  ref_high: number | null;
  comparison: Comparison;
  report_id: string;
  report_name: string;
}

export interface TrendSeries {
  analyte_code: string;
  name: string;
  category: string | null;
  unit: string;
  specimen?: string | null;
  points: TrendPoint[];
  reference_intervals_vary: boolean;
}

export interface TrendsResponse {
  series: TrendSeries[];
  excluded_counts: Record<string, number>;
  note: string;
}

// ---- care ------------------------------------------------------------------------------
export type CareType = "emergency" | "urgent_care" | "routine";

export interface CareSearchRequest {
  care_type: CareType;
  latitude?: number;
  longitude?: number;
  query_text?: string;
  location_consent?: boolean;
}

export interface Facility {
  id: string;
  name: string;
  category: string;
  address: string | null;
  distance_km: number | null;
  travel_time_minutes: number | null;
  phone: string | null;
  opening_hours: string[] | null;
  open_now: boolean | null;
  operational_status: string | null;
  emergency_hint: boolean;
  emergency_department: "unverified" | string;
  rating: number | null;
  rating_count: number | null;
  maps_url: string | null;
  directions_url: string | null;
}

export interface CareSearchResponse {
  facilities: Facility[];
  limitations: string[];
  emergency_number: string;
}

// ---- admin -----------------------------------------------------------------------------
export interface AdminSource {
  id: string;
  name: string;
  organization: string;
  license: string | null;
  reuse_terms: string | null;
  authority_tier: number | null;
  evidence_category: string | null;
  enabled: boolean;
  blocked_reason: string | null;
  active_documents: number;
}

export interface AdminIngestionJob {
  id: string;
  source_id: string | null;
  trigger: string;
  mode: string;
  status: string;
  stats: Record<string, unknown> | null;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface AdminDocument {
  id: string;
  title: string;
  source_id: string;
  url: string | null;
  status: string;
  review_status: string;
  version: number | string | null;
  license: string | null;
  evidence_category: string | null;
  associated_tests: string[] | null;
  chunks: number;
  last_reviewed_date: string | null;
  ingested_at: string;
}

export interface AdminRuleVersion {
  version: number;
  ruleset_version: string;
  review_status: string;
  approved_by: string | null;
  population: string | null;
  definition: Record<string, unknown>;
  created_at: string;
}

export interface AdminRule {
  id: string;
  name: string;
  rule_type: string;
  analyte_code: string | null;
  active_version: number | null;
  versions: AdminRuleVersion[];
}

export interface AdminEvaluation {
  id: string;
  suite: string;
  configuration: Record<string, unknown> | null;
  metrics: Record<string, unknown> | null;
  notes: string | null;
  created_at: string;
}

export interface AdminSystemHealth {
  jobs_by_status: Record<string, number>;
  failures_last_24h: Record<string, number>;
  knowledge_documents: Record<string, number>;
  embeddings: Record<string, number>;
  total_reports: number;
  workflow_errors_last_24h: number;
  note: string;
}

export interface ReviewRequest {
  decision: "approved" | "rejected" | "needs_changes";
  review_type: "editorial" | "clinical";
  reviewer_label: string;
  notes?: string;
}
