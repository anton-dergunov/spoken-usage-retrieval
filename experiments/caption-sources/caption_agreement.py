"""Pure logic of the caption-source experiment (Plan 28), steps 2 and 3.

Which videos and words are taken, and how a caption track is compared with recognized speech.
Nothing here touches the network, a file or a model. All times are seconds from the start of the
video.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from caption_sources import order_key

from speech_retrieval.audio_scoring import (
    ScoringNormalizer,
    align_sequences,
    default_normalization,
    get_normalizer,
)
from speech_retrieval.captions import automatic_units, manual_units
from speech_retrieval.models import TimedUnit

ON_TIME = "on_time"
ANOTHER_TIME = "another_time"
NOT_SAID = "not_said"

# Words nobody looks up: articles, pronouns, prepositions, conjunctions, auxiliaries, particles.
FUNCTION_WORDS = {
    language: frozenset(words.split())
    for language, words in {
        "es": """el la los las lo un una unos unas uno y e o u pero sino ni que de del a al en por para con sin
            sobre entre hasta desde hacia según ante bajo tras contra durante mediante yo tú tu él ella ello usted
            ustedes nosotros nosotras vosotros vosotras ellos ellas me te se nos os le les mi mis su sus nuestro
            vuestro mío tuyo suyo este esta esto estos estas ese esa eso esos esas aquel aquella aquello si sí no
            como cómo cuando cuándo donde dónde quien quién cual cuál cuanto cuánto porque pues aunque mientras ser
            estar haber muy más menos tan tanto ya también tampoco todo algo nada alguno ninguno otro mismo cada""",
        "en": """the and but for nor yet not you she her him his they them their theirs its our ours your yours who whom
            whose which what that this these those there here with from into onto upon about above below over under
            between through during before after against without within than then when where why how while because
            although though unless until since are was were been being have has had having does did done doing can
            could will would shall should may might must all any both each few more most other some such only own
            same too very just also myself yourself himself herself itself ourselves themselves one""",
        "ru": """как что это этот эта эти тот так такой там тут здесь где когда куда откуда почему зачем кто который чей
            какой или либо если чтобы потому хотя пока при про для без над под перед через между после около вокруг
            она оно они мой твой наш ваш свой его ему ним них нее неё ней ими нам нас вам вас мне меня мной тебя тебе
            тобой себя себе собой быть есть был была было были уже ещё еще тоже также только даже ведь вот вон бы
            лишь разве неужели весь все всё сам самый каждый другой нет что-то кто-то очень можно нужно надо мы вы""",
    }.items()
}


@dataclass(frozen=True, slots=True)
class Word:
    """One scored unit: a word, or a character where words have no spaces."""

    token: str
    start: float
    end: float
    # The caption line of a creator caption; None where every word has its own time.
    line: tuple[float, float] | None = None
    first_of_line: bool = False

    @property
    def middle(self) -> float:
        return (self.start + self.end) / 2


# ---------- samples --------------------------------------------------------------------------


def spread(
    rows: Iterable[dict[str, Any]], wanted: int, per_channel: int, seed: int
) -> list[dict[str, Any]]:
    """One video from every channel in a random order, then a second one, up to the limits."""
    ordered = sorted(rows, key=lambda row: order_key(seed, row["video_id"]))
    seen: Counter[str] = Counter()
    ranked = []
    for row in ordered:
        ranked.append((seen[row["channel_id"]], row))
        seen[row["channel_id"]] += 1
    allowed = [row for turn, row in sorted(ranked, key=lambda item: item[0]) if turn < per_channel]
    return allowed[:wanted]


def in_turn(
    rows: Iterable[dict[str, Any]],
    languages: Sequence[str],
    wanted: int,
    per_channel: int,
    seed: int,
) -> list[dict[str, Any]]:
    """Take one video of each language in turn, until enough are taken or none are left."""
    by_language: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_language[row["language"]].append(row)
    queues = [
        spread(by_language[language], len(by_language[language]), per_channel, seed)
        for language in languages
    ]
    taken = [queue[turn] for turn in range(wanted) for queue in queues if turn < len(queue)]
    return taken[:wanted]


def choose_stretch(
    tracks: Sequence[Sequence[Word]],
    *,
    duration: float,
    seconds: float,
    scored: float,
    minimum_words: int,
    seed: int,
    key: str,
    attempts: int = 20,
) -> float | None:
    """A random start whose scored middle has speech in at least one track, or None."""
    room = max(0.0, duration - seconds)
    edge = (seconds - scored) / 2
    for attempt in range(attempts):
        fraction = int(order_key(seed, f"{key}\0{attempt}")[:12], 16) / 16**12
        start = round(fraction * room, 1)
        low, high = start + edge, start + edge + scored
        if any(
            sum(low <= word.start < high for word in track) >= minimum_words for track in tracks
        ):
            return start
    return None


def around(start: float, end: float, *, duration: float, seconds: float) -> float:
    """The start of a stretch of `seconds` with the passage in its middle, inside the video."""
    middle = (start + end) / 2
    return round(max(0.0, min(duration - seconds, middle - seconds / 2)), 1)


def lookup_words(
    lemmas: Iterable[str],
    language: str,
    *,
    minimum_letters: int,
    seed: int,
    known: Callable[[str], bool],
) -> list[str]:
    """Content words in a random order: what a learner might look up."""
    blocked = FUNCTION_WORDS[language]
    return sorted(
        {
            lemma
            for lemma in lemmas
            if len(lemma) >= minimum_letters
            and lemma.isalpha()
            and lemma not in blocked
            and known(lemma)
        },
        key=lambda lemma: order_key(seed, f"{language}\0{lemma}"),
    )


def choose_clips(
    words: Iterable[str],
    top_passage: Callable[[str], dict[str, Any] | None],
    *,
    wanted: int,
    per_video: int,
    taken: Sequence[dict[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The first passage search shows for each word, unless its video is full or it overlaps."""
    chosen: list[dict[str, Any]] = []
    for word in words:
        if len(chosen) >= wanted:
            break
        passage = top_passage(word)
        if passage is None:
            continue
        same_video = [item for item in chosen if item["video_id"] == passage["video_id"]]
        others = [item for item in taken if item["video_id"] == passage["video_id"]]
        if len(same_video) >= per_video or any(
            passage["clip_start"] < item["clip_end"] and item["clip_start"] < passage["clip_end"]
            for item in [*same_video, *others]
        ):
            continue
        chosen.append({**passage, "word": word})
    return chosen


def listening_order(clips: Sequence[str], *, repeats: int, seed: int) -> list[tuple[str, int]]:
    """(clip, copy) in the order they are heard; the repeats come late, far from the first time."""
    first = sorted(clips, key=lambda clip: order_key(seed, f"order\0{clip}"))
    again = sorted(first[: len(first) // 2], key=lambda clip: order_key(seed, f"again\0{clip}"))
    order = [(clip, 0) for clip in first]
    room = len(first) // 4
    for number, clip in enumerate(again[:repeats]):
        order.insert(len(order) - (number * room) // max(1, repeats), (clip, 1))
    return order


# ---------- words with times -----------------------------------------------------------------


def _divide(
    tokens: Sequence[str], start: float, end: float, line: tuple[float, float] | None
) -> list[Word]:
    step = (end - start) / len(tokens) if tokens else 0.0
    return [
        Word(token, start + step * i, start + step * (i + 1), line, line is not None and i == 0)
        for i, token in enumerate(tokens)
    ]


def caption_words(payload: dict[str, Any], kind: str, language: str) -> list[Word]:
    """Every word of a caption track. A creator line has one time, so its words are spread over it."""
    normalizer = get_normalizer(default_normalization(language))
    units: list[TimedUnit] = manual_units(payload) if kind == "manual" else automatic_units(payload)
    words: list[Word] = []
    for unit in units:
        line = (unit.start, unit.end) if kind == "manual" else None
        words += _divide(normalizer.tokenize(unit.text), unit.start, unit.end, line)
    return sorted(words, key=lambda word: word.start)


def recognized_words(words: Iterable[dict[str, Any]], offset: float, language: str) -> list[Word]:
    """Whisper's words, moved from the start of the stretch to the start of the video."""
    normalizer = get_normalizer(default_normalization(language))
    result: list[Word] = []
    for word in words:
        tokens = normalizer.tokenize(word["word"])
        result += _divide(tokens, word["start"] + offset, word["end"] + offset, None)
    return result


# ---------- comparison -----------------------------------------------------------------------


def miss_of(caption: Word, spoken: Word) -> float:
    """How far the caption misses the spoken word; positive when it comes too early, 0 for a hit.

    A word with its own time hits anywhere between the spoken word's start and end, because Whisper
    often starts a word in the pause before it. A creator line hits when the word starts inside it.
    """
    if caption.line is None:
        moment, start, end = caption.start, spoken.start, spoken.end
        return start - moment if moment < start else min(0.0, end - moment)
    start, end = caption.line
    return spoken.start - start if spoken.start < start else max(0.0, spoken.start - end)


def compare(
    caption: Sequence[Word],
    spoken: Sequence[Word],
    *,
    window: tuple[float, float],
    tolerance: float,
    nearby: float,
) -> dict[str, Any]:
    """Text errors and timing of a caption track, counted only inside `window`.

    The texts are aligned beyond the window, so a caption shown too early is a timing failure and
    not also a text error at the edge.
    """
    low, high = window
    counts = align_sequences([w.token for w in spoken], [w.token for w in caption])
    errors: Counter[str] = Counter()
    partner: dict[int, int] = {}
    alignment = []
    for chunk in counts.alignment:
        for step in range(
            max(
                chunk.reference_end - chunk.reference_start,
                chunk.hypothesis_end - chunk.hypothesis_start,
            )
        ):
            said = chunk.reference_start + step
            shown = chunk.hypothesis_start + step
            if chunk.operation == "insert":
                # An extra caption word belongs to the pause between the words around it.
                before = spoken[said - step - 1].end if chunk.reference_start else -math.inf
                after = (
                    spoken[chunk.reference_start].start
                    if chunk.reference_start < len(spoken)
                    else math.inf
                )
                moment = min(max(caption[shown].middle, before), after)
            else:
                moment = spoken[said].middle
            if chunk.operation == "equal":
                partner[shown] = said
            if low <= moment < high:
                errors[chunk.operation] += 1
                alignment.append(
                    [
                        chunk.operation,
                        None if chunk.operation == "insert" else spoken[said].token,
                        None if chunk.operation == "delete" else caption[shown].token,
                        round(moment, 2),
                    ]
                )
    reference = errors["equal"] + errors["substitute"] + errors["delete"]
    wrong = errors["substitute"] + errors["delete"] + errors["insert"]

    free: dict[str, list[int]] = defaultdict(list)
    used = set(partner.values())
    for index, word in enumerate(spoken):
        if index not in used:
            free[word.token].append(index)
    words = []
    timing: Counter[str] = Counter()
    line_leads = []
    for index, word in enumerate(caption):
        inside = low <= word.start < high
        match = partner.get(index)
        if match is None and inside and free[word.token]:
            near = min(free[word.token], key=lambda i: abs(miss_of(word, spoken[i])))
            if abs(miss_of(word, spoken[near])) <= nearby:
                match = near
                free[word.token].remove(near)
        if not inside:
            continue
        miss = None if match is None else miss_of(word, spoken[match])
        if match is None or miss is None or abs(miss) > nearby:
            verdict = NOT_SAID
        else:
            verdict = ON_TIME if abs(miss) <= tolerance else ANOTHER_TIME
        timing[verdict] += 1
        # For the record: how much later the word starts than it is shown.
        lead = miss if word.line or match is None else spoken[match].start - word.start
        words.append(
            [
                word.token,
                round(word.start, 2),
                verdict,
                None if lead is None else round(lead, 2),
            ]
        )
        if word.first_of_line and word.line and index in partner:
            line_leads.append(round(spoken[partner[index]].start - word.line[0], 2))
    return {
        "reference_words": reference,
        "hits": errors["equal"],
        "substitutions": errors["substitute"],
        "deletions": errors["delete"],
        "insertions": errors["insert"],
        "error_rate": round(wrong / reference, 4) if reference else None,
        "caption_words": len(words),
        "timing": {name: timing[name] for name in (ON_TIME, ANOTHER_TIME, NOT_SAID)},
        "line_leads": line_leads,
        "alignment": alignment,
        "words": words,
    }


def passage_text(
    words: Sequence[dict[str, Any]],
    offset: float,
    *,
    passage: tuple[float, float],
    clip: tuple[float, float],
    caption: str,
    language: str,
) -> str:
    """What Whisper heard in a clip, without the neighbouring speech its margins let in.

    A word in the margins, or up to half a second outside them because Whisper's times are not
    exact, stays only if the caption begins or ends with it.
    """
    normalizer: ScoringNormalizer = get_normalizer(default_normalization(language))
    tokens = normalizer.tokenize(caption)
    first, last = set(tokens[:3]), set(tokens[-3:])

    def middle(word: dict[str, Any]) -> float:
        return float(word["start"] + word["end"]) / 2 + offset

    def among(word: dict[str, Any], edge: set[str]) -> bool:
        return any(token in edge for token in normalizer.tokenize(word["word"]))

    heard = [word for word in words if clip[0] - 0.5 <= middle(word) <= clip[1] + 0.5]
    while heard and middle(heard[0]) < passage[0] and not among(heard[0], first):
        heard.pop(0)
    while heard and middle(heard[-1]) > passage[1] and not among(heard[-1], last):
        heard.pop()
    return "".join(word["word"] for word in heard).strip()


def repeats_itself(words: Sequence[str], *, group: int = 6, limit: int = 10) -> bool:
    """Whether a text is stuck: the same one to `group` words over and over for `limit` words."""
    for size in range(1, group + 1):
        run = 0
        for index in range(size, len(words)):
            run = run + 1 if words[index] == words[index - size] else 0
            if run > limit:
                return True
    return False


def same_text(left: str, right: str, language: str) -> bool:
    normalizer = get_normalizer(default_normalization(language))
    return normalizer.tokenize(left) == normalizer.tokenize(right)


def summarize(scores: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Totals over stretches: words are pooled, and every denominator is beside its number."""
    rows = list(scores)
    timing: Counter[str] = Counter()
    for row in rows:
        timing.update(row["timing"])
    reference = sum(row["reference_words"] for row in rows)
    wrong = sum(row["substitutions"] + row["deletions"] + row["insertions"] for row in rows)
    shown = sum(timing.values())
    rates = sorted(row["error_rate"] for row in rows if row["error_rate"] is not None)
    leads = sorted(lead for row in rows for lead in row["line_leads"])
    leads_of_words = sorted(word[3] for row in rows for word in row["words"] if word[3] is not None)

    def quantiles(values: list[float]) -> dict[str, float] | None:
        if not values:
            return None
        return {
            name: values[min(len(values) - 1, int(share * len(values)))]
            for name, share in (
                ("p10", 0.1),
                ("p25", 0.25),
                ("median", 0.5),
                ("p75", 0.75),
                ("p90", 0.9),
            )
        }

    return {
        "stretches": len(rows),
        "reference_words": reference,
        "error_rate": round(wrong / reference, 4) if reference else None,
        "error_rate_by_stretch": quantiles(rates),
        "caption_words": shown,
        "timing": {
            name: {
                "words": timing[name],
                "share": round(timing[name] / shown, 4) if shown else None,
            }
            for name in (ON_TIME, ANOTHER_TIME, NOT_SAID)
        },
        "word_lead_seconds": quantiles(leads_of_words),
        "creator_line_lead_seconds": quantiles(leads),
    }
