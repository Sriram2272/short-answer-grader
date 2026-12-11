"""Read an uploaded question paper (.txt, .md, .pdf, .docx) into questions with model answers.

Expected layout (header lines and the rubric are optional)::

    Title: Mid Term 1
    Subject: CSB306 - Natural Language Processing

    Q1. What is tokenization? [5 marks]
    Answer: Tokenization splits text into words or sentences called tokens.
    Points:
    - Splits text into smaller units (3)
    - The units are called tokens (2)

    Q2. ...
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree

from ..core.errors import ValidationFailed
from ..ml.rag import extract_text

MAX_QUESTIONS = 50

_QUESTION = re.compile(r"^\s*Q(?:uestion)?\s*\.?\s*(\d{1,3})\b\s*[.):\-]?\s*(.*)$", re.I)
_ANSWER = re.compile(
    r"^\s*(?:(?:model|reference)\s+)?(?:answer|ans|key)\s*\.?\s*[:\-]\s*(.*)$", re.I
)
_POINTS = re.compile(r"^\s*(?:points|key points|rubric|marking scheme)\s*:?\s*$", re.I)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*(.+)$")
_MARKS = re.compile(r"[\[(]\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)?\s*[\])]", re.I)
_TITLE_MARKS = re.compile(r"[\[(]\s*(\d+(?:\.\d+)?)\s*(?:marks?|m)\s*[\])]", re.I)
_HEADER = re.compile(r"^\s*(title|subject|instructions)\s*:\s*(.+)$", re.I)


@dataclass
class ParsedQuestion:
    number: int
    prompt: str
    answer: str = ""
    marks: float = 5.0
    points: list[tuple[str, float]] = field(default_factory=list)


@dataclass
class ParsedPaper:
    title: str = ""
    subject: str = ""
    instructions: str = ""
    questions: list[ParsedQuestion] = field(default_factory=list)


def _docx_text(data: bytes) -> str:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 10_000_000:
                raise ValidationFailed("the Word document is too large")
            xml = z.read(info)
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:  # no entity expansion tricks
            raise ValidationFailed("unsupported Word document")
        root = ElementTree.fromstring(xml)  # noqa: S314 - DTDs rejected above
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as e:
        raise ValidationFailed("could not read the Word document") from e
    return "\n".join("".join(t.text or "" for t in p.iter(f"{ns}t")) for p in root.iter(f"{ns}p"))


def read_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".docx"):
        return _docx_text(data)
    if name.endswith((".txt", ".md", ".pdf")):
        return extract_text(filename, data).lstrip("﻿")
    raise ValidationFailed("upload the question paper as .txt, .md, .pdf or .docx")


def parse_paper(text: str) -> ParsedPaper:
    paper = ParsedPaper()
    current: ParsedQuestion | None = None
    section = "prompt"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if m := _QUESTION.match(line):
            current = ParsedQuestion(number=int(m.group(1)), prompt=m.group(2).strip())
            paper.questions.append(current)
            section = "prompt"
            continue
        if current is None:
            if h := _HEADER.match(line):
                setattr(paper, h.group(1).lower(), h.group(2).strip())
            elif not paper.title:
                paper.title = line
            continue
        if m := _ANSWER.match(line):
            current.answer = m.group(1).strip()
            section = "answer"
        elif _POINTS.match(line):
            section = "points"
        elif section == "points" and (b := _BULLET.match(line)):
            body = b.group(1)
            found = list(_MARKS.finditer(body))
            if not found:
                raise ValidationFailed(
                    f"Q{current.number}: give marks for every point, like (2): {body[:60]}"
                )
            last = found[-1]
            point = (body[: last.start()] + body[last.end() :]).strip()
            current.points.append((point, float(last.group(1))))
        elif section == "answer":
            current.answer = f"{current.answer} {line}".strip()
        elif section == "prompt":
            current.prompt = f"{current.prompt} {line}".strip()
    _validate(paper)
    return paper


def _validate(paper: ParsedPaper) -> None:
    if not paper.questions:
        raise ValidationFailed("no questions found: start each question with Q1., Q2., ...")
    if len(paper.questions) > MAX_QUESTIONS:
        raise ValidationFailed(f"a paper can have at most {MAX_QUESTIONS} questions")
    for q in paper.questions:
        found = list(_TITLE_MARKS.finditer(q.prompt))
        stated = float(found[-1].group(1)) if found else None
        if found:
            q.prompt = (q.prompt[: found[-1].start()] + q.prompt[found[-1].end() :]).strip()
        total = sum(m for _, m in q.points)
        q.marks = stated if stated is not None else (total or 5.0)
        if not q.prompt:
            raise ValidationFailed(f"Q{q.number}: the question text is empty")
        if not q.answer:
            raise ValidationFailed(
                f"Q{q.number}: add a model answer on a line starting 'Answer:' (grading needs it)"
            )
        if not 0 < q.marks <= 100:
            raise ValidationFailed(f"Q{q.number}: marks must be between 0 and 100")
        if q.points and (abs(total - q.marks) > 1e-6 or any(m <= 0 or not t for t, m in q.points)):
            raise ValidationFailed(
                f"Q{q.number}: point marks add up to {total:g} but the question is {q.marks:g}"
            )
        if len(q.prompt) > 5000 or len(q.answer) > 5000 or len(q.points) > 20:
            raise ValidationFailed(f"Q{q.number}: question, answer or rubric is too long")
