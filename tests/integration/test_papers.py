"""Subjects, question-paper upload, answering a paper and per-student totals."""

from __future__ import annotations

import asyncio
import io
import zipfile

import pytest

from grader.core.errors import ValidationFailed
from grader.services.paper_parser import parse_paper, read_text

P = "/api/v1"

PAPER = """Title: Data Structures Mid Term
Subject: CSE205 - Data Structures
Instructions: Answer all questions.

Q1. What is a stack? [4 marks]
Answer: A stack is last in first out.
Elements are pushed and popped at the top.
Points:
- A stack is last in first out (2)
- Push and pop happen at the top (2)

Q2) What is a queue? (6 marks)
Ans: A queue is first in first out. Items join at the rear and leave from the front.
"""


def test_parser_reads_header_marks_answers_and_points():
    p = parse_paper(PAPER)
    assert p.title == "Data Structures Mid Term" and p.subject.startswith("CSE205")
    assert [q.marks for q in p.questions] == [4, 6]
    assert p.questions[0].prompt == "What is a stack?"
    assert p.questions[0].answer.endswith("popped at the top.")
    assert p.questions[0].points[1] == ("Push and pop happen at the top", 2.0)
    assert p.questions[1].points == []


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("just some notes", "no questions found"),
        ("Q1. What is X? [2 marks]", "model answer"),
        ("Q1. X? [4 marks]\nAnswer: y\nPoints:\n- a (1)", "add up"),
        ("Q1. X?\nAnswer: y\nPoints:\n- no marks here", "give marks"),
    ],
)
def test_parser_explains_what_is_wrong(text, message):
    with pytest.raises(ValidationFailed, match=message):
        parse_paper(text)


def _docx(lines: list[str]) -> bytes:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{x}</w:t></w:r></w:p>" for x in lines)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
        )
    return buf.getvalue()


def test_word_documents_are_read_and_bad_ones_rejected():
    text = read_text("p.docx", _docx(["Q1. Define X [2 marks]", "Answer: X is Y."]))
    assert parse_paper(text).questions[0].answer == "X is Y."
    with pytest.raises(ValidationFailed):
        read_text("p.docx", b"not a zip")
    with pytest.raises(ValidationFailed):
        read_text("p.exe", b"x")


async def _upload(client, headers, text=PAPER, **data):
    return await client.post(
        f"{P}/papers/upload",
        files={"file": ("mid.txt", text.encode(), "text/plain")},
        data=data,
        headers=headers,
    )


async def test_upload_publish_answer_and_totals(api, client):
    t = await api.user("t@example.com")
    s = await api.user("s@example.com", role="student")

    r = await _upload(client, t)
    assert r.status_code == 201, r.text
    paper = r.json()
    assert paper["subject"]["code"] == "CSE205" and paper["is_published"] is False
    assert paper["question_count"] == 2 and paper["total_marks"] == 10
    assert len(paper["questions"][0]["rubric"]) == 2
    pid = paper["id"]
    ids = [q["id"] for q in paper["questions"]]

    # unpublished: students see nothing, and paper questions never appear as single questions
    assert (await client.get(f"{P}/papers", headers=s)).json() == []
    assert (await client.get(f"{P}/papers/{pid}", headers=s)).status_code == 404
    assert (await client.get(f"{P}/questions/{ids[0]}", headers=s)).status_code == 404
    r = await client.patch(f"{P}/papers/{pid}", json={"is_published": True}, headers=t)
    assert r.status_code == 200 and r.json()["is_published"] is True
    assert (await client.get(f"{P}/questions", headers=s)).json() == []

    seen = (await client.get(f"{P}/papers/{pid}", headers=s)).json()
    assert "reference_answer" not in seen["questions"][0] and "rubric" not in seen["questions"][0]

    answers = [
        {"question_id": ids[0], "answer": "A stack is last in first out; push and pop at the top."},
        {"question_id": ids[1], "answer": ""},
    ]
    r = await client.post(f"{P}/papers/{pid}/submissions", json={"answers": answers}, headers=s)
    assert r.status_code == 201, r.text
    mine = r.json()
    assert mine["out_of"] == 10 and mine["submitted"] is True and len(mine["items"]) == 2
    assert mine["items"][0]["answered"] and not mine["items"][1]["answered"]

    results = (await client.get(f"{P}/papers/{pid}/results", headers=t)).json()
    assert results["question_marks"] == [4, 6] and len(results["students"]) == 1
    row = results["students"][0]
    assert row["student"] == "s@example.com" and len(row["scores"]) == 2
    assert row["total"] == pytest.approx(sum(x or 0 for x in row["scores"]), abs=0.01)

    r = await client.post(f"{P}/papers/{pid}/accept", headers=t)
    assert r.status_code == 200
    after = (await client.get(f"{P}/papers/{pid}/my-result", headers=s)).json()
    assert after["pending_review"] == 0
    assert after["total"] == pytest.approx(row["total"], abs=0.01)

    assert (await client.delete(f"{P}/papers/{pid}", headers=t)).status_code == 204
    assert (await client.get(f"{P}/papers/{pid}", headers=t)).status_code == 404
    assert (await client.get(f"{P}/submissions", headers=t)).json() == []


async def test_class_csv_for_a_whole_paper(api, client):
    t = await api.user("t@example.com")
    pid = (await _upload(client, t, title="Class test")).json()["id"]
    csv = "student_ref,q1,q2\nR1,last in first out,first in first out\nR2,no idea,\n"
    r = await client.post(
        f"{P}/papers/{pid}/batch", files={"file": ("c.csv", csv.encode())}, headers=t
    )
    assert r.status_code == 202, r.text
    jobs = r.json()
    assert len(jobs) == 2
    for job in jobs:
        for _ in range(100):
            state = (await client.get(f"{P}/batch-jobs/{job['id']}", headers=t)).json()
            if state["status"] in ("succeeded", "failed"):
                break
            await asyncio.sleep(0.05)
        assert state["status"] == "succeeded", state
    results = (await client.get(f"{P}/papers/{pid}/results", headers=t)).json()
    assert [r["student"] for r in results["students"]] == ["R1", "R2"]
    assert results["highest"] >= results["lowest"]

    bad = await client.post(
        f"{P}/papers/{pid}/batch", files={"file": ("c.csv", b"answer\nx\n")}, headers=t
    )
    assert bad.status_code == 422


async def test_subjects_classify_and_filter_questions(api, client):
    t = await api.user("t@example.com")
    s = await api.user("s@example.com", role="student")
    r = await client.post(
        f"{P}/subjects", json={"code": "csb306", "name": "Natural Language Processing"}, headers=t
    )
    assert r.status_code == 201 and r.json()["code"] == "CSB306"
    sid = r.json()["id"]
    dup = await client.post(f"{P}/subjects", json={"code": "CSB306", "name": "x"}, headers=t)
    assert dup.status_code == 409
    forbidden = await client.post(f"{P}/subjects", json={"code": "A", "name": "b"}, headers=s)
    assert forbidden.status_code == 403

    q = await api.question(t, subject_id=sid)
    assert q["subject"]["code"] == "CSB306"
    await api.question(t, title="Unclassified")
    only = (await client.get(f"{P}/questions", params={"subject_id": sid}, headers=s)).json()
    assert [x["id"] for x in only] == [q["id"]] and only[0]["subject"]["code"] == "CSB306"
    listed = (await client.get(f"{P}/subjects", headers=s)).json()
    assert listed[0]["questions"] == 1

    bad = await client.patch(f"{P}/questions/{q['id']}", json={"subject_id": 999}, headers=t)
    assert bad.status_code == 422
    assert (await client.delete(f"{P}/subjects/{sid}", headers=t)).status_code == 204
    after = (await client.get(f"{P}/questions/{q['id']}", headers=t)).json()
    assert after["subject"] is None


async def test_other_teachers_cannot_open_a_paper(api, client):
    t = await api.user("t@example.com")
    other = await api.user("o@example.com")
    pid = (await _upload(client, t)).json()["id"]
    assert (await client.get(f"{P}/papers/{pid}", headers=other)).status_code == 403
    assert (await client.get(f"{P}/papers/{pid}/results", headers=other)).status_code == 403
    assert (await client.get(f"{P}/papers", headers=other)).json() == []
