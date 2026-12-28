"""The ways to cut captions into passages, and how the pilot of Plan 25 compares them.

Only functions of their arguments: no files, no network and no model. A method is a `split` for
`segment_payload`, so units, limits, joining of short groups and clip times are the product's own.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import accumulate
from typing import Any

from speech_retrieval.captions import (
    SPEAKER_RE,
    Groups,
    _goes_on,
    _sentence_end,
    _starts_turn,
    split_by_rules,
)
from speech_retrieval.models import Segment, TimedUnit
from speech_retrieval.stopwords import stopwords
from speech_retrieval.text import (
    has_unspaced_script,
    join_text,
    label_spans,
    spoken_word_count,
    tokens_with_spans,
)

RULES, PAUSE, SAT, SAT_PAUSE, CEILING = "rules", "pause", "sat", "sat-pause", "gemini"
#: In the order of the plan: A0, A1, A3, A4, A7.
METHODS = (RULES, PAUSE, SAT, SAT_PAUSE, CEILING)
LOCAL = METHODS[:-1]
NEVER = 1e9
MARKS_RE = re.compile(r"[.,;:!?¿¡…。，、；：！？｡．،؛؟۔।॥\u037e]+")
#: A share of cuts at sentence ends from which a track counts as punctuated.
PUNCTUATED = 0.3
#: How long an ordinary spoken word takes, where only whole lines are timed.
WORD_SECONDS = 0.3

Split = Callable[..., Groups]


def digest(*parts: Any) -> str:
    return hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest()


def logit(value: float) -> float:
    value = min(max(value, 1e-6), 1 - 1e-6)
    return math.log(value / (1 - value))


# ---------- what the models see ----------------------------------------------------------------


def without_marks(units: Sequence[TimedUnit]) -> list[TimedUnit]:
    """The units as a track without punctuation has them."""
    bare = [replace(unit, text=MARKS_RE.sub("", unit.text).lower()) for unit in units]
    return [
        replace(unit, text=unit.text if unit.text.strip() else old.text)
        for unit, old in zip(bare, units, strict=True)
    ]


def model_text(units: Sequence[TimedUnit], *, lower: bool) -> tuple[str, list[int]]:
    """The text for SaT, and for each unit the place of its last character."""
    parts: list[str] = []
    ends: list[int] = []
    size = 0
    for unit in units:
        text = SPEAKER_RE.sub("", unit.text).strip() or "-"
        text = text.lower() if lower else text
        glued = parts and has_unspaced_script(parts[-1][-1]) and has_unspaced_script(text[0])
        if parts and not glued:
            parts.append(" ")
            size += 1
        parts.append(text)
        size += len(text)
        ends.append(size - 1)
    return "".join(parts), ends


def pause_strength(units: Sequence[TimedUnit], caption_kind: str) -> list[float]:
    """How long each unit is followed by nothing, against this speaker's usual word: 0 is no pause.

    Automatic captions time only the start of a word, so there the step to the next start is
    compared with the usual step. Creator lines have an end.
    """
    if caption_kind == "manual":
        gaps = [b.start - a.end for a, b in zip(units, units[1:], strict=False)]
        return [math.log1p(min(max(gap, 0.0), 5.0) / WORD_SECONDS) for gap in gaps] + [3.0]
    steps = [b.start - a.start for a, b in zip(units, units[1:], strict=False)]
    usual = max(sorted(steps)[len(steps) // 2], 0.05) if steps else WORD_SECONDS
    return [math.log(max(min(step, 5.0), 0.05) / usual) for step in steps] + [3.0]


def pause_at(units: Sequence[TimedUnit], percentile: float) -> float:
    """A percentile of the silences in this video."""
    gaps = sorted(b.start - a.end for a, b in zip(units, units[1:], strict=False))
    if not gaps:
        return 0.9
    return max(0.2, gaps[min(len(gaps) - 1, int(len(gaps) * percentile / 100))])


def is_punctuated(units: Sequence[TimedUnit], language: str, caption_kind: str) -> bool:
    groups = split_by_rules(list(units), language, caption_kind, 0.9, 15.0, 32)
    ended = sum(reason in ("punctuation", "ellipsis") for _, reason in groups)
    return ended > PUNCTUATED * max(1, len(groups))


# ---------- the cuts ---------------------------------------------------------------------------


def cut_by_scores(
    units: Sequence[TimedUnit],
    scores: Sequence[float],
    required: Mapping[int, str],
    hard_seconds: float,
    hard_tokens: int,
) -> Groups:
    """The cuts with the highest sum of scores, where no group is longer than the limits.

    `scores[i]` belongs to a cut after unit i. Above 0 a cut is wanted; below 0 it is made only
    where a group would become too long. `required` cuts are always made.
    """
    joined = any(has_unspaced_script(unit.text) for unit in units)
    counts = list(accumulate((spoken_word_count(unit.text) for unit in units), initial=0))
    best = [0.0] + [-math.inf] * len(units)
    previous = [0] * (len(units) + 1)
    for end in range(1, len(units) + 1):
        gain = 0.0 if end == len(units) or end - 1 in required else scores[end - 1]
        for start in range(end - 1, -1, -1):
            if start < end - 1:
                if start in required:
                    break
                words = (
                    spoken_word_count(" ".join(unit.text for unit in units[start:end]))
                    if joined
                    else counts[end] - counts[start]
                )
                if units[end - 1].end - units[start].start > hard_seconds or words > hard_tokens:
                    break
            if best[start] + gain > best[end]:
                best[end], previous[end] = best[start] + gain, start
    cuts = []
    end = len(units)
    while end:
        cuts.append((previous[end], end))
        end = previous[end]
    return [
        (
            list(units[start:end]),
            required.get(end - 1)
            or ("end" if end == len(units) else "punctuation" if scores[end - 1] > 0 else "forced"),
        )
        for start, end in reversed(cuts)
    ]


def required_cuts(
    units: Sequence[TimedUnit], language: str, caption_kind: str, *, punctuation: bool
) -> dict[int, str]:
    """Changes of speaker, and with `punctuation` also the written sentence ends."""
    cuts: dict[int, str] = {}
    text = ""
    for index, (unit, following) in enumerate(zip(units, units[1:], strict=False)):
        reason = None
        if punctuation:
            text = join_text(text[-80:], unit.text, pieces=caption_kind != "manual")
            reason = _sentence_end(text, language, following.text)
        if reason is None and _starts_turn(following, caption_kind) and not _goes_on(following):
            reason = "speaker"
        if reason:
            cuts[index] = reason
            text = ""
    return cuts


def pause_split(percentile: float | None) -> Split:
    """A1: the rules, with a pause length from this video. None: a pause never cuts."""

    def split(
        units: list[TimedUnit], language: str, kind: str, _pause: float, seconds: float, words: int
    ) -> Groups:
        pause = NEVER if percentile is None else pause_at(units, percentile)
        return split_by_rules(units, language, kind, pause, seconds, words)

    return split


def score_split(scores: Sequence[float], *, punctuation: bool) -> Split:
    """A3, A4 and A7: the best cuts for given scores."""

    def split(
        units: list[TimedUnit], language: str, kind: str, _pause: float, seconds: float, words: int
    ) -> Groups:
        required = required_cuts(units, language, kind, punctuation=punctuation)
        return cut_by_scores(units, scores, required, seconds, words)

    return split


@dataclass(frozen=True)
class Settings:
    """What tuning found. `offset`, `sat` and `pause` make the score of A4."""

    pause_percentile: float
    pause_percentile_punctuated: float | None
    sat_threshold: float
    offset: float
    sat: float
    pause: float


def sat_scores(probabilities: Sequence[float], threshold: float) -> list[float]:
    return [logit(value) - logit(threshold) for value in probabilities]


def fused_scores(
    probabilities: Sequence[float], pauses: Sequence[float], offset: float, sat: float, pause: float
) -> list[float]:
    return [
        offset + sat * logit(value) + pause * strength
        for value, strength in zip(probabilities, pauses, strict=True)
    ]


def local_splits(
    units: Sequence[TimedUnit],
    probabilities: Sequence[float],
    language: str,
    caption_kind: str,
    settings: Settings,
) -> dict[str, Split]:
    punctuated = is_punctuated(units, language, caption_kind)
    percentile = settings.pause_percentile_punctuated if punctuated else settings.pause_percentile
    fused = fused_scores(
        probabilities,
        pause_strength(units, caption_kind),
        settings.offset,
        settings.sat,
        settings.pause,
    )
    return {
        RULES: split_by_rules,
        PAUSE: pause_split(percentile),
        SAT: score_split(sat_scores(probabilities, settings.sat_threshold), punctuation=False),
        SAT_PAUSE: score_split(fused, punctuation=True),
    }


def boundaries(groups: Groups) -> set[int]:
    """The units after which there is a cut, without the end of the track."""
    ends = list(accumulate(len(units) for units, _ in groups))
    return {end - 1 for end in ends[:-1]}


def f1(found: set[int], true: set[int]) -> dict[str, float]:
    hits = len(found & true)
    precision = hits / len(found) if found else 0.0
    recall = hits / len(true) if true else 0.0
    both = precision + recall
    return {
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / both if both else 0.0,
    }


# ---------- the ceiling ------------------------------------------------------------------------


def numbered(units: Sequence[TimedUnit], first: int, last: int) -> str:
    """Units `first` to `last` for the prompt: a number, the text, and a pause worth seeing."""
    lines = []
    for index in range(first, last + 1):
        line = f"{index - first + 1} {units[index].text}"
        if index < last:
            silence = units[index + 1].start - units[index].end
            if silence >= 0.3:
                line += f"  ({silence:.1f} s pause)"
        lines.append(line)
    return "\n".join(lines)


def window(units: Sequence[TimedUnit], first: int, last: int, seconds: float) -> tuple[int, int]:
    """The units up to `seconds` before and after a match."""
    low, high = first, last
    while low > 0 and units[first].start - units[low - 1].start <= seconds:
        low -= 1
    while high + 1 < len(units) and units[high + 1].end - units[last].end <= seconds:
        high += 1
    return low, high


def valid_cuts(answer: Any, count: int) -> list[int] | None:
    """The numbers of a reply, or None if it is not a rising list of units that exist."""
    cuts = answer.get("cut_after") if isinstance(answer, dict) else None
    if not isinstance(cuts, list) or not cuts:
        return None
    if any(isinstance(cut, bool) or not isinstance(cut, int) for cut in cuts):
        return None
    if cuts != sorted(set(cuts)) or cuts[0] < 1 or cuts[-1] > count:
        return None
    return cuts


def ceiling_scores(count: int, low: int, high: int, cuts: Sequence[int], outside: set[int]):
    """Scores from the numbers Gemini returned for units `low` to `high`; elsewhere the rules."""
    scores = [1.0 if index in outside else -1.0 for index in range(count)]
    for index in range(low, high + 1):
        scores[index] = -1.0
    for cut in cuts:
        scores[low + cut - 1] = 1.0
    if low:
        scores[low - 1] = 1.0
    return scores


# ---------- occurrences and cards --------------------------------------------------------------


@dataclass(frozen=True)
class Match:
    """What a learner searched: tokens from unit `first` to unit `last`."""

    text: str
    band: str
    first: int
    last: int
    char_start: int
    char_end: int


BANDS = ("common", "middle", "rare", "phrase")


def words_of(unit: TimedUnit, language: str) -> list[tuple[str, int, int]]:
    """(normalized word, start, end) in the unit's text, without what stands in brackets."""
    labels = label_spans(unit.text)
    found: list[tuple[str, int, int]]
    if has_unspaced_script(unit.text):
        import jieba

        found = [
            (word, start, end)
            for word, start, end in jieba.tokenize(unit.text)
            if len(word) > 1 and all("\u4e00" <= char <= "\u9fff" for char in word)
        ]
    else:
        found = [(t.normalized, t.start, t.end) for t in tokens_with_spans(unit.text, language)]
    return [
        (word, start, end)
        for word, start, end in found
        if not any(low <= start < high for low, high in labels)
    ]


def frequency_bands(counts: Counter[str], language: str) -> dict[str, str]:
    """Which words are common, middle or rare in this corpus. Words seen once are left out."""
    ignored = stopwords(language)
    ranked = [
        word
        for word, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if count > 1 and word not in ignored and not any(char.isdigit() for char in word)
    ]
    return {
        word: "common" if rank < 300 else "middle" if rank < 3000 else "rare"
        for rank, word in enumerate(ranked)
    }


def draw_match(
    units: Sequence[TimedUnit], bands: Mapping[str, str], band: str, language: str, seed: str
) -> Match | None:
    """One occurrence of this band, at random, not within 20 seconds of the ends of the video."""
    inside = [
        index
        for index, unit in enumerate(units)
        if unit.start >= units[0].start + 20 and unit.end <= units[-1].end - 20
    ]
    found: list[Match] = []
    for index in inside:
        words = words_of(units[index], language)
        for word, start, end in words:
            if band != "phrase" and bands.get(word) == band:
                shown = units[index].text[start:end]
                found.append(Match(shown, band, index, index, start, end))
    if band == "phrase":
        rng = random.Random(seed + "/length")
        for index in inside:
            if has_unspaced_script(units[index].text):
                parts = words_of(units[index], language)
                for one, two in zip(parts, parts[1:], strict=False):
                    if one[2] == two[1]:
                        shown = units[index].text[one[1] : two[2]]
                        found.append(Match(shown, band, index, index, one[1], two[2]))
                continue
            last = index + rng.choice((1, 2))
            if last >= len(units):
                continue
            stretch = [words_of(unit, language) for unit in units[index : last + 1]]
            if any(len(words) != 1 for words in stretch):
                continue
            # A phrase that is searched has a word with a meaning and no sentence end inside.
            if not any(words[0][0] in bands for words in stretch):
                continue
            if any(MARKS_RE.search(unit.text) for unit in units[index:last]):
                continue
            shown = " ".join(
                unit.text[words[0][1] : words[0][2]]
                for unit, words in zip(units[index : last + 1], stretch, strict=True)
            )
            found.append(Match(shown, band, index, last, stretch[0][0][1], stretch[-1][0][2]))
    return random.Random(seed).choice(found) if found else None


def passage_for(
    segments: Sequence[Segment], units: Sequence[TimedUnit], match: Match
) -> tuple[Segment, tuple[int, int]] | None:
    """The passage that holds the whole match, and the match in its text. None: a cut inside it."""
    first, last = round(units[match.first].start, 3), round(units[match.last].start, 3)
    for segment in segments:
        starts = [part.start for part in segment.segments]
        if first not in starts:
            continue
        if last not in starts:
            return None
        head = segment.segments[starts.index(first)]
        tail = segment.segments[starts.index(last)]
        # A speaker sign at the start of a passage is dropped, so count from the end of the unit.
        from_end = len(units[match.first].text) - match.char_start
        start = head.char_end - from_end
        end = tail.char_end - (len(units[match.last].text) - match.char_end)
        return segment, (start, end)
    return None


def cards(found: Mapping[str, tuple[Segment, tuple[int, int]] | None]) -> list[dict[str, Any]]:
    """One card per different passage, with the methods that made it."""
    result: dict[tuple[str, float], dict[str, Any]] = {}
    for method, passage in found.items():
        if passage is None:
            continue
        segment, match = passage
        card = result.setdefault(
            (segment.text, segment.start),
            {
                "methods": [],
                "text": segment.text,
                "match": list(match),
                "start": segment.start,
                "end": segment.end,
                "clip_start": segment.clip_start,
                "clip_end": segment.clip_end,
                "timing": [[p.char_start, p.char_end, p.start] for p in segment.segments],
            },
        )
        card["methods"].append(method)
    return list(result.values())


def shuffled(items: Sequence[Any], *seed: Any) -> list[Any]:
    result = list(items)
    random.Random(digest(*seed)).shuffle(result)
    return result


# ---------- what the answers say ---------------------------------------------------------------


def good_by_method(
    clip: Mapping[str, Any], good: Sequence[bool], methods: Sequence[str] = METHODS
) -> dict[str, bool]:
    """Whether each method's passage is good. A method that cut through the match failed."""
    answer = dict.fromkeys(methods, False)
    for card, accepted in zip(clip["cards"], good, strict=True):
        for method in card["methods"]:
            answer[method] = bool(accepted)
    return answer


def good_by_length(
    judged: Iterable[tuple[str, bool]], edges: Sequence[int] = (6, 11, 16, 23, 29)
) -> dict[str, dict[str, int]]:
    """How many passages with so many words were judged, and how many of them were good."""
    lows = (1, *edges)
    names = [f"{low}-{high - 1}" for low, high in zip(lows, edges, strict=False)]
    names.append(f"{edges[-1]}+")
    result = {name: {"passages": 0, "good": 0} for name in names}
    for text, good in judged:
        row = result[names[bisect_right(edges, len(text.split()))]]
        row["passages"] += 1
        row["good"] += bool(good)
    return result


def paired_difference(
    rows: Sequence[Mapping[str, float]], one: str, other: str, *, seed: int = 25, draws: int = 5000
) -> dict[str, float]:
    """The share for `one` minus the share for `other`, with a 95% bootstrap interval."""
    values = [row[one] - row[other] for row in rows]
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(draws))
    return {
        "difference": sum(values) / len(values),
        "low": means[int(0.025 * draws)],
        "high": means[int(0.975 * draws) - 1],
    }


def kappa(pairs: Sequence[tuple[bool, bool]]) -> float:
    """Cohen's kappa of two judges."""
    if not pairs:
        return 0.0
    agreed = sum(a == b for a, b in pairs) / len(pairs)
    one = sum(a for a, _ in pairs) / len(pairs)
    two = sum(b for _, b in pairs) / len(pairs)
    chance = one * two + (1 - one) * (1 - two)
    return (agreed - chance) / (1 - chance) if chance < 1 else 1.0


def decide(shares: Mapping[str, Mapping[str, float]], *, gap: float = 0.2) -> dict[str, str]:
    """The rule fixed before judging, for each group of clips: what its shares of good clips say."""
    result = {}
    for group, share in shares.items():
        room = share[CEILING] - share[RULES]
        if room < gap - 1e-9:
            result[group] = "close to the limit"
            continue
        won = {name: share[name] - share[RULES] >= room / 2 - 1e-9 for name in LOCAL[1:]}
        if won[SAT] or won[SAT_PAUSE]:
            result[group] = "stage 2"
        elif won[PAUSE]:
            result[group] = "pause rule alone"
        else:
            result[group] = "ask the owner"
    return result


def overall(decisions: Mapping[str, str]) -> str:
    counted = defaultdict(list)
    for group, decision in decisions.items():
        counted[decision].append(group)
    for decision in ("stage 2", "pause rule alone", "ask the owner"):
        if counted[decision]:
            return decision
    return "stop"
