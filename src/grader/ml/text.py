"""Tokenisation and concept extraction shared by every grading component."""

from __future__ import annotations

import re
from functools import lru_cache

from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

_TOKEN = re.compile(r"[a-z0-9]+(?:\([a-z0-9 ]*\))?")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
NEGATIONS = frozenset({"not", "no", "never", "cannot", "cant", "dont", "doesnt", "isnt", "without"})
STOP_WORDS = frozenset(ENGLISH_STOP_WORDS) - NEGATIONS
_stemmer = PorterStemmer()


@lru_cache(maxsize=50_000)
def stem(token: str) -> str:
    """Porter stem, memoised: the same few thousand words recur across every answer."""
    return str(_stemmer.stem(token))


def tokens(text: str) -> list[str]:
    """Lower-cased alphanumeric tokens; keeps call syntax such as ``push()`` together."""
    return _TOKEN.findall(text.lower())


def concepts(text: str) -> set[str]:
    """Stemmed content words of a text, stop words removed (negations kept)."""
    return {stem(t) for t in tokens(text) if t not in STOP_WORDS and len(t) > 1}


def has_negation(text: str) -> bool:
    return bool(NEGATIONS & set(tokens(text)))


def sentences(text: str) -> list[str]:
    """Split on sentence punctuation, semicolons and newlines; drop empty pieces."""
    return [s.strip() for s in _SENTENCE.split(text) if s and s.strip()]


def missing_concepts(question: str, reference: str, answer: str) -> list[str]:
    """Reference words (as written) whose stem the answer lacks, ignoring words from the question."""
    have = concepts(answer) | concepts(question)
    seen: set[str] = set()
    out: list[str] = []
    for t in tokens(reference):
        s = stem(t)
        if t not in STOP_WORDS and len(t) > 1 and s not in have and s not in seen:
            seen.add(s)
            out.append(t)
    return out
