import numpy as np
import pytest

from grader.core.errors import ValidationFailed
from grader.ml.embeddings import (
    CachedEmbedder,
    HashingEmbedder,
    MemoryEmbeddingCache,
    build_embedder,
    cosine_rows,
)
from grader.ml.rag import Chunk, VectorIndex, chunk_text, extract_text


class CountingEmbedder(HashingEmbedder):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def encode(self, texts):
        self.seen.extend(texts)
        return super().encode(texts)


def test_hashing_vectors_are_normalised_and_deterministic():
    e = HashingEmbedder()
    a, b = e.encode(["hello world"]), e.encode(["hello world"])
    assert np.allclose(a, b) and np.isclose(np.linalg.norm(a), 1.0)


def test_cache_encodes_each_text_once():
    inner = CountingEmbedder()
    e = CachedEmbedder(inner)
    first = e.encode(["a stack", "a queue", "a stack"])
    second = e.encode(["a queue", "a stack"])
    assert sorted(inner.seen) == ["a queue", "a stack"]
    assert np.allclose(first[0], second[1]) and e.hits >= 2


def test_cache_bounds_its_memory():
    c = MemoryEmbeddingCache(max_items=2)
    c.set_many({"a": b"1", "b": b"2"})
    c.set_many({"c": b"3"})
    assert c.get_many(["a", "c"]) == [None, b"3"]


def test_empty_input_returns_empty_matrix(embedder):
    assert embedder.encode([]).shape[0] == 0


def test_cosine_of_identical_rows_is_one(embedder):
    v = embedder.encode(["binary tree", "binary tree"])
    assert cosine_rows(v[:1], v[1:])[0] == pytest.approx(1.0)


def test_build_embedder_picks_hashing_offline():
    assert build_embedder("hashing", "unused").name.startswith("hashing")


def test_chunks_overlap_and_cover_the_text():
    words = [f"w{i}" for i in range(300)]
    chunks = chunk_text(" ".join(words), size=100, overlap=20)
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]
    assert chunks[-1].split()[-1] == "w299"


def test_chunk_text_validates_sizes():
    with pytest.raises(ValueError):
        chunk_text("a b c", size=10, overlap=10)
    assert chunk_text("   ") == []


def test_extract_text_plain_and_unsupported():
    assert extract_text("notes.md", b"# Stacks\nLIFO") == "# Stacks\nLIFO"
    with pytest.raises(ValidationFailed):
        extract_text("slides.pptx", b"...")


def test_extract_text_rejects_a_broken_pdf():
    with pytest.raises(ValidationFailed):
        extract_text("bad.pdf", b"not a pdf")


def test_index_returns_the_most_similar_chunk(embedder):
    idx = VectorIndex(embedder)
    idx.add(
        [
            Chunk(0, "n", "A stack is last in first out."),
            Chunk(1, "n", "Photosynthesis makes sugar."),
        ]
    )
    hits = idx.search("What is a stack? last in first out", k=1, min_score=0.0)
    assert hits[0].chunk.id == 0
    assert idx.search("") == [] and VectorIndex(embedder).search("x") == []


def test_build_embedder_selects_each_kind(monkeypatch):
    from grader.ml import embeddings as emb

    assert isinstance(build_embedder("sbert", "m").inner, emb.SBERTEmbedder)
    assert isinstance(build_embedder("onnx", "m").inner, emb.OnnxEmbedder)


def test_onnx_embedder_normalises_rows(monkeypatch):
    import sys
    import types

    from grader.ml.embeddings import OnnxEmbedder

    class FakeTextEmbedding:
        def __init__(self, model_name):
            self.model_name = model_name

        def embed(self, texts, batch_size=64):
            return [np.array([3.0, 4.0]) * (i + 1) for i, _ in enumerate(texts)] + []

    monkeypatch.setitem(
        sys.modules, "fastembed", types.SimpleNamespace(TextEmbedding=FakeTextEmbedding)
    )
    v = OnnxEmbedder("m").encode(["a", "b"])
    assert v.dtype == np.float32 and np.allclose(np.linalg.norm(v, axis=1), 1.0)


def test_onnx_embedder_loads_the_model_once_under_concurrent_use(monkeypatch):
    """Batch grading calls encode from several threads; only one model copy may be loaded."""
    import sys
    import threading
    import time
    import types

    from grader.ml.embeddings import OnnxEmbedder

    created: list[object] = []

    class FakeTextEmbedding:
        def __init__(self, model_name: str) -> None:
            time.sleep(0.05)  # widen the race window
            created.append(self)

        def embed(self, texts, batch_size=64):
            return [np.ones(4, dtype=np.float32) for _ in texts]

    monkeypatch.setitem(
        sys.modules, "fastembed", types.SimpleNamespace(TextEmbedding=FakeTextEmbedding)
    )
    emb = OnnxEmbedder()
    threads = [threading.Thread(target=emb.encode, args=(["a", "b"],)) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(created) == 1
    assert np.allclose(np.linalg.norm(emb.encode(["x"]), axis=1), 1.0)
