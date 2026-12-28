from __future__ import annotations

import json
import random
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from speech_retrieval.captions import segment_payload, split_by_rules, split_without_model
from speech_retrieval.models import TimedUnit
from speech_retrieval.sentence_cuts import (
    CHINESE,
    LARGE_STEP,
    SMALL_STEP,
    Cutter,
    logit,
    tuning_for,
    without_silent_start,
)
from speech_retrieval.text import spoken_word_count

EXPERIMENTS = Path(__file__).parents[1] / "experiments"
LIMITS = (0.9, 15.0, 32)


def track(text: str, *, step: float = 0.4) -> list[TimedUnit]:
    """One unit per word. `|` is a silence of two seconds."""
    units, now = [], 0.0
    for word in text.split():
        if word == "|":
            now += 2
            continue
        units.append(TimedUnit(word, now, now + 0.4))
        now += step
    return units


def ends_at(*words: str):
    """A model that is sure of a sentence end after these words, and nowhere else."""

    def score(text, ends, step):
        return [0.99 if text[: end + 1].endswith(words) else 0.001 for end in ends]

    return score


def texts(groups) -> list[str]:
    return [" ".join(unit.text for unit in units) for units, _ in groups]


@pytest.mark.parametrize(
    ("tuning", "path"),
    [
        (LARGE_STEP, "better-cuts/tuning-384.json"),
        (SMALL_STEP, "passage-extraction/tuning.json"),
    ],
)
def test_the_numbers_are_the_tuned_ones(tuning, path):
    found = json.loads((EXPERIMENTS / path).read_text(encoding="utf-8"))["settings"]
    assert (tuning.offset, tuning.sat, tuning.pause) == (
        found["offset"],
        found["sat"],
        found["pause"],
    )


def test_which_language_is_read_how():
    assert [tuning_for(name).step for name in ("es", "ru", "zh", "ar", "th")] == [
        384,
        384,
        384,
        256,
        256,
    ]
    assert tuning_for("zh-Hans") == tuning_for("zh") == CHINESE
    # Without a pause, a cut is wanted from the model's own threshold on.
    assert CHINESE.offset + CHINESE.sat * logit(0.25) == pytest.approx(0)
    assert (CHINESE.sat, CHINESE.pause) == (SMALL_STEP.sat, SMALL_STEP.pause)


BARE = "hoy hace mucho frío en la calle mañana vamos todos juntos al cine"
MARKED = "Hoy hace mucho frío. Mañana vamos | al cine."


def test_captions_with_punctuation_need_no_model():
    def never(*_):
        raise AssertionError("the model was asked")

    cutter = Cutter(never)
    groups = cutter(track(MARKED), "es", "automatic", *LIMITS)
    assert texts(groups) == ["Hoy hace mucho frío.", "Mañana vamos al cine."]
    assert cutter.cut_by == "punctuation"


def test_captions_without_punctuation_are_cut_by_the_model():
    cutter = Cutter(ends_at("calle"))
    groups = cutter(track(BARE), "es", "automatic", *LIMITS)
    assert texts(groups) == [BARE[:31], BARE[32:]]
    assert [reason for _, reason in groups] == ["punctuation", "end"]
    assert cutter.cut_by == "model"


def test_chinese_is_cut_by_the_model_also_where_it_has_marks():
    lines = [TimedUnit(text, i, i + 0.9) for i, text in enumerate(["我们走吧。", "好的", "再见"])]
    cutter = Cutter(ends_at("好的"))
    groups = cutter(lines, "zh", "manual", *LIMITS)
    assert texts(groups) == ["我们走吧。", "好的", "再见"]
    assert cutter.cut_by == "model"


@pytest.mark.parametrize("text", [BARE, MARKED, BARE.replace("calle ", "calle | ")])
def test_without_the_model_the_rules_cut_as_the_library_does_by_default(text):
    cutter = Cutter()
    groups = cutter(track(text), "es", "automatic", *LIMITS)
    assert groups == split_without_model(track(text), "es", "automatic", *LIMITS)
    assert cutter.cut_by == ("punctuation" if text == MARKED else "model_missing")
    if text != MARKED:
        assert groups == split_by_rules(track(text), "es", "automatic", *LIMITS)


def test_the_model_reads_lower_case_only_where_there_is_no_punctuation():
    read = []

    def score(text, ends, step):
        read.append((text, step))
        return [0.001] * len(ends)

    Cutter(score)(track("Hola Ana OK"), "ar", "automatic", *LIMITS)
    Cutter(score)([TimedUnit("我说OK。", 0, 1), TimedUnit("好的。", 1, 2)], "zh", "manual", *LIMITS)
    assert read == [("hola ana ok", 256), ("我说OK。 好的。", 384)]


@pytest.mark.parametrize("seed", range(6))
def test_no_word_is_lost_and_the_limits_hold(seed):
    rng = random.Random(seed)
    vocabulary = ("sí", "claro", "vivo", ">> bueno", "[risas]", "|")
    units = track(" ".join(rng.choice(vocabulary) for _ in range(400)).replace(">> ", ">>"))
    units = [replace(unit, text=unit.text.replace(">>", ">> ")) for unit in units]
    cutter = Cutter(lambda text, ends, step: [rng.random() ** 4 for _ in ends])
    groups = cutter(list(units), "es", "automatic", *LIMITS)
    assert cutter.cut_by == "model"
    assert [unit for group, _ in groups for unit in group] == units
    for group, _ in groups:
        assert group[-1].end - group[0].start <= LIMITS[1]
        assert sum(spoken_word_count(unit.text) for unit in group) <= LIMITS[2]


def test_a_label_and_a_silence_are_no_beginning():
    groups = [(track("[música] | [risas] hola a todos"), "end")]
    assert without_silent_start(groups) == [
        (groups[0][0][:1], "pause"),
        (groups[0][0][1:], "end"),
    ]
    labels = track("[música] | [risas]")
    assert without_silent_start([(labels, "forced")]) == [
        (labels[:1], "pause"),
        (labels[1:], "forced"),
    ]
    for text in ("[risas] hola a todos", "hola [risas] | a todos", "[música] |"):
        assert without_silent_start([(track(text), "end")]) == [(track(text), "end")]


def passages(words: list[str], language: str, split: Any, **options: Any) -> list[str]:
    events = [
        {"tStartMs": i * 400, "dDurationMs": 400, "segs": [{"utf8": word}]}
        for i, word in enumerate(words)
    ]
    return [
        segment.text
        for segment in segment_payload(
            {"events": events},
            video_id="v",
            source_language=language,
            caption_kind="manual" if language == "zh" else "automatic",
            split=split,
            **options,
        )
    ]


def test_the_model_s_cuts_are_joined_only_in_chinese() -> None:
    spanish = "hoy hace frío mañana vamos al cine".split()
    apart = ["hoy hace frío", "mañana vamos al cine"]
    cutter = Cutter(ends_at("frío"))
    assert passages(spanish, "es", cutter) == apart
    assert not cutter.joins
    # A split that says nothing about it is joined.
    assert passages(spanish, "es", lambda *args: cutter(*args)) == [" ".join(apart)]

    chinese = ["今天很冷", "明天去看电影"]
    assert passages(chinese, "zh", Cutter(ends_at("很冷"))) == [" ".join(chinese)]
    assert passages(chinese, "zh", Cutter(ends_at("很冷")), join_below=0) == chinese


def test_punctuated_captions_are_joined_and_one_cutter_can_do_both() -> None:
    cutter = Cutter(ends_at("frío"))
    assert passages("hoy hace frío mañana vamos al cine".split(), "es", cutter) != []
    assert not cutter.joins
    assert passages("Hoy hace frío. Mañana vamos al cine.".split(), "es", cutter) == [
        "Hoy hace frío. Mañana vamos al cine."
    ]
    assert cutter.joins
