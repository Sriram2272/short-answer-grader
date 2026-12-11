// Hand-written from docs/openapi.json (components.schemas). Keep in sync with the backend.

export type Role = 'admin' | 'teacher' | 'student';
export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed';
export type PointStatus = 'covered' | 'partial' | 'missing';

export interface ErrorBody {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string | null;
}

export interface ErrorResponse {
  error: ErrorBody;
}

export interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
  type?: string;
}

export interface TokenResponse {
  access_token: string;
  token_type?: 'bearer';
  expires_in: number;
}

export interface UserOut {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at?: string | null;
}

export interface AdminCreateUser {
  email: string;
  password: string;
  full_name?: string;
  role: Role;
}

export interface AdminUserUpdate {
  full_name?: string;
  role?: Role;
  is_active?: boolean;
}

export interface ActivityItem {
  kind: 'user' | 'submission';
  at: string;
  text: string;
  needs_review: boolean;
}

export interface AdminStatsOut {
  users_total: number;
  users_active: number;
  users_by_role: Record<Role, number>;
  questions: number;
  submissions: number;
  needs_review: number;
  overridden: number;
  injection_flagged: number;
  documents: number;
  batch_jobs: Partial<Record<JobStatus, number>>;
  mean_score: number | null;
  submissions_per_day: { date: string; count: number }[];
  recent_activity: ActivityItem[];
}

export interface HealthOut {
  status: 'ok' | 'degraded';
  version: string;
  database: boolean;
  cache: string;
  embedder: string;
  llm_provider: string;
  classical_model: boolean;
  fusion: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name?: string;
  role?: 'teacher' | 'student';
}

export interface RubricPointIn {
  text: string;
  marks: number;
  keywords?: string[];
}

export interface RubricPointOut {
  id: number;
  position: number;
  text: string;
  marks: number;
  keywords: string[];
}

export interface QuestionCreate {
  subject_id?: number | null;
  title: string;
  prompt: string;
  reference_answer: string;
  max_marks?: number;
  rubric?: RubricPointIn[];
  use_course_material?: boolean;
  is_published?: boolean;
}

export type QuestionUpdate = Partial<{ [K in keyof QuestionCreate]: QuestionCreate[K] | null }>;

export interface QuestionOut {
  id: number;
  owner_id: number;
  subject_id?: number | null;
  subject?: SubjectRef | null;
  paper_id?: number | null;
  title: string;
  prompt: string;
  reference_answer: string;
  max_marks: number;
  use_course_material: boolean;
  is_published: boolean;
  rubric: RubricPointOut[];
  created_at: string;
}

export interface QuestionStudentView {
  id: number;
  subject_id?: number | null;
  subject?: SubjectRef | null;
  title: string;
  prompt: string;
  max_marks: number;
}

export interface PointBreakdown {
  point_id: string;
  text: string;
  marks: number;
  awarded: number;
  status: PointStatus;
  match: number;
  missing_keywords: string[];
  feedback: string;
  llm_awarded?: number | null;
  llm_justification?: string | null;
}

/** Component scores keyed by name (classical, semantic, rubric, llm), each a 0-1 fraction or null. */
export type Components = Record<string, number | null>;

export interface AdHocGradeRequest {
  question: string;
  reference_answer: string;
  answer: string;
  max_marks?: number;
  rubric?: RubricPointIn[];
}

export interface GradeOut {
  score: number;
  max_marks: number;
  confidence: number;
  needs_review: boolean;
  review_reasons: string[];
  components: Components;
  breakdown: PointBreakdown[];
  feedback: string[];
  injection_flagged: boolean;
  fusion: string;
  llm_model?: string | null;
}

export interface SubmissionCreate {
  answer: string;
}

export interface StudentSubmissionOut {
  id: number;
  question_id: number;
  answer: string;
  score?: number | null;
  max_marks: number;
  feedback: string[];
  breakdown: PointBreakdown[];
  under_review: boolean;
  created_at: string;
}

export interface SubmissionOut {
  id: number;
  question_id: number;
  student_id: number | null;
  student_ref: string | null;
  batch_job_id: number | null;
  answer: string;
  auto_score: number | null;
  final_score: number | null;
  max_marks: number;
  confidence: number | null;
  needs_review: boolean;
  review_reasons: string[];
  components: Components;
  breakdown: PointBreakdown[];
  feedback: string[];
  injection_flagged: boolean;
  fusion: string | null;
  llm_model: string | null;
  override_reason: string | null;
  created_at: string;
  graded_at: string | null;
  reviewed_at: string | null;
}

export interface OverrideRequest {
  final_score: number;
  reason: string;
}

export interface BatchJobOut {
  id: number;
  question_id: number;
  filename: string;
  status: JobStatus;
  total: number;
  processed: number;
  failed: number;
  flagged: number;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface Histogram {
  /** Bin edges (len = counts.length + 1), as score fractions 0..1. */
  bins: number[];
  counts: number[];
}

export interface AnalyticsOut {
  submissions: number;
  graded: number;
  mean_score_fraction: number | null;
  review_rate: number | null;
  override_rate: number | null;
  mean_override_delta: number | null;
  injection_flags: number;
  score_histogram: Histogram;
  per_point_coverage: Record<string, number>;
}

export interface DocumentOut {
  id: number;
  filename: string;
  n_chunks: number;
  embedder: string;
  created_at: string;
}

export interface RetrievedPassage {
  document: string;
  text: string;
  score: number;
}

export interface DraftRequest {
  question: string;
  total_marks?: number;
  top_k?: number;
}

export interface DraftOut {
  model_answer: string;
  rubric: RubricPointIn[];
  sources: RetrievedPassage[];
  model: string;
}

export interface SubmissionFilters {
  question_id?: number;
  needs_review?: boolean;
  batch_job_id?: number;
  limit?: number;
  offset?: number;
}

export interface SubjectRef {
  id: number;
  code: string;
  name: string;
}

export interface SubjectOut extends SubjectRef {
  questions: number;
  papers: number;
}

export interface PaperSummary {
  id: number;
  title: string;
  instructions: string;
  subject: SubjectRef | null;
  is_published: boolean;
  question_count: number;
  total_marks: number;
  created_at: string;
}

export interface PaperOut extends PaperSummary {
  questions: QuestionOut[];
}

export interface PaperStudentOut extends PaperSummary {
  questions: QuestionStudentView[];
}

export interface PaperResultItem {
  question_id: number;
  number: number;
  prompt: string;
  max_marks: number;
  score: number | null;
  under_review: boolean;
  answered: boolean;
  feedback: string[];
}

export interface PaperResultOut {
  paper_id: number;
  title: string;
  total: number;
  out_of: number;
  percentage: number;
  pending_review: number;
  submitted: boolean;
  items: PaperResultItem[];
}

export interface StudentResultRow {
  student: string;
  scores: (number | null)[];
  total: number;
  out_of: number;
  percentage: number;
  answered: number;
  pending_review: number;
}

export interface PaperResultsOut {
  paper_id: number;
  title: string;
  question_marks: number[];
  out_of: number;
  students: StudentResultRow[];
  average: number | null;
  highest: number | null;
  lowest: number | null;
}
