"""Whether a caption text is in the language its label names.

YouTube labels some tracks wrongly, so the text has the last word. Close relatives, such as Spanish
and Portuguese, are not told apart here: the errors seen are English speech under another label and
the reverse. The limits were set on every cached track (`experiments/passage-fixes`).
"""

from __future__ import annotations

import re
from collections.abc import Callable

from simplemma import in_target_language

# Languages with their own writing system.
SCRIPTS: dict[str, Callable[[str], bool]] = {
    "ru": lambda c: "\u0400" <= c <= "\u04ff",
    "uk": lambda c: "\u0400" <= c <= "\u04ff",
    "el": lambda c: "\u0370" <= c <= "\u03ff" or "\u1f00" <= c <= "\u1fff",
    "ar": lambda c: "\u0600" <= c <= "\u06ff" or "\u0750" <= c <= "\u077f",
    "hi": lambda c: "\u0900" <= c <= "\u097f",
    "th": lambda c: "\u0e00" <= c <= "\u0e7f",
    "ko": lambda c: (
        "\uac00" <= c <= "\ud7af" or "\u1100" <= c <= "\u11ff" or "\u3130" <= c <= "\u318f"
    ),
    "ja": lambda c: "\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff",
    "zh": lambda c: "\u4e00" <= c <= "\u9fff" or "\u3400" <= c <= "\u4dbf",
}
_KANA_RE = re.compile("[\u3040-\u30ff]")
_VIETNAMESE_RE = re.compile("[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", re.IGNORECASE)
_DICTIONARY_LANGUAGES = frozenset("de en es fr id it nl pl pt tr".split())

MIN_WORDS = 30
SAMPLES = 10
SAMPLE_CHARACTERS = 300
MIN_SCRIPT_SHARE = 0.5
MIN_KANA_SHARE = 0.1
MIN_VIETNAMESE_SHARE = 0.25
MIN_KNOWN_SHARE = 0.3


def text_is_in(text: str, language: str) -> bool:
    """Judge a text by ten places spread over it: a guest may speak another language for minutes.

    A text too short to judge passes, and so does one in a language without a rule here.
    """
    primary = language.split("-", 1)[0]
    step = max(SAMPLE_CHARACTERS, len(text) // SAMPLES)
    sample = " ".join(
        text[start : start + SAMPLE_CHARACTERS] for start in range(0, len(text), step)
    )
    letters = [char for char in sample if char.isalpha()]
    words = sample.split()
    if in_script := SCRIPTS.get(primary):
        if len(letters) < 4 * MIN_WORDS:
            return True
        if primary == "ja" and len(_KANA_RE.findall(sample)) < MIN_KANA_SHARE * len(letters):
            return False  # Chinese characters without kana are Chinese.
        return sum(map(in_script, letters)) >= MIN_SCRIPT_SHARE * len(letters)
    if len(words) < MIN_WORDS:
        return True
    if primary == "vi":
        marked = sum(_VIETNAMESE_RE.search(word) is not None for word in words)
        return marked >= MIN_VIETNAMESE_SHARE * len(words)
    if primary not in _DICTIONARY_LANGUAGES:
        return True
    known = in_target_language(sample, lang=primary)
    if primary == "en":
        return known >= MIN_SCRIPT_SHARE
    return known >= MIN_KNOWN_SHARE and known > in_target_language(sample, lang="en")
