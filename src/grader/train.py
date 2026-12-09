"""Train the production artifacts the API loads: the classical model and the learned fusion.

    python -m grader.train [--data data/raw/mohler.csv] [--out artifacts] [--embedder sbert]

The fusion is trained on out-of-fold classical scores (grouped by question), the same way the
evaluation harness does it, so its weights are not fitted to a classical model's training error.
The LLM component is not part of the saved fusion unless ``--llm-sample`` scores are available; at
grading time a missing component simply selects the fusion model trained without it.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .core.config import get_settings
from .core.logging import configure_logging
from .evaluation.data import DEFAULT_PATH, download_mohler, load
from .evaluation.harness import classical_oof, component_scores
from .ml.classical import MAX_SCORE, best_grader
from .ml.embeddings import build_embedder
from .ml.hybrid import HybridGrader, LearnedFusion


def train(data: Path, out: Path, embedder_kind: str) -> dict[str, object]:
    settings = get_settings()
    df = load(download_mohler(data) if data == DEFAULT_PATH else data)
    embedder = build_embedder(embedder_kind, settings.sbert_model)
    comps = component_scores(df, embedder)
    comps["classical"] = classical_oof(df, k=5)
    fusion = LearnedFusion().fit(
        comps[["classical", "semantic", "rubric"]], df["score"] / MAX_SCORE
    )
    classical = best_grader().fit(df)
    HybridGrader(embedder, classical=classical, fusion=fusion).save(out)
    meta = {
        "answers": len(df),
        "embedder": embedder.name,
        "weights": fusion.weights()["classical+semantic+rubric"],
    }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--data", type=Path, default=DEFAULT_PATH)
    p.add_argument("--out", type=Path, default=Path("artifacts"))
    p.add_argument("--embedder", choices=["sbert", "onnx", "hashing"], default="sbert")
    a = p.parse_args()
    configure_logging("INFO", json_output=False)
    print(json.dumps(train(a.data, a.out, a.embedder), indent=2))


if __name__ == "__main__":
    main()
