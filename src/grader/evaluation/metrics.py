"""Agreement between predicted and human scores."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.stats import pearsonr, spearmanr
from sklearn.metrics import cohen_kappa_score, mean_absolute_error, mean_squared_error

METRIC_NAMES: Sequence[str] = ("pearson", "spearman", "qwk", "mae", "rmse")


def to_half_points(x: ArrayLike, max_score: float = 5.0) -> NDArray[np.float64]:
    """Clip to [0, max] and round to the 0.5 steps the Mohler graders' average uses."""
    out: NDArray[np.float64] = (
        np.rint(np.clip(np.asarray(x, dtype=np.float64), 0, max_score) * 2) / 2
    )
    return out


def _corr(kind: str, a: NDArray[np.float64], b: NDArray[np.float64]) -> float | None:
    """Correlation, or None when either side is constant (undefined, not zero)."""
    if len(a) < 2 or a.std() == 0 or b.std() == 0:
        return None
    r = pearsonr(a, b)[0] if kind == "pearson" else spearmanr(a, b)[0]
    return None if math.isnan(float(r)) else round(float(r), 3)


def report(y_true: ArrayLike, y_pred: ArrayLike, max_score: float = 5.0) -> dict[str, float | None]:
    """Pearson, Spearman, quadratic weighted kappa on half-point bands, MAE and RMSE.

    Correlations are ``None`` (JSON null) when undefined, never NaN, so reports stay valid JSON.
    """
    t = np.asarray(y_true, dtype=float)
    p = np.clip(np.asarray(y_pred, dtype=float), 0, max_score)
    bands = list(range(int(max_score * 2) + 1))
    qwk = cohen_kappa_score(
        (to_half_points(t, max_score) * 2).astype(int),
        (to_half_points(p, max_score) * 2).astype(int),
        weights="quadratic",
        labels=bands,
    )
    return {
        "pearson": _corr("pearson", t, p),
        "spearman": _corr("spearman", t, p),
        "qwk": round(float(np.nan_to_num(qwk)), 3),
        "mae": round(float(mean_absolute_error(t, p)), 3),
        "rmse": round(float(np.sqrt(mean_squared_error(t, p))), 3),
    }
