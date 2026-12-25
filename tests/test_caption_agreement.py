"""Plan 28, steps 2 and 3: comparing captions with speech, and choosing clips. No network, no model."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments/caption-sources"))

import run_step2  # noqa: E402
from caption_agreement import (  # noqa: E402
    Word,
    around,
    caption_words,
    choose_clips,
    choose_stretch,
    compare,
    in_turn,
    listening_order,
    lookup_words,
    passage_text,
    recognized_words,
    repeats_itself,
    same_text,
    spread,
    summarize,
)
from goldset_task import build_items  # noqa: E402
from run_step1 import Journal  # noqa: E402
from run_step2 import choose_track, draw_sample, load_config, write_frozen  # noqa: E402


def words(text: str, start: float = 0.0, step: float = 1.0) -> list[Word]:
    return [
        Word(token, start + i * step, start + i * step + 0.3)
        for i, token in enumerate(text.split())
    ]


def run(caption: list[Word], spoken: list[Word], window: tuple[float, float] = (0, 100)) -> Any:
    return compare(caption, spoken, window=window, tolerance=0.5, nearby=10)


def test_matching_words_are_on_time_within_the_tolerance() -> None:
    result = run(words("a b c", start=0.4), words("a b c"))
    assert result["error_rate"] == 0
    assert result["timing"] == {"on_time": 3, "another_time": 0, "not_said": 0}


def test_a_late_caption_is_a_timing_failure_and_not_a_text_error() -> None:
    result = run(words("a b c", start=3), words("a b c"))
    assert result["error_rate"] == 0
    assert result["timing"]["another_time"] == 3
    assert [word[3] for word in result["words"]] == [-3, -3, -3]


def test_a_word_that_whisper_starts_in_the_pause_before_it_is_on_time() -> None:
    result = run([Word("a", 10.0, 10.3)], [Word("a", 9.2, 10.2)])
    assert result["timing"]["on_time"] == 1
    assert result["words"][0][3] == -0.8


def test_a_word_said_elsewhere_differs_from_a_word_not_said() -> None:
    # "x" was moved from the end to the beginning; "z" is never said.
    result = run(words("x a b c z"), words("q a b c x"))
    verdicts = {word[0]: word[2] for word in result["words"]}
    assert verdicts == {
        "x": "another_time",
        "a": "on_time",
        "b": "on_time",
        "c": "on_time",
        "z": "not_said",
    }


def test_a_spoken_word_answers_for_one_caption_word_only() -> None:
    result = run(words("de de de"), words("de"))
    assert result["timing"]["not_said"] == 2
    assert result["insertions"] == 2


def test_a_word_too_far_away_is_not_said() -> None:
    result = run([Word("x", 0, 0.3)], [Word("x", 12, 12.3)], window=(0, 5))
    assert result["timing"]["not_said"] == 1


def test_only_the_window_is_counted_but_early_captions_still_match() -> None:
    # Captions run two seconds early, so words near the edges fall on different sides of it.
    result = run(words("a b c d e f", start=-2), words("a b c d e f"), window=(2, 4))
    assert (result["reference_words"], result["error_rate"]) == (2, 0)
    assert result["caption_words"] == 2


def test_extra_words_belong_to_the_pause_they_fall_in() -> None:
    spoken = [Word("a", 0, 1), Word("b", 50, 51)]
    caption = [Word("a", 0, 1), Word("new", 20, 21), Word("b", 50, 51)]
    assert run(caption, spoken, window=(10, 30))["insertions"] == 1
    assert run(caption, spoken, window=(30, 60))["insertions"] == 0


def event(start: int, duration: int, *segments: tuple[str, int]) -> dict[str, Any]:
    return {
        "tStartMs": start,
        "dDurationMs": duration,
        "segs": [{"utf8": text, "tOffsetMs": offset} for text, offset in segments],
    }


def test_a_creator_line_counts_as_on_time_anywhere_inside_it() -> None:
    payload = {"events": [event(1000, 4000, ("Uno dos, tres.", 0))]}
    caption = caption_words(payload, "manual", "es")
    assert [word.token for word in caption] == ["uno", "dos", "tres"]
    assert {word.line for word in caption} == {(1.0, 5.0)}
    inside = run(caption, words("uno dos tres", start=2.5))
    assert inside["timing"]["on_time"] == 3
    assert inside["line_leads"] == [1.5]
    early = run(caption, words("uno dos tres", start=7))
    assert early["timing"]["another_time"] == 3
    assert early["words"][0][3] == 2  # shown two seconds before it is said


def test_automatic_words_keep_their_own_times() -> None:
    payload = {"events": [event(1000, 4000, ("hola", 0), (" amigo", 700))]}
    caption = caption_words(payload, "automatic", "es")
    assert [(word.token, word.start, word.line) for word in caption] == [
        ("hola", 1.0, None),
        ("amigo", 1.7, None),
    ]


def test_chinese_is_compared_by_character() -> None:
    payload = {"events": [event(0, 4000, ("你好，世界", 0))]}
    caption = caption_words(payload, "manual", "zh")
    assert [word.token for word in caption] == list("你好世界")
    spoken = recognized_words([{"word": "你好", "start": 0, "end": 1}], 0, "zh")
    result = run(caption, spoken)
    assert (result["hits"], result["insertions"]) == (2, 2)


def test_silence_gives_no_rate_instead_of_an_error() -> None:
    assert run(words("a"), [])["error_rate"] is None
    assert run([], [])["error_rate"] is None


def test_summary_pools_words_and_keeps_denominators() -> None:
    total = summarize([run(words("a b"), words("a b")), run(words("x"), words("a b"))])
    assert (total["stretches"], total["reference_words"], total["error_rate"]) == (2, 4, 0.5)
    assert total["timing"]["not_said"] == {"words": 1, "share": 0.3333}
    assert summarize([])["error_rate"] is None


def video(name: str, channel: str, language: str = "es", group: str = "both") -> dict[str, Any]:
    return {
        "video_id": name,
        "channel_id": f"{language}/{channel}",
        "language": language,
        "group": group,
        "kept": True,
    }


def test_spread_takes_every_channel_before_a_second_video() -> None:
    rows = [video(f"a{i}", "a") for i in range(5)] + [video("b0", "b"), video("c0", "c")]
    taken = spread(rows, 4, 2, seed=1)
    assert {row["channel_id"] for row in taken[:3]} == {"es/a", "es/b", "es/c"}
    assert [row["channel_id"] for row in taken].count("es/a") == 2
    assert taken == spread(list(reversed(rows)), 4, 2, seed=1)


def test_languages_take_turns_and_a_short_one_does_not_block() -> None:
    rows = [video(f"e{i}", str(i)) for i in range(9)] + [video("r0", "r", "ru")]
    taken = in_turn(rows, ["es", "ru"], 6, 3, seed=1)
    assert [row["language"] for row in taken] == ["es", "ru", "es", "es", "es", "es"]


def test_the_sample_says_what_each_video_is_needed_for() -> None:
    rows = [video(f"{lang}{i}", str(i), lang) for lang in ("es", "en", "ru") for i in range(8)]
    rows += [video(f"zh{i}", str(i), "zh", "creator_only") for i in range(3)]
    durations = {f"{row['channel_id']}/{row['video_id']}": 600.0 for row in rows}
    durations["es/0/es0"] = 60.0  # too short
    sample = draw_sample(rows, durations, load_config())
    by_name = {item["video_id"]: item for item in sample["videos"]}
    assert "es0" not in by_name
    assert by_name["zh1"]["kinds"] == ["manual"]
    assert by_name["es1"]["kinds"] == ["automatic", "manual"]
    assert set(by_name["es1"]["uses"]) == {"main", "listen_automatic", "listen_manual"}


def test_a_frozen_sample_is_not_replaced(tmp_path: Path) -> None:
    write_frozen(tmp_path / "sample.json", {"a": 1})
    with pytest.raises(SystemExit):
        write_frozen(tmp_path / "sample.json", {"a": 2})


def test_a_stretch_needs_speech_and_is_the_same_every_time() -> None:
    options: dict[str, Any] = {
        "duration": 600,
        "seconds": 60,
        "scored": 40,
        "minimum_words": 20,
        "seed": 1,
        "key": "k",
    }
    talk = words("a " * 200, start=300)
    start = choose_stretch([talk], **options)
    assert start is not None and 250 <= start <= 490
    assert start == choose_stretch([[], talk], **options)
    assert choose_stretch([[]], **options) is None


def test_a_passage_at_the_edge_keeps_the_stretch_inside_the_video() -> None:
    assert around(2, 6, duration=300, seconds=60) == 0
    assert around(295, 299, duration=300, seconds=60) == 240
    assert around(100, 110, duration=300, seconds=60) == 75


def test_lookup_words_are_known_content_words() -> None:
    lemmas = ["casa", "de", "porque", "xkcd", "r2d2", "sol", "ir"]
    chosen = lookup_words(lemmas, "es", minimum_letters=3, seed=1, known=lambda w: w != "xkcd")
    assert sorted(chosen) == ["casa", "sol"]


def test_clips_respect_the_video_limit_and_never_overlap() -> None:
    passages = {
        "a": ("v1", 0, 5),
        "b": ("v1", 4, 9),
        "c": ("v1", 20, 25),
        "d": ("v1", 40, 45),
        "e": ("v2", 0, 5),
        "f": ("v3", 0, 5),
    }

    def top(word: str) -> dict[str, Any] | None:
        if word not in passages:
            return None
        video_id, start, end = passages[word]
        return {"video_id": video_id, "clip_start": start, "clip_end": end}

    taken = [{"video_id": "v2", "clip_start": 3, "clip_end": 8}]
    chosen = choose_clips("zabcdef", top, wanted=9, per_video=2, taken=taken)
    assert [clip["word"] for clip in chosen] == ["a", "c", "f"]


def test_repeats_come_late_and_far_from_the_first_time() -> None:
    clips = [f"c{i}" for i in range(150)]
    order = listening_order(clips, repeats=10, seed=1)
    assert len(order) == 160 and sum(copy for _, copy in order) == 10
    for place, (clip, copy) in enumerate(order):
        if copy:
            assert place - order.index((clip, 0)) >= 30


def test_the_recognized_text_leaves_out_neighbouring_speech() -> None:
    heard = [
        {"word": word, "start": start, "end": start + 0.2}
        for word, start in (
            (" antes", 0.1),
            (" Vamos", 0.4),
            (" a", 1),
            (" casa.", 2),
            (" Luego", 2.6),
        )
    ]
    text = passage_text(
        heard, 10, passage=(10.6, 12.3), clip=(10, 13), caption="vamos a casa", language="es"
    )
    assert text == "Vamos a casa."
    assert same_text(text, "vamos a casa", "es")


def test_a_matching_word_just_outside_the_clip_is_kept() -> None:
    heard = [
        {"word": " Vacunas.", "start": 4.5, "end": 5.1},
        {"word": " No.", "start": 6.3, "end": 6.5},
    ]
    text = passage_text(
        heard, 0, passage=(5.2, 6), clip=(4.85, 6.2), caption="vacunas", language="es"
    )
    assert text == "Vacunas."


def test_a_loop_is_told_from_ordinary_repetition() -> None:
    assert repeats_itself(["no"] * 12)
    assert repeats_itself("y se fue a casa".split() * 4)
    assert not repeats_itself("no no no no sé qué decir de esto no no".split())


def test_the_original_recognized_track_is_preferred() -> None:
    facts = {"recognized": ["es", "es-orig"], "creator": ["en", "es-419", "es"]}
    assert choose_track(facts, "automatic", "es") == "es-orig"
    assert choose_track(facts, "manual", "es") == "es"
    assert choose_track({"recognized": ["en-orig"], "creator": []}, "automatic", "zh") == "en-orig"
    assert choose_track({"recognized": [], "creator": ["en"]}, "manual", "es") is None


def listening_clip(kind: str, number: int) -> dict[str, Any]:
    segments = [
        {"text": "la", "start": 100.0, "end": 100.4, "char_start": 0, "char_end": 2},
        {"text": "casa", "start": 101.0, "end": 101.4, "char_start": 3, "char_end": 7},
    ]
    return {
        "id": f"{kind}/es/{number}",
        "kind": kind,
        "language": "es",
        "word": "casa",
        "video_id": f"v{number}",
        "channel_id": "es/a",
        "text": "la casa",
        "match": [3, 7],
        "start": 100.0,
        "end": 101.4,
        "clip_start": 99.65,
        "clip_end": 102.05,
        "segments": segments if kind == "automatic" else segments[:1],
    }


def test_the_task_hides_the_kind_the_repeats_and_the_recognized_text() -> None:
    clips = [listening_clip("automatic" if i % 2 else "manual", i) for i in range(40)]
    heard = {
        f"listen/{clip['id']}": {
            "start": 70.0,
            "words": [
                {"word": " La", "start": 30.1, "end": 30.3},
                {"word": " cosa.", "start": 31.0, "end": 31.3},
            ],
        }
        for clip in clips
    }
    durations = {f"es/v{i}": 104.0 for i in range(40)}
    items, texts, key = build_items(clips, heard, durations, load_config())
    assert len(items) == len({item["id"] for item in items}) == 50
    assert len({item["audio"] for item in items}) == len({item["other"] for item in items}) == 50
    seen = json.dumps(items)
    assert not any(word in seen for word in ("automatic", "manual", "cosa", "copy", "whisper"))
    assert {tuple(sorted(item)) for item in items} == {
        ("audio", "from", "id", "language", "match", "other", "text", "timing", "to")
    }
    item = next(item for item in items if item["timing"])
    assert (item["from"], item["to"]) == (5.0, 7.4)
    assert item["timing"] == [[0, 2, 5.35], [3, 7, 6.35]]
    assert key[item["id"]]["audio_to"] == 104.0  # not past the end of the video
    assert texts[item["other"]] == {"text": "La cosa.", "same": False}
    assert sum(entry["copy"] for entry in key.values()) == 10


def test_a_text_whisper_gave_up_on_gets_one_plain_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def said(words: str, temperature: float) -> dict[str, Any]:
        return {
            "detected": "th",
            "words": [{"word": word, "start": 0, "end": 1} for word in words.split()],
            "segments": [{"temperature": temperature}],
        }

    class FakeWhisper:
        versions: dict[str, str] = {}

        def __init__(self, _settings: Any) -> None:
            pass

        def memory(self) -> int:
            return 0

        def __call__(
            self, path: Path, _language: str | None, single_pass: bool = False
        ) -> dict[str, Any]:
            if not single_pass:
                return said("random", 1.0)
            return said("good text" if path.name == "good" else "la " * 20, 0.0)

    names = {run_step2.video_key("youtube", "th", name): name for name in ("good", "loop")}
    monkeypatch.setattr(run_step2, "Whisper", FakeWhisper)
    monkeypatch.setattr(
        run_step2,
        "prepare_clip",
        lambda _root, *, video_key, start, **_: SimpleNamespace(
            path=Path(names[video_key]), effective_start=start
        ),
    )
    stretches = [
        {"id": name, "use": "language", "language": "th", "video_id": name, "start": 0.0}
        for name in ("good", "loop")
    ]
    journal = Journal(tmp_path / "recognized.jsonl")
    journal.add("good", start=0.0, **said("random", 1.0))  # recognized before this rule existed
    run_step2.recognize(stretches, tmp_path, journal, load_config(), None)
    assert [word["word"] for word in journal.rows["good"]["words"]] == ["good", "text"]
    assert (journal.rows["good"]["single_pass"], journal.rows["loop"]["single_pass"]) == (
        True,
        False,
    )


def test_recognition_resumes_and_a_wrong_language_is_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str | None]] = []

    class FakeWhisper:
        versions = {"fake": "1"}

        def __init__(self, _settings: Any) -> None:
            pass

        def memory(self) -> int:
            return 0

        def __call__(self, path: Path, language: str | None) -> dict[str, Any]:
            asked.append((path.name, language))
            words = [{"word": " hola", "start": 20.0, "end": 20.4, "p": 1.0}]
            return {
                "detected": language or ("en" if path.name == "b" else "es"),
                "words": words,
                "segments": [],
            }

    def fake_clip(_root: Path, *, video_key: str, start: float, **_: Any) -> Any:
        return SimpleNamespace(path=Path(names[video_key]), effective_start=start)

    names = {run_step2.video_key("youtube", "es", name): name for name in "abc"}
    monkeypatch.setattr(run_step2, "Whisper", FakeWhisper)
    monkeypatch.setattr(run_step2, "prepare_clip", fake_clip)
    payload = {"events": [event(120_200, 1000, ("hola", 0))]}
    monkeypatch.setattr(run_step2, "track_payload", lambda *_: payload)
    stretches = [
        {
            "id": name,
            "use": "listen_automatic",
            "language": "es",
            "video_id": name,
            "channel_id": "es/x",
            "kinds": ["automatic"],
            "start": 100.0,
        }
        for name in "abc"
    ]
    config = load_config()
    path = tmp_path / "recognized.jsonl"
    run_step2.recognize(stretches, tmp_path, Journal(path), config, 1)
    run_step2.recognize(stretches, tmp_path, Journal(path), config, None)
    # Nothing twice, and the misheard clip again in the expected language.
    assert asked == [("a", None), ("b", None), ("b", "es"), ("c", None)]

    results = run_step2.score(
        stretches, [{"id": "d", "reason": "audio"}], tmp_path, Journal(path), config
    )
    assert [item["id"] for item in results["failures"]] == ["d", "b"]
    total = results["summary"]["listen_automatic/automatic"]
    assert (total["stretches"], total["error_rate"]) == (2, 0)
    assert total["timing"]["on_time"] == {"words": 2, "share": 1.0}
