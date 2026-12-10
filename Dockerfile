# syntax=docker/dockerfile:1.7
# Multi-stage build for the API. Math libraries are pinned to one thread: containers often report the
# host's CPU count while getting a fraction of one CPU, and OpenMP oversubscription then stalls training.
# The runtime image has no compilers and no PyTorch: embeddings run
# on ONNX Runtime (fastembed), and the model artifacts are trained at build time from the pinned,
# checksum-verified dataset, so nothing binary is committed to the repository.

# ---------------------------------------------------------------- builder
FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FASTEMBED_CACHE_PATH=/opt/models \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    LOKY_MAX_CPU_COUNT=1 \
    PATH=/opt/venv/bin:$PATH

RUN python -m venv /opt/venv && pip install --upgrade pip setuptools
WORKDIR /build

# Dependencies first, for layer caching: they change far less often than the source.
COPY pyproject.toml README.md ./
RUN mkdir -p src/grader && echo '__version__ = "0"' > src/grader/__init__.py \
    && pip install ".[api,onnx,llm]" \
    && pip uninstall -y short-answer-grader

COPY src ./src
RUN pip install --no-deps .

# Bake the embedding model and train the classical model + fusion into /opt/artifacts.
RUN python -m grader.train --embedder onnx --out /opt/artifacts --data data/raw/mohler.csv \
    && rm -rf data

# ---------------------------------------------------------------- runtime
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    FASTEMBED_CACHE_PATH=/opt/models \
    HF_HUB_OFFLINE=1 \
    EMBEDDER=onnx \
    MODEL_DIR=/opt/artifacts \
    ENVIRONMENT=prod \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    LOKY_MAX_CPU_COUNT=1 \
    PORT=8000

# Patch OS packages and the base image's packaging tools (unused at runtime, but scanners flag them).
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && /usr/local/bin/python -m pip install --no-cache-dir --upgrade pip setuptools \
    && rm -rf /usr/local/lib/python3.11/ensurepip/_bundled \
    && groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/models /opt/models
COPY --from=builder /opt/artifacts /opt/artifacts

# /app is writable by the app user (the SQLite fallback lives there; PostgreSQL in production).
WORKDIR /app
RUN chown app:app /app
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app alembic ./alembic
COPY --chmod=0755 docker/entrypoint.sh /usr/local/bin/entrypoint.sh

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/v1/health', timeout=4)" || exit 1

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
