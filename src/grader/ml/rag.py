"""Retrieval over course material (notes, PDFs) to ground model answers and the LLM judge.

Text is split into overlapping word windows, embedded once, and stored with its vector. Retrieval
is exact cosine top-k with numpy: at course scale (thousands of chunks) this is milliseconds and
needs no vector database; pgvector is the documented path beyond that.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..core.errors import ValidationFailed
from .embeddings import Embedder

SUPPORTED_TYPES = (".txt", ".md", ".pdf")


@dataclass(frozen=True)
class Chunk:
    id: int
    document: str
    text: str


@dataclass(frozen=True)
class Retrieved:
    chunk: Chunk
    score: float


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith((".txt", ".md")):
        return data.decode("utf-8", errors="replace")
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as e:  # pypdf raises several error types for malformed files
            raise ValidationFailed(f"could not read PDF {filename}") from e
    raise ValidationFailed(f"unsupported file type: {filename} (use {', '.join(SUPPORTED_TYPES)})")


def chunk_text(text: str, size: int = 160, overlap: int = 40) -> list[str]:
    """Split into windows of ``size`` words overlapping by ``overlap`` words."""
    if size <= overlap:
        raise ValueError("size must be larger than overlap")
    words = text.split()
    if not words:
        return []
    step = size - overlap
    return [" ".join(words[i : i + size]) for i in range(0, max(len(words) - overlap, 1), step)]


class VectorIndex:
    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder
        self.chunks: list[Chunk] = []
        self.vectors: NDArray[np.float32] = np.zeros((0, 0), dtype=np.float32)

    def add(self, chunks: Sequence[Chunk], vectors: NDArray[np.float32] | None = None) -> None:
        if not chunks:
            return
        vecs = vectors if vectors is not None else self.embedder.encode([c.text for c in chunks])
        self.vectors = vecs if self.vectors.size == 0 else np.vstack([self.vectors, vecs])
        self.chunks.extend(chunks)

    def search(self, query: str, k: int = 4, min_score: float = 0.2) -> list[Retrieved]:
        if not self.chunks or not query.strip():
            return []
        q = self.embedder.encode([query])[0].astype(np.float64)
        sims = self.vectors.astype(np.float64) @ q
        order = np.argsort(-sims)[:k]
        return [Retrieved(self.chunks[i], float(sims[i])) for i in order if sims[i] >= min_score]
