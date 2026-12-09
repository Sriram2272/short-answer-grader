import json

from grader.evaluation.metrics import report, to_half_points


def test_perfect_agreement():
    assert report([0, 2.5, 5], [0, 2.5, 5]) == {
        "pearson": 1.0,
        "spearman": 1.0,
        "qwk": 1.0,
        "mae": 0.0,
        "rmse": 0.0,
    }


def test_rounding_to_half_points():
    assert list(to_half_points([-1, 2.26, 7])) == [0, 2.5, 5]


def test_constant_prediction_gives_null_correlation_not_nan():
    r = report([0, 2, 5], [3, 3, 3])
    assert r["pearson"] is None and r["spearman"] is None
    json.dumps(r)  # stays valid JSON


def test_predictions_are_clipped_before_scoring():
    assert report([5, 5], [9, 9])["mae"] == 0.0


def test_spearman_is_rank_based():
    r = report([1, 2, 3, 4], [0.1, 0.2, 0.9, 4.5])  # monotone but not linear
    assert r["spearman"] == 1.0 and r["pearson"] < 1.0
