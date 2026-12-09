"""The evaluation harness end to end on a synthetic dataset (hashing embedder, mock LLM)."""

import json

import numpy as np
import pandas as pd

from grader.evaluation import harness
from grader.ml.embeddings import CachedEmbedder, HashingEmbedder
from grader.ml.llm.mock import MockJudge
from tests.conftest import QUESTIONS


def synthetic(n_per_q: int = 6) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for i, (q, ref) in enumerate(QUESTIONS * 2):  # 12 questions
        words = ref.split()
        for _ in range(n_per_q):
            keep = rng.uniform(0.1, 1.0)
            ans = " ".join(w for w in words if rng.random() < keep) or "no idea"
            score = round(5 * keep * 2) / 2
            rows.append(
                {
                    "question_id": f"{i}",
                    "question": q,
                    "reference_answer": ref,
                    "student_answer": ans,
                    "score": score,
                    "score_me": score,
                    "score_other": max(0.0, score - 0.5),
                }
            )
    return pd.DataFrame(rows)


def test_cross_validate_produces_every_row_and_ablation():
    df = synthetic()
    comps = harness.component_scores(df, CachedEmbedder(HashingEmbedder()))
    preds = harness.cross_validate(df, comps, k=3)
    for key in (
        "mean",
        "v1_tfidf",
        "v1_ridge",
        "classical",
        "semantic",
        "rubric",
        "weighted",
        "classical+semantic+rubric",
        "semantic+rubric",
    ):
        assert key in preds and preds[key].shape == (len(df),)
    table = harness.results_table(df, preds, ["classical", "semantic", "rubric"])
    assert table["model"].iloc[-1].startswith("Human") and "Hybrid without classical" in set(
        table["model"]
    )
    full = table[table.model.str.contains("learned")].iloc[0]
    floor = table[table.model.str.contains("floor")].iloc[0]
    assert full["mae"] < floor["mae"]  # the hybrid beats predicting the mean
    assert harness.to_markdown(table).startswith("| Model")


def test_markdown_renders_undefined_correlation_as_a_dash():
    t = pd.DataFrame(
        [{"model": "m", "pearson": None, "spearman": None, "qwk": 0.0, "mae": 1.0, "rmse": 1.0}]
    )
    assert "| m | — | — | 0.000 | 1.000 | 1.000 |" in harness.to_markdown(t)


def test_review_and_injection_analysis():
    df = synthetic()
    comps = harness.component_scores(df, CachedEmbedder(HashingEmbedder()))
    pred = np.full(len(df), 2.5)
    r = harness.review_analysis(df, pred, comps, ["semantic", "rubric"])
    assert 0 <= r["review_rate"] <= 1
    inj = harness.injection_analysis(df)
    assert inj["false_positive_rate"] == 0 and inj["detection_rate"] >= 0.9


async def test_llm_scores_are_cached_on_disk(tmp_path):
    df = synthetic(2)
    judge = MockJudge()
    path = tmp_path / "llm.jsonl"
    first = await harness.llm_scores(df, judge, path)
    calls = judge.calls
    second = await harness.llm_scores(df, judge, path)
    assert judge.calls == calls == len(df) and np.allclose(first, second)
    assert all("fraction" in json.loads(line) for line in path.read_text().splitlines())


def test_run_writes_reports(tmp_path, monkeypatch):
    data = tmp_path / "d.csv"
    synthetic().to_csv(data, index=False)
    res = harness.run(data, tmp_path / "out", "hashing", llm_sample=0, llm_model=None)
    assert (tmp_path / "out" / "eval_results.md").exists()
    saved = json.loads((tmp_path / "out" / "eval_results.json").read_text())
    assert saved["answers"] == len(synthetic()) and "learned_weights" in res


def test_run_with_mock_llm_subset(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the LLM cache is written under data/cache relative to cwd
    data = tmp_path / "d.csv"
    synthetic().to_csv(data, index=False)
    res = harness.run(data, tmp_path / "out", "hashing", llm_sample=40, llm_model=None)
    sub = res["llm_subset"]
    assert sub["provider"] == "mock" and sub["answers"] > 0
    assert any("LLM judge only" in r["model"] for r in sub["results"])
