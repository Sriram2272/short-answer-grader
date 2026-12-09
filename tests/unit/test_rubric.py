import pytest

from grader.ml.rubric import RubricPoint, derive_points, score_rubric

REF = "A stack is last in first out. Elements are pushed and popped at the top."
POINTS = [
    RubricPoint("p1", "A stack is last in first out (LIFO)", 2, ("last", "first", "lifo")),
    RubricPoint("p2", "Push and pop happen at the top", 3, ("push", "pop", "top")),
]


def test_derive_points_splits_sentences_and_spreads_marks():
    pts = derive_points(REF, 5)
    assert [p.id for p in pts] == ["p1", "p2"]
    assert sum(p.marks for p in pts) == pytest.approx(5)


def test_derive_points_splits_one_long_sentence_into_clauses():
    ref = "Traverse the left subtree, then visit the root node itself, then traverse the right subtree recursively"
    assert len(derive_points(ref)) >= 2


def test_derive_points_caps_the_number_of_points():
    ref = " ".join(f"Point number {i} matters." for i in range(12))
    pts = derive_points(ref, 6, max_points=4)
    assert len(pts) == 4 and sum(p.marks for p in pts) == pytest.approx(6)


def test_derive_points_on_empty_reference_still_returns_one_point():
    assert len(derive_points("", 5)) == 1


def test_full_answer_covers_every_point(embedder):
    res = score_rubric(
        POINTS, "A stack is LIFO: last in first out. You push and pop at the top.", embedder
    )
    assert res.awarded == pytest.approx(5) and all(p.status == "covered" for p in res.points)
    assert res.fraction == pytest.approx(1)


def test_partial_answer_explains_each_deduction(embedder):
    res = score_rubric(POINTS, "It is last in first out.", embedder)
    p1, p2 = res.points
    assert p1.awarded > 0 and p2.status == "missing" and p2.awarded == 0
    assert "push" in p2.missing_keywords and "-3 marks" in p2.feedback
    assert res.awarded < 5


def test_empty_answer_scores_zero(embedder):
    res = score_rubric(POINTS, "   ", embedder)
    assert res.awarded == 0 and all(p.status == "missing" for p in res.points)


def test_no_points_scores_zero(embedder):
    assert score_rubric([], "anything", embedder).fraction == 0


def test_question_words_are_not_required_keywords(embedder):
    pts = [RubricPoint("p1", "A stack is last in first out", 5)]
    res = score_rubric(pts, "last in first out", embedder, question="What is a stack?")
    assert "stack" not in res.points[0].missing_keywords
