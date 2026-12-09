"""Shared fixtures. Tests never call a real LLM or download a model."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import pytest

# Settings for every test, set before any grader module reads them.
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "EMBEDDER": "hashing",
        "LLM_PROVIDER": "mock",
        "JWT_SECRET": "test-secret-test-secret-test-secret-123",
        "LOG_JSON": "false",
        "MODEL_DIR": "tests/.artifacts-none",
        "RATE_LIMIT_DEFAULT": "1000/minute",
        "RATE_LIMIT_GRADING": "1000/minute",
        "RATE_LIMIT_AUTH": "1000/minute",
    }
)
os.environ.pop("REDIS_URL", None)
os.environ.pop("ANTHROPIC_API_KEY", None)

from grader.ml.embeddings import CachedEmbedder, HashingEmbedder

MOHLER = Path("data/raw/mohler.csv")


@pytest.fixture
def embedder() -> CachedEmbedder:
    return CachedEmbedder(HashingEmbedder())


QUESTIONS = [
    ("What is a stack?", "A stack is last in first out; push and pop happen at the top."),
    (
        "What is a queue?",
        "A queue is first in first out; enqueue at the rear, dequeue at the front.",
    ),
    ("What is a constructor?", "A constructor initializes a new object when it is created."),
    (
        "What is a binary search tree?",
        "A binary tree where left children are smaller and right children larger than the node.",
    ),
    ("What is recursion?", "A function that calls itself, with a base case that stops the calls."),
    (
        "What is an array?",
        "A contiguous block of memory holding elements of the same type, accessed by index.",
    ),
]


def toy_frame(repeat: int = 1) -> pd.DataFrame:
    rows = []
    for q, ref in QUESTIONS:
        for ans, s in [
            (ref, 5.0),
            ("It is a kind of data structure used in programs.", 2.0),
            ("I do not know.", 0.0),
        ]:
            rows.append(
                {
                    "question_id": q,
                    "question": q,
                    "reference_answer": ref,
                    "student_answer": ans,
                    "score": s,
                }
            )
    return pd.concat([pd.DataFrame(rows)] * repeat, ignore_index=True)


@pytest.fixture
def toy() -> pd.DataFrame:
    return toy_frame()


needs_mohler = pytest.mark.skipif(
    not MOHLER.exists(), reason="Mohler dataset not downloaded (make data)"
)
