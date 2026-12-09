# Architecture

## System overview

```mermaid
flowchart LR
    subgraph Browser
        UI["React + TypeScript SPA<br/>(teacher dashboard, student view)"]
    end
    subgraph API["FastAPI service (async)"]
        MW["Middleware<br/>request id · JSON logs · CORS · rate limit"]
        R["Routers<br/>auth · questions · grading · batch · materials · system"]
        S["Services<br/>grading · batch · materials · analytics · auth"]
        REPO["Repositories<br/>(SQLAlchemy 2.0 async)"]
        ENG["Grading engine<br/>HybridGrader"]
    end
    DB[("PostgreSQL<br/>(SQLite in dev/tests)")]
    REDIS[("Redis<br/>result + embedding cache")]
    LLM["LLM provider<br/>Anthropic · OpenAI · Azure OpenAI · Gemini"]

    UI -- "JWT bearer, JSON" --> MW --> R --> S
    S --> REPO --> DB
    S --> ENG
    ENG -- "cache by input + engine version" --> REDIS
    ENG -- "structured judge call (optional)" --> LLM
```

The backend is a layered FastAPI application under `src/grader`:

| Layer | Package | Responsibility |
|---|---|---|
| API | `grader.api` | Routers, dependency injection (`deps.py`), auth guards, rate limits, error envelope, OpenAPI metadata |
| Schemas | `grader.schemas` | Pydantic v2 request/response models; the public contract |
| Services | `grader.services` | Use cases: grade and store a submission, run a batch job, override a grade, ingest course material, analytics |
| Repositories | `grader.repositories` | All SQL; services never build queries |
| Models | `grader.db` | SQLAlchemy 2.0 typed ORM models, async session factory; Alembic migrations in `alembic/` |
| Core | `grader.core` | Settings (pydantic-settings), JSON logging, error types, JWT/bcrypt, caches |
| ML | `grader.ml` | The grading engine: classical model, embeddings, rubric matching, injection guard, LLM judges, fusion, retrieval |
| Evaluation | `grader.evaluation` | Dataset loading, metrics, the cross-validated benchmark and ablations |

The ML package has no dependency on the web layers, so the evaluation harness grades with exactly the code
the API serves.

## The grading engine

`HybridGrader.grade()` (in `src/grader/ml/hybrid.py`) turns one answer into a score, a per-point breakdown,
feedback, a confidence and a review decision.

```mermaid
flowchart TD
    A["Student answer"] --> G{"Injection guard<br/>(regex on NFKC text)"}
    A --> C1["Classical model<br/>GBM over 9 lexical features (v1)"]
    A --> C2["Semantic similarity<br/>MiniLM cosine to reference"]
    A --> C3["Rubric coverage<br/>per point: sentence cosine + keywords"]
    G -- "clean" --> C4["LLM judge<br/>structured output, rubric-aware"]
    G -- "flagged" --> X["LLM skipped · review"]
    C1 & C2 & C3 & C4 --> F["Fusion<br/>learned (non-negative ridge) or weighted"]
    F --> S["Score, rounded to the mark step"]
    C1 & C2 & C3 & C4 --> CF["Confidence from component agreement"]
    S & CF --> RV{"Needs review?"}
```

### Components

Every component is expressed as a fraction of the maximum mark, so they can be compared and fused.

1. **Classical** (`ml/classical.py`, `ml/features.py`): the v1 project's model, kept as a component. A
   gradient-boosted regressor over nine features: TF-IDF cosine, LSA cosine, unigram/bigram overlap,
   length ratios and keyword coverage. Trained on the Mohler dataset by `python -m grader.train`.
2. **Semantic** (`ml/embeddings.py`): cosine similarity between the reference and the student answer using
   `sentence-transformers/all-MiniLM-L6-v2`. Two interchangeable runtimes: PyTorch
   (`sentence-transformers`, used for training and evaluation) and ONNX Runtime (`fastembed`, used in the
   Docker image so the API needs no PyTorch). A hashing embedder exists for tests only.
3. **Rubric** (`ml/rubric.py`): for each rubric point, the best cosine between the point and any sentence of
   the answer is blended with keyword coverage (`0.6 · semantic + 0.4 · keywords`). A match of 0.70 or more
   is *covered* (full marks), 0.35 or more is *partial* (marks in proportion, rounded to the mark step),
   below that *missing*. Each point gets a sentence of feedback naming what is missing. When a question has
   no rubric, `derive_points` splits the reference answer into points.
4. **LLM judge** (`ml/llm/`): a provider-agnostic interface (`LLMJudge`) with Anthropic, OpenAI, Azure
   OpenAI and Gemini adapters and a deterministic mock for tests. The judge receives the question, reference,
   rubric and (optionally) retrieved course material, and returns a validated structured object: per-point
   marks with justifications, overall feedback, its own confidence and an `injection_suspected` flag.
   Provider errors and timeouts degrade gracefully: the answer is graded without the LLM and the reason is
   recorded.

### Fusion

* **Learned** (default): `LearnedFusion` fits a non-negative ridge regression from component scores to the
  human score fraction, one model per subset of available components (so a deployment without an LLM key
  still uses a fitted model). Non-negative coefficients keep it monotone (a better component score can never
  lower the grade) and make the weights directly interpretable; they are stored in
  `artifacts/metadata.json`.
* **Weighted**: a configurable weighted mean (`WEIGHT_CLASSICAL`, `WEIGHT_SEMANTIC`, `WEIGHT_RUBRIC`, `WEIGHT_LLM`), renormalised over the components present.
  Used when no fitted fusion exists.

### Confidence and review

Confidence is `1 − min(1, std(component scores) / 0.35)`: high when the independent signals agree. With an
LLM it is blended with the judge's self-reported confidence (`0.7 · agreement + 0.3 · llm`). It is reduced
when the reference answer is very short (similarity evidence is weak) and capped at 0.3 for a suspected
injection.

An answer is flagged `needs_review` when any of these hold:

* possible prompt injection (guard or LLM flagged it; the LLM score is then discarded);
* the score is within ±5 % of the pass mark (borderline);
* the LLM and the other components disagree by more than 0.40 of the max mark;
* confidence is below 0.6.

Teachers work through the review queue (`GET /submissions?needs_review=true`) and either accept the automatic
score or override it with a reason; both are recorded on the submission.

### Prompt-injection defence

Student answers are untrusted input that reach an LLM. The defences are layered:

1. `ml/guard.py` normalises the text (NFKC, zero-width characters removed) and matches patterns for
   instruction overrides, score demands, addressing the grader, role-play, fake system markup and
   output-format hijacking.
2. The prompt (`ml/llm/prompts.py`) fences the answer inside `<student_answer>` tags, neutralises any copy of
   those tags inside the answer, and instructs the model to treat the content as data.
3. The judge reports `injection_suspected`; either signal discards the LLM score and sends the answer to
   review.

`data/adversarial_answers.csv` holds 30 attack answers used by the tests and the evaluation.

### Retrieval (RAG over course material)

Teachers upload `.txt`, `.md` or `.pdf` notes (`POST /materials`). Text is chunked into 160-word windows with
40-word overlap, embedded, and stored in `document_chunks`. When a question has `use_course_material`, the
top passages for the question are retrieved (cosine ≥ 0.2, k = 4) and given to the LLM judge as grounding.
`POST /materials/draft` uses the same retrieval to draft a reference answer and rubric for a new question.
Vectors are stored as float32 blobs in the database and searched in memory per teacher, which is adequate for a
course's notes; `pgvector` is the upgrade path for larger corpora.

## Request lifecycle

1. The request-context middleware (`api/middleware.py`) assigns a request id (or accepts `X-Request-ID`), times the request and emits a
   JSON log line.
2. The router validates the body with Pydantic and resolves dependencies: settings, DB session, current user
   from the JWT, role guard.
3. slowapi enforces the rate limit (per user when authenticated, otherwise per IP).
4. The service runs the use case. Grading checks the result cache first: the key is a hash of the inputs plus
   an *engine version* (model artifacts, embedder, fusion, LLM model), so retraining invalidates old results.
5. Domain errors (`NotFoundError`, `PermissionDenied`, `ConflictError`, `ValidationFailed`, `PayloadTooLarge`, `LLMUnavailable`, …) are mapped by
   one exception handler to a consistent envelope:
   `{"error": {"code", "message", "details", "request_id"}}`.

## Batch jobs

`POST /questions/{id}/batch` validates the CSV up front (size, row count, required column), creates a
`batch_jobs` row and starts an asyncio task; the client polls `GET /batch-jobs/{id}` for status and
progress. Rows are graded concurrently (bounded by a semaphore) while database access is serialised with a
lock, and each row is committed as it finishes, so progress is visible and a crash loses at most the rows in
flight. On startup `recover_stale_jobs` marks jobs left `running` by a previous process as failed.

Running jobs in-process keeps the deployment to one container, which suits a free-tier host; it is also why
the service runs a single Uvicorn worker. The upgrade path is a separate worker (Arq or Celery on the
existing Redis) consuming the same `run_job` function.

## Data model

```mermaid
erDiagram
    USERS ||--o{ QUESTIONS : owns
    USERS ||--o{ SUBMISSIONS : submits
    USERS ||--o{ BATCH_JOBS : starts
    USERS ||--o{ DOCUMENTS : uploads
    QUESTIONS ||--o{ RUBRIC_POINTS : has
    QUESTIONS ||--o{ SUBMISSIONS : receives
    BATCH_JOBS ||--o{ SUBMISSIONS : produces
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : "split into"

    USERS { int id string email string role bool is_active }
    QUESTIONS { int id string prompt string reference_answer float max_marks bool use_course_material }
    RUBRIC_POINTS { int id int position string text float marks json keywords }
    SUBMISSIONS { int id string answer float auto_score float final_score float confidence bool needs_review json breakdown }
    BATCH_JOBS { int id string status int total int processed int failed }
    DOCUMENTS { int id string filename }
    DOCUMENT_CHUNKS { int id string text bytes vector }
```

`auto_score` is the engine's score and never changes; `final_score` starts equal to it and changes only by a
teacher's override (with `override_reason` and `reviewed_at`), so the agreement between the engine and
teachers can be measured from production data.

## Security

* Passwords hashed with bcrypt; JWT (HS256) access tokens with expiry; the secret must be at least 32
  characters and the default is refused in production.
* Roles: `admin` (user management), `teacher` (own questions, submissions, materials, analytics),
  `student` (published questions, own submissions; never sees reference answers or rubrics).
* Self-registration can create teachers and students only; admins are created by the bootstrap settings or by
  another admin.
* Upload limits on size, rows and answer length; CSV and PDF parsing errors become 422 responses.
* Rate limits on every route, tighter on grading and login.
* The Docker image runs as a non-root user, contains no compilers, and is scanned by Trivy in CI.

## Configuration

All settings come from environment variables (or `.env`) through `grader.core.config.Settings`; see
[`.env.example`](../.env.example) for the full list with defaults.
