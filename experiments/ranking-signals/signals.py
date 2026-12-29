"""The signals that were tested. Each is a fault between 0 (none) and 1.

They need the text of a passage, its times and how it was cut. None needs the sound.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import cache
from typing import Any

from speech_retrieval.text import (
    LABEL_RE,
    has_sound_label,
    spoken_word_count,
    tokens_with_spans,
)

__all__ = ["fixed_expressions", "has_sound_label", "of_passage", "ramp", "spoken_word_count"]

MARK = re.compile(r"[.!?…]")
FILLERS = frozenset("eh em este bueno pues osea digamos mmm ah oh ajá".split())
LEAST_TIMES = 3


def ramp(value: float, low: float, high: float) -> float:
    """0 at `low`, 1 at `high`, and even between. `high` may be the smaller one."""
    return min(1.0, max(0.0, (value - low) / (high - low)))


def words_of(text: str) -> list[str]:
    return [token.normalized for token in tokens_with_spans(LABEL_RE.sub(" ", text), "es")]


@cache
def _known(word: str) -> bool:
    from simplemma import is_known

    return bool(is_known(word, lang="es"))


@cache
def _zipf(word: str) -> float:
    from wordfreq import zipf_frequency

    return float(zipf_frequency(word, "es"))


def repeats(words: Sequence[str]) -> float:
    """The share of words that repeat the one or two before them, or are loose fillers."""
    if not words:
        return 0.0
    count = 0
    for index, word in enumerate(words):
        again = index > 0 and words[index - 1] == word
        pair = index > 2 and list(words[index - 3 : index - 1]) == list(
            words[index - 1 : index + 1]
        )
        count += again or pair or word in FILLERS
    return count / len(words)


def of_passage(row: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, float]:
    text, count = row["text"], row["token_count"]
    said = LABEL_RE.sub(" ", text)
    found = row.get("surface") or text[row["char_start"] : row["char_end"]]
    others = [
        t.text for t in tokens_with_spans(said, "es") if t.text.casefold() != found.casefold()
    ]
    spoken = [word.casefold() for word in others if not word.isnumeric()]
    unknown = sum(not _known(word) for word in spoken) / max(1, len(spoken))
    rarest = min((_zipf(word) for word in spoken), default=9.0)
    return {
        "long": ramp(count, *config["long"]),
        "short": ramp(count, *config["short"]),
        "very_few_words": float(count <= config["one_or_few_words"]),
        "fast": ramp(count / max(0.2, row["end"] - row["start"]), *config["fast"]),
        "no_marks": float(not MARK.search(said)),
        "cut_by_limit": float(row["boundary_reason"] == "forced"),
        "sound": float(has_sound_label(text)),
        "unknown_simplemma": ramp(unknown, *config["unknown_simplemma"]),
        "rare_wordfreq": ramp(rarest, *config["rare_wordfreq"]),
        "repeats": ramp(repeats(words_of(text)), *config["repeats"]),
    }


def phrases(row: Mapping[str, Any]) -> tuple[str, list[tuple[tuple[str, ...], tuple[str, ...]]]]:
    """The form that was found, and the two or three words with it, as what is left and right."""
    tokens = tokens_with_spans(row["text"], "es")
    inside = [
        i for i, t in enumerate(tokens) if t.start >= row["char_start"] and t.end <= row["char_end"]
    ]
    if not inside:
        return "", []
    first, last = inside[0], inside[-1]
    words = [token.normalized for token in tokens]
    around = []
    for before, after in ((1, 0), (0, 1), (2, 0), (0, 2), (1, 1)):
        if first - before >= 0 and last + after < len(words):
            around.append(
                (tuple(words[first - before : first]), tuple(words[last + 1 : last + 1 + after]))
            )
    return " ".join(words[first : last + 1]), around


def fixed_expressions(
    pool: Sequence[Mapping[str, Any]],
    connection: sqlite3.Connection,
    config: Mapping[str, Any],
    language: str = "es",
) -> list[dict[str, float]]:
    """How far the word is used in one repeated phrase in each passage, counted in the pool.

    `fixed_share`: how much of the form's use is this phrase (*a ver* is most of *ver*).
    `fixed_npmi`: how much more often the words stand together than by chance (*fin de semana*).
    """
    parsed = [phrases(row) for row in pool]
    forms = Counter(form for form, _ in parsed)
    together: Counter[Any] = Counter((form, part) for form, parts in parsed for part in parts)
    total = connection.execute(
        "SELECT SUM(total_count) FROM ngram_stats WHERE source_language = ? AND n = 1", (language,)
    ).fetchone()[0]

    @cache
    def seen(words: tuple[str, ...]) -> int:
        row = connection.execute(
            "SELECT total_count FROM ngram_stats WHERE source_language=? AND normalized=? AND n=?",
            (language, " ".join(words), len(words)),
        ).fetchone()
        return max(1, row[0] if row else 1)

    result = []
    for form, parts in parsed:
        share = strongest = 0.0
        for part in parts:
            times = together[form, part]
            if times < LEAST_TIMES:
                continue
            share = max(share, times / forms[form])
            chance = forms[form] / total
            for side in part:
                if side:
                    chance *= seen(side) / total
            strongest = max(strongest, math.log(times / total / chance) / -math.log(times / total))
        result.append({"fixed_share": share, "fixed_npmi": ramp(strongest, *config["fixed_npmi"])})
    return result
