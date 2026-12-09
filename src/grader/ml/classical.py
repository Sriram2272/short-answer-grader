"""Classical graders (v1): each fits on a training frame and predicts a 0-5 score per row."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import FEATURE_NAMES, FeatureBuilder, FloatArray

MAX_SCORE = 5.0


class Grader(Protocol):
    name: str

    def fit(self, df: pd.DataFrame) -> Grader: ...

    def predict(self, df: pd.DataFrame) -> FloatArray: ...


class MeanGrader:
    """Predicts the training mean for everyone: the floor any model must beat."""

    name = "mean (floor)"

    def __init__(self) -> None:
        self.mean = 0.0

    def fit(self, df: pd.DataFrame) -> MeanGrader:
        self.mean = float(df["score"].mean())
        return self

    def predict(self, df: pd.DataFrame) -> FloatArray:
        return np.full(len(df), self.mean)


class FeatureGrader:
    """A regressor over FeatureBuilder's features, optionally restricted to some of them."""

    def __init__(self, name: str, regressor: Any, use: list[str] | None = None) -> None:
        self.name = name
        self.regressor = regressor
        self.cols = [FEATURE_NAMES.index(f) for f in (use or FEATURE_NAMES)]
        self.fb: FeatureBuilder | None = None

    def fit(self, df: pd.DataFrame) -> FeatureGrader:
        self.fb = FeatureBuilder()
        self.regressor.fit(self.fb.fit_transform(df)[:, self.cols], df["score"])
        return self

    def features(self, df: pd.DataFrame) -> FloatArray:
        if self.fb is None:
            raise RuntimeError(f"{self.name}: predict called before fit")
        return self.fb.transform_df(df)[:, self.cols]

    def predict(self, df: pd.DataFrame) -> FloatArray:
        out = np.asarray(self.regressor.predict(self.features(df)), dtype=float)
        clipped: FloatArray = np.clip(out, 0.0, MAX_SCORE)
        return clipped

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> FeatureGrader:
        obj = joblib.load(path)  # trusted artifact produced by `make train`
        if not isinstance(obj, FeatureGrader):
            raise TypeError(f"{path} does not contain a FeatureGrader")
        return obj


def gradient_boosting() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=200, learning_rate=0.05, max_depth=3, min_samples_leaf=20, random_state=0
    )


def all_graders() -> list[Grader]:
    """The v1 comparison table's rows, simplest first."""
    return [
        MeanGrader(),
        FeatureGrader(
            "TF-IDF cosine only", make_pipeline(StandardScaler(), Ridge(1.0)), ["word_tfidf_cos"]
        ),
        FeatureGrader("All features + Ridge", make_pipeline(StandardScaler(), Ridge(1.0))),
        FeatureGrader("All features + Gradient Boosting", gradient_boosting()),
    ]


def best_grader() -> FeatureGrader:
    """The v1 production model, used as the classical component of the hybrid grader."""
    return FeatureGrader("All features + Gradient Boosting", gradient_boosting())
