"""Pure logic of the Chinese word-timing experiment: words, their times, and how they are scored.

Nothing here touches the network, a model or a recording. A *word* is one of the words that the
search index sees, given by its character range in the passage.
"""

from __future__ import annotations

import difflib
import random
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from speech_retrieval.analysis import get_analyzer
from speech_retrieval.models import TimedUnit
from speech_retrieval.text import to_simplified

HAN_RE = re.compile(r"[\u3400-\u9fff]")
Span = tuple[int, int]


def words_of(text: str) -> list[Span]:
    """The words that can have a time. Numbers in digits have none: nobody knows how they were read."""
    return [
        (token.start, token.end)
        for token in get_analyzer("zh", "jieba").analyze(text).tokens
        if any(char.isalpha() for char in text[token.start : token.end])
    ]


# ---------- times without a model ------------------------------------------------------------


def line_starts(text: str, words: Sequence[Span], lines: Sequence[TimedUnit]) -> list[float | None]:
    """Word starts from the caption lines: each line's time is spread over its characters."""
    placed: list[tuple[int, int, float, float]] = []
    cursor = 0
    for number, line in enumerate(lines):
        # The passage drops the mark of a new speaker, so the line is looked up without it.
        shown = line.text.lstrip("->–— ")
        at = text.find(shown, cursor)
        if at < 0:
            continue
        cursor = at + len(shown)
        following = lines[number + 1].start if number + 1 < len(lines) else line.end
        placed.append((at, cursor, line.start, max(line.start, min(line.end, following))))
    starts: list[float | None] = []
    for start, _ in words:
        found = next((item for item in placed if item[0] <= start < item[1]), None)
        if found is None:
            starts.append(None)
            continue
        first, last, begin, end = found
        starts.append(round(begin + (end - begin) * (start - first) / (last - first), 3))
    return starts


# ---------- times from a model ---------------------------------------------------------------


def starts_from_ranges(
    words: Sequence[Span], ranges: Iterable[tuple[int, int, float | None]]
) -> list[float | None]:
    """The start of each word from timed character ranges: the first one that touches the word."""
    timed = [(first, last, start) for first, last, start in ranges if start is not None]
    return [
        next((start for first, last, start in timed if first < end and last > begin), None)
        for begin, end in words
    ]


def locate_units(
    text: str, units: Iterable[tuple[str, float]]
) -> list[tuple[int, int, float | None]]:
    """Where each unit of a model's own word list stands in the text."""
    ranges: list[tuple[int, int, float | None]] = []
    cursor = 0
    for unit, start in units:
        at = text.find(unit, cursor) if unit else -1
        if at < 0:
            continue
        cursor = at + len(unit)
        ranges.append((at, cursor, start))
    return ranges


# ---------- reference times ------------------------------------------------------------------


def syllable_starts(interval_file: str) -> list[float]:
    """Where each syllable starts in a CSMSC label file.

    A syllable is an optional initial and a final; only finals carry the digit of the tone.
    """
    lines = [line.strip() for line in interval_file.splitlines()]
    at = lines.index('"IntervalTier"') + 5
    starts: list[float] = []
    begin: float | None = None
    for index in range(at, len(lines) - 2, 3):
        sound = lines[index + 2].strip('"')
        if sound in {"sil", "sp", "sp1", ""}:
            continue
        if begin is None:
            begin = float(lines[index])
        if sound[-1].isdigit():
            starts.append(begin)
            begin = None
    return starts


def hand_checked_starts(text: str, syllables: Sequence[float]) -> list[float | None] | None:
    """The start of every word, or None when characters and syllables do not pair one to one."""
    han = [index for index, char in enumerate(text) if HAN_RE.match(char)]
    if len(han) != len(syllables) or any(
        char.isalnum() and not HAN_RE.match(char) for char in text
    ):
        return None
    by_character = dict(zip(han, syllables, strict=True))
    return [by_character.get(start) for start, _ in words_of(text)]


@dataclass(frozen=True, slots=True)
class Heard:
    """One character of the recognized text. Only the first of a recognized word has a time."""

    char: str
    start: float | None


def heard_characters(words: Iterable[dict[str, Any]], offset: float) -> list[Heard]:
    result: list[Heard] = []
    for word in words:
        letters = [char for char in to_simplified(word["word"].strip()).lower() if char.isalnum()]
        result += [
            Heard(char, round(word["start"] + offset, 3) if index == 0 else None)
            for index, char in enumerate(letters)
        ]
    return result


def recognized_starts(
    text: str, words: Sequence[Span], heard: Sequence[Heard]
) -> tuple[list[float | None], list[bool]]:
    """Whisper's start of each word, and whether all of the word was recognized.

    The texts are matched by character, because the two split words differently. A word has a
    reference time only where a recognized word starts with it, in a run of two equal characters or
    more, so nothing is interpolated.
    """
    shown = [
        (index, char) for index, char in enumerate(to_simplified(text).lower()) if char.isalnum()
    ]
    matcher = difflib.SequenceMatcher(
        a=[char for _, char in shown], b=[item.char for item in heard], autojunk=False
    )
    same: dict[int, Heard] = {}
    for block in matcher.get_matching_blocks():
        if block.size >= 2:
            for step in range(block.size):
                same[shown[block.a + step][0]] = heard[block.b + step]
    starts = [same[begin].start if begin in same else None for begin, _ in words]
    complete = [all(index in same for index in range(begin, end)) for begin, end in words]
    return starts, complete


# ---------- scores ---------------------------------------------------------------------------


def errors(starts: Sequence[float | None], reference: Sequence[float | None]) -> list[float | None]:
    """Start minus reference for every word with a reference; None where the version has no time."""
    return [
        None if start is None else round(start - truth, 3)
        for start, truth in zip(starts, reference, strict=True)
        if truth is not None
    ]


def median(values: Sequence[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def summarize(values: Sequence[float | None], tolerances: Sequence[float]) -> dict[str, Any]:
    """Shares over all words with a reference: a word without a time is a miss, not left out."""
    timed = [value for value in values if value is not None]
    offset = median(timed)
    absolute = sorted(abs(value) for value in timed)
    return {
        "words": len(values),
        "without_time": len(values) - len(timed),
        "median_error": round(median(absolute) or 0.0, 3) if timed else None,
        "p90_error": absolute[int(0.9 * (len(absolute) - 1))] if timed else None,
        "median_offset": round(offset, 3) if offset is not None else None,
        "within": {
            str(limit): round(sum(value <= limit for value in absolute) / len(values), 4)
            for limit in tolerances
        }
        if values
        else {},
        "within_after_offset": {
            str(limit): round(sum(abs(v - (offset or 0)) <= limit for v in timed) / len(values), 4)
            for limit in tolerances
        }
        if values
        else {},
    }


def gain_interval(
    pairs: Iterable[tuple[str, bool, bool]], *, seed: int, resamples: int = 2000
) -> dict[str, float]:
    """How much larger the first share is than the second, with a 95% interval over videos.

    A pair is (video, hit of the model, hit of the lines) for one word. Words of one video fail
    together, so whole videos are drawn.
    """
    by_video: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for video, model, lines in pairs:
        by_video[video][0] += int(model) - int(lines)
        by_video[video][1] += 1
    totals = list(by_video.values())
    generator = random.Random(seed)
    drawn = []
    for _ in range(resamples):
        sample = generator.choices(totals, k=len(totals))
        drawn.append(sum(gain for gain, _ in sample) / sum(count for _, count in sample))
    drawn.sort()
    return {
        "gain": round(sum(gain for gain, _ in totals) / sum(count for _, count in totals), 4),
        "low": round(drawn[int(0.025 * resamples)], 4),
        "high": round(drawn[int(0.975 * resamples)], 4),
        "videos": len(totals),
    }


# ---------- cut and recognize ----------------------------------------------------------------


def choose_cut(
    text: str,
    words: Sequence[Span],
    reference: Sequence[float | None],
    complete: Sequence[bool],
    rules: dict[str, Any],
    key: str,
) -> int | None:
    """The first of the words to cut out, or None. Whisper must have heard their text somewhere.

    The first word of a passage is never taken: every version knows where a passage starts.
    """
    size, (shortest, longest) = rules["words"], rules["reference_seconds"]
    candidates = []
    for first in range(1, len(words) - size):
        begin, end = reference[first], reference[first + size]
        chars = text[words[first][0] : words[first + size - 1][1]]
        if (
            begin is not None
            and end is not None
            and shortest <= end - begin <= longest
            and all(complete[first : first + size])
            and len(chars) >= rules["minimum_characters"]
            and all(HAN_RE.match(char) for char in chars)
        ):
            candidates.append(first)
    return random.Random(key).choice(candidates) if candidates else None


def recognized_share(expected: str, heard: str) -> float:
    """Characters in common, in order, over the longer text: extra speech counts against a cut too."""
    left = [char for char in to_simplified(expected) if char.isalnum()]
    right = [char for char in to_simplified(heard).lower() if char.isalnum()]
    return shared(left, right)


def shared(left: Sequence[str], right: Sequence[str]) -> float:
    if not left or not right:
        return 0.0
    row = [0] * (len(right) + 1)
    for item in left:
        previous = 0
        for index, other in enumerate(right, 1):
            kept = row[index]
            row[index] = previous + 1 if item == other else max(row[index], row[index - 1])
            previous = kept
    return round(row[-1] / max(len(left), len(right)), 4)


# ---------- decision -------------------------------------------------------------------------


def decide(
    hand_checked: dict[str, dict[str, Any]],
    against_whisper: dict[str, dict[str, Any]],
    gains: dict[str, dict[str, float]],
    cuts: dict[str, int],
    rule: dict[str, Any],
    models: Sequence[str],
) -> dict[str, Any]:
    """Apply the rule of the config, which was written before any result."""
    limit = str(rule["tolerance_seconds"])
    measured = [model for model in models if model in against_whisper]
    best = max(measured, key=lambda model: against_whisper[model]["within"][limit])
    checks = {
        "hand_checked": hand_checked[best]["within"][limit]
        >= rule["minimum_share_against_hand_checked"],
        "gain_over_lines": gains[best]["gain"] >= rule["minimum_gain_over_lines"]
        and gains[best]["low"] > 0,
        "cuts": cuts[best] > cuts["lines"],
    }
    return {"best_model": best, "checks": checks, "align": all(checks.values())}
