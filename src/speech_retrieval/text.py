"""Splitting and normalizing text, by the same rules for captions and for queries.

How a word is found depends on the script, so the rules follow the characters rather than a language
setting: a query and a caption cannot be split differently.

- Scripts that put spaces between words: a run of letters and digits is one token, with its combining
  marks. Hindi vowel signs and Arabic vowel marks are such marks.
- Scripts that do not (Han, kana, Thai): every character is one token, and a word is found as
  consecutive tokens. Where the words are is an analyzer's job (`analysis.py`).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

# Changes whenever the same text would give other tokens or other normalized forms.
TOKENIZER_ID = "unicode-script-v2"

_HAN = "々〆〇\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af"
_KANA = "\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\u31f0-\u31ff\uff66-\uff9f"
_THAI = "\u0e01-\u0e2e\u0e30-\u0e3a\u0e40-\u0e4e"
_UNSPACED = _HAN + _KANA + _THAI
# Invisible joiners, which Hindi and Persian spelling put inside a word.
_JOINERS = "\u200c\u200d"


def _mark_ranges() -> str:
    """Every combining mark, as the inside of a character class; `re` has no `\\p{M}`."""
    ranges: list[list[int]] = []
    for code in range(0x300, 0x1F000):
        if unicodedata.category(chr(code))[0] != "M":
            continue
        if ranges and ranges[-1][1] == code - 1:
            ranges[-1][1] = code
        else:
            ranges.append([code, code])
    return "".join(f"{chr(first)}-{chr(last)}" for first, last in ranges)


_MARKS = _mark_ranges()
_LETTER = rf"[^\W_{_UNSPACED}]"
_WORD = rf"{_LETTER}(?:[{_MARKS}]|{_LETTER}|[{_JOINERS}]+(?={_LETTER}))*"

TOKEN_RE = re.compile(rf"[{_UNSPACED}][{_MARKS}]*|{_WORD}(?:['’]{_WORD})*")
UNSPACED_RE = re.compile(f"[{_UNSPACED}]")
TERMINAL_RE = re.compile(r"[.!?…。！？｡．।॥؟۔][\]\)\"'»”’」』）】]*\s*$")
# In Greek a semicolon is the question mark.
GREEK_TERMINAL_RE = re.compile(r"[.!?…;\u037e][\]\)\"'»”’]*\s*$")
ELLIPSIS_RE = re.compile(r"(?:…|\.{3})[\]\)\"'»”’」』）】]*\s*$")
# What a caption writes in square brackets is a sound, a speaker's name or a censored word. Nobody
# says it.
LABEL_RE = re.compile(r"\[[^\]]*\]|【[^】]*】")
SPACE_BEFORE_PUNCTUATION_RE = re.compile(r"\s+([,.;:!?…%\]\)、。，！？；：」』）】])")
SPACE_AFTER_OPEN_RE = re.compile(r"([¿¡\[\(「『（【])\s+")
UNSPACED_EDGE = f"{_UNSPACED}{_MARKS}、。，！？；：」』）】「『（【"
UNSPACED_START_RE = re.compile(f"[{UNSPACED_EDGE}]")
UNSPACED_END_RE = re.compile(f"[{UNSPACED_EDGE}]$")
UNSPACED_GAP_RE = re.compile(rf"(?<=[{UNSPACED_EDGE}])\s+(?=[{UNSPACED_EDGE}])")

# Hindi writes a nasal before a consonant either as a dot or as the letter: हिंदी, हिन्दी.
_HINDI_NASAL_RE = re.compile("ङ्(?=[क-घ])|ञ्(?=[च-झ])|ण्(?=[ट-ढ])|न्(?=[त-ध])|म्(?=[प-भ])")
_HINDI_FOLDS = {"\u093c": "", "\u0901": "\u0902"}
_LETTER_FOLDS = str.maketrans(
    {
        "’": "'",
        "\u200c": "",
        "\u200d": "",
        "ı": "i",  # Turkish: lower-casing "Işık" gives "işık", never "ışık"
        "\u0640": "",  # Arabic letter stretching
        "ى": "ي",
        "ة": "ه",
        "ٱ": "ا",
    }
)

# Rough tokens per word, to compare a passage's length with one written with spaces.
_THAI_PER_WORD = 3.0
_HAN_AND_KANA_PER_WORD = 1.7


@dataclass(frozen=True)
class TextToken:
    text: str
    normalized: str
    start: int
    end: int


def _is_accent(mark: str, base: str) -> bool:
    """Whether a mark on this letter is an accent rather than part of the spelling.

    Latin, Greek, Cyrillic, Hebrew and Arabic are the blocks below U+0900. In Hindi, Thai and
    Japanese a mark is a vowel, a tone or another consonant, so dropping it gives another word.
    """
    code = ord(base or mark)
    return code < 0x0900 or 0x1E00 <= code < 0x2000


def fold_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    if decomposed.isascii():
        return decomposed
    kept: list[str] = []
    base = ""
    for char in decomposed:
        if unicodedata.category(char) != "Mn":
            base = char
            kept.append(char)
        elif not _is_accent(char, base):
            kept.append(_HINDI_FOLDS.get(char, char))
    folded = unicodedata.normalize("NFC", "".join(kept)).translate(_LETTER_FOLDS)
    return _HINDI_NASAL_RE.sub("\u0902", folded)


@lru_cache(maxsize=32768)
def _simplified(char: str) -> str:
    converted = _simplifier().convert(char)
    return converted if len(converted) == 1 else char


@lru_cache(maxsize=1)
def _simplifier():
    from opencc import OpenCC

    return OpenCC("t2s")


def to_simplified(value: str) -> str:
    """Traditional characters as Simplified, one for one, so every offset stays where it was."""
    return "".join(char if char.isascii() else _simplified(char) for char in value)


def normalize_token(value: str, language: str = "") -> str:
    """The form a token is matched by. `language` matters only for Chinese.

    Chinese matches Traditional and Simplified as one, a character at a time so that nothing moves.
    Japanese must not: 机 (desk) is also the Simplified form of 機 (machine).
    """
    folded = fold_accents(value).replace("’", "'")
    return to_simplified(folded) if language.split("-")[0] == "zh" else folded


def tokens_with_spans(value: str, language: str = "") -> list[TextToken]:
    return [
        TextToken(
            text=match.group(0),
            normalized=normalize_token(match.group(0), language),
            start=match.start(),
            end=match.end(),
        )
        for match in TOKEN_RE.finditer(value)
    ]


def has_unspaced_script(value: str) -> bool:
    """Whether the text has characters of a script written without spaces between words."""
    return UNSPACED_RE.search(value) is not None


def word_count(value: str) -> int:
    """How many words a text has, estimated where the script does not show them."""
    tokens = [match.group(0) for match in TOKEN_RE.finditer(value)]
    unspaced = [token[0] for token in tokens if UNSPACED_RE.match(token)]
    if not unspaced:
        return len(tokens)
    thai = sum("\u0e00" <= char < "\u0e80" for char in unspaced)
    words = thai / _THAI_PER_WORD + (len(unspaced) - thai) / _HAN_AND_KANA_PER_WORD
    return len(tokens) - len(unspaced) + max(1, round(words))


def spoken_word_count(value: str) -> int:
    """How many words are said, without what stands in square brackets."""
    return word_count(LABEL_RE.sub(" ", value))


def label_spans(value: str) -> list[tuple[int, int]]:
    """Where the text is a label in square brackets."""
    return [match.span() for match in LABEL_RE.finditer(value)]


def has_sound_label(value: str) -> bool:
    """Whether a caption names a sound or marks music. `[ __ ]` is a censored word, not a sound."""
    return (
        "♪" in value
        or "♫" in value
        or any(TOKEN_RE.search(label) for label in LABEL_RE.findall(value))
    )


# A name follows these, so their period never ends a sentence.
_TITLES = frozenset(
    "sr sra srta dr dra dres mr mrs ms prof st mme mlle hr dhr mevr mgr inż sig dott κ κα".split()
)
# These can end a sentence. They do not when it visibly goes on.
_ABBREVIATIONS = frozenset(
    # Spanish, Portuguese, Italian, French
    "ej núm pág aprox máx mín ud uds vd vds etc vs ecc env"
    # English, German, Dutch
    " approx ca bzw usw evtl inkl ggf bspw nr bijv bv enz"
    # Polish, Turkish, Indonesian, Greek
    " np ul tys mln mld zł godz ok tzw itd itp vb örn dll dsb κλπ"
    # Russian
    " гг вв руб коп тыс млн млрд км см мм ул им стр др пр кв".split()
)
_BEFORE_A_GERMAN_DATE = frozenset("am ab bis dem den der im vom zum".split())
_DOTTED_RE = re.compile(r"(?:[^\W\d_]{1,3}\.){2,}")
_INITIAL_RE = re.compile(r"[^\W\d_]\.")
_OPENING = "¿¡\"'«“‘([{-–—"


def _period_continues(value: str, following: str, language: str) -> bool:
    """Whether the period at the end of `value` belongs to its last word, given what follows it."""
    primary = language.split("-")[0]
    words = value.split()
    last = words[-1].lstrip(_OPENING)
    following = LABEL_RE.sub(" ", following).strip().lstrip(_OPENING)
    if not last.endswith(".") or not following:
        return False
    if primary == "th":
        return True  # Thai has no full stop. It writes a period only in abbreviations.
    word = last[:-1].casefold()
    if word in _TITLES or (last == "M." and primary == "fr"):
        return True
    goes_on = following[0].islower()
    if word.isdigit():
        # Only these languages write "3rd" as "3.": "am 3. Oktober", "23. gün".
        dated = len(words) > 1 and words[-2].casefold() in _BEFORE_A_GERMAN_DATE
        return (primary in {"de", "pl", "tr"} and goes_on) or (primary == "de" and dated)
    if word in _ABBREVIATIONS or _DOTTED_RE.fullmatch(last):
        return goes_on or following[0].isdigit()
    if not _INITIAL_RE.fullmatch(last):
        return False
    if goes_on or not last[0].isupper():
        return goes_on
    # An initial inside a name: "J. K. Rowling", "John F. Kennedy", but not "vitamina C. Luego".
    # Elsewhere a capital before the letter is no sign of one: "Primera Federal A. El ganador".
    before = words[-2] if len(words) > 1 else ""
    inside_name = (
        primary in {"en", "de", "nl", "pl"}
        and before[:1].isupper()
        and not TERMINAL_RE.search(before)
    )
    return bool(
        inside_name or _INITIAL_RE.fullmatch(before) or _INITIAL_RE.fullmatch(following.split()[0])
    )


def ends_sentence(value: str, language: str = "", following: str = "") -> bool:
    """Whether the text ends a sentence. `following` is the text after it, where it is known."""
    pattern = GREEK_TERMINAL_RE if language.split("-")[0] == "el" else TERMINAL_RE
    if pattern.search(value) is None:
        return False
    return not _period_continues(value, following, language)


def trails_off(value: str) -> bool:
    """Whether the text ends in an ellipsis, which often means that the sentence goes on."""
    return ELLIPSIS_RE.search(value) is not None


def normalized_query(value: str, language: str = "") -> tuple[str, list[TextToken]]:
    tokens = tokens_with_spans(value, language)
    return " ".join(token.normalized for token in tokens), tokens


def accent_key(value: str) -> str:
    return " ".join(
        unicodedata.normalize("NFC", token.text).casefold().replace("’", "'")
        for token in tokens_with_spans(value)
    )


def has_accents(value: str) -> bool:
    """Whether the text has marks that normalizing would drop."""
    return any(
        unicodedata.category(char) == "Mn"
        for char in unicodedata.normalize("NFD", value.casefold())
    )


def clean_spacing(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    value = SPACE_BEFORE_PUNCTUATION_RE.sub(r"\1", value)
    return SPACE_AFTER_OPEN_RE.sub(r"\1", value)


def without_gaps(value: str) -> str:
    """The text without the spaces two caption lines left between characters of one phrase."""
    return UNSPACED_GAP_RE.sub("", value)


def join_text(left: str, right: str, *, pieces: bool = False) -> str:
    """Join two caption texts. `pieces` are parts of one utterance, as automatic captions give them.

    Between pieces of Chinese, Japanese or Thai there is no space. Between two authored lines there
    is: those languages separate clauses with one, and authored captions often have no punctuation.
    """
    left = left.strip()
    right = right.strip()
    if not left:
        return right
    if not right:
        return left
    # A dash that stands alone is punctuation between two words; one that ends a word joins them.
    joined = left[-1] in "¿¡[({/" or (left[-1] in "—-" and len(left) > 1 and left[-2] != " ")
    if right[0] in ",.;:!?…%])}»”’" or joined:
        return clean_spacing(left + right)
    if pieces and UNSPACED_START_RE.match(right) and UNSPACED_END_RE.search(left):
        return clean_spacing(left + right)
    return clean_spacing(f"{left} {right}")
