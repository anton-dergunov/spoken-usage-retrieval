from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1] / "evaluation/clips-v1"
sys.path.insert(0, str(HERE))

import owner_task as T  # noqa: E402
import run_clips as R  # noqa: E402

CONFIG = R.load_config()


def answer(meaning: Any, grade: str, *flags: str, sure: bool = True) -> dict[str, Any]:
    return {"meaning": meaning, "grade": grade, "flags": list(flags), "sure": sure}


def test_words_are_drawn_evenly_and_always_alike() -> None:
    rows = [
        {"word": f"{size}-{number}-{kind}", "passages": size, "meanings": [{}] * kind}
        for size in (5, 29, 30, 99, 100, 5000)
        for number in range(12)
        for kind in (1, 2)
    ]
    drawn = R.draw_words(rows, CONFIG)
    assert drawn == R.draw_words(rows[::-1], CONFIG)
    assert len({row["word"] for row in drawn}) == 40
    assert sum(len(row["meanings"]) > 1 for row in drawn) == 30
    aside = [row for row in drawn if row["split"] == "aside"]
    assert len(aside) == 12
    assert {
        band: sum(r["band"] == band for r in aside) for band in ("common", "middle", "rare")
    } == {
        "common": 4,
        "middle": 4,
        "rare": 4,
    }


def test_the_random_rest_leaves_out_what_acervo_gets() -> None:
    first = [{"segment_id": "a"}, {"segment_id": "b"}]
    drawn = [{"segment_id": name} for name in "bcade"]
    assert [row["segment_id"] for row in R.others(first, drawn, 2)] == ["c", "d"]


def test_a_majority_decides_and_no_meaning_counts_as_bad() -> None:
    same = R.verdict([answer(1, "good", "too_long"), answer(1, "good")])
    assert (same["meaning"], same["counts_as"], same["sure"]) == (1, "good", True)
    assert same["flags"] == ["too_long"]
    three = R.verdict([answer(1, "good", "misheard"), answer(2, "bad"), answer(2, "usable")])
    assert (three["meaning"], three["grade"], three["sure"], three["flags"]) == (
        2,
        "usable",
        False,
        [],
    )
    none = R.verdict([answer("none", "good"), answer("none", "good")])
    assert (none["grade"], none["counts_as"]) == ("good", "bad")
    assert (
        R.verdict([answer(1, "good"), answer(2, "good"), answer("none", "good")])["meaning"]
        == "none"
    )
    assert not R.verdict([answer(1, "good", sure=False), answer(1, "good")])["sure"]


def test_only_complete_answers_are_taken() -> None:
    assert R.usable(answer(2, "good", "misheard"), 2)
    assert R.usable(answer("none", "bad"), 2)
    for wrong in (
        answer(3, "good"),
        answer(True, "good"),
        answer(1, "fine"),
        answer(1, "bad", "x"),
    ):
        assert not R.usable(wrong, 2)
    assert not R.usable({"meaning": 1, "grade": "good"}, 2)


def test_every_clip_is_asked_once_in_a_pass_and_calls_hold_one_word() -> None:
    clips = [{"id": f"{word}{n}", "word": word} for word in "ab" for n in range(25)]
    made = R.batches(clips, 10, 1, 0)
    assert sorted(row["id"] for batch in made for row in batch) == sorted(c["id"] for c in clips)
    assert all(len({row["word"] for row in batch}) == 1 and len(batch) <= 10 for batch in made)
    assert made != R.batches(clips, 10, 1, 1)


def test_the_owners_clips_are_random_first_and_unsure_after() -> None:
    clips = [{"id": f"{n:03}"} for n in range(500)]
    unsure = {f"{n:03}" for n in range(0, 500, 5)}
    drawn = T.draw(clips, unsure, CONFIG["owner"], 26)
    kinds = [list(drawn.values()).count(kind) for kind in ("random-a", "random-b", "unsure")]
    assert kinds == [25, 25, 30]
    assert all(name in unsure for name, kind in drawn.items() if kind == "unsure")
    assert drawn == T.draw(clips[::-1], unsure, CONFIG["owner"], 26)
    # The random part does not depend on what the judge said.
    other = T.draw(clips, set(), CONFIG["owner"], 26)
    assert other == {name: kind for name, kind in drawn.items() if kind != "unsure"}


def test_the_page_gives_nothing_away() -> None:
    video = dict.fromkeys(T.VIDEO, "v") | {"source_language": "es"}
    fields = ("sentence", "match", "sentence_start", "sentence_end", "clip_start", "clip_end")
    clip = {
        "id": "secret-id",
        "word": "banco",
        "draw": "others",
        "rank": 7,
        "score": 0.77,
        "segment_id": "seg_secret",
        "segments": [],
        "video": video,
        "context_before": {"text": "secret words"},
        **dict.fromkeys(fields, 1),
    }
    word = {
        "headword": "el banco",
        "meanings": [{"number": 1, "glosses": ["bank"], "definition": "Where money is."}],
    }
    items, key = T.build_items({"secret-id": clip}, {"banco": word}, {"secret-id": "unsure"}, 26)
    shown = json.dumps(items)
    for hidden in ("secret", "others", "unsure", "rank", "score", "draw", "grade", "context"):
        assert hidden not in shown
    assert key == {items[0]["id"]: {"clip": "secret-id", "draw": "unsure"}}


def test_a_video_that_did_not_play_is_no_answer() -> None:
    key = {name: {"clip": f"c{name}", "draw": "random-a"} for name in "abc"}
    labels = {
        "a": {
            "status": "done",
            "value": {"meaning": "none", "grade": "good", "flags": ["misheard"]},
        },
        "b": {"status": "done", "value": {"broken": True}},
        "c": {"status": "flag", "value": {"grade": "good"}},
    }
    found = R.owner_answers(labels, key)
    assert list(found) == ["ca"]
    assert (found["ca"]["grade"], found["ca"]["counts_as"]) == ("good", "bad")


def test_the_owners_answers_keep_the_order_they_were_given_in() -> None:
    key = {name: {"clip": f"c{name}", "draw": "random-a"} for name in "abc"}
    value = {"meaning": 1, "grade": "good"}
    labels = {
        "a": {"status": "done", "cts": "2026-12-28T23:00:00.000Z", "value": value},
        "b": {"status": "done", "cts": "2026-12-28T22:59:00.000Z", "value": {"broken": True}},
        "c": {"status": "done", "cts": "2026-12-28T22:58:00.000Z", "value": value},
    }
    found = R.owner_answers(labels, key)
    assert {name: row["place"] for name, row in found.items()} == {"cc": 1, "ca": 2}


def test_the_random_rest_stands_for_all_other_passages() -> None:
    rows = [{"draw": "first", "good": n < 5} for n in range(20)]
    rows += [{"draw": "others", "good": n < 2} for n in range(10)]
    # 5 of the first 20, and 2 in 10 of the other 200: 45 of 220.
    assert R.share_of_all(rows, lambda row: row["good"], 220) == 45 / 220
    assert R.share_of_all(rows[:12], lambda row: row["good"], 12) == 5 / 12


def test_meanings_with_a_good_clip_are_counted_by_place() -> None:
    word = {"word": "w", "band": "rare", "passages": 40, "meanings": [{"number": 1}, {"number": 2}]}
    clips: dict[str, list[dict[str, Any]]] = {
        "w": [
            {"id": "a", "draw": "first", "rank": 1},
            {"id": "b", "draw": "first", "rank": 12},
            {"id": "c", "draw": "others", "rank": None},
        ]
    }
    judged = {
        "a": {"meaning": 1, "counts_as": "good"},
        "b": {"meaning": 2, "counts_as": "usable"},
        "c": {"meaning": 2, "counts_as": "good"},
    }
    found = R.places([word], clips, judged)
    assert (found["with_a_good_clip_in_first_20"], found["with_a_good_clip_of_all"]) == (1, 2)
    assert found["grades_by_rank"] == {
        "1-5": {"good": 1},
        "6-10": {},
        "11-20": {"usable": 1},
        "others": {"good": 1},
    }
    first, second = R.corpus_size([word], clips, judged, 300, 1500)
    assert (first["share"], first["needed"], first["at_target"]) == (0.025, 120, 200)
    assert second["share"] == 0.95
