"""What is said around a clip, and finding a clip again after its passage was cut differently."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3

import pytest
from fastapi.testclient import TestClient
from test_index_search_api import add_video, write_catalogue

from speech_retrieval import Corpus, Settings
from speech_retrieval.api import create_app
from speech_retrieval.contracts import ClipContext
from speech_retrieval.indexing import build_index
from speech_retrieval.packing import pack, unpack
from speech_retrieval.search import SearchError

URL = "https://www.youtube.com/watch?v=video"


def corpus_of(tmp_path, lines, *, language="es", duration=600) -> Corpus:
    """An index of one video whose caption lines are (start, end, text).

    Automatic captions say only when a line starts, and it then ends 0.4 seconds later.
    """
    data_dir, catalogue_dir = tmp_path / "data", tmp_path / "config" / "channels"
    kind = "manual" if language == "zh" else "automatic"
    write_catalogue(catalogue_dir, language)
    add_video(data_dir, "video", "Channel", language=language, caption_kind=kind)
    raw = next(data_dir.glob("raw/corpora/*/*/*/subtitles.raw.json3"))
    events = [
        {
            "tStartMs": round(start * 1000),
            "dDurationMs": round((end - start) * 1000),
            "segs": [{"utf8": text}],
        }
        for start, end, text in lines
    ]
    raw.write_text(json.dumps({"events": events}))
    metadata_path = raw.with_name("metadata.json")
    metadata = json.loads(metadata_path.read_text())
    metadata["content_sha256"] = hashlib.sha256(raw.read_bytes()).hexdigest()
    metadata["duration"] = duration
    metadata_path.write_text(json.dumps(metadata))
    build_index(data_dir=data_dir, max_ngram=5)
    return Corpus(Settings(data_dir=data_dir, catalogue_dir=catalogue_dir))


def recut(corpus: Corpus, groups: list[list[int]]) -> None:
    """Rewrite the passages of the video so that each holds these caption lines."""
    with sqlite3.connect(corpus.database) as connection:
        connection.row_factory = sqlite3.Row
        rows = [dict(r) for r in connection.execute("SELECT * FROM segments ORDER BY start")]
        lines = [
            (row, part, unpack(row["analysis_packed"]))
            for row in rows
            for part in unpack(row["segments_packed"])
        ]
        connection.execute("DELETE FROM segments")
        for number, group in enumerate(groups):
            text, parts, tokens = "", [], []
            for index in group:
                row, part, analysis = lines[index]
                offset = len(text) + bool(text)
                text = f"{text} {part['text']}".strip()
                parts.append({**part, "char_start": offset, "char_end": offset + len(part["text"])})
                shift = offset - part["char_start"]
                tokens += [
                    {**token, "start": token["start"] + shift, "end": token["end"] + shift}
                    for token in analysis["tokens"]
                    if part["char_start"] <= token["start"] and token["end"] <= part["char_end"]
                ]
            new = {
                **row,
                "segment_id": f"seg_new{number}",
                "text": text,
                "start": parts[0]["start"],
                "end": parts[-1]["end"],
                "segments_packed": pack(parts),
                "analysis_packed": pack({**analysis, "tokens": tokens}),
            }
            names = ", ".join(new)
            connection.execute(
                f"INSERT INTO segments ({names}) VALUES ({', '.join('?' * len(new))})",
                tuple(new.values()),
            )


def only(corpus: Corpus, query: str, language: str = "es"):
    results = corpus.search(query, source_language=language, match_mode="exact").results
    assert len(results) == 1
    return results[0]


def check_parts(item) -> None:
    assert [item.text[p.char_start : p.char_end] for p in item.segments] == [
        p.text for p in item.segments
    ]


TALK = [
    (10.0, 13.0, "Ayer fui al mercado con mi hermana mayor."),
    (13.2, 16.0, "Compramos fruta para toda la semana entera."),
    (16.2, 19.0, "Después llovió mucho y volvimos en taxi."),
    (19.2, 22.0, "El conductor contaba chistes sobre los políticos."),
    (22.2, 25.0, "Mi hermana no paraba de reír con él."),
]


# ── context ─────────────────────────────────────────────────────────────────


def test_a_result_and_its_clip_say_what_is_said_around_them(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    result = only(corpus, "llovió")
    assert result.sentence == TALK[2][2]
    before, after = result.context_before, result.context_after
    assert before is not None and after is not None
    assert before.text == f"{TALK[0][2]} {TALK[1][2]}"
    assert after.text == f"{TALK[3][2]} {TALK[4][2]}"
    assert (before.start, before.end) == (10.0, 13.6)
    assert (before.clip_start, after.clip_end) == (9.65, 23.25)
    check_parts(before)
    check_parts(after)
    clip = corpus.clip(result.segment_id)
    assert (clip.context_before, clip.context_after) == (before, after)


def test_a_word_in_the_context_is_not_a_match(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    found = corpus.search("mercado", source_language="es", match_mode="exact")
    assert found.total_occurrences == 1
    assert found.results[0].sentence == TALK[0][2]


def test_there_is_nothing_before_the_first_and_after_the_last_passage(tmp_path):
    corpus = corpus_of(tmp_path, TALK, duration=22.9)
    first, last = only(corpus, "mercado"), only(corpus, "reír")
    assert first.context_before is None and first.context_after is not None
    assert last.context_after is None and last.context_before is not None
    before_last = only(corpus, "conductor")
    assert before_last.context_after is not None
    assert before_last.context_after.clip_end == 22.9, "not after the end of the video"


def test_context_stops_at_about_25_words(tmp_path):
    lines = [
        (3.0 * n, 3.0 * n + 2.8, f"Esta frase tiene siempre ocho palabras número {n}.")
        for n in range(9)
    ]
    corpus = corpus_of(tmp_path, lines)
    result = next(
        item
        for item in corpus.search("frase", source_language="es", limit=20).results
        if item.sentence.endswith("4.")
    )
    assert result.context_before is not None and result.context_after is not None
    assert [part.start for part in result.context_before.segments] == [3.0, 6.0, 9.0]
    assert [part.start for part in result.context_after.segments] == [15.0, 18.0, 21.0]


def test_a_long_neighbour_comes_whole_and_alone(tmp_path):
    long = " ".join(f"palabra{n}" for n in range(30)) + "."
    corpus = corpus_of(
        tmp_path, [TALK[0], (13.2, 16.0, long), (16.2, 19.0, "Llegamos tarde a casa por la noche.")]
    )
    before = only(corpus, "Llegamos").context_before
    assert before is not None
    assert before.text == long


def test_a_long_silence_ends_the_context(tmp_path):
    corpus = corpus_of(
        tmp_path,
        [
            TALK[0],
            (18.5, 21.0, "Compramos fruta para toda la semana entera."),
            (21.2, 24.0, "Después llovió mucho y volvimos en taxi."),
        ],
    )
    result = only(corpus, "llovió")
    assert result.context_before is not None
    assert "mercado" not in result.context_before.text
    assert only(corpus, "fruta").context_before is None


def test_a_sound_label_at_the_far_end_is_left_out(tmp_path):
    corpus = corpus_of(tmp_path, [(7.0, 9.8, "[música]"), *TALK[:2]])
    before = only(corpus, "fruta").context_before
    assert before is not None
    assert not before.text.endswith("[música]")
    assert before.segments[-1].start == 10.0


def test_context_of_chinese_lines(tmp_path):
    lines = [
        (1.0, 3.0, "我昨天去市场买水果"),
        (3.0, 5.0, "后来下雨了"),
        (5.0, 8.0, "我们坐出租车回家吃饭"),
        (8.0, 11.0, "司机一直讲很多笑话"),
    ]
    corpus = corpus_of(tmp_path, lines, language="zh")
    recut(corpus, [[0], [1], [2], [3]])
    clip = corpus.clip("seg_new2")
    assert clip.context_before is not None and clip.context_after is not None
    assert clip.context_before.text == "我昨天去市场买水果 后来下雨了"
    assert clip.context_after.text == "司机一直讲很多笑话"
    check_parts(clip.context_before)


def test_chinese_words_have_times_wherever_a_clip_is_shown(tmp_path):
    lines = [
        (1.0, 3.0, "我昨天去市场买水果"),
        (3.0, 5.0, "后来下雨了"),
        (5.0, 8.0, "我们坐出租车回家吃饭"),
        (8.0, 11.0, "司机一直讲很多笑话"),
    ]
    corpus = corpus_of(tmp_path, lines, language="zh")
    found = only(corpus, "出租车", language="zh")
    assert "出租车" in [part.text for part in found.segments]
    assert found.segments == corpus.clip(found.segment_id).segments
    recut(corpus, [[0], [1, 2], [3]])
    clip = corpus.clip("seg_new1")
    check_parts(ClipContext(**clip_as_context(clip)))
    assert [(p.text, p.start) for p in clip.segments if p.start >= 5.0][:3] == [
        ("我们", 5.0),
        ("坐", 5.6),
        ("出租车", 5.9),
    ]
    assert clip.context_before is not None and clip.context_after is not None
    for context, words in ((clip.context_before, 5), (clip.context_after, 4)):
        check_parts(context)
        assert len(context.segments) >= words
        assert (context.segments[0].start, context.segments[-1].end) == (context.start, context.end)

    # A saved clip keeps the ID that its lines give it, and its words have times too.
    old = corpus.clip_at(video_url=URL, start=5.0, end=8.0, text="我们坐出租车回家吃饭")
    assert old.segment_id.endswith("_5000_8000")
    assert old.segments == [
        p.model_copy(update={"char_start": p.char_start - 6, "char_end": p.char_end - 6})
        for p in clip.segments
        if p.start >= 5.0
    ]
    # The index itself keeps the lines.
    with sqlite3.connect(corpus.database) as connection:
        rows = connection.execute("SELECT segments_packed FROM segments ORDER BY start").fetchall()
    assert [len(unpack(row[0])) for row in rows] == [1, 2, 1]


def clip_as_context(clip) -> dict:
    """A clip in the shape of its context, so that both can be checked the same way."""
    times = {name: 0.0 for name in ("start", "end", "clip_start", "clip_end")}
    return {"text": clip.source_text, "segments": clip.segments, **times}


# ── a clip saved before the cuts changed ────────────────────────────────────


def saved(clip) -> dict:
    """What a host keeps of a clip: its text, and its times in whole seconds."""
    return {
        "video_url": clip.video.url,
        "start": math.floor(clip.clip_start),
        "end": math.ceil(clip.clip_end),
        "text": clip.source_text,
    }


def test_a_saved_clip_is_found_when_its_passage_is_joined_to_others(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    before = corpus.clip(only(corpus, "llovió").segment_id)
    recut(corpus, [[0], [1, 2, 3], [4]])
    with pytest.raises(KeyError):
        corpus.clip(before.segment_id)
    clip = corpus.clip_at(**saved(before))
    assert clip.segment_id.startswith("cut_")
    assert clip.source_text == before.source_text
    assert (clip.clip_start, clip.clip_end) == (before.clip_start, before.clip_end)
    assert clip.segments == before.segments
    assert clip.token_analysis == before.token_analysis
    # The rest of the passage it is in is its context, together with the passage before that.
    assert clip.context_before == before.context_before
    assert clip.context_after == before.context_after


def test_a_saved_clip_is_found_when_its_passage_is_cut_in_two(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    recut(corpus, [[0], [1, 2], [3, 4]])
    before = corpus.clip("seg_new1")
    recut(corpus, [[0, 1], [2, 3], [4]])
    clip = corpus.clip_at(**saved(before))
    assert clip.source_text == before.source_text
    check_parts(
        type(before.context_before)(  # type: ignore[misc]
            text=clip.source_text, start=0, end=0, clip_start=0, clip_end=0, segments=clip.segments
        )
    )
    assert [(clip.source_text[t.start : t.end], t.start) for t in clip.token_analysis] == [
        (before.source_text[t.start : t.end], t.start) for t in before.token_analysis
    ]


def test_the_id_of_a_found_clip_opens_again_after_another_change(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    before = corpus.clip(only(corpus, "llovió").segment_id)
    recut(corpus, [[0], [1, 2, 3], [4]])
    found = corpus.clip_at(**saved(before))
    recut(corpus, [[0, 1, 2], [3, 4]])
    assert corpus.clip(found.segment_id).source_text == before.source_text


def test_a_passage_with_exactly_these_words_is_returned_itself(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    clip = corpus.clip(only(corpus, "llovió").segment_id)
    assert corpus.clip_at(**saved(clip)).segment_id == clip.segment_id


def test_other_wording_still_finds_the_first_and_last_word(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    recut(corpus, [[0, 1, 2, 3, 4]])
    clip = corpus.clip_at(
        video_url=URL, start=15, end=20, text="[Ana] Después llovía mucho; volvimos en el taxi"
    )
    assert clip.source_text == TALK[2][2]


def test_without_a_text_the_times_decide(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    recut(corpus, [[0, 1, 2, 3, 4]])
    assert corpus.clip_at(video_url=URL, start=15.85, end=18.0).source_text == TALK[2][2]


def test_another_text_than_what_is_said_there_is_not_found(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    with pytest.raises(KeyError):
        corpus.clip_at(video_url=URL, start=15, end=20, text="Nada de esto se dice jamás aquí")


def test_a_word_said_twice_is_the_one_at_the_saved_time(tmp_path):
    lines = [(10.0, 10.6, "Sí."), (11.0, 11.6, "Sí."), (12.0, 12.6, "Sí.")]
    corpus = corpus_of(tmp_path, lines)
    recut(corpus, [[0, 1, 2]])
    clip = corpus.clip_at(video_url=URL, start=11.65, end=13.25, text="Sí.")
    assert clip.sentence_start == 12.0


def test_nothing_is_found_in_another_video_or_where_nobody_speaks(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    with pytest.raises(KeyError):
        corpus.clip_at(video_url=URL + "2", start=15, end=20, text=TALK[2][2])
    with pytest.raises(KeyError):
        corpus.clip_at(video_url=URL, start=100, end=105, text=TALK[2][2])


@pytest.mark.parametrize("times", [(20, 15), (5, 5), (0, 500)])
def test_times_that_are_no_clip_are_refused(tmp_path, times):
    corpus = corpus_of(tmp_path, TALK)
    with pytest.raises(SearchError):
        corpus.clip_at(video_url=URL, start=times[0], end=times[1])


def test_a_made_up_id_is_unknown(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    track = corpus.clip(only(corpus, "llovió").segment_id).video.track_id
    for clip_id in (
        f"cut_{track}_100000_105000",
        f"cut_{track}_0_500000",
        f"cut_{track}_19000_16000",
        "cut_trk_00000000000000000000_16000_19000",
        "cut_nonsense",
    ):
        with pytest.raises(KeyError):
            corpus.clip(clip_id)


def test_http_route(tmp_path):
    corpus = corpus_of(tmp_path, TALK)
    before = corpus.clip(only(corpus, "llovió").segment_id)
    recut(corpus, [[0], [1, 2, 3], [4]])
    with TestClient(create_app(corpus.settings)) as client:
        found = client.get("/api/v1/clips", params=saved(before))
        assert found.status_code == 200
        body = found.json()
        assert body["source_text"] == before.source_text
        assert body["context_before"]["text"]
        assert client.get(f"/api/v1/clips/{body['segment_id']}").json() == body
        gone = client.get("/api/v1/clips", params={**saved(before), "video_url": "https://x.test"})
        assert (gone.status_code, gone.json()["error"]["code"]) == (404, "clip_not_found")
        assert client.get("/api/v1/clips", params={"video_url": URL}).status_code == 422
        refused = client.get("/api/v1/clips", params={"video_url": URL, "start": 9, "end": 4})
        assert refused.status_code == 400
