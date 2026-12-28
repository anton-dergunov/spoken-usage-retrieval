"""Times of the words inside a creator's caption line."""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("jieba")

from speech_retrieval.analysis import get_analyzer
from speech_retrieval.word_times import SLOWEST_PACE, pace, timed_words


def words(*lines: tuple[str, float, float], slowest_pace: float = SLOWEST_PACE):
    """The parts of a passage made of these lines, checked for what must always hold."""
    text = ""
    given: list[dict[str, Any]] = []
    for line, start, end in lines:
        text += " " if text else ""
        given.append(
            {
                "text": line,
                "start": start,
                "end": end,
                "char_start": len(text),
                "char_end": len(text) + len(line),
            }
        )
        text += line
    tokens = [{"start": t.start} for t in get_analyzer("zh", "jieba").analyze(text).tokens]
    parts = timed_words(given, tokens, slowest_pace)
    assert all(part["text"] == text[part["char_start"] : part["char_end"]] for part in parts)
    for whole in given:
        inside = [
            part for part in parts if whole["char_start"] <= part["char_start"] < whole["char_end"]
        ]
        assert "".join(part["text"] for part in inside) == whole["text"]
        assert (inside[0]["start"], inside[-1]["end"]) == (whole["start"], whole["end"])
        assert all(
            left["end"] == right["start"] for left, right in zip(inside, inside[1:], strict=False)
        )
        assert all(part["start"] <= part["end"] for part in inside)
    return parts


def test_each_word_gets_its_share_of_the_line():
    parts = words(("我昨天去银行", 10.0, 13.0), ("然后回家", 14.0, 16.0))
    assert [(part["text"], part["start"]) for part in parts] == [
        ("我", 10.0),
        ("昨天", 10.5),
        ("去", 11.5),
        ("银行", 12.0),
        ("然后", 14.0),
        ("回家", 15.0),
    ]


def test_marks_and_spaces_belong_to_the_word_before_them():
    parts = words(("“你好，我 去银行。”", 0.0, 2.0))
    assert [part["text"] for part in parts] == ["“你好，", "我 ", "去", "银行。”"]


def test_digits_and_latin_letters_are_words_too():
    parts = words(("我有2024个Snackbox", 0.0, 4.0))
    assert [part["text"] for part in parts] == ["我", "有", "2024", "个", "Snackbox"]


def test_a_line_of_marks_only_and_one_that_is_shown_for_a_moment():
    assert [part["text"] for part in words(("……", 0.0, 1.0))] == ["……"]
    assert len(words(("我昨天去银行然后回家吃饭", 5.0, 5.08))) > 3


def test_a_slow_line_stays_whole_below_the_limit():
    slow, quick = ("旁边是卖票的机器", 0.0, 8.0), ("我昨天去银行", 8.0, 9.0)
    parts = words(slow, quick)
    assert [part["text"] for part in parts] == ["旁边是卖票的机器", "我", "昨天", "去", "银行"]
    assert len(words(slow, slowest_pace=0.5)) > 3
    assert pace({"text": "旁边，是", "start": 0.0, "end": 1.0}) == 3.0
