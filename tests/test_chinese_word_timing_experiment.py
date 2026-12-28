"""Scoring logic of the Chinese word-timing experiment. No model, recording or network."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("jieba")

HOME = Path(__file__).parents[1] / "experiments" / "chinese-word-timing"
sys.path.insert(0, str(HOME))

from slow_channels import Row, said_at  # noqa: E402
from slow_channels import decide as decide_slow  # noqa: E402
from word_timing import (  # noqa: E402
    choose_cut,
    decide,
    errors,
    gain_interval,
    hand_checked_starts,
    heard_characters,
    line_starts,
    locate_units,
    recognized_share,
    recognized_starts,
    starts_from_ranges,
    summarize,
    syllable_starts,
    words_of,
)

from speech_retrieval.models import TimedUnit  # noqa: E402

TEXT = "我昨天去银行 然后回家"
WORDS = [(0, 1), (1, 3), (3, 4), (4, 6), (7, 9), (9, 11)]


def config() -> dict:
    return json.loads((HOME / "config-v1.json").read_text(encoding="utf-8"))


def test_words_are_those_of_the_index_without_numbers_in_digits():
    assert words_of(TEXT) == WORDS
    assert words_of("有2024个") == [(0, 1), (5, 6)]


def test_a_caption_line_spreads_its_time_over_its_characters():
    lines = [TimedUnit("我昨天去银行", 10.0, 13.0), TimedUnit("- 然后回家", 12.4, 14.4)]
    # The first line is shown until the second one starts.
    assert line_starts(TEXT, WORDS, lines) == [10.0, 10.4, 11.2, 11.6, 12.4, 13.4]
    assert line_starts(TEXT, WORDS, lines[1:])[:2] == [None, None]


def test_model_times_are_taken_from_the_first_range_that_touches_a_word():
    ranges = locate_units(TEXT, [("我", 0.1), ("昨", 0.3), ("天", 0.5), ("去银行", 0.7)])
    assert starts_from_ranges(WORDS, ranges) == [0.1, 0.3, 0.7, 0.7, None, None]


def interval_file(*sounds: tuple[float, str]) -> str:
    rows = [f'{start}\n{start + 0.1}\n"{sound}"' for start, sound in sounds]
    head = ['File type = "ooTextFile"', "", "1", '"IntervalTier"', '"x"', "0", "2", str(len(rows))]
    return "\n".join([*head, *rows])


def test_a_syllable_starts_with_its_initial():
    labels = interval_file((0, "sil"), (0.2, "k"), (0.3, "a2"), (0.4, "er2"), (0.5, "sp1"))
    assert syllable_starts(labels) == [0.2, 0.4]


def test_hand_checked_times_need_one_syllable_per_character():
    assert hand_checked_starts("昨天，去。", [0.1, 0.2, 0.3]) == [0.1, 0.3]
    assert hand_checked_starts("昨天，去。", [0.1, 0.2]) is None
    assert hand_checked_starts("去KTV", [0.1]) is None


def test_whisper_times_a_word_only_where_its_own_word_starts():
    heard = heard_characters(
        [
            {"word": "我昨", "start": 0.0},
            {"word": "天", "start": 0.4},
            {"word": "去", "start": 0.6},
            {"word": "銀行", "start": 0.8},
            {"word": "回", "start": 1.5},
        ],
        10.0,
    )
    starts, complete = recognized_starts(TEXT, WORDS, heard)
    # 昨天 starts inside a recognized word, and the single 回 is too little to match on.
    assert starts == [10.0, None, 10.6, 10.8, None, None]
    assert complete == [True, True, True, True, False, False]


def test_a_word_without_a_time_is_a_miss():
    values = errors([1.0, None, 3.4, 9.0], [1.1, 2.0, 3.0, None])
    assert values == [-0.1, None, 0.4]
    summary = summarize(values, [0.3])
    assert (summary["words"], summary["without_time"]) == (3, 1)
    assert summary["within"]["0.3"] == round(1 / 3, 4)


def test_the_gain_is_resampled_by_video():
    same = gain_interval([("a", True, False), ("b", True, False)], seed=1)
    assert (same["gain"], same["low"], same["high"]) == (1.0, 1.0, 1.0)
    mixed = gain_interval([("a", True, False), ("b", False, True)], seed=1)
    assert mixed["low"] < 0 < mixed["high"]


def test_a_cut_is_never_the_start_and_needs_recognized_text():
    rules = config()["cuts"]
    reference: list[float | None] = [0.0, 0.3, 0.7, 0.9, 1.6, 2.0]
    assert choose_cut(TEXT, WORDS, reference, [True] * 6, rules, "k") in {1, 2}
    assert (
        choose_cut(TEXT, WORDS, reference, [True, True, False, True, True, True], rules, "k")
        is None
    )
    assert choose_cut(TEXT, WORDS, [None] * 6, [True] * 6, rules, "k") is None


def test_too_much_speech_counts_against_a_cut():
    assert recognized_share("昨天去銀行", "昨天去银行。") == 1.0
    assert recognized_share("昨天", "我昨天去银行") == pytest.approx(1 / 3, abs=1e-4)
    assert recognized_share("昨天", "") == 0.0


@pytest.mark.parametrize(
    ("hand", "gain", "low", "cuts", "align"),
    [
        (0.95, 0.2, 0.1, 9, True),
        (0.85, 0.2, 0.1, 9, False),
        (0.95, 0.1, 0.05, 9, False),
        (0.95, 0.2, -0.01, 9, False),
        (0.95, 0.2, 0.1, 5, False),
    ],
)
def test_every_condition_of_the_rule_is_needed(hand, gain, low, cuts, align):
    decision = decide(
        {"mms": {"within": {"0.3": hand}}},
        {"lines": {"within": {"0.3": 0.6}}, "mms": {"within": {"0.3": 0.8}}},
        {"mms": {"gain": gain, "low": low}},
        {"mms": cuts, "lines": 5},
        config()["decision"],
        config()["models"],
    )
    assert decision["best_model"] == "mms"
    assert decision["align"] is align


# ── second round: slow channels ─────────────────────────────────────────────


def round_two() -> dict:
    return json.loads((HOME / "config-v2.json").read_text(encoding="utf-8"))


def spoken(channel: str, pace: float, *errors: float, first: bool = True) -> list[Row]:
    return [
        Row(channel, f"{channel}-{first}", first, pace, 0.0, 10.0 + error, (10.0, 10.0))
        for error in errors
    ]


def test_words_on_which_the_models_disagree_have_no_reference():
    assert said_at(Row("a", "v", True, 3.0, 0.0, 1.0, (1.0, 1.1)), 0.15) == pytest.approx(1.05)
    assert said_at(Row("a", "v", True, 3.0, 0.0, 1.0, (1.0, 1.2)), 0.15) is None
    assert said_at(Row("a", "v", True, 3.0, 0.0, 1.0, (1.0, None)), 0.15) is None


def test_plain_spreading_must_be_good_in_every_channel():
    good = spoken("fast", 5.0, *[0.1] * 400) + spoken("fast", 5.0, *[0.1] * 400, first=False)
    assert decide_slow(good, round_two())["way"] == "plain"
    slow = [*[0.1] * 20, *[0.9] * 20]
    rows = good + spoken("slow", 2.0, *slow) + spoken("slow", 2.0, *slow, first=False)
    found = decide_slow(rows, round_two())
    assert found["plain"]["share"] > 0.9 and found["plain"]["failing_channels"] == ["slow"]
    # Without the slow lines it passes, on both halves.
    assert (found["way"], found["limit"]) == ("safe", 2.25)


def test_the_limit_must_hold_on_the_other_videos_too():
    rows = spoken("a", 3.0, *[0.1] * 100) + spoken("a", 3.0, *[0.9] * 100, first=False)
    found = decide_slow(rows, round_two())
    assert found["limit"] == 1.5 and found["way"] == "whole"


def test_a_channel_with_few_words_does_not_decide_slow():
    rows = spoken("a", 5.0, *[0.1] * 300) + spoken("b", 5.0, *[0.9] * 29)
    assert decide_slow(rows, round_two())["plain"]["passes"]
