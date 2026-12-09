"""Rubric-based grading: per-point credit with an explanation for every deduction.

A teacher defines key points and the marks each is worth. Each point is matched against the
student's answer two ways, and the evidence is combined:

* semantic: the best cosine between the point and any sentence of the answer (or the whole answer),
  so a paraphrase still earns credit;
* lexical: the share of the point's keywords (or, if none were given, its content words) present.

When a question has no rubric (as in the Mohler dataset), ``derive_points`` splits the reference
answer into sentences/clauses and spreads the marks evenly.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from .embeddings import Embedder
from .text import concepts, sentences, stem, tokens

Status = Literal["covered", "partial", "missing"]
_CLAUSE = re.compile(r",\s+(?:and\s+|then\s+|so\s+)?|\s+and\s+(?=\w+\s+\w+)")


@dataclass(frozen=True)
class RubricPoint:
    id: str
    text: str
    marks: float
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class RubricConfig:
    sem_low: float = 0.30  # cosine at or below this counts as no semantic evidence
    sem_high: float = 0.80  # cosine at or above this counts as full semantic evidence
    semantic_weight: float = 0.6
    covered_at: float = 0.70
    partial_at: float = 0.35
    mark_step: float = 0.25  # awarded marks are rounded to this step


@dataclass
class PointResult:
    point_id: str
    text: str
    marks: float
    awarded: float
    match: float
    semantic: float
    keyword_coverage: float
    status: Status
    missing_keywords: list[str] = field(default_factory=list)
    feedback: str = ""


@dataclass
class RubricResult:
    points: list[PointResult]
    awarded: float
    max_marks: float

    @property
    def fraction(self) -> float:
        return self.awarded / self.max_marks if self.max_marks > 0 else 0.0


def derive_points(
    reference: str, total_marks: float = 5.0, max_points: int = 6
) -> list[RubricPoint]:
    """Split a reference answer into rubric points with equal marks."""
    pieces = sentences(reference)
    if len(pieces) == 1 and len(tokens(reference)) > 14:
        pieces = [p.strip() for p in _CLAUSE.split(reference) if len(tokens(p)) >= 3]
    pieces = [p for p in pieces if concepts(p)] or [reference.strip() or "(empty reference)"]
    if len(pieces) > max_points:  # merge the tail so a long reference does not explode into points
        pieces = [*pieces[: max_points - 1], " ".join(pieces[max_points - 1 :])]
    each = total_marks / len(pieces)
    return [RubricPoint(id=f"p{i + 1}", text=p, marks=each) for i, p in enumerate(pieces)]


def _round_to(x: float, step: float) -> float:
    return round(round(x / step) * step, 4) if step > 0 else x


def _keyword_coverage(
    point: RubricPoint, answer_concepts: set[str], answer_stems: set[str], question: str
) -> tuple[float, list[str]]:
    if point.keywords:
        # Teacher keywords are matched against every answer token, stop words included ("first",
        # "last" are sklearn stop words), and a multi-word keyword needs all of its words.
        kws = [k for k in point.keywords if tokens(k)]
        if not kws:
            return 1.0, []
        missing_kw = [k for k in kws if not {stem(t) for t in tokens(k)} <= answer_stems]
        return 1 - len(missing_kw) / len(kws), missing_kw
    else:
        give_away = concepts(question)
        wanted: dict[str, str] = {}
        for t in tokens(point.text):
            s = stem(t)
            if s in concepts(t) and s not in give_away:
                wanted.setdefault(s, t)
    if not wanted:
        return 1.0, []
    missing = [w for s, w in wanted.items() if s not in answer_concepts]
    return 1 - len(missing) / len(wanted), missing


def score_rubric(
    points: Sequence[RubricPoint],
    answer: str,
    embedder: Embedder,
    question: str = "",
    config: RubricConfig | None = None,
) -> RubricResult:
    cfg = config or RubricConfig()
    max_marks = float(sum(p.marks for p in points))
    if not points:
        return RubricResult([], 0.0, 0.0)
    answer_units = [*sentences(answer), answer] if answer.strip() else []
    if answer_units:
        vecs = embedder.encode([p.text for p in points] + answer_units)
        pv, av = vecs[: len(points)], vecs[len(points) :]
        best = (pv.astype(np.float64) @ av.astype(np.float64).T).max(axis=1)
    else:
        best = np.zeros(len(points))
    ans_concepts = concepts(answer)
    ans_stems = {stem(t) for t in tokens(answer)}
    results: list[PointResult] = []
    for p, cos in zip(points, best, strict=True):
        sem = float(np.clip((cos - cfg.sem_low) / (cfg.sem_high - cfg.sem_low), 0.0, 1.0))
        kw, missing = _keyword_coverage(p, ans_concepts, ans_stems, question)
        match = cfg.semantic_weight * sem + (1 - cfg.semantic_weight) * kw if answer_units else 0.0
        status: Status = (
            "covered"
            if match >= cfg.covered_at
            else "partial" if match >= cfg.partial_at else "missing"
        )
        awarded = p.marks if status == "covered" else _round_to(p.marks * match, cfg.mark_step)
        awarded = 0.0 if status == "missing" else min(awarded, p.marks)
        results.append(
            PointResult(
                point_id=p.id,
                text=p.text,
                marks=p.marks,
                awarded=awarded,
                match=round(match, 3),
                semantic=round(float(cos), 3),
                keyword_coverage=round(kw, 3),
                status=status,
                missing_keywords=missing,
                feedback=_feedback(p, status, awarded, missing),
            )
        )
    return RubricResult(results, round(sum(r.awarded for r in results), 4), max_marks)


def _feedback(p: RubricPoint, status: Status, awarded: float, missing: list[str]) -> str:
    lost = round(p.marks - awarded, 2)
    if status == "covered":
        return f'Covered: "{p.text}" (+{awarded:g}/{p.marks:g}).'
    hint = f" Missing key terms: {', '.join(missing[:6])}." if missing else ""
    if status == "partial":
        return (
            f'Partly covered: "{p.text}". -{lost:g} marks: the idea is only partly expressed.{hint}'
        )
    return f'Not addressed: "{p.text}". -{lost:g} marks.{hint}'
