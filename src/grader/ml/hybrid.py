"""The hybrid grader: four components, one fused score, a confidence and a human-review decision.

Components, each expressed as a fraction of the maximum marks:

* ``classical``: the v1 feature model (TF-IDF, LSA, concept coverage, gradient boosting).
* ``semantic``: cosine between sentence embeddings of the reference and the answer.
* ``rubric``: per-point rubric coverage (``rubric.score_rubric``).
* ``llm``: the LLM judge's rubric-based grade (optional; provider-agnostic).

Fusion is either *learned* (a non-negative linear model per available component subset, trained on
out-of-fold component scores, so its coefficients are interpretable weights) or *weighted* (fixed
weights from configuration, normalised over the components that produced a score).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray
from sklearn.linear_model import Ridge

from ..core.errors import LLMUnavailable
from .classical import FeatureGrader
from .embeddings import Embedder, cosine_rows
from .guard import InjectionReport, detect_injection
from .llm.base import JudgeRequest, JudgeResult, LLMJudge
from .rubric import RubricConfig, RubricPoint, RubricResult, derive_points, score_rubric
from .text import concepts

log = logging.getLogger(__name__)

COMPONENTS: tuple[str, ...] = ("classical", "semantic", "rubric", "llm")
MOHLER_MAX = 5.0


@dataclass(frozen=True)
class HybridConfig:
    weights: Mapping[str, float] = field(
        default_factory=lambda: {"classical": 0.35, "semantic": 0.20, "rubric": 0.25, "llm": 0.20}
    )
    semantic_low: float = 0.20  # cosine mapped to 0 in weighted mode
    semantic_high: float = 0.90  # cosine mapped to 1 in weighted mode
    review_confidence_threshold: float = 0.6
    borderline_margin: float = 0.05  # fraction of max marks either side of the pass mark
    pass_mark_fraction: float = 0.5
    disagreement_threshold: float = 0.40
    mark_step: float = 0.25
    rubric: RubricConfig = field(default_factory=RubricConfig)


@dataclass
class GradeInput:
    question: str
    reference_answer: str
    answer: str
    max_marks: float = 5.0
    rubric: Sequence[RubricPoint] | None = None
    context: Sequence[str] = ()


@dataclass
class GradeResult:
    score: float
    max_marks: float
    fraction: float
    components: dict[str, float | None]
    semantic_cosine: float
    rubric: RubricResult
    llm: JudgeResult | None
    feedback: list[str]
    confidence: float
    needs_review: bool
    review_reasons: list[str]
    injection: InjectionReport
    fusion: str


class LearnedFusion:
    """One non-negative ridge model per subset of components seen in training."""

    def __init__(self, alpha: float = 1.0) -> None:
        self.alpha = alpha
        self.models: dict[tuple[str, ...], Ridge] = {}

    def fit(self, X: pd.DataFrame, y_fraction: ArrayLike) -> LearnedFusion:
        """Fit a model for every non-empty subset of the components present in ``X``.

        At grading time a component can be missing (no trained classical model, LLM down or
        disabled); the subset model trained without it is then used, never a model with a hole.
        """
        cols = [c for c in COMPONENTS if c in X.columns and X[c].notna().all()]
        y = np.asarray(y_fraction, dtype=float)
        for k in range(1, len(cols) + 1):
            for subset in combinations(cols, k):
                self.models[subset] = Ridge(alpha=self.alpha, positive=True).fit(
                    X[list(subset)].to_numpy(dtype=float), y
                )
        return self

    def available(self, present: Sequence[str]) -> bool:
        return tuple(c for c in COMPONENTS if c in present) in self.models

    def predict(self, scores: Mapping[str, float]) -> float:
        key = tuple(c for c in COMPONENTS if c in scores)
        model = self.models[key]
        x = np.array([[scores[c] for c in key]], dtype=float)
        return float(np.clip(model.predict(x)[0], 0.0, 1.0))

    def weights(self) -> dict[str, dict[str, float]]:
        """Learned coefficients per subset: the interpretable 'weights' of each component."""
        return {
            "+".join(k): {
                **{c: round(float(w), 4) for c, w in zip(k, m.coef_, strict=True)},
                "intercept": round(float(m.intercept_), 4),
            }
            for k, m in self.models.items()
        }

    def predict_frame(self, X: pd.DataFrame, cols: Sequence[str]) -> NDArray[np.float64]:
        key = tuple(c for c in COMPONENTS if c in cols)
        out: NDArray[np.float64] = np.clip(
            self.models[key].predict(X[list(key)].to_numpy(dtype=float)), 0.0, 1.0
        )
        return out


def weighted_fusion(scores: Mapping[str, float], weights: Mapping[str, float]) -> float:
    total = sum(weights.get(c, 0.0) for c in scores)
    if total <= 0:
        return float(np.mean(list(scores.values()))) if scores else 0.0
    return float(sum(weights.get(c, 0.0) * v for c, v in scores.items()) / total)


class HybridGrader:
    def __init__(
        self,
        embedder: Embedder,
        classical: FeatureGrader | None = None,
        judge: LLMJudge | None = None,
        fusion: LearnedFusion | None = None,
        config: HybridConfig | None = None,
    ) -> None:
        self.embedder = embedder
        self.classical = classical
        self.judge = judge
        self.fusion = fusion
        self.config = config or HybridConfig()

    # ---- persistence -------------------------------------------------------------------------
    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        if self.classical is not None:
            self.classical.save(d / "classical.joblib")
        if self.fusion is not None:
            joblib.dump(self.fusion, d / "fusion.joblib")

    @staticmethod
    def load_artifacts(directory: str | Path) -> tuple[FeatureGrader | None, LearnedFusion | None]:
        d = Path(directory)
        classical = (
            FeatureGrader.load(d / "classical.joblib")
            if (d / "classical.joblib").exists()
            else None
        )
        fusion = joblib.load(d / "fusion.joblib") if (d / "fusion.joblib").exists() else None
        return classical, fusion

    # ---- components --------------------------------------------------------------------------
    def semantic_cosine(self, reference: str, answer: str) -> float:
        if not answer.strip() or not reference.strip():
            return 0.0
        v = self.embedder.encode([reference, answer])
        return float(cosine_rows(v[:1], v[1:])[0])

    def _semantic_fraction(self, cos: float) -> float:
        lo, hi = self.config.semantic_low, self.config.semantic_high
        return float(np.clip((cos - lo) / (hi - lo), 0.0, 1.0))

    def _classical_fraction(self, inp: GradeInput) -> float | None:
        if self.classical is None:
            return None
        row = pd.DataFrame(
            [
                {
                    "question": inp.question,
                    "reference_answer": inp.reference_answer,
                    "student_answer": inp.answer,
                }
            ]
        )
        return float(self.classical.predict(row)[0]) / MOHLER_MAX

    def _local_components(
        self, inp: GradeInput, points: list[RubricPoint]
    ) -> tuple[float, RubricResult, dict[str, float]]:
        """The components that run locally (everything but the LLM)."""
        cosine = self.semantic_cosine(inp.reference_answer, inp.answer)
        rubric = score_rubric(points, inp.answer, self.embedder, inp.question, self.config.rubric)
        scores: dict[str, float] = {
            "semantic": self._semantic_fraction(cosine),
            "rubric": rubric.fraction,
        }
        if (c := self._classical_fraction(inp)) is not None:
            scores["classical"] = c
        return cosine, rubric, scores

    def _fuse(self, scores: dict[str, float], cosine: float) -> tuple[float, str]:
        if self.fusion is not None and self.fusion.available(list(scores)):
            learned = dict(scores)
            if "semantic" in learned:
                learned["semantic"] = cosine  # the learned model was trained on raw cosine
            return self.fusion.predict(learned), "learned"
        return weighted_fusion(scores, self.config.weights), "weighted"

    # ---- grading -----------------------------------------------------------------------------
    async def grade(self, inp: GradeInput) -> GradeResult:
        cfg = self.config
        points = (
            list(inp.rubric) if inp.rubric else derive_points(inp.reference_answer, inp.max_marks)
        )
        max_marks = float(sum(p.marks for p in points)) or inp.max_marks
        injection = detect_injection(inp.answer)
        reasons: list[str] = []

        if not inp.answer.strip():
            empty = score_rubric(points, "", self.embedder, inp.question, cfg.rubric)
            return GradeResult(
                score=0.0,
                max_marks=max_marks,
                fraction=0.0,
                components={c: 0.0 for c in COMPONENTS if c != "llm"} | {"llm": None},
                semantic_cosine=0.0,
                rubric=empty,
                llm=None,
                feedback=["No answer was given."],
                confidence=1.0,
                needs_review=False,
                review_reasons=[],
                injection=injection,
                fusion="none",
            )

        # Embedding and sklearn inference are CPU-bound: run them off the event loop.
        cosine, rubric, scores = await asyncio.to_thread(self._local_components, inp, points)

        llm: JudgeResult | None = None
        if self.judge is not None and not injection.flagged:
            try:
                llm = await self.judge.judge(
                    JudgeRequest(
                        inp.question,
                        inp.reference_answer,
                        inp.answer,
                        points,
                        max_marks,
                        inp.context,
                    )
                )
            except LLMUnavailable as e:
                log.warning(
                    "llm judge unavailable, grading without it", extra={"reason": e.message}
                )
                reasons.append(f"LLM judge unavailable ({e.message}); graded without it")
        if llm is not None:
            others = float(np.mean(list(scores.values())))
            if llm.injection_suspected:
                injection = InjectionReport(True, [*injection.reasons, "flagged_by_llm"])
            elif llm.fraction - others > cfg.disagreement_threshold:
                reasons.append("LLM awarded far more than the other components support")
            elif abs(llm.fraction - others) > cfg.disagreement_threshold:
                reasons.append("LLM and the other components disagree")
            if not injection.flagged:
                scores["llm"] = llm.fraction
        if injection.flagged:
            reasons.insert(
                0, f"possible prompt injection ({', '.join(injection.reasons)}); LLM score not used"
            )

        fraction, fusion_kind = self._fuse(scores, cosine)
        score = min(
            max_marks, round(round(fraction * max_marks / cfg.mark_step) * cfg.mark_step, 4)
        )

        values = np.array(list(scores.values()))
        agreement = 1.0 - min(1.0, float(values.std()) / 0.35) if len(values) > 1 else 0.5
        confidence = (
            0.7 * agreement + 0.3 * llm.confidence
            if llm is not None and "llm" in scores
            else agreement
        )
        if len(concepts(inp.reference_answer)) < 3:
            confidence *= 0.75
            reasons.append("reference answer is very short, so similarity evidence is weak")
        if injection.flagged:
            confidence = min(confidence, 0.3)
        if abs(fraction - cfg.pass_mark_fraction) < cfg.borderline_margin:
            reasons.append("score is within the borderline band around the pass mark")
        confidence = round(float(np.clip(confidence, 0.0, 1.0)), 3)
        if confidence < cfg.review_confidence_threshold:
            reasons.append(f"low confidence ({confidence:.2f})")
        hard = ("injection", "borderline", "far more", "disagree", "low confidence")
        needs_review = any(h in r for r in reasons for h in hard)

        feedback = [p.feedback for p in rubric.points]
        if llm is not None and "llm" in scores and llm.feedback:
            feedback.append(f"Examiner comment: {llm.feedback}")
        return GradeResult(
            score=score,
            max_marks=max_marks,
            fraction=round(fraction, 4),
            components={c: (round(scores[c], 4) if c in scores else None) for c in COMPONENTS},
            semantic_cosine=round(cosine, 4),
            rubric=rubric,
            llm=llm,
            feedback=feedback,
            confidence=confidence,
            needs_review=needs_review,
            review_reasons=reasons,
            injection=injection,
            fusion=fusion_kind,
        )
