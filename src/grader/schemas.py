"""API request and response schemas (Pydantic v2). These are the public contract and the OpenAPI docs."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from .db.models import JobStatus, Role

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorBody(BaseModel):
    code: str = Field(examples=["not_found"])
    message: str
    details: dict[str, object] = {}
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


# ---------------------------------------------------------------- auth & users
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72, description="8-72 characters")
    full_name: str = Field("", max_length=200)
    role: Literal["teacher", "student"] = Field(
        "student", description="Admins are created by other admins"
    )


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - not a secret
    expires_in: int = Field(description="Lifetime in seconds")


class CaptchaOut(BaseModel):
    enabled: bool = Field(description="Whether login and registration require the captcha")
    captcha_id: str = Field(description="Send back in the X-Captcha-Id header")
    image: str = Field(description="PNG data URL to show the user")


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class AdminCreateUser(RegisterRequest):
    role: Literal["admin", "teacher", "student"] = "teacher"  # type: ignore[assignment]


class AdminUserUpdate(BaseModel):
    full_name: str | None = Field(None, max_length=200)
    role: Literal["admin", "teacher", "student"] | None = None
    is_active: bool | None = None


class AdminPasswordReset(BaseModel):
    password: str = Field(min_length=8, max_length=72, description="8-72 characters")


class DailyCount(BaseModel):
    date: str = Field(description="YYYY-MM-DD (UTC)")
    count: int


class ActivityItem(BaseModel):
    kind: Literal["user", "submission"]
    at: datetime
    text: str
    needs_review: bool = False


class AdminStatsOut(BaseModel):
    users_total: int
    users_active: int
    users_by_role: dict[str, int]
    questions: int
    submissions: int
    needs_review: int
    overridden: int
    injection_flagged: int
    documents: int
    batch_jobs: dict[str, int]
    mean_score: float | None = Field(description="Mean final score as a fraction of max marks")
    submissions_per_day: list[DailyCount] = Field(description="Last 14 days, oldest first")
    recent_activity: list[ActivityItem]


# ---------------------------------------------------------------- questions & rubric
class RubricPointIn(BaseModel):
    text: Text
    marks: float = Field(gt=0, le=100)
    keywords: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    ] = Field(default_factory=list, max_length=20)


class RubricPointOut(ORM):
    id: int
    position: int
    text: str
    marks: float
    keywords: list[str]


class SubjectCreate(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    name: ShortText


class SubjectRef(ORM):
    id: int
    code: str
    name: str


class SubjectOut(SubjectRef):
    questions: int = 0
    papers: int = 0


class QuestionCreate(BaseModel):
    subject_id: int | None = None
    title: ShortText
    prompt: Text
    reference_answer: Text
    max_marks: float = Field(5.0, gt=0, le=100)
    rubric: list[RubricPointIn] = Field(
        default_factory=list,
        max_length=20,
        description="Key points and their marks. Empty: points are derived from the reference answer.",
    )
    use_course_material: bool = Field(
        False, description="Give the LLM judge retrieved course passages"
    )
    is_published: bool = True

    @model_validator(mode="after")
    def _rubric_adds_up(self) -> QuestionCreate:
        if self.rubric:
            total = round(sum(p.marks for p in self.rubric), 4)
            if abs(total - self.max_marks) > 1e-6:
                raise ValueError(
                    f"rubric marks add up to {total}, but max_marks is {self.max_marks}"
                )
        return self


class QuestionUpdate(BaseModel):
    subject_id: int | None = None
    title: ShortText | None = None
    prompt: Text | None = None
    reference_answer: Text | None = None
    max_marks: float | None = Field(None, gt=0, le=100)
    rubric: list[RubricPointIn] | None = Field(None, max_length=20)
    use_course_material: bool | None = None
    is_published: bool | None = None


class QuestionOut(ORM):
    id: int
    owner_id: int
    subject_id: int | None = None
    subject: SubjectRef | None = None
    paper_id: int | None = None
    title: str
    prompt: str
    reference_answer: str
    max_marks: float
    use_course_material: bool
    is_published: bool
    rubric: list[RubricPointOut]
    created_at: datetime


class QuestionStudentView(ORM):
    """What a student sees: no reference answer, no rubric details."""

    id: int
    subject_id: int | None = None
    subject: SubjectRef | None = None
    title: str
    prompt: str
    max_marks: float


# ---------------------------------------------------------------- grading
class PointBreakdown(BaseModel):
    point_id: str
    text: str
    marks: float
    awarded: float
    status: Literal["covered", "partial", "missing"]
    match: float
    missing_keywords: list[str]
    feedback: str
    llm_awarded: float | None = None
    llm_justification: str | None = None


class GradeOut(BaseModel):
    score: float
    max_marks: float
    confidence: float = Field(ge=0, le=1)
    needs_review: bool
    review_reasons: list[str]
    components: dict[str, float | None] = Field(
        description="Each component's score as a fraction of max marks"
    )
    breakdown: list[PointBreakdown]
    feedback: list[str]
    injection_flagged: bool
    fusion: str
    llm_model: str | None = None


class AdHocGradeRequest(BaseModel):
    """Grade without storing anything: for trying out a question and rubric."""

    question: Text
    reference_answer: Text
    answer: Annotated[str, StringConstraints(max_length=5000)]
    max_marks: float = Field(5.0, gt=0, le=100)
    rubric: list[RubricPointIn] = Field(default_factory=list, max_length=20)


class SubmissionCreate(BaseModel):
    answer: Annotated[str, StringConstraints(max_length=5000)]


class SubmissionOut(ORM):
    id: int
    question_id: int
    student_id: int | None
    student_ref: str | None
    batch_job_id: int | None
    answer: str
    auto_score: float | None
    final_score: float | None
    max_marks: float
    confidence: float | None
    needs_review: bool
    review_reasons: list[str]
    components: dict[str, float | None]
    breakdown: list[PointBreakdown]
    feedback: list[str]
    injection_flagged: bool
    fusion: str | None
    llm_model: str | None
    override_reason: str | None
    created_at: datetime
    graded_at: datetime | None
    reviewed_at: datetime | None


class StudentSubmissionOut(ORM):
    """A student's own result: the grade and feedback, not the internals."""

    id: int
    question_id: int
    answer: str
    score: float | None = Field(None, description="Final score (teacher override if any)")
    max_marks: float
    feedback: list[str]
    breakdown: list[PointBreakdown]
    under_review: bool
    created_at: datetime


class OverrideRequest(BaseModel):
    final_score: float = Field(ge=0, le=100)
    reason: str = Field(min_length=3, max_length=1000)


# ---------------------------------------------------------------- batch
class BatchJobOut(ORM):
    id: int
    question_id: int
    filename: str
    status: JobStatus
    total: int
    processed: int
    failed: int
    flagged: int
    error: str | None
    created_at: datetime
    finished_at: datetime | None


# ---------------------------------------------------------------- course material (RAG)
class DocumentOut(ORM):
    id: int
    filename: str
    n_chunks: int
    embedder: str
    created_at: datetime


class RetrievedPassage(BaseModel):
    document: str
    text: str
    score: float


class DraftRequest(BaseModel):
    question: Text
    total_marks: float = Field(5.0, gt=0, le=100)
    top_k: int = Field(4, ge=1, le=10)


class DraftOut(BaseModel):
    model_answer: str
    rubric: list[RubricPointIn]
    sources: list[RetrievedPassage]
    model: str


# ---------------------------------------------------------------- analytics & health
class Histogram(BaseModel):
    bins: list[float]
    counts: list[int]


class AnalyticsOut(BaseModel):
    submissions: int
    graded: int
    mean_score_fraction: float | None
    review_rate: float | None
    override_rate: float | None
    mean_override_delta: float | None = Field(
        description="Mean (final - auto) score where overridden"
    )
    injection_flags: int
    score_histogram: Histogram
    per_point_coverage: dict[str, float] = Field(
        description="Share of answers covering each rubric point"
    )


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: bool
    cache: str
    embedder: str
    llm_provider: str
    classical_model: bool
    fusion: str


# ---------------------------------------------------------------- question papers
class PaperUpdate(BaseModel):
    title: ShortText | None = None
    subject_id: int | None = None
    instructions: str | None = Field(None, max_length=2000)
    is_published: bool | None = None


class PaperSummary(ORM):
    id: int
    title: str
    instructions: str
    subject: SubjectRef | None
    is_published: bool
    question_count: int
    total_marks: float
    created_at: datetime


class PaperOut(PaperSummary):
    questions: list[QuestionOut]


class PaperStudentOut(PaperSummary):
    questions: list[QuestionStudentView]


class PaperAnswer(BaseModel):
    question_id: int
    answer: str = Field("", max_length=5000)


class PaperSubmit(BaseModel):
    answers: list[PaperAnswer] = Field(min_length=1, max_length=50)


class PaperResultItem(BaseModel):
    question_id: int
    number: int
    prompt: str
    max_marks: float
    score: float | None = Field(None, description="None while unanswered or awaiting review")
    under_review: bool = False
    answered: bool = False
    feedback: list[str] = []


class PaperResultOut(BaseModel):
    """A student's own result on a paper. Scores awaiting review are not counted yet."""

    paper_id: int
    title: str
    total: float
    out_of: float
    percentage: float
    pending_review: int
    submitted: bool
    items: list[PaperResultItem]


class StudentResultRow(BaseModel):
    student: str
    scores: list[float | None] = Field(description="One entry per question, in paper order")
    total: float
    out_of: float
    percentage: float
    answered: int
    pending_review: int


class PaperResultsOut(BaseModel):
    """Teacher view: every student's marks per question and total."""

    paper_id: int
    title: str
    question_marks: list[float]
    out_of: float
    students: list[StudentResultRow]
    average: float | None
    highest: float | None
    lowest: float | None
