"""Aggregates for the teacher dashboard."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Role, User
from ..repositories import SubmissionRepository
from ..schemas import AnalyticsOut, Histogram


class AnalyticsService:
    def __init__(self, session: AsyncSession) -> None:
        self.subs = SubmissionRepository(session)

    async def summary(self, user: User, question_id: int | None = None) -> AnalyticsOut:
        owner = None if user.role == Role.admin else user.id
        rows = await self.subs.for_analytics(owner, question_id)
        bins = [round(x, 1) for x in np.linspace(0, 1, 11)]
        if not rows:
            return AnalyticsOut(
                submissions=0,
                graded=0,
                mean_score_fraction=None,
                review_rate=None,
                override_rate=None,
                mean_override_delta=None,
                injection_flags=0,
                score_histogram=Histogram(bins=bins, counts=[0] * 10),
                per_point_coverage={},
            )
        fractions = np.array(
            [
                (r.final_score if r.final_score is not None else r.auto_score or 0) / r.max_marks
                for r in rows
            ]
        )
        overridden = [r for r in rows if r.override_reason]
        counts, _ = np.histogram(np.clip(fractions, 0, 1), bins=bins)
        coverage: dict[str, list[int]] = defaultdict(list)
        for r in rows:
            for p in r.breakdown:
                coverage[p["text"][:80]].append(int(p["status"] == "covered"))
        return AnalyticsOut(
            submissions=len(rows),
            graded=sum(r.final_score is not None for r in rows),
            mean_score_fraction=round(float(fractions.mean()), 3),
            review_rate=round(sum(r.needs_review for r in rows) / len(rows), 3),
            override_rate=round(len(overridden) / len(rows), 3),
            mean_override_delta=(
                round(
                    float(
                        np.mean([(r.final_score or 0) - (r.auto_score or 0) for r in overridden])
                    ),
                    3,
                )
                if overridden
                else None
            ),
            injection_flags=sum(r.injection_flagged for r in rows),
            score_histogram=Histogram(bins=bins, counts=[int(c) for c in counts]),
            per_point_coverage={k: round(sum(v) / len(v), 3) for k, v in coverage.items()},
        )
