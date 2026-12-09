"""Builds the process-wide grading engine from settings (once, at startup)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from ..core.cache import MemoryResultCache, RedisEmbeddingCache, RedisResultCache, ResultCache
from ..core.config import Settings
from ..ml.embeddings import CachedEmbedder, EmbeddingCache, build_embedder
from ..ml.hybrid import HybridConfig, HybridGrader
from ..ml.llm.factory import build_judge
from ..ml.rubric import RubricConfig

log = logging.getLogger(__name__)


@dataclass
class Engine:
    grader: HybridGrader
    embedder: CachedEmbedder
    cache: ResultCache
    version: (
        str  # changes whenever the models change, so cached results are not reused across versions
    )


def build_engine(settings: Settings) -> Engine:
    emb_cache: EmbeddingCache | None = (
        RedisEmbeddingCache(settings.redis_url, settings.cache_ttl_seconds)
        if settings.redis_url
        else None
    )
    embedder = build_embedder(settings.embedder, settings.sbert_model, emb_cache)
    classical, fusion = HybridGrader.load_artifacts(settings.model_dir)
    judge = build_judge(settings)
    w = settings.weights
    config = HybridConfig(
        weights={
            "classical": w.classical,
            "semantic": w.semantic,
            "rubric": w.rubric,
            "llm": w.llm,
        },
        review_confidence_threshold=settings.review_confidence_threshold,
        borderline_margin=settings.review_borderline_margin,
        pass_mark_fraction=settings.pass_mark_fraction,
        rubric=RubricConfig(),
    )
    grader = HybridGrader(
        embedder,
        classical=classical,
        judge=judge,
        fusion=fusion if settings.fusion == "learned" else None,
        config=config,
    )
    cache: ResultCache = (
        RedisResultCache(settings.redis_url) if settings.redis_url else MemoryResultCache()
    )
    version = "|".join(
        [
            embedder.name,
            "classical" if classical else "-",
            "fusion" if grader.fusion else "-",
            f"{judge.provider}:{judge.model}" if judge else "-",
        ]
    )
    log.info(
        "grading engine ready",
        extra={
            "embedder": embedder.name,
            "classical": classical is not None,
            "fusion": settings.fusion if fusion else "weighted",
            "llm": settings.llm_provider,
        },
    )
    return Engine(grader, embedder, cache, version)
