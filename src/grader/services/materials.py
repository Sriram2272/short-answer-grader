"""Course material: upload, retrieval, and grounded drafting of model answers and rubrics (RAG)."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings
from ..core.errors import NotFoundError, PayloadTooLarge, PermissionDenied, ValidationFailed
from ..db.models import Document, DocumentChunk, User
from ..ml.rag import Chunk, Retrieved, VectorIndex, chunk_text, extract_text
from ..repositories import DocumentRepository
from ..schemas import DraftOut, RetrievedPassage, RubricPointIn
from .engine import Engine


async def retrieve_for_owner(
    repo: DocumentRepository, engine: Engine, owner_id: int, query: str, k: int = 4
) -> list[Retrieved]:
    rows = await repo.chunks_for_owner(owner_id, engine.embedder.name)
    if not rows:
        return []
    index = VectorIndex(engine.embedder)
    vectors = np.vstack([np.frombuffer(c.embedding, dtype=np.float32) for c, _ in rows])
    index.add([Chunk(c.id, fname, c.text) for c, fname in rows], vectors)
    return await asyncio.to_thread(index.search, query, k)


class MaterialService:
    def __init__(self, session: AsyncSession, engine: Engine, settings: Settings) -> None:
        self.s = session
        self.engine = engine
        self.settings = settings
        self.docs = DocumentRepository(session)

    async def upload(self, owner: User, filename: str, data: bytes) -> Document:
        if len(data) > self.settings.max_upload_bytes:
            raise PayloadTooLarge(f"file larger than {self.settings.max_upload_bytes} bytes")
        text = await asyncio.to_thread(extract_text, filename, data)
        pieces = chunk_text(text)
        if not pieces:
            raise ValidationFailed("no text could be extracted from the file")
        vectors = await asyncio.to_thread(self.engine.embedder.encode, pieces)
        chunks = [
            DocumentChunk(position=i, text=t, embedding=v.astype(np.float32).tobytes())
            for i, (t, v) in enumerate(zip(pieces, vectors, strict=True))
        ]
        doc = Document(
            owner_id=owner.id,
            filename=filename[:255],
            n_chunks=len(chunks),
            embedder=self.engine.embedder.name,
        )
        await self.docs.add(doc, chunks)
        await self.s.commit()
        return doc

    async def find(self, owner: User) -> Sequence[Document]:
        return await self.docs.find(owner.id)

    async def delete(self, owner: User, doc_id: int) -> None:
        doc = await self.docs.get(doc_id)
        if doc is None:
            raise NotFoundError("document not found")
        if doc.owner_id != owner.id:
            raise PermissionDenied("not your document")
        await self.docs.delete(doc)
        await self.s.commit()

    async def search(self, owner: User, query: str, k: int) -> list[RetrievedPassage]:
        hits = await retrieve_for_owner(self.docs, self.engine, owner.id, query, k)
        return [
            RetrievedPassage(document=h.chunk.document, text=h.chunk.text, score=round(h.score, 4))
            for h in hits
        ]

    async def draft(self, owner: User, question: str, total_marks: float, k: int) -> DraftOut:
        judge = self.engine.grader.judge
        if judge is None:
            raise ValidationFailed("drafting needs an LLM provider (set LLM_PROVIDER)")
        hits = await retrieve_for_owner(self.docs, self.engine, owner.id, question, k)
        if not hits:
            raise ValidationFailed("no relevant course material found; upload notes first")
        draft = await judge.draft_reference(question, [h.chunk.text for h in hits], total_marks)
        rubric = [
            RubricPointIn(text=p.text, marks=p.marks, keywords=p.keywords[:20])
            for p in draft.rubric
            if p.marks > 0
        ]
        total = sum(p.marks for p in rubric)
        if rubric and abs(total - total_marks) > 1e-6:  # rescale so the rubric adds up exactly
            rubric = [
                RubricPointIn(
                    text=p.text, marks=round(p.marks * total_marks / total, 2), keywords=p.keywords
                )
                for p in rubric
            ]
            rubric[-1].marks = round(total_marks - sum(p.marks for p in rubric[:-1]), 2)
        used = [hits[i] for i in draft.cited_chunks if 0 <= i < len(hits)] or hits
        sources = [
            RetrievedPassage(document=h.chunk.document, text=h.chunk.text, score=round(h.score, 4))
            for h in used
        ]
        return DraftOut(
            model_answer=draft.model_answer, rubric=rubric, sources=sources, model=judge.model
        )
