"""How good an example a passage probably is, by what its text and times give away.

Every fault is between 0 (none) and 1, and all count the same: the score is 1 minus their mean. So
the score can always be explained by its parts. Which faults are here, and why none has a weight of
its own, was measured on judged Spanish clips: `experiments/ranking-signals`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from functools import lru_cache

from .text import LABEL_RE, has_unspaced_script

MARK_RE = re.compile(r"[.!?…。！？｡．।॥؟۔]")
#: Creators of Chinese captions set marks as they like, and Thai is written without full stops.
WITHOUT_MARKS = frozenset({"zh", "th"})
DIGIT_RE = re.compile(r"\d")
PUNCTUATION = ".,;:!?…¿¡\"'«»“”‘’()[]-–—%€$£°♪।॥؟،؛۔"
FILLERS: Mapping[str, frozenset[str]] = {
    "es": frozenset("eh em este bueno pues osea digamos mmm ah oh ajá aja".split())
}
FAULTS = (
    "cut_by_limit",
    "fast",
    "long",
    "no_sentence_mark",
    "repeats",
    "unknown_words",
    "very_few_words",
    "other_accents",
)


def ramp(value: float, low: float, high: float) -> float:
    """0 up to `low`, 1 from `high`, and even between."""
    return min(1.0, max(0.0, (value - low) / (high - low)))


@lru_cache(maxsize=1)
def _dictionaries() -> frozenset[str]:
    try:
        from simplemma.strategies.dictionaries.dictionary_factory import SUPPORTED_LANGUAGES
    except ImportError:  # pragma: no cover - simplemma is a dependency of the package
        return frozenset()
    return frozenset(SUPPORTED_LANGUAGES)


@lru_cache(maxsize=200_000)
def _known(word: str, language: str) -> bool:
    from simplemma import is_known

    return is_known(word, lang=language)


def _repeats(words: Sequence[str], fillers: frozenset[str]) -> float:
    """The share of words that say the one or two words before them again, or only fill a pause."""
    different = set(words)
    if len(different) == len(words) and different.isdisjoint(fillers):
        return 0.0
    count = 0
    for index, word in enumerate(words):
        count += (
            (index > 0 and words[index - 1] == word)
            or (index > 2 and words[index - 3 : index - 1] == words[index - 1 : index + 1])
            or word in fillers
        )
    return count / len(words)


@lru_cache(maxsize=50_000)
def _of_text(text: str, base: str) -> tuple[bool, float, int, int]:
    """Whether it has a sentence mark, its repeats, its unknown words and all its words.

    Kept between searches, because a common word has thousands of passages.
    """
    said = LABEL_RE.sub(" ", text) if "[" in text or "【" in text else text
    marked = base in WITHOUT_MARKS or MARK_RE.search(said) is not None
    # Without spaces the words cannot be told apart here, and 看看 or 妈妈 is no mistake.
    if has_unspaced_script(said):
        return marked, 0.0, 0, 0
    # Splitting at spaces is much faster than the index's own tokens.
    words = [word for part in said.casefold().split() if (word := part.strip(PUNCTUATION))]
    repeats = _repeats(words, FILLERS.get(base, frozenset()))
    unknown = 0
    if base in _dictionaries():
        # What has a digit is a number, a price or a time.
        words = [word for word in words if word.isalpha() or not DIGIT_RE.search(word)]
        unknown = sum(not _known(word, base) for word in words)
    return marked, repeats, unknown, len(words)


def faults(
    text: str,
    *,
    found: str,
    seconds: float,
    word_count: int,
    boundary_reason: str,
    language: str,
    other_accents: bool = False,
) -> dict[str, float]:
    """What speaks against a passage as an example of the word `found` in it.

    `other_accents` says that the word is written with other accents than the query, as *si* is for
    *sí*. That is mostly another word.
    """
    base = language.split("-")[0]
    marked, repeats, unknown, words = _of_text(text, base)
    # The word itself is no fault, also when the dictionary does not have it.
    if unknown and not _known(found.casefold(), base):
        unknown -= 1
    return {
        "cut_by_limit": float(boundary_reason == "forced"),
        "fast": ramp(word_count / max(0.2, seconds), 3.0, 5.0),
        "long": ramp(word_count, 25, 33),
        "no_sentence_mark": float(not marked),
        "repeats": ramp(repeats, 0.0, 0.25),
        "unknown_words": ramp(unknown / max(1, words - 1), 0.0, 0.2),
        "very_few_words": float(word_count <= 3),
        "other_accents": float(other_accents),
    }


def parts(found: Mapping[str, float]) -> dict[str, float]:
    """What each fault takes away from a score of 1."""
    return {name: value / len(FAULTS) for name, value in found.items()}


def score(found: Mapping[str, float]) -> float:
    return 1 - sum(found.values()) / len(FAULTS)
