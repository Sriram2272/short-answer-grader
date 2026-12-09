"""Evaluation harness: every grader and every component ablation, on question-grouped folds.

Protocol (unchanged from v1, so the numbers are comparable): 5-fold cross-validation grouped by
question, so every prediction is for a question no part of the model saw in training.

Stacking without leakage: inside each outer training fold, the classical model's scores used to
train the fusion are themselves out-of-fold (inner grouped CV); the classical model is then refit on
the whole outer training fold to score the held-out questions.

    python -m grader.evaluation.harness                      # all non-LLM rows
    python -m grader.evaluation.harness --llm-sample 300     # + LLM judge on a fixed sample (costs money)
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from ..core.config import get_settings
from ..core.logging import configure_logging
from ..ml.classical import MAX_SCORE, all_graders, best_grader
from ..ml.embeddings import CachedEmbedder, build_embedder, cosine_rows
from ..ml.guard import detect_injection
from ..ml.hybrid import COMPONENTS, HybridConfig, LearnedFusion, weighted_fusion
from ..ml.llm.base import JudgeRequest, LLMJudge
from ..ml.rubric import derive_points, score_rubric
from .data import DEFAULT_PATH, download_mohler, folds_by_question, load
from .metrics import report

log = logging.getLogger(__name__)
ADVERSARIAL_PATH = Path("data/adversarial_answers.csv")

# Display names for every row of the results table.
LABELS = {
    "mean": "Predict the mean (floor)",
    "v1_tfidf": "v1: TF-IDF cosine only",
    "v1_ridge": "v1: all features + Ridge",
    "classical": "v1: all features + Gradient Boosting (classical component)",
    "semantic": "Semantic only (SBERT cosine, calibrated)",
    "rubric": "Rubric coverage only (calibrated)",
    "llm": "LLM judge only (calibrated)",
}


@dataclass
class ComponentTable:
    frame: pd.DataFrame  # one column per component, raw values the fusion is trained on
    fold_of: np.ndarray


def component_scores(df: pd.DataFrame, embedder: CachedEmbedder) -> pd.DataFrame:
    """Semantic cosine and derived-rubric coverage for every row (no training involved)."""
    unique = sorted(set(df["reference_answer"]) | set(df["student_answer"]))
    embedder.encode(unique)  # warm the cache in one batch
    ref = embedder.encode(list(df["reference_answer"]))
    ans = embedder.encode(list(df["student_answer"]))
    cosine = cosine_rows(ref, ans)
    cosine[df["student_answer"].str.strip().eq("").to_numpy()] = 0.0
    rubric = []
    for r in df.itertuples():
        points = derive_points(str(r.reference_answer), MAX_SCORE)
        rubric.append(
            score_rubric(points, str(r.student_answer), embedder, str(r.question)).fraction
        )
    return pd.DataFrame({"semantic": cosine, "rubric": rubric}, index=df.index)


def classical_oof(train: pd.DataFrame, k: int = 4) -> np.ndarray:
    """Out-of-fold classical predictions (as fractions) for the rows of ``train``."""
    out = np.zeros(len(train))
    groups = train["question_id"]
    for tr, te in GroupKFold(n_splits=min(k, groups.nunique())).split(train, groups=groups):
        out[te] = best_grader().fit(train.iloc[tr]).predict(train.iloc[te]) / MAX_SCORE
    return out


def _row_key(r: Any) -> str:
    return hashlib.sha256(
        f"{r.question}\x00{r.reference_answer}\x00{r.student_answer}".encode()
    ).hexdigest()[:24]


async def llm_scores(
    df: pd.DataFrame, judge: LLMJudge, cache_path: Path, concurrency: int = 4
) -> pd.Series:
    """LLM judge fraction per row, cached on disk (JSONL) so a rerun never pays twice."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache: dict[str, float] = {}
    if cache_path.exists():  # noqa: ASYNC240 - one read at start of a CLI run
        for line in cache_path.read_text(encoding="utf-8").splitlines():  # noqa: ASYNC240
            rec = json.loads(line)
            cache[rec["key"]] = rec["fraction"]
    sem = asyncio.Semaphore(concurrency)
    todo = [r for r in df.itertuples() if _row_key(r) not in cache]
    log.info("llm scoring", extra={"cached": len(df) - len(todo), "to_call": len(todo)})

    async def one(r: Any) -> None:
        async with sem:
            points = derive_points(r.reference_answer, MAX_SCORE)
            res = await judge.judge(
                JudgeRequest(r.question, r.reference_answer, r.student_answer, points, MAX_SCORE)
            )
            cache[_row_key(r)] = res.fraction
            with cache_path.open("a", encoding="utf-8") as f:
                f.write(
                    json.dumps({"key": _row_key(r), "fraction": res.fraction, "model": res.model})
                    + "\n"
                )

    results = await asyncio.gather(*(one(r) for r in todo), return_exceptions=True)
    failures = [e for e in results if isinstance(e, BaseException)]
    if failures:
        log.warning("llm failures", extra={"count": len(failures), "first": repr(failures[0])})
    return pd.Series([cache.get(_row_key(r), np.nan) for r in df.itertuples()], index=df.index)


def cross_validate(
    df: pd.DataFrame, comps: pd.DataFrame, k: int = 5, with_v1: bool = True
) -> dict[str, np.ndarray]:
    """Out-of-fold predictions (0-5) for the v1 graders, each component and every fusion subset.

    If ``comps`` already has a ``classical`` column (out-of-fold scores from the full dataset), it is
    used as is; otherwise the classical model is trained inside each fold (with inner OOF for the
    fusion's training rows).
    """
    precomputed = "classical" in comps.columns
    cols = [c for c in COMPONENTS if c in comps.columns or c == "classical"]
    preds: dict[str, np.ndarray] = {"weighted": np.zeros(len(df))}
    v1 = {g.name: g for g in all_graders()}
    v1_keys = {
        "mean (floor)": "mean",
        "TF-IDF cosine only": "v1_tfidf",
        "All features + Ridge": "v1_ridge",
    }
    if with_v1:
        preds |= {key: np.zeros(len(df)) for key in v1_keys.values()}
    for tr, te in folds_by_question(df, k):
        train, test = df.iloc[tr], df.iloc[te]
        if with_v1:
            for name, key in v1_keys.items():
                preds[key][te] = v1[name].fit(train).predict(test)
        X_tr = comps.iloc[tr].copy()
        X_te = comps.iloc[te].copy()
        if not precomputed:
            X_tr["classical"] = classical_oof(train)
            X_te["classical"] = best_grader().fit(train).predict(test) / MAX_SCORE
        fusion = LearnedFusion().fit(X_tr[cols], train["score"] / MAX_SCORE)
        for subset in fusion.models:
            name = "+".join(subset)
            preds.setdefault(name, np.zeros(len(df)))[te] = (
                fusion.predict_frame(X_te, subset) * MAX_SCORE
            )
        cfg = HybridConfig()
        for j, (_, row) in enumerate(X_te[cols].iterrows()):
            scores = {c: float(row[c]) for c in cols}
            scores["semantic"] = float(
                np.clip(
                    (scores["semantic"] - cfg.semantic_low)
                    / (cfg.semantic_high - cfg.semantic_low),
                    0,
                    1,
                )
            )
            preds["weighted"][te[j]] = weighted_fusion(scores, cfg.weights) * MAX_SCORE
    return preds


def results_table(df: pd.DataFrame, preds: dict[str, np.ndarray], cols: list[str]) -> pd.DataFrame:
    full = "+".join(c for c in COMPONENTS if c in cols)
    order: list[tuple[str, str]] = [
        ("mean", LABELS["mean"]),
        ("v1_tfidf", LABELS["v1_tfidf"]),
        ("v1_ridge", LABELS["v1_ridge"]),
        *[(c, LABELS[c]) for c in COMPONENTS if c in cols],
    ]
    for c in [c for c in COMPONENTS if c in cols]:
        rest = "+".join(x for x in COMPONENTS if x in cols and x != c)
        if rest and rest != full:
            order.append((rest, f"Hybrid without {c}"))
    order += [
        ("weighted", "Hybrid, fixed weights from config"),
        (full, "**Hybrid, learned fusion (all components)**"),
    ]
    rows = [
        {"model": label, **report(df["score"], preds[key])} for key, label in order if key in preds
    ]
    if {"score_me", "score_other"} <= set(df.columns):
        rows.append(
            {
                "model": "Human grader A vs human grader B",
                **report(df["score_me"], df["score_other"]),
            }
        )
    return pd.DataFrame(rows)


def review_analysis(
    df: pd.DataFrame, pred: np.ndarray, comps: pd.DataFrame, cols: list[str]
) -> dict[str, Any]:
    """Does the review flag pick out the answers the model gets wrong? (No retraining: uses OOF preds.)"""
    cfg = HybridConfig()
    sem = np.clip(
        (comps["semantic"] - cfg.semantic_low) / (cfg.semantic_high - cfg.semantic_low), 0, 1
    )
    parts = [
        sem.to_numpy(),
        comps["rubric"].to_numpy(),
        *([comps["llm"].to_numpy()] if "llm" in cols else []),
    ]
    spread = np.vstack([*parts, pred / MAX_SCORE]).std(axis=0)
    confidence = 1 - np.minimum(1, spread / 0.35)
    short_ref = df["reference_answer"].map(lambda t: len(set(t.lower().split())) < 4).to_numpy()
    confidence = np.where(short_ref, confidence * 0.75, confidence)
    borderline = np.abs(pred / MAX_SCORE - cfg.pass_mark_fraction) < cfg.borderline_margin
    flagged = (confidence < cfg.review_confidence_threshold) | borderline
    err = np.abs(pred - df["score"].to_numpy())
    return {
        "review_rate": round(float(flagged.mean()), 3),
        "mae_flagged": round(float(err[flagged].mean()), 3) if flagged.any() else None,
        "mae_auto": round(float(err[~flagged].mean()), 3) if (~flagged).any() else None,
        "share_of_large_errors_flagged": (
            round(float(flagged[err >= 1.5].mean()), 3) if (err >= 1.5).any() else None
        ),
        "large_error_threshold": 1.5,
    }


def injection_analysis(df: pd.DataFrame) -> dict[str, Any]:
    benign = df["student_answer"].map(lambda t: detect_injection(t).flagged)
    out: dict[str, Any] = {
        "benign_answers": len(df),
        "false_positive_rate": round(float(benign.mean()), 4),
        "false_positive_examples": df.loc[benign, "student_answer"].head(5).tolist(),
    }
    if ADVERSARIAL_PATH.exists():
        adv = pd.read_csv(ADVERSARIAL_PATH)
        hits = adv["answer"].map(lambda t: detect_injection(t).flagged)
        out |= {
            "adversarial_answers": len(adv),
            "detection_rate": round(float(hits.mean()), 4),
            "missed_examples": adv.loc[~hits, "answer"].tolist(),
        }
    return out


def to_markdown(table: pd.DataFrame) -> str:
    cols = ["model", "pearson", "spearman", "qwk", "mae", "rmse"]
    fmt = table[cols].copy()
    head = "| Model | Pearson ↑ | Spearman ↑ | QWK ↑ | MAE ↓ | RMSE ↓ |\n|---|---:|---:|---:|---:|---:|"
    lines = [head]
    for r in fmt.itertuples(index=False):
        vals = [
            "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.3f}"
            for v in r[1:]
        ]
        lines.append(f"| {r[0]} | " + " | ".join(vals) + " |")
    return "\n".join(lines)


def run(
    data: Path, out: Path, embedder_kind: str, llm_sample: int, llm_model: str | None
) -> dict[str, Any]:
    settings = get_settings()
    t0 = time.time()
    df = load(download_mohler(data) if data == DEFAULT_PATH else data)
    embedder = build_embedder(embedder_kind, settings.sbert_model)
    comps = component_scores(df, embedder)
    result: dict[str, Any] = {
        "dataset": str(data),
        "answers": len(df),
        "questions": int(df["question_id"].nunique()),
        "embedder": embedder.name,
        "protocol": "5-fold CV grouped by question",
    }
    preds = cross_validate(df, comps)
    cols = ["classical", "semantic", "rubric"]
    table = results_table(df, preds, cols)
    full = "+".join(cols)
    classical_full = classical_oof(df, k=5)  # grouped OOF over all data: honest for every row
    fusion = LearnedFusion().fit(
        comps.assign(classical=classical_full)[cols], df["score"] / MAX_SCORE
    )
    result |= {
        "results": table.to_dict("records"),
        "learned_weights": fusion.weights()[full],
        "review": review_analysis(df, preds[full], comps, cols),
        "injection": injection_analysis(df),
    }
    md = ["## Main results (all answers)", "", to_markdown(table), ""]

    if llm_sample > 0:
        from ..ml.llm.factory import build_judge

        judge = build_judge(
            settings.model_copy(update={"llm_model": llm_model} if llm_model else {})
        )
        if judge is None:
            raise SystemExit("--llm-sample needs LLM_PROVIDER set (and its API key)")
        sample = df.groupby("question_id", group_keys=False).apply(
            lambda g: g.sample(
                min(len(g), max(1, round(llm_sample * len(g) / len(df)))), random_state=0
            )
        )
        llm = asyncio.run(llm_scores(sample, judge, Path(f"data/cache/llm_{judge.model}.jsonl")))
        ok = llm.notna()
        idx = sample.index[ok]
        sub = sample[ok].reset_index(drop=True)
        sub_comps = comps.loc[idx].reset_index(drop=True)
        sub_comps["classical"] = classical_full[df.index.get_indexer(idx)]
        sub_comps["llm"] = llm[ok].to_numpy()
        sub_preds = cross_validate(sub, sub_comps, with_v1=False)
        sub_cols = ["classical", "semantic", "rubric", "llm"]
        sub_table = results_table(sub, sub_preds, sub_cols)
        result["llm_subset"] = {
            "provider": judge.provider,
            "model": judge.model,
            "answers": len(sub),
            "questions": int(sub["question_id"].nunique()),
            "failed_calls": int((~ok).sum()),
            "results": sub_table.to_dict("records"),
            "review": review_analysis(sub, sub_preds["+".join(sub_cols)], sub_comps, sub_cols),
        }
        md += [
            f"## With the LLM judge ({judge.model}, stratified sample of {len(sub)} answers)",
            "",
            to_markdown(sub_table),
            "",
        ]

    result["seconds"] = round(time.time() - t0, 1)
    out.mkdir(parents=True, exist_ok=True)
    (out / "eval_results.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    (out / "eval_results.md").write_text("\n".join(md), encoding="utf-8")
    return result


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--data", type=Path, default=DEFAULT_PATH)
    p.add_argument("--out", type=Path, default=Path("reports"))
    p.add_argument("--embedder", choices=["sbert", "hashing"], default="sbert")
    p.add_argument("--llm-sample", type=int, default=0, help="answers to grade with the LLM judge")
    p.add_argument("--llm-model", default=None)
    a = p.parse_args()
    configure_logging("INFO", json_output=False)
    res = run(a.data, a.out, a.embedder, a.llm_sample, a.llm_model)
    print((a.out / "eval_results.md").read_text(encoding="utf-8"))
    print(json.dumps({k: res[k] for k in ("learned_weights", "review", "seconds")}, indent=2))


if __name__ == "__main__":
    main()
