"""Cutting captions where a model finds the end of a sentence, and where the speaker pauses.

Only functions of their arguments: no files and no model. `sentence_model.py` runs the model. How
the ways were compared and the numbers found is in `experiments/passage-extraction` and
`experiments/better-cuts`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import accumulate

from .captions import (
    PAUSE_SECONDS,
    SPEAKER_RE,
    Groups,
    Split,
    _goes_on,
    _sentence_end,
    _starts_turn,
    is_punctuated,
    split_by_rules,
    trusts_marks,
)
from .models import TimedUnit
from .text import has_unspaced_script, join_text, spoken_word_count

#: How long an ordinary spoken word takes, where only whole lines are timed.
WORD_SECONDS = 0.3


def logit(value: float) -> float:
    value = min(max(value, 1e-6), 1 - 1e-6)
    return math.log(value / (1 - value))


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


def fused_scores(
    probabilities: Sequence[float], pauses: Sequence[float], offset: float, sat: float, pause: float
) -> list[float]:
    return [
        offset + sat * logit(value) + pause * strength
        for value, strength in zip(probabilities, pauses, strict=True)
    ]


def score_split(scores: Sequence[float], *, punctuation: bool) -> Split:
    """The best cuts for given scores."""

    def split(
        units: list[TimedUnit], language: str, kind: str, _pause: float, seconds: float, words: int
    ) -> Groups:
        required = required_cuts(units, language, kind, punctuation=punctuation)
        return cut_by_scores(units, scores, required, seconds, words)

    return split


def without_silent_start(groups: Groups) -> Groups:
    """The groups, with labels at the start apart from speech that comes long after them.

    `[music]` and then ten seconds of silence must not be the beginning of a clip.
    """
    result: Groups = []
    for units, reason in groups:
        # A group of labels only is joined to the speech after it, so its silences count as well.
        spoken = (i for i, unit in enumerate(units) if spoken_word_count(unit.text))
        first = next(spoken, len(units) - 1)
        silences = [
            i for i in range(1, first + 1) if units[i].start - units[i - 1].end >= PAUSE_SECONDS
        ]
        if silences:
            result.append((units[: silences[-1]], "pause"))
            units = units[silences[-1] :]
        result.append((units, reason))
    return result


@dataclass(frozen=True)
class Tuning:
    """What the model reads, and how its answer and the pauses make one score.

    `step` is how many tokens the model moves on between two blocks. Above 0 the score wants a cut.
    """

    step: int
    offset: float
    sat: float
    pause: float


#: Found on Spanish captions whose punctuation was removed, once for each step.
LARGE_STEP = Tuning(384, -0.8295307348115282, 0.6427194998362605, 1.214655003754016)
SMALL_STEP = Tuning(256, -0.7953698365368407, 0.6523848313566769, 1.1966162123648263)
#: No captions to tune on, so the model keeps its own threshold of 0.25.
CHINESE = Tuning(384, -SMALL_STEP.sat * logit(0.25), SMALL_STEP.sat, SMALL_STEP.pause)
#: Arabic loses too much with the large step, and Thai could not be tested.
TUNINGS = {"zh": CHINESE, "ar": SMALL_STEP, "th": SMALL_STEP}

#: For a text, the places of the last characters of its units and a step: how likely a sentence
#: ends after each unit.
Scorer = Callable[[str, Sequence[int], int], Sequence[float]]


def tuning_for(language: str) -> Tuning:
    return TUNINGS.get(language.split("-")[0], LARGE_STEP)


class Cutter:
    """The product's `split` for one track, which notes in `cut_by` what decided.

    - `punctuation`: the captions have it, so the rules find the sentences.
    - `model`: they do not, or they are Chinese. The model and the pauses decide.
    - `model_missing`: the same captions without a `score`. The rules do what they can.

    `joins` says whether short passages may take a neighbour. Not where the model cut captions
    without punctuation: judged there, it helped as often as it brought in a badly cut piece.
    """

    def __init__(self, score: Scorer | None = None) -> None:
        self.score = score
        self.cut_by: str | None = None
        self.joins = True

    def __call__(
        self,
        units: list[TimedUnit],
        language: str,
        kind: str,
        pause_seconds: float,
        hard_seconds: float,
        hard_tokens: int,
    ) -> Groups:
        punctuated = is_punctuated(units, language, kind)
        self.joins = True
        if punctuated and trusts_marks(language):
            self.cut_by = "punctuation"
            return split_by_rules(units, language, kind, math.inf, hard_seconds, hard_tokens)
        if self.score is None:
            self.cut_by = "model_missing"
            return split_by_rules(units, language, kind, pause_seconds, hard_seconds, hard_tokens)
        self.cut_by = "model"
        self.joins = not trusts_marks(language)
        tuning = tuning_for(language)
        text, ends = model_text(units, lower=not punctuated)
        scores = fused_scores(
            self.score(text, ends, tuning.step),
            pause_strength(units, kind),
            tuning.offset,
            tuning.sat,
            tuning.pause,
        )
        required = required_cuts(units, language, kind, punctuation=True)
        return without_silent_start(
            cut_by_scores(units, scores, required, hard_seconds, hard_tokens)
        )
