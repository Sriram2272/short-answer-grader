# Short-Answer Grader

[![CI](https://github.com/Sriram2272/short-answer-grader/actions/workflows/ci.yml/badge.svg)](https://github.com/Sriram2272/short-answer-grader/actions/workflows/ci.yml)
[![Evaluation](https://github.com/Sriram2272/short-answer-grader/actions/workflows/eval.yml/badge.svg)](https://github.com/Sriram2272/short-answer-grader/actions/workflows/eval.yml)

**Rubric-aware automatic grading of short written answers, with explanations, confidence and a human
review loop.** Final-year major project by Dama Sri Ram; it grew out of the CSB306 NLP minor project
([v1 → v2](#upgrade-from-v1-minor-project-to-v2-major-project)).

## The problem

Short-answer questions test understanding better than multiple choice, but grading them by hand is slow
and inconsistent: on the benchmark used here, two trained human graders agree with a quadratic weighted
kappa of only 0.49. A useful grading assistant therefore has to do three things, not one:

1. **score** an answer close to how a teacher would;
2. **explain** the score in terms of the rubric, so students learn and teachers can check it;
3. **know when it is unsure**, and route those answers (and any attempt to game an LLM grader) to a human.

## Features

* **Hybrid grading engine**: four independent signals fused into one score.
  * the v1 classical model (gradient boosting over TF-IDF, LSA and coverage features);
  * semantic similarity (sentence-transformers MiniLM);
  * rubric coverage: per rubric point, sentence-level similarity plus keyword matching;
  * an LLM judge with structured output: Anthropic Claude, OpenAI, Azure OpenAI or Gemini behind one
    interface. It is optional; everything works without a key.
* **Learned fusion**: non-negative ridge regression fitted on human scores, with interpretable weights.
  Configurable weighted fusion is the fallback.
* **Per-point breakdown and feedback**: each rubric point is marked covered, partial or missing, with the
  marks awarded and the missing key terms.
* **Confidence and review flags**: answers are flagged for review when they are borderline, have low
  confidence, show LLM disagreement, or look like prompt injection. Teachers accept or override flagged
  answers with a reason.
* **Prompt-injection defence**: pattern guard, fenced prompts and an LLM self-report, tested on 30
  adversarial answers.
* **RAG over course notes**: upload PDFs or notes to ground the LLM judge, and draft reference answers and
  rubrics from them.
* **Batch grading**: upload a class's CSV and poll the job's progress.
* **Teacher dashboard and student view** (React): questions and rubrics, grading sandbox, review queue,
  analytics charts; students see their scores with per-point feedback.
* **Production backend**: FastAPI (async, layered), PostgreSQL + SQLAlchemy 2.0 + Alembic, Redis cache,
  JWT roles (admin, teacher, student), rate limiting, JSON logs, a consistent error envelope and full
  OpenAPI docs.
* **Engineering**: 85%+ test coverage, ruff, black, mypy (strict on the grading core), pre-commit, Docker,
  and CI/CD to GHCR, Render and Cloudflare Pages.

## Architecture

```mermaid
flowchart LR
    UI["React SPA<br/>Cloudflare Pages"] -- "JWT · JSON" --> API["FastAPI<br/>routers → services → repositories"]
    API --> DB[("PostgreSQL")]
    API --> ENG["Hybrid grading engine"]
    ENG --> C1["Classical v1 model"]
    ENG --> C2["Semantic similarity<br/>MiniLM (ONNX in prod)"]
    ENG --> C3["Rubric coverage"]
    ENG --> C4["LLM judge<br/>Claude · OpenAI · Gemini"]
    ENG --> R[("Redis cache")]
    C1 & C2 & C3 & C4 --> F["Learned fusion → score,<br/>confidence, review flag"]
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tech stack

| Area | Tools |
|---|---|
| NLP / ML | scikit-learn, sentence-transformers (MiniLM), ONNX Runtime via fastembed, NLTK |
| LLM | Anthropic SDK (Claude, structured outputs), OpenAI SDK, Google GenAI SDK |
| Backend | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic, PostgreSQL, Redis, PyJWT, slowapi |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Recharts, Vitest + Testing Library |
| Quality | pytest + coverage, ruff, black, mypy, ESLint, pre-commit |
| DevOps | Docker (multi-stage, non-root), Docker Compose, GitHub Actions, GHCR, Trivy, pip-audit, Dependabot, Render, Cloudflare Pages |

## Quickstart

With Docker:

```bash
git clone https://github.com/Sriram2272/short-answer-grader && cd short-answer-grader
cp .env.example .env        # set JWT_SECRET; optionally LLM_PROVIDER=anthropic + ANTHROPIC_API_KEY
docker compose up --build   # web UI http://localhost:5173 · API docs http://localhost:8000/docs
```

Without Docker (Python 3.11+, Node 20+, `make` from Git Bash or WSL on Windows):

```bash
make install   # virtualenv, backend + dev dependencies, pre-commit, npm packages
make train     # downloads the dataset (checksum-verified) and trains the artifacts
make dev       # API on :8000 with reload, web UI on :5173
```

`make help` lists the rest (`test`, `lint`, `typecheck`, `eval`, `eval-llm`, `migrate`, `docker`).

## API example

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/token \
  -d 'username=teacher@example.edu&password=s3cret-pass' | jq -r .access_token)

curl -X POST localhost:8000/api/v1/grade -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{
    "question": "What is the difference between a stack and a queue?",
    "reference_answer": "A stack is last-in first-out; a queue is first-in first-out.",
    "answer": "A stack is LIFO, the last element pushed is the first popped. A queue works in the order items arrive.",
    "max_marks": 4,
    "rubric": [
      {"text": "A stack is last-in first-out (LIFO)", "marks": 2, "keywords": ["LIFO"]},
      {"text": "A queue is first-in first-out (FIFO)", "marks": 2, "keywords": ["FIFO"]}
    ]}'
```

The response has the score, the confidence, the review decision and reasons, each component's score, and a
per-point breakdown with feedback. [docs/API.md](docs/API.md) walks through the whole flow with real
responses: questions, student submissions, the review queue, batch jobs and errors.

## Evaluation

<!-- EVAL:START -->
Benchmark: Mohler et al. (2011), 2,264 answers to 81 Data Structures questions, scored 0–5 by two graders.
Protocol: 5-fold cross-validation **grouped by question**, so every number is for questions the models never saw
in training.

| Grader | Answers | Pearson ↑ | QWK ↑ | MAE ↓ |
|---|---:|---:|---:|---:|
| v1: gradient boosting over lexical features | 2,264 | 0.529 | 0.416 | 0.713 |
| **v2 hybrid, no LLM** (classical + semantic + rubric, learned fusion) | 2,264 | **0.565** | **0.477** | **0.680** |
| Human grader A vs grader B | 2,264 | 0.599 | 0.492 | 0.747 |
| v2 hybrid without the LLM, same sample as below | 303 | 0.581 | 0.471 | 0.690 |
| **v2 hybrid + Claude judge** (`claude-opus-5-5`) | 303 | **0.821** | **0.791** | **0.431** |
| Human grader A vs grader B, same sample | 303 | 0.624 | 0.523 | 0.691 |

* The LLM judge is the biggest gain: on the same 303 answers it lifts QWK from 0.471 to 0.791.
* The review flag catches **92–100 %** of large errors (≥ 1.5 marks). Auto-released answers have MAE
  0.31 (0.21 with the LLM). It currently flags too many answers (73–79 %), and tuning it is on the roadmap.
* Injection guard: **29/30** adversarial answers caught, **1** false positive in 2,264 real answers.
<!-- EVAL:END -->

Method, metrics and the full ablation are in [docs/EVALUATION.md](docs/EVALUATION.md). Reproduce them with
`make eval`, or `make eval-llm` for the LLM sample (this needs a key and costs money).

## Screenshots

| Teacher: review queue | Teacher: analytics | Student: feedback |
|---|---|---|
| _screenshot placeholder_ | _screenshot placeholder_ | _screenshot placeholder_ |

<!-- Add images under docs/img/ and reference them here. -->

## Deployment

The web UI is on Cloudflare Pages and the API runs in Docker on Render with PostgreSQL. CD deploys both on
every merge to `main`. One-time setup: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Project layout

```
src/grader/
  api/          FastAPI app, routers, dependencies, middleware
  services/     use cases: grading, batch jobs, materials, analytics, auth
  repositories/ database access
  db/           SQLAlchemy models and session
  ml/           grading engine: classical, embeddings, rubric, guard, llm/, hybrid fusion, RAG
  evaluation/   dataset, metrics, cross-validated benchmark harness
  core/         settings, logging, errors, security, cache
alembic/        migrations
frontend/       React + TypeScript web UI
tests/          unit and API integration tests
docs/           architecture, API, evaluation, deployment
```

## Upgrade from v1 (minor project) to v2 (major project)

| | v1: minor project | v2: major project |
|---|---|---|
| Grading | One gradient-boosting model over 9 lexical features | Hybrid: v1 model + semantic similarity + rubric coverage + LLM judge, learned fusion |
| Output | A 0–5 score and missing concepts | Score on any mark scale, per-rubric-point breakdown, feedback, confidence, review flag |
| Rubrics | None (reference answer only) | Teacher-defined points with marks and keywords; derived from the reference when absent |
| Trust and safety | None | Review queue with override audit trail; prompt-injection guard tested on 30 attacks |
| Knowledge | None | RAG over uploaded course notes |
| Interface | Streamlit demo | React teacher dashboard and student portal |
| Backend | None | FastAPI, PostgreSQL, Redis, JWT roles, batch jobs, rate limits |
| Evaluation | Classical models, grouped CV | Same protocol, extended to every component, fusion and ablation, plus the LLM on a sample |
| Engineering | Scripts, a few tests | Typed package, 85%+ coverage, strict mypy on the core, Docker, CI/CD, automated deploys |

v1's model is still in the engine (as the `classical` component), and its results are still reproduced by the
evaluation, so the gain from each v2 component is measured against it.

## Roadmap

* Tune the review thresholds on teacher overrides, to cut the review rate while still catching large errors.
* Fine-tuned cross-encoder as a fifth component (training script in `src/grader/evaluation/transformer.py`).
* Per-question calibration from a few teacher-graded answers; active learning from overrides.
* Background worker (Arq on Redis) for batch jobs, so the API can scale out.
* `pgvector` for course-material retrieval at scale.
* Further datasets (SciEntsBank, Beetle) to test beyond one course.
* API refinements found while building the UI: question titles on submissions, rubric point ids in
  analytics, and a filter for listing batch jobs by question.

## Reference

Mohler, M., Bunescu, R., & Mihalcea, R. (2011). Learning to Grade Short Answer Questions using Semantic
Similarity Measures and Dependency Graph Alignments. *ACL 2011*.
