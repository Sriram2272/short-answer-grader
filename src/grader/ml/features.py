"""Hand-built similarity features between a reference answer and a student answer (the v1 model)."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.sparse import spmatrix
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from .text import concepts, has_negation, stem, tokens

FloatArray = NDArray[np.float64]

FEATURE_NAMES: list[str] = [
    "word_tfidf_cos",
    "char_tfidf_cos",
    "lsa_cos",
    "ref_coverage",
    "ref_coverage_minus_question",
    "answer_precision",
    "length_ratio",
    "log_answer_words",
    "negation_mismatch",
]


def _row_cosine_sparse(a: spmatrix, b: spmatrix) -> FloatArray:
    """Row-wise cosine of two L2-normalised sparse TF-IDF matrices (a dot product)."""
    out: FloatArray = np.asarray(a.multiply(b).sum(axis=1), dtype=np.float64).ravel()
    return out


def _row_cosine_dense(a: FloatArray, b: FloatArray) -> FloatArray:
    num = (a * b).sum(axis=1)
    den = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
    out: FloatArray = np.divide(num, den, out=np.zeros_like(num), where=den > 0)
    return out


def _normalise(text: str) -> str:
    return " ".join(stem(t) for t in tokens(text))


class FeatureBuilder:
    """Fits its vocabularies on training text only; ``transform`` is per row and deterministic."""

    def __init__(self, lsa_dims: int = 100, seed: int = 0) -> None:
        self.word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, preprocessor=_normalise)
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.lsa_dims = lsa_dims
        self.seed = seed
        self.svd: TruncatedSVD | None = None

    def fit(self, df: pd.DataFrame) -> FeatureBuilder:
        corpus = list(df["reference_answer"]) + list(df["student_answer"]) + list(df["question"])
        self.word.fit(corpus)
        self.char.fit(corpus)
        dims = max(2, min(self.lsa_dims, len(self.word.vocabulary_) - 1))
        self.svd = TruncatedSVD(n_components=dims, random_state=self.seed)
        self.svd.fit(self.word.transform(corpus))
        return self

    def transform(
        self, questions: Iterable[str], refs: Iterable[str], answers: Iterable[str]
    ) -> FloatArray:
        if self.svd is None:
            raise RuntimeError("FeatureBuilder.transform called before fit")
        q_list, r_list, a_list = list(questions), list(refs), list(answers)
        wr, wa = self.word.transform(r_list), self.word.transform(a_list)
        word_cos = _row_cosine_sparse(wr, wa)
        char_cos = _row_cosine_sparse(self.char.transform(r_list), self.char.transform(a_list))
        lsa_cos = _row_cosine_dense(self.svd.transform(wr), self.svd.transform(wa))
        rows: list[list[float]] = []
        for i, (q, ref, ans) in enumerate(zip(q_list, r_list, a_list, strict=True)):
            rc, ac, qc = concepts(ref), concepts(ans), concepts(q)
            rc_new = rc - qc  # credit only concepts the question did not already give away
            n_ans, n_ref = len(tokens(ans)), max(len(tokens(ref)), 1)
            rows.append(
                [
                    float(word_cos[i]),
                    float(char_cos[i]),
                    float(lsa_cos[i]),
                    len(rc & ac) / len(rc) if rc else 0.0,
                    len(rc_new & ac) / len(rc_new) if rc_new else 0.0,
                    len(rc & ac) / len(ac) if ac else 0.0,
                    min(n_ans / n_ref, 3.0),
                    float(np.log1p(n_ans)),
                    float(has_negation(ref) != has_negation(ans)),
                ]
            )
        return np.array(rows, dtype=float).reshape(len(rows), len(FEATURE_NAMES))

    def transform_df(self, df: pd.DataFrame) -> FloatArray:
        return self.transform(df["question"], df["reference_answer"], df["student_answer"])

    def fit_transform(self, df: pd.DataFrame) -> FloatArray:
        return self.fit(df).transform_df(df)
