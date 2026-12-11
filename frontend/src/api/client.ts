import type {
  AdHocGradeRequest,
  AdminCreateUser,
  AdminStatsOut,
  AdminUserUpdate,
  HealthOut,
  PaperOut,
  PaperResultOut,
  PaperResultsOut,
  PaperStudentOut,
  PaperSummary,
  SubjectOut,
  Role,
  AnalyticsOut,
  BatchJobOut,
  DocumentOut,
  DraftOut,
  DraftRequest,
  ErrorBody,
  GradeOut,
  OverrideRequest,
  QuestionCreate,
  QuestionOut,
  QuestionStudentView,
  QuestionUpdate,
  RegisterRequest,
  StudentSubmissionOut,
  SubmissionFilters,
  SubmissionOut,
  TokenResponse,
  UserOut,
  ValidationIssue,
} from './types';

const DEFAULT_API_URL = 'http://localhost:8000';
export const API_URL = (import.meta.env.VITE_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');
const BASE = `${API_URL}/api/v1`;
const TOKEN_KEY = 'sag.token';

/** An API failure, carrying the backend's error envelope. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | null;

  constructor(status: number, body: ErrorBody) {
    super(body.message);
    this.name = 'ApiError';
    this.status = status;
    this.code = body.code;
    this.details = body.details ?? {};
    this.requestId = body.request_id ?? null;
  }

  /** Field-level validation problems from a 422 (`details.errors`), if any. */
  get validationIssues(): ValidationIssue[] {
    const errors = this.details.errors;
    return Array.isArray(errors) ? (errors as ValidationIssue[]) : [];
  }
}

/** Turn anything thrown into a message suitable for the UI. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    const issues = err.validationIssues;
    if (issues.length > 0) {
      const lines = issues.map((i) => {
        const field = i.loc.filter((p) => p !== 'body').join('.');
        return field ? `${field}: ${i.msg}` : i.msg;
      });
      return `${err.message}: ${lines.join('; ')}`;
    }
    return err.message;
  }
  if (err instanceof Error) return err.message;
  return 'Something went wrong';
}

// ------------------------------------------------------------------ token storage

export const tokenStore = {
  get(): string | null {
    try {
      const raw = localStorage.getItem(TOKEN_KEY);
      if (!raw) return null;
      const { token, expiresAt } = JSON.parse(raw) as { token: string; expiresAt: number };
      if (Date.now() >= expiresAt) {
        localStorage.removeItem(TOKEN_KEY);
        return null;
      }
      return token;
    } catch {
      return null;
    }
  },
  set(token: string, expiresInSeconds: number): void {
    localStorage.setItem(
      TOKEN_KEY,
      JSON.stringify({ token, expiresAt: Date.now() + expiresInSeconds * 1000 }),
    );
  },
  clear(): void {
    localStorage.removeItem(TOKEN_KEY);
  },
};

let unauthorizedHandler: (() => void) | null = null;

/** Register the callback run when an authenticated request gets a 401. */
export function onUnauthorized(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

// ------------------------------------------------------------------ core request

type Query = Record<string, string | number | boolean | undefined | null>;

interface RequestOptions {
  method?: string;
  query?: Query;
  json?: unknown;
  form?: URLSearchParams | FormData;
  /** Send the bearer token (default true). */
  auth?: boolean;
  /** Extra request headers. */
  headers?: Record<string, string>;
}

function buildUrl(path: string, query?: Query): string {
  const url = `${BASE}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null) params.set(k, String(v));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

async function parseError(res: Response): Promise<ApiError> {
  let body: ErrorBody = { code: 'http_error', message: `Request failed (${res.status})` };
  try {
    const data: unknown = await res.json();
    if (data && typeof data === 'object' && 'error' in data) {
      const e = (data as { error: Partial<ErrorBody> }).error;
      if (e && typeof e.message === 'string') {
        body = {
          code: e.code ?? body.code,
          message: e.message,
          details: e.details ?? {},
          request_id: e.request_id ?? null,
        };
      }
    }
  } catch {
    // Not JSON: keep the generic message.
  }
  return new ApiError(res.status, body);
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', query, json, form, auth = true } = opts;
  const headers: Record<string, string> = { Accept: 'application/json', ...opts.headers };
  let body: BodyInit | undefined;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form instanceof URLSearchParams) {
    headers['Content-Type'] = 'application/x-www-form-urlencoded';
    body = form;
  } else if (form) {
    body = form; // multipart: the browser sets the boundary
  }
  const token = auth ? tokenStore.get() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(buildUrl(path, query), { method, headers, body });
  } catch {
    throw new ApiError(0, {
      code: 'network_error',
      message: `Cannot reach the server at ${API_URL}. Is the backend running?`,
    });
  }

  if (!res.ok) {
    const err = await parseError(res);
    if (res.status === 401 && auth) {
      tokenStore.clear();
      unauthorizedHandler?.();
    }
    throw err;
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function fileForm(file: File): FormData {
  const fd = new FormData();
  fd.append('file', file);
  return fd;
}

/** Human checks sent with login and registration. */
export interface SecurityCheck {
  turnstileToken?: string;
  captchaId?: string;
  captchaAnswer?: string;
}

function securityHeaders(check: SecurityCheck = {}): Record<string, string> {
  const h: Record<string, string> = {};
  if (check.turnstileToken) h['X-Turnstile-Token'] = check.turnstileToken;
  if (check.captchaId) h['X-Captcha-Id'] = check.captchaId;
  if (check.captchaAnswer) h['X-Captcha-Answer'] = check.captchaAnswer;
  return h;
}

// ------------------------------------------------------------------ endpoints

export const api = {
  login(email: string, password: string, check?: SecurityCheck): Promise<TokenResponse> {
    const form = new URLSearchParams({ username: email, password });
    return request('/auth/token', { method: 'POST', form, auth: false, headers: securityHeaders(check) });
  },
  register(body: RegisterRequest, check?: SecurityCheck): Promise<UserOut> {
    return request('/auth/register', {
      method: 'POST',
      json: body,
      auth: false,
      headers: securityHeaders(check),
    });
  },
  captcha(): Promise<{ enabled: boolean; captcha_id: string; image: string }> {
    return request('/auth/captcha', { auth: false });
  },
  me(): Promise<UserOut> {
    return request('/auth/me');
  },

  // Questions: the same endpoint returns QuestionOut for teachers and QuestionStudentView for students.
  listQuestions(): Promise<QuestionOut[]> {
    return request('/questions', { query: { limit: 200 } });
  },
  listPublishedQuestions(): Promise<QuestionStudentView[]> {
    return request('/questions', { query: { limit: 200 } });
  },
  getQuestion(id: number): Promise<QuestionOut> {
    return request(`/questions/${id}`);
  },
  getStudentQuestion(id: number): Promise<QuestionStudentView> {
    return request(`/questions/${id}`);
  },
  createQuestion(body: QuestionCreate): Promise<QuestionOut> {
    return request('/questions', { method: 'POST', json: body });
  },
  updateQuestion(id: number, body: QuestionUpdate): Promise<QuestionOut> {
    return request(`/questions/${id}`, { method: 'PATCH', json: body });
  },
  deleteQuestion(id: number): Promise<void> {
    return request(`/questions/${id}`, { method: 'DELETE' });
  },

  grade(body: AdHocGradeRequest): Promise<GradeOut> {
    return request('/grade', { method: 'POST', json: body });
  },

  submitAnswer(questionId: number, answer: string): Promise<StudentSubmissionOut> {
    return request(`/questions/${questionId}/submissions`, { method: 'POST', json: { answer } });
  },
  mySubmissions(): Promise<StudentSubmissionOut[]> {
    return request('/submissions/mine', { query: { limit: 200 } });
  },
  listSubmissions(filters: SubmissionFilters = {}): Promise<SubmissionOut[]> {
    return request('/submissions', { query: { limit: 200, ...filters } });
  },
  overrideSubmission(id: number, body: OverrideRequest): Promise<SubmissionOut> {
    return request(`/submissions/${id}/override`, { method: 'POST', json: body });
  },
  acceptSubmission(id: number): Promise<SubmissionOut> {
    return request(`/submissions/${id}/accept`, { method: 'POST' });
  },

  uploadBatch(questionId: number, file: File): Promise<BatchJobOut> {
    return request(`/questions/${questionId}/batch`, { method: 'POST', form: fileForm(file) });
  },
  getBatchJob(id: number): Promise<BatchJobOut> {
    return request(`/batch-jobs/${id}`);
  },

  analytics(questionId?: number): Promise<AnalyticsOut> {
    return request('/analytics', { query: { question_id: questionId } });
  },

  listMaterials(): Promise<DocumentOut[]> {
    return request('/materials');
  },
  uploadMaterial(file: File): Promise<DocumentOut> {
    return request('/materials', { method: 'POST', form: fileForm(file) });
  },
  deleteMaterial(id: number): Promise<void> {
    return request(`/materials/${id}`, { method: 'DELETE' });
  },
  draft(body: DraftRequest): Promise<DraftOut> {
    return request('/materials/draft', { method: 'POST', json: body });
  },

  // Subjects and question papers
  listSubjects(): Promise<SubjectOut[]> {
    return request('/subjects');
  },
  createSubject(code: string, name: string): Promise<SubjectOut> {
    return request('/subjects', { method: 'POST', json: { code, name } });
  },
  listPapers(subjectId?: number): Promise<PaperSummary[]> {
    return request('/papers', { query: { subject_id: subjectId } });
  },
  getPaper(id: number): Promise<PaperOut> {
    return request(`/papers/${id}`);
  },
  getStudentPaper(id: number): Promise<PaperStudentOut> {
    return request(`/papers/${id}`);
  },
  uploadPaper(file: File, subjectId?: number, title?: string): Promise<PaperOut> {
    const form = fileForm(file);
    if (subjectId) form.append('subject_id', String(subjectId));
    if (title) form.append('title', title);
    return request('/papers/upload', { method: 'POST', form });
  },
  updatePaper(id: number, body: { is_published?: boolean; subject_id?: number | null }): Promise<PaperOut> {
    return request(`/papers/${id}`, { method: 'PATCH', json: body });
  },
  deletePaper(id: number): Promise<void> {
    return request(`/papers/${id}`, { method: 'DELETE' });
  },
  submitPaper(id: number, answers: { question_id: number; answer: string }[]): Promise<PaperResultOut> {
    return request(`/papers/${id}/submissions`, { method: 'POST', json: { answers } });
  },
  myPaperResult(id: number): Promise<PaperResultOut> {
    return request(`/papers/${id}/my-result`);
  },
  paperResults(id: number): Promise<PaperResultsOut> {
    return request(`/papers/${id}/results`);
  },
  acceptPaper(id: number): Promise<{ accepted: number }> {
    return request(`/papers/${id}/accept`, { method: 'POST' });
  },
  batchPaper(id: number, file: File): Promise<BatchJobOut[]> {
    return request(`/papers/${id}/batch`, { method: 'POST', form: fileForm(file) });
  },

  health(): Promise<HealthOut> {
    return request('/health', { auth: false });
  },

  // Admin
  adminStats(): Promise<AdminStatsOut> {
    return request('/admin/stats');
  },
  adminListUsers(filters: { q?: string; role?: Role } = {}): Promise<UserOut[]> {
    return request('/admin/users', { query: { limit: 200, ...filters } });
  },
  adminCreateUser(body: AdminCreateUser): Promise<UserOut> {
    return request('/admin/users', { method: 'POST', json: body });
  },
  adminUpdateUser(id: number, body: AdminUserUpdate): Promise<UserOut> {
    return request(`/admin/users/${id}`, { method: 'PATCH', json: body });
  },
  adminResetPassword(id: number, password: string): Promise<void> {
    return request(`/admin/users/${id}/password`, { method: 'POST', json: { password } });
  },
  adminDeleteUser(id: number): Promise<void> {
    return request(`/admin/users/${id}`, { method: 'DELETE' });
  },
};
