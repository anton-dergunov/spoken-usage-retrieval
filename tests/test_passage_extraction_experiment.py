from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "experiments/passage-extraction"
sys.path.insert(0, str(HERE))

import passages as P  # noqa: E402
import providers  # noqa: E402

from speech_retrieval.captions import segment_payload, split_by_rules  # noqa: E402
from speech_retrieval.models import TimedUnit  # noqa: E402
from speech_retrieval.text import spoken_word_count  # noqa: E402

LIMITS = (0.9, 15.0, 32)


def words(text: str, *, step: float = 0.4, pauses: dict[int, float] | None = None) -> list:
    units, now = [], 0.0
    for index, word in enumerate(text.split()):
        units.append(TimedUnit(word, now, now + min(0.4, step)))
        now += step + (pauses or {}).get(index, 0.0)
    return units


def payload(units: list[TimedUnit]) -> dict:
    return {
        "events": [
            {
                "tStartMs": round(unit.start * 1000),
                "dDurationMs": 4000,
                "segs": [{"utf8": unit.text}],
            }
            for unit in units
        ]
    }


def random_track(seed: int, count: int = 300) -> tuple[list[TimedUnit], list[float]]:
    rng = random.Random(seed)
    pauses = {i: rng.choice((0.0, 0.0, 0.0, 0.5, 1.5)) for i in range(count)}
    text = " ".join(rng.choice(("sí", "claro", "vivo", ">> bueno", "aquí.")) for _ in range(count))
    units = words(text, pauses=pauses)
    return units, [rng.random() ** 4 for _ in units]


SETTINGS = P.Settings(95, None, 0.2, 0.5, 0.8, 1.0)


@pytest.mark.parametrize("seed", range(4))
def test_every_method_keeps_all_words_in_order_and_the_limits(seed: int) -> None:
    units, scores = random_track(seed)
    for name, split in P.local_splits(units, scores, "es", "automatic", SETTINGS).items():
        groups = split(list(units), "es", "automatic", *LIMITS)
        assert [unit for group, _ in groups for unit in group] == units, name
        for group, _ in groups:
            # The rules cut after the word that passes the limit, as they always did.
            slack = 2.0 if name in (P.RULES, P.PAUSE) else 0.0
            assert group[-1].end - group[0].start <= LIMITS[1] + slack or len(group) == 1
            assert sum(spoken_word_count(unit.text) for unit in group) <= LIMITS[2]


def test_scores_choose_the_cuts_and_a_long_stretch_is_cut_at_its_least_bad_place() -> None:
    units = words("a " * 50, step=0.2)
    scores = [-5.0] * 50
    scores[9], scores[30] = 2.0, -1.0
    groups = P.cut_by_scores(units, scores, {}, 15.0, 32)
    assert P.boundaries(groups) == {9, 30}
    assert [reason for _, reason in groups] == ["punctuation", "forced", "end"]


def test_a_required_cut_is_always_made() -> None:
    units = words("a " * 10)
    groups = P.cut_by_scores(units, [-9.0] * 10, {3: "speaker"}, 15.0, 32)
    assert P.boundaries(groups) == {3}


def test_sentence_ends_as_captioned_match_the_ones_the_product_finds() -> None:
    units = words("Hola. El Sr. Pra vive aquí. ¿Y tú? >> Yo no")
    rules = P.boundaries(split_by_rules(list(units), "es", "automatic", 1e9, 1e9, 10**9))
    assert set(P.required_cuts(units, "es", "automatic", punctuation=True)) == rules


def test_the_model_text_points_at_the_last_character_of_every_unit() -> None:
    units = words(">> Hola Juan ¿qué tal")
    text, ends = P.model_text([units[0], *units[1:]], lower=True)
    assert text[ends[1]] == "a" and text[ends[-1]] == "l" and text == text.lower()
    lines = [TimedUnit("我们走吧", 0, 1), TimedUnit("好的", 1, 2), TimedUnit("OK", 2, 3)]
    assert P.model_text(lines, lower=False) == ("我们走吧好的 OK", [3, 5, 8])


def test_a_longer_silence_never_counts_as_a_weaker_pause() -> None:
    units = words("a b c d e f", pauses={2: 1.0, 4: 3.0})
    strengths = P.pause_strength(units, "automatic")
    assert strengths[0] == 0 and strengths[0] < strengths[2] < strengths[4]


@pytest.mark.parametrize(
    ("answer", "cuts"),
    [
        ({"cut_after": [2, 5]}, [2, 5]),
        ({"cut_after": [5, 2]}, None),
        ({"cut_after": [0]}, None),
        ({"cut_after": [11]}, None),
        ({"cut_after": [2, 2]}, None),
        ({"cut_after": ["2"]}, None),
        ({"cut_after": []}, None),
        ([], None),
    ],
)
def test_only_rising_numbers_of_existing_units_are_accepted(answer: object, cuts: object) -> None:
    assert P.valid_cuts(answer, 10) == cuts


def test_the_ceiling_cuts_where_it_was_told_and_leaves_the_rest_to_the_rules() -> None:
    scores = P.ceiling_scores(10, 3, 7, [2, 4], outside={0, 5, 8})
    assert [i for i, score in enumerate(scores) if score > 0] == [0, 2, 4, 6, 8]


def match(text: str, first: int, last: int, units: list[TimedUnit]) -> P.Match:
    return P.Match(text, "common", first, last, 0, len(units[last].text))


def test_the_match_is_found_in_the_passage_and_a_cut_inside_it_is_a_failure() -> None:
    units = words(">> Vivo en Madrid. Me gusta mucho Madrid y su gente.")
    made = segment_payload(payload(units), video_id="v", caption_kind="automatic", join_below=0)
    found = P.passage_for(made, units, match("Madrid.", 3, 3, units))
    assert found is not None
    segment, (start, end) = found
    assert segment.text[start:end] == "Madrid."
    first = P.passage_for(made, units, P.Match("Vivo", "rare", 1, 1, 0, 4))
    assert first is not None and first[0].text[slice(*first[1])] == "Vivo"
    assert P.passage_for(made, units, match("Madrid Me", 3, 4, units)) is None


def test_equal_passages_become_one_card_with_all_their_methods() -> None:
    units = words("Vivo en Madrid. Me gusta mucho Madrid y su gente.")
    made = segment_payload(payload(units), video_id="v", caption_kind="automatic", join_below=0)
    one = P.passage_for(made, units, match("gusta", 4, 4, units))
    other = P.passage_for(made, units, match("en", 1, 1, units))
    cards = P.cards({"rules": one, "sat": one, "gemini": other, "pause": None})
    assert [card["methods"] for card in cards] == [["rules", "sat"], ["gemini"]]


def test_the_same_seed_draws_the_same_match() -> None:
    units, _ = random_track(1)
    bands = {"claro": "common", "vivo": "rare"}
    one = P.draw_match(units, bands, "common", "es", "seed")
    assert one == P.draw_match(units, bands, "common", "es", "seed")
    assert one is not None and units[one.first].text == "claro"


def clip(number: int) -> dict:
    cards = [
        {
            "methods": methods,
            "text": f"texto {number} {i}",
            "match": [0, 5],
            "start": 10.0 + i,
            "end": 14.0 + i,
            "clip_start": 9.65 + i,
            "clip_end": 14.65 + i,
            "timing": [[0, 5, 10.0 + i]],
        }
        for i, methods in enumerate((["rules", "pause"], ["sat", "sat-pause"], ["gemini"]))
    ]
    return {
        "id": f"clip{number}",
        "group": "unpunctuated",
        "language": "es",
        "video_id": f"video{number}",
        "match": {"text": "texto"},
        "around": "algo",
        "cards": cards,
        "cut_through": [],
    }


def test_neither_the_owner_nor_the_judge_sees_a_method_or_a_repeat() -> None:
    from listening_task import build_items
    from run_passages import judge_items

    clips = [clip(number) for number in range(20)]
    items, key = build_items(clips, 4, 25, lambda _: 100.0)
    judged = judge_items(clips, 2)
    assert len(items) == 24 and len({item["id"] for item in items}) == 24
    assert len(judged) == 40 and len({item["seen"]["id"] for item in judged}) == 40
    for shown in (items, [item["seen"] for item in judged]):
        text = json.dumps(shown)
        assert not any(name in text for name in ("rules", "pause", "sat", "gemini", "method"))
        assert "clip1" not in text and "video1" not in text and "copy" not in text
    places = {name: number for number, name in enumerate(key)}
    twice = [entry["clip"] for entry in key.values() if entry["copy"]]
    for name in twice:
        both = [places[item] for item, entry in key.items() if entry["clip"] == name]
        assert min(both) < 12 <= max(both)


def test_letters_lead_back_to_the_right_card() -> None:
    from run_passages import judge_items

    clips = [clip(number) for number in range(5)]
    by_id = {row["id"]: row for row in clips}
    for item in judge_items(clips, 2):
        for letter, index in zip("ABC", item["order"], strict=True):
            card = by_id[item["clip"]]["cards"][index]
            assert item["seen"]["cards"][letter]["text"] == card["text"]


def test_the_second_pass_always_shows_another_order() -> None:
    from run_passages import judge_items

    clips = [clip(number) for number in range(40)]
    shown: dict[str, list[list[int]]] = {}
    for item in judge_items(clips, 2):
        shown.setdefault(item["clip"], []).append(item["order"])
    assert all(first != second for first, second in shown.values())


def test_a_cut_through_the_match_counts_as_a_failure() -> None:
    row = clip(1)
    row["cards"] = row["cards"][1:]
    good = P.good_by_method(row, [True, False])
    assert good == {
        "rules": False,
        "pause": False,
        "sat": True,
        "sat-pause": True,
        "gemini": False,
    }


@pytest.mark.parametrize(
    ("share", "answer"),
    [
        ({"rules": 0.6, "pause": 0.6, "sat": 0.7, "sat-pause": 0.7, "gemini": 0.7}, "close"),
        ({"rules": 0.4, "pause": 0.4, "sat": 0.4, "sat-pause": 0.6, "gemini": 0.8}, "stage 2"),
        ({"rules": 0.4, "pause": 0.7, "sat": 0.4, "sat-pause": 0.5, "gemini": 0.8}, "pause rule"),
        ({"rules": 0.4, "pause": 0.5, "sat": 0.5, "sat-pause": 0.5, "gemini": 0.8}, "ask"),
    ],
)
def test_the_decision_follows_the_rule_fixed_before_judging(share: dict, answer: str) -> None:
    decided = P.decide({"unpunctuated": share})
    assert decided["unpunctuated"].startswith(answer)
    assert P.overall(decided).startswith("stop" if answer == "close" else answer)


def test_the_interval_and_kappa_on_known_answers() -> None:
    rows = [{"a": True, "b": False}] * 10 + [{"a": True, "b": True}] * 10
    found = P.paired_difference(rows, "a", "b")
    assert found["difference"] == 0.5 and 0.2 < found["low"] < 0.5 < found["high"] < 0.8
    assert P.kappa([(True, True), (False, False)]) == 1
    assert P.kappa([(True, True), (True, False), (False, True), (False, False)]) == 0


def test_passages_are_counted_by_their_length() -> None:
    judged = [("a " * 5, False), ("a " * 6, True), ("a " * 28, True), ("a " * 29, False)]
    found = P.good_by_length(judged)
    assert list(found) == ["1-5", "6-10", "11-15", "16-22", "23-28", "29+"]
    assert found["1-5"] == {"passages": 1, "good": 0}
    assert found["6-10"] == {"passages": 1, "good": 1}
    assert found["23-28"] == {"passages": 1, "good": 1}
    assert found["29+"] == {"passages": 1, "good": 0}


def test_each_group_says_what_the_model_adds_to_the_pause_rule() -> None:
    from run_passages import by_group

    clips = [clip(number) for number in range(6)]
    answers = {c["id"]: {"good": [False, True, True], "best": 1, "marks": [[]] * 3} for c in clips}
    group = by_group(clips, [answers])["unpunctuated"]
    assert group["sat_pause_against_pause"] == {"difference": 1.0, "low": 1.0, "high": 1.0}


def test_no_call_is_sent_that_could_pass_the_cap(tmp_path: Path) -> None:
    budget = providers.Budget(tmp_path / "spend.jsonl", 1.0)
    budget.hold(0.6)
    with pytest.raises(providers.Refused):
        budget.hold(0.5)
    budget.settle(0.6, {"usd": 0.3})
    budget.hold(0.5)
    assert providers.Budget(tmp_path / "spend.jsonl", 1.0).spent == 0.3
