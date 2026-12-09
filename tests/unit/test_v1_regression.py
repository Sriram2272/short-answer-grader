"""The v1 behaviour that v2 must keep: grouped splits, the feature model, concept handling."""

import numpy as np
import pandas as pd

from grader.evaluation.data import folds_by_question, load, split_by_question
from grader.ml.classical import FeatureGrader, MeanGrader, all_graders, best_grader
from grader.ml.features import FEATURE_NAMES, FeatureBuilder
from grader.ml.text import concepts, missing_concepts, sentences
from tests.conftest import MOHLER, needs_mohler, toy_frame


@needs_mohler
def test_folds_never_share_a_question():
    df = load(MOHLER)
    for tr, te in folds_by_question(df):
        assert not set(df.iloc[tr].question_id) & set(df.iloc[te].question_id)
    tr, te = split_by_question(df)
    assert not set(tr.question_id) & set(te.question_id)


@needs_mohler
def test_mohler_loads_cleaned():
    raw = load(MOHLER, clean=False)
    df = load(MOHLER)
    assert len(raw) == 2273 and raw.question_id.nunique() == 81
    assert len(df) == 2273 - 9  # the nine '#NAME?' rows Excel destroyed
    assert not df.student_answer.eq("#NAME?").any()
    assert df.score.between(0, 5).all()


def test_load_rejects_missing_columns(tmp_path):
    p = tmp_path / "bad.csv"
    pd.DataFrame({"question": ["q"]}).to_csv(p, index=False)
    try:
        load(p)
    except ValueError as e:
        assert "missing columns" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_toy_folds_group_by_question(toy):
    for tr, te in folds_by_question(toy, k=3):
        assert not set(toy.iloc[tr].question_id) & set(toy.iloc[te].question_id)


def test_the_reference_scores_above_a_wrong_answer():
    df = toy_frame()
    g = best_grader().fit(toy_frame(repeat=10))
    good, bad = g.predict(df.iloc[[0, 2]])
    assert good > bad


def test_every_v1_grader_predicts_in_range(toy):
    for g in all_graders():
        p = g.fit(toy_frame(repeat=5)).predict(toy)
        assert p.shape == (len(toy),) and np.all((p >= 0) & (p <= 5))


def test_mean_grader_predicts_training_mean(toy):
    assert np.allclose(MeanGrader().fit(toy).predict(toy), toy.score.mean())


def test_feature_grader_round_trips_to_disk(tmp_path, toy):
    g = best_grader().fit(toy_frame(repeat=5))
    g.save(tmp_path / "m.joblib")
    assert np.allclose(FeatureGrader.load(tmp_path / "m.joblib").predict(toy), g.predict(toy))


def test_predict_before_fit_raises(toy):
    try:
        best_grader().predict(toy)
    except RuntimeError as e:
        assert "before fit" in str(e)
    else:
        raise AssertionError("expected RuntimeError")


def test_features_are_one_row_per_answer_and_finite(toy):
    X = FeatureBuilder().fit_transform(toy)
    assert X.shape == (len(toy), len(FEATURE_NAMES)) and np.isfinite(X).all()


def test_question_words_are_not_counted_as_missing():
    assert "stack" not in missing_concepts("What is a stack?", "A stack is LIFO", "It is LIFO")
    assert "lifo" in missing_concepts("What is a stack?", "A stack is LIFO", "a pile")


def test_concepts_stem_and_keep_negation():
    assert concepts("Nodes are not linked") == {"node", "not", "link"}


def test_sentences_split_on_punctuation_and_semicolons():
    assert sentences("One. Two; three\nfour") == ["One.", "Two;", "three", "four"]
