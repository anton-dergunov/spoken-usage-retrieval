"""Scoring of the listening answers in Plan 28, step 3."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parents[1] / "experiments/caption-sources"
sys.path.insert(0, str(HERE))

from run_step2 import spelling_only  # noqa: E402
from run_step3 import collect, difference, interval, score  # noqa: E402


def clip(name, said="yes", text="yes", easy="yes", closer="same", **more):
    first = {"said": said, "text": text, "easy": easy}
    return {
        "id": name,
        "kind": "automatic",
        "language": "es",
        "video_id": name,
        "channel_id": "es/one",
        "uploaded": "20260101",
        "caption": "Una frase completa.",
        "difference": 0.0,
        "first": first,
        "final": first,
        "closer": closer,
        "closer_filled_in": False,
        "cannot_judge": False,
        **more,
    }


def test_the_interval_of_a_perfect_score_does_not_reach_one_hundred_percent_from_below():
    assert interval(120, 120) == [0.969, 1.0]
    assert interval(0, 0) is None


def test_difference_ignores_case_and_punctuation_and_counts_missing_words():
    assert difference("Hola, Ana.", "hola ana", "es") == 0
    assert difference("hola", "hola ana", "es") == 0.5
    assert difference("hola ana", "", "es") == 2


def test_the_answers_from_before_the_second_text_count_and_repeats_stay_apart():
    base = {"said": "yes", "text": "yes", "easy": "yes"}
    labels = {
        "a": {"value": {**base, "text": "no", "first": base, "closer": "whisper"}},
        "b": {"value": {**base, "closer": "same", "closer_auto": True}},
    }
    entry = {"clip": "automatic/es/one", "whisper_text": "una frase"}
    key = {"b": {**entry, "copy": 1}, "a": {**entry, "copy": 0}}
    source = {
        "id": "automatic/es/one",
        "text": "una frase",
        **dict.fromkeys(("kind", "language", "channel_id", "video_id"), "es"),
        **dict.fromkeys(("word", "match", "start", "end", "boundary")),
    }
    (row,) = collect(labels, key, [source], {"es": "20250101"})
    assert (row["item"], row["first"]["text"], row["final"]["text"]) == ("a", "yes", "no")
    assert row["repeat"]["item"] == "b" and row["repeat"]["closer_filled_in"]


def test_cannot_judge_leaves_the_denominator_and_the_worst_quarter_is_compared_with_the_rest():
    clips = [clip(f"c{i}", difference=0.0) for i in range(6)]
    clips += [clip("bad", text="no", closer="whisper", difference=0.9)]
    clips += [clip("flawed", text="small", difference=0.5, caption="sin punto")]
    clips += [clip("skipped", cannot_judge=True)]
    result = score(clips)
    group = result["groups"]["automatic/es"]
    assert (group["clips"], group["cannot_judge"]) == (8, 1)
    assert group["whisper_lead_points"] == 12.5
    test = result["planned_ranking_test"]["text is not fully right"]
    assert (test["chosen"], test["others"], test["ratio"]) == ([2, 2], [0, 6], None)
    marks = result["tried_after_seeing_the_labels"]["no sentence mark in the clip"]
    assert marks["text is not fully right"]["chosen"] == [1, 1]


@pytest.mark.parametrize(
    ("said", "shown", "language", "count"),
    [("إلى", "الى", "ar", 1), ("قال", "كان", "ar", 0), ("mañana", "manana", "es", 1)],
)
def test_spellings_that_search_joins_are_counted_apart(said, shown, language, count):
    assert spelling_only([["substitute", said, shown, 0.0]], language) == count


def test_the_committed_results_come_from_the_committed_answers():
    answers = json.loads((HERE / "listening-answers.json").read_text(encoding="utf-8"))
    results = json.loads((HERE / "results-step3.json").read_text(encoding="utf-8"))
    assert {name: results[name] for name in score(answers)} == json.loads(
        json.dumps(score(answers))
    )
