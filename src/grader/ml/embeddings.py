"""Sentence embeddings behind one interface, with a content-addressed cache.

``SBERTEmbedder`` is the real model. ``HashingEmbedder`` is a deterministic, dependency-free stand-in
(character n-gram hashing) used by tests and CI so they never download a model; it captures surface
overlap only, so evaluation numbers always come from SBERT.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from sklearn.feature_extraction.text import HashingVectorizer

Vectors = NDArray[np.float32]


class Embedder(Protocol):
    name: str

    def encode(self, texts: Sequence[str]) -> Vectors:
        """Return one L2-normalised row per text."""
        ...


class EmbeddingCache(Protocol):
    def get_many(self, keys: Sequence[str]) -> list[bytes | None]: ...

    def set_many(self, items: dict[str, bytes]) -> None: ...


class MemoryEmbeddingCache:
    def __init__(self, max_items: int = 100_000) -> None:
        self._data: dict[str, bytes] = {}
        self.max_items = max_items

    def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        return [self._data.get(k) for k in keys]

    def set_many(self, items: dict[str, bytes]) -> None:
        if len(self._data) + len(items) > self.max_items:
            self._data.clear()  # simple bound; Redis handles eviction in production
        self._data.update(items)


class SBERTEmbedder:
    """sentence-transformers model, loaded lazily on first use.

    Callers run ``encode`` from several threads at once (batch grading). The lock makes sure the
    model is loaded exactly once and that only one inference runs at a time, which keeps memory
    flat on a small instance.
    """

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.name = model_name
        self._model: Any = None
        self._lock = threading.Lock()

    def encode(self, texts: Sequence[str]) -> Vectors:
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.name, device="cpu")
            out = self._model.encode(
                list(texts), batch_size=64, normalize_embeddings=True, show_progress_bar=False
            )
        return np.asarray(out, dtype=np.float32)


class OnnxEmbedder:
    """The same sentence-transformers model run with ONNX Runtime (fastembed): no PyTorch.

    Used in the deployed image, where PyTorch would not fit a small instance's memory. Its vectors
    match ``SBERTEmbedder``'s to within float rounding (checked in docs/EVALUATION.md).
    """

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.name = model_name  # same name: the cache and stored chunk vectors stay interchangeable
        self._model: Any = None
        self._lock = threading.Lock()  # one load, one inference at a time (see SBERTEmbedder)

    def encode(self, texts: Sequence[str]) -> Vectors:
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.name)
            vecs = np.asarray(list(self._model.embed(list(texts), batch_size=64)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        out: Vectors = (vecs / np.where(norms > 0, norms, 1.0)).astype(np.float32)
        return out


class HashingEmbedder:
    """Character 3-5-gram hashing vectors: deterministic, offline, surface similarity only."""

    def __init__(self, dims: int = 1024) -> None:
        self.name = f"hashing-{dims}"
        self._vec = HashingVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), n_features=dims, alternate_sign=False, norm="l2"
        )

    def encode(self, texts: Sequence[str]) -> Vectors:
        return np.asarray(self._vec.transform([t.lower() for t in texts]).toarray(), np.float32)


class CachedEmbedder:
    """Wraps an embedder; vectors are cached by sha256(model name + text)."""

    def __init__(self, inner: Embedder, cache: EmbeddingCache | None = None) -> None:
        self.inner = inner
        self.name = inner.name
        self.cache = cache or MemoryEmbeddingCache()
        self.hits = 0
        self.misses = 0

    def _key(self, text: str) -> str:
        return "emb:" + hashlib.sha256(f"{self.name}\x00{text}".encode()).hexdigest()

    def encode(self, texts: Sequence[str]) -> Vectors:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        keys = [self._key(t) for t in texts]
        cached = self.cache.get_many(keys)
        todo = sorted({i for i, c in enumerate(cached) if c is None}, key=lambda i: keys[i])
        unique: dict[str, int] = {}
        for i in todo:
            unique.setdefault(keys[i], i)
        fresh: dict[str, NDArray[np.float32]] = {}
        if unique:
            vecs = self.inner.encode([texts[i] for i in unique.values()])
            fresh = {k: vecs[j] for j, k in enumerate(unique)}
            self.cache.set_many({k: v.astype(np.float32).tobytes() for k, v in fresh.items()})
        self.misses += len(unique)
        self.hits += len(texts) - len(todo)
        rows = [
            fresh[k] if c is None else np.frombuffer(c, dtype=np.float32)
            for k, c in zip(keys, cached, strict=True)
        ]
        return np.vstack(rows).astype(np.float32)


def cosine_rows(a: Vectors, b: Vectors) -> NDArray[np.float64]:
    """Row-wise cosine of two matrices of L2-normalised rows."""
    out: NDArray[np.float64] = np.clip(
        (a.astype(np.float64) * b.astype(np.float64)).sum(axis=1), -1.0, 1.0
    )
    return out


def build_embedder(
    kind: str, model_name: str, cache: EmbeddingCache | None = None
) -> CachedEmbedder:
    inner: Embedder
    if kind == "sbert":
        inner = SBERTEmbedder(model_name)
    elif kind == "onnx":
        inner = OnnxEmbedder(model_name)
    else:
        inner = HashingEmbedder()
    return CachedEmbedder(inner, cache)
