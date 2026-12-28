from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1] / "experiments/better-cuts"
sys.path.insert(0, str(HERE))

import run_checks as C  # noqa: E402
import run_tests as T  # noqa: E402

from speech_retrieval.captions import automatic_units, split_by_rules  # noqa: E402
from speech_retrieval.models import TimedUnit  # noqa: E402

P = T.P


def units(text: str) -> list[TimedUnit]:
    return [TimedUnit(word, i * 0.4, i * 0.4 + 0.4) for i, word in enumerate(text.split())]


def bare(text: str, language: str) -> tuple[str, set[int]]:
    made = units(text)
    true = set(P.required_cuts(made, language, "automatic", punctuation=True))
    stripped, ends = T.bare_track(made, true)
    return " ".join(unit.text for unit in stripped), ends


@pytest.mark.parametrize(
    ("language", "text", "expected", "ends"),
    [
        ("ar", "كيف حالك؟ أنا بخير، شكرا. نعم", "كيف حالك أنا بخير شكرا نعم", {1, 4}),
        ("hi", "मैं ठीक हूँ। आप कैसे", "मैं ठीक हूँ आप कैसे", {2}),
        ("es", "¿Qué tal? Muy bien. Adiós", "qué tal muy bien adiós", {1, 3}),
        # A mark that stands alone belongs to the word before it.
        ("fr", "Tu viens ? Oui ! Bien", "tu viens oui bien", {1, 2}),
        # A change of speaker stays an end, but its sign is not shown.
        ("en", "a good way to >> Yeah, sure", "a good way to yeah sure", {3}),
        ("en", "a good way to >> >> Yeah, sure", "a good way to yeah sure", {3}),
    ],
)
def test_no_answer_stays_in_the_text(language, text, expected, ends) -> None:
    assert bare(text, language) == (expected, ends)


def test_the_end_of_the_track_is_no_cut() -> None:
    made = units("Hola . Vale . ?")
    stripped, ends = T.bare_track(made, {1, 3, 4})
    assert [unit.text for unit in stripped] == ["hola", "vale"]
    assert ends == {0}
    assert len(split_by_rules(stripped, "es", "automatic", *T.pilot.LIMITS)) == 1


def test_a_serious_fault_costs_twice_as_much_as_a_small_one() -> None:
    small, half = ["extra", "too_long"], 0.5
    assert T.score(True, [], small, half) == 1
    assert T.score(False, ["extra"], small, half) == 0.5
    assert T.score(False, ["extra", "too_long"], small, half) == 0.5
    assert T.score(False, ["extra", "ends_mid"], small, half) == 0
    assert T.score(False, ["unclear"], small, half) == 0
    assert T.score(False, [], small, half) == 0


def test_a_language_keeps_the_smaller_step_or_the_rules_where_they_are_better() -> None:
    assert T.ends_decision(0.4, 0.72, 0.70, 0.02) == "384"
    assert T.ends_decision(0.4, 0.72, 0.699, 0.02) == "256"
    assert T.ends_decision(0.8, 0.72, 0.72, 0.02) == "rules"
    assert T.ends_decision(0.71, 0.72, 0.70, 0.02) == "rules"


def test_chinese_moves_only_if_every_check_allows_it() -> None:
    assert T.steps_decision(-0.09, True, "384", -0.1) == "384"
    assert T.steps_decision(-0.1, True, "384", -0.1) == "256"
    assert T.steps_decision(-0.09, False, "384", -0.1) == "256"
    assert T.steps_decision(-0.09, True, "256", -0.1) == "256"


def joining(all_today, gently_today, gently_all, trusted=True) -> str:
    names = ("all-today", "gently-today", "gently-all")
    found = {
        name: {"difference": middle, "low": low}
        for name, (middle, low) in zip(names, (all_today, gently_today, gently_all), strict=True)
    }
    return T.joining_decision(found, trusted, -0.05, 0.1)


def test_which_way_of_joining_ships() -> None:
    assert joining((0.04, -0.04), (0.2, 0.1), (0.05, 0.01)) == "all"
    assert joining((0.04, -0.04), (0.2, 0.1), (0.1, 0.01)) == "gently"
    assert joining((0.04, -0.04), (0.2, 0.1), (0.1, 0.0)) == "all"
    assert joining((0.04, -0.05), (0.02, -0.04), (0.0, -0.1)) == "gently"
    assert joining((0.0, -0.04), (0.0, -0.04), (0.0, -0.1)) == "today"
    assert joining((0.2, 0.1), (0.2, 0.1), (0.0, -0.1), trusted=False) == "today"


def test_torn_off_ends_stay_out_only_if_that_is_clearly_better() -> None:
    assert T.torn_decision(0.01, True) == "whole"
    assert T.torn_decision(0.0, True) == "all"
    assert T.torn_decision(0.01, False) == "all"


def test_the_interval_resamples_videos() -> None:
    one_video = [{"video_id": "a", "x": float(i % 2), "y": 0.0} for i in range(20)]
    found = T.difference(one_video, "x", "y", seed=1)
    assert found == {"difference": 0.5, "low": 0.5, "high": 0.5}


def test_a_language_keeps_the_rules_unless_the_model_is_ahead() -> None:
    assert C.language_decision(0.01, 0.0, True) == "model"
    assert C.language_decision(0.3, -0.01, True) == "rules"
    assert C.language_decision(0.0, 0.1, True) == "rules"
    assert C.language_decision(0.3, 0.3, False) == "undecided"


def test_joining_stays_on_unless_it_is_behind() -> None:
    assert C.joining_decision(0.0, True) == "joined"
    assert C.joining_decision(-1e-17, True) == "joined"
    assert C.joining_decision(-0.01, True) == "alone"
    assert C.joining_decision(0.2, False) == "undecided"


def test_a_caption_file_loses_its_marks_but_no_time() -> None:
    segs = [
        {"utf8": ">> Hello,"},
        {"utf8": " Anna.", "tOffsetMs": 400},
        {"utf8": " ?", "tOffsetMs": 800},
        {"utf8": " [Music]", "tOffsetMs": 1200},
    ]
    payload: dict[str, Any] = {
        "events": [{"tStartMs": 1000, "dDurationMs": 2000, "segs": segs}, {"tStartMs": 9}]
    }
    made = automatic_units(C.bare_payload(payload))
    assert [(unit.text, unit.start) for unit in made] == [
        ("hello", 1.0),
        ("anna", 1.4),
        ("[music]", 2.2),
    ]
    assert payload["events"][0]["segs"][0]["utf8"] == ">> Hello,"  # the original stays


def test_a_wrong_cut_begins_and_ends_inside_a_sentence() -> None:
    made = units(" ".join(f"w{i}" for i in range(60)))
    ends = {4, 16, 18, 31, 45}
    # 5-16 ends two words before another end, and 46-59 has no known end.
    assert C.sentences_to_shift(made, ends, []) == [(19, 31), (32, 45)]
    assert C.sentences_to_shift(made, ends, [(made[20].start, made[22].end)]) == [(32, 45)]
