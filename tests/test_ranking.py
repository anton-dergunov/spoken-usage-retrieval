from __future__ import annotations

from typing import Any

import pytest

from speech_retrieval import ranking as K


def found(text: str, language: str = "es", **changes: Any) -> dict[str, float]:
    given: dict[str, Any] = {
        "found": "casa",
        "seconds": 4.0,
        "word_count": 10,
        "boundary_reason": "punctuation",
        **changes,
    }
    return K.faults(text, language=language, **given)


def test_a_clean_sentence_has_no_fault_and_a_score_of_one() -> None:
    clean = found("Vivo en una casa grande con mi familia.")
    assert set(clean) == set(K.FAULTS)
    assert not any(clean.values())
    assert K.score(clean) == 1


def test_the_parts_add_up_to_the_score() -> None:
    faults = found("la la casa xqzt", boundary_reason="forced", word_count=40, seconds=8)
    assert K.score(faults) == pytest.approx(1 - sum(K.parts(faults).values()))
    assert 0 < K.score(faults) < 0.6


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("cut_by_limit", {"boundary_reason": "forced"}),
        ("fast", {"word_count": 20, "seconds": 4.0}),
        ("long", {"word_count": 33, "seconds": 20.0}),
        ("very_few_words", {"word_count": 3}),
        ("other_accents", {"other_accents": True}),
    ],
)
def test_each_fault_comes_alone(name: str, changes: dict[str, Any]) -> None:
    faults = found("Vivo en una casa grande.", **changes)
    assert [key for key, value in faults.items() if value] == [name]
    assert faults[name] == 1


def test_a_length_between_the_limits_counts_in_part() -> None:
    assert found("Vivo en una casa.", word_count=29, seconds=20)["long"] == 0.5


def test_marks_repeats_and_unknown_words_are_read_from_the_text() -> None:
    assert found("vivo en una casa grande")["no_sentence_mark"] == 1
    assert found("vivo en una casa [¡música!]")["no_sentence_mark"] == 1
    assert found("Vivo en en una casa.")["repeats"] > 0
    assert found("Vivo en una casa xqzt.")["unknown_words"] > 0
    assert found("Una casa por 1.000 € a las 9:30, un 10% menos.")["unknown_words"] == 0


def test_the_word_itself_is_no_fault_when_the_dictionary_lacks_it() -> None:
    assert found("Vivo en una xqzt.", found="xqzt")["unknown_words"] == 0


def test_what_does_not_apply_to_a_language_is_no_fault() -> None:
    chinese = found("我妈妈今天去看看老师", "zh-Hans", found="妈妈")
    assert not any(chinese.values())
    assert found("ฉันรักบ้านของฉัน", "th", found="บ้าน")["no_sentence_mark"] == 0
    assert found("Well este house.", "en", found="house")["repeats"] == 0
