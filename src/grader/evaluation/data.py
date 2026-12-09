"""Loading short-answer grading data, cleaning it and splitting it by question."""

from __future__ import annotations

import hashlib
import logging
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

log = logging.getLogger(__name__)

REQUIRED = ["question_id", "question", "reference_answer", "student_answer", "score"]

# Mohler et al. (2011) column names -> ours. score_avg is the mean of the two graders.
MOHLER = {"id": "question_id", "desired_answer": "reference_answer", "score_avg": "score"}
MOHLER_URL = (
    "https://raw.githubusercontent.com/gsasikiran/"
    "Comparative-Evaluation-of-Pretrained-Transfer-Learning-Models-on-ASAG/master/"
    "comparative_evaluation_on_mohler_dataset/dataset/mohler_dataset_edited.csv"
)
MOHLER_SHA256 = "6a5b1656bc942559f3610e75b201e1e7be1a82e508590288c4ac13a4d35d3943"
DEFAULT_PATH = Path("data/raw/mohler.csv")

# Values a spreadsheet wrote in place of an answer it tried to evaluate as a formula.
SPREADSHEET_ERRORS = frozenset({"#NAME?", "#VALUE!", "#REF!", "#DIV/0!", "#N/A", "#NUM!", "#NULL!"})

Folds = list[tuple[NDArray[np.intp], NDArray[np.intp]]]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download_mohler(path: Path = DEFAULT_PATH, expected_sha256: str | None = MOHLER_SHA256) -> Path:
    """Fetch the Mohler CSV once; verify its checksum when one is given."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        log.info("downloading Mohler dataset", extra={"url": MOHLER_URL})
        urllib.request.urlretrieve(MOHLER_URL, path)
    digest = sha256(path)
    if expected_sha256 and digest != expected_sha256:
        path.unlink()
        raise ValueError(f"checksum mismatch for {path}: got {digest}, expected {expected_sha256}")
    return path


def load(path: str | Path, clean: bool = True) -> pd.DataFrame:
    """Read a CSV in our schema or Mohler's; refuse one that lacks a required column.

    With ``clean``, rows whose student answer is a spreadsheet error value (``#NAME?``: the original
    text was destroyed when the CSV went through Excel) are dropped: their human score refers to text
    we no longer have.
    """
    df = pd.read_csv(path).rename(columns=MOHLER)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    df["question_id"] = df["question_id"].astype(str)
    for c in ("question", "reference_answer", "student_answer"):
        df[c] = df[c].fillna("").astype(str).str.strip()
    df["score"] = df["score"].astype(float)
    if clean:
        bad = df["student_answer"].isin(SPREADSHEET_ERRORS)
        if bad.any():
            log.info("dropped spreadsheet-corrupted answers", extra={"rows": int(bad.sum())})
        df = df[~bad]
    extra = [c for c in ("score_me", "score_other") if c in df.columns]
    return df[REQUIRED + extra].reset_index(drop=True)


def split_by_question(
    df: pd.DataFrame, test_size: float = 0.2, seed: int = 42
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One train/test split in which no question appears on both sides.

    Grading unseen questions is the real use case; a random row split lets the model learn each
    question's answers and reports inflated scores.
    """
    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    tr, te = next(gss.split(df, groups=df["question_id"]))
    return df.iloc[tr].reset_index(drop=True), df.iloc[te].reset_index(drop=True)


def folds_by_question(df: pd.DataFrame, k: int = 5) -> Folds:
    """k (train_idx, test_idx) pairs, each question in exactly one test fold."""
    return list(GroupKFold(n_splits=k).split(df, groups=df["question_id"]))
