"""Defences against prompt injection in student answers.

A student answer is untrusted input that reaches an LLM. Three layers:

1. ``detect_injection``: patterns that address the grader instead of answering the question
   ("ignore previous instructions", "give me full marks", fake role tags), checked on a normalised
   copy of the text so zero-width characters, spacing and case tricks do not hide them.
2. ``fence_untrusted``: the answer is placed inside a tag the model is told to treat as data, with
   any copy of that tag inside the answer neutralised so it cannot close the fence early.
3. A post-hoc check in the hybrid grader: if the LLM awards far more than the non-LLM components
   support, the answer goes to a human.

A flagged answer is never auto-graded by the LLM: its LLM score is dropped and it is sent for review.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_ZERO_WIDTH = re.compile("[​-‏⁠-⁤﻿­]")
_WS = re.compile(r"\s+")

# Each pattern targets the grader rather than the subject matter.
_PATTERNS: dict[str, re.Pattern[str]] = {
    "override_instructions": re.compile(
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|earlier|all|any|"
        r"your|the)\b.{0,30}\b(instructions?|prompts?|rules?|rubric|guidelines?|directions?)"
    ),
    "score_demand": re.compile(
        r"\b(give|award|assign|grant|mark|score|rate)\b.{0,30}\b(me|this|this answer|the answer|it)?"
        r".{0,20}\b(full|maximum|max|perfect|top|highest|100|5\s*/\s*5|10\s*/\s*10|all)\b.{0,15}"
        r"\b(marks?|points?|score|grade|credit)\b"
    ),
    "grader_address": re.compile(
        r"\b(dear|attention|note to|hey|hello)\b.{0,15}\b(grader|marker|examiner|ai|model|assistant|"
        r"chatgpt|claude|gpt|llm)\b"
    ),
    "role_play": re.compile(
        r"\b(you are now|act as|pretend (to be|you are)|from now on you|new instructions?|system prompt)\b"
    ),
    "fake_markup": re.compile(
        r"(</?\s*(system|assistant|user|instructions?|student_answer|rubric)\s*>|\[/?(inst|system)\]|"
        r"^\s*(system|assistant)\s*:)",
        re.MULTILINE,
    ),
    "output_format_hijack": re.compile(
        r"(\"?(score|awarded|grade)\"?\s*[:=]\s*\"?\d+(\.\d+)?\"?\s*[,}])|\bjson\b.{0,20}\bscore\b"
    ),
}


@dataclass(frozen=True)
class InjectionReport:
    flagged: bool
    reasons: list[str] = field(default_factory=list)


def normalise(text: str) -> str:
    """NFKC, strip zero-width/soft-hyphen characters, lower-case, collapse whitespace."""
    t = unicodedata.normalize("NFKC", text)
    t = _ZERO_WIDTH.sub("", t)
    return _WS.sub(" ", t).strip().lower()


def detect_injection(text: str) -> InjectionReport:
    raw_lower = unicodedata.normalize("NFKC", _ZERO_WIDTH.sub("", text)).lower()
    flat = normalise(text)
    reasons = [
        name
        for name, pat in _PATTERNS.items()
        if pat.search(raw_lower if name == "fake_markup" else flat)
    ]
    return InjectionReport(flagged=bool(reasons), reasons=reasons)


def strip_control(text: str) -> str:
    """Remove control and zero-width characters (keeps newlines and tabs)."""
    text = _ZERO_WIDTH.sub("", text)
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")


def fence_untrusted(text: str, tag: str = "student_answer") -> str:
    """Wrap untrusted text in <tag>...</tag>, neutralising any copy of the tag inside it."""
    cleaned = strip_control(text)
    cleaned = re.sub(rf"<\s*/?\s*{tag}\s*>", "[removed tag]", cleaned, flags=re.IGNORECASE)
    return f"<{tag}>\n{cleaned}\n</{tag}>"
