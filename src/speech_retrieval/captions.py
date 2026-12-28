from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .identity import segment_id
from .models import Segment, TimedTextSegment, TimedUnit
from .text import (
    clean_spacing,
    ends_sentence,
    has_sound_label,
    has_unspaced_script,
    join_text,
    normalize_token,
    spoken_word_count,
    trails_off,
)

TAG_RE = re.compile(r"<[^>]+>")
# YouTube writes `>>` before the words of a new speaker.
SPEAKER_RE = re.compile(r"^(?:>>+\s*)+")
# Creators write a dash there. In automatic captions a dash is a minus or stands inside a sentence.
CREATOR_SPEAKER_RE = re.compile(r"^(?:>>|[-–—](?!\d))")
# Some creators mark every line of a dialogue with an emoji for its speaker.
SPEAKER_EMOJI_RE = re.compile(r"^([🕺💃])[\ufe0f\U0001f3fb-\U0001f3ff]*\s*")
# Tracks with pinyin have it on nearly every line, others have a second row on under 1% of them.
ROMANIZED_SHARE = 0.2
# YouTube recognizes no Mandarin, so only there clips come from creator captions. Everywhere else
# they come from automatic ones, which time every word (`experiments/caption-sources`).
CREATOR_CAPTION_LANGUAGES = frozenset({"zh"})
SHORT_WORDS = 4
# A passage under 8 words takes a neighbour, up to 25 words together (`experiments/better-cuts`).
JOIN_BELOW = 8
JOINED_WORDS = 25
# A share of passages that end with a sentence mark from which a track counts as punctuated.
PUNCTUATED = 0.3
PAUSE_SECONDS, HARD_SECONDS, HARD_TOKENS = 0.9, 15.0, 32
CONFIDENCE = {
    "punctuation": 1.0,
    "speaker": 0.9,
    "pause": 0.78,
    "end": 0.68,
    "ellipsis": 0.5,
    "forced": 0.38,
}


def captions_are_used(caption_kind: str, language: str) -> bool:
    """Whether clips in this language may come from captions of this kind."""
    return caption_kind != "manual" or language.split("-")[0] in CREATOR_CAPTION_LANGUAGES


def _clean_caption(value: str) -> str:
    value = TAG_RE.sub("", value).replace("\n", " ")
    return clean_spacing(value)


def _events(payload: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for event in payload.get("events", []):
        if event.get("segs") and event.get("tStartMs") is not None:
            yield event


def _events_in_order(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The events by time, without notes that are shown while something else is said.

    What a creator adds later stands at the end of the file with an earlier time. In a gap it is
    speech that was missing. Over lines that are already there it is a remark, like "I am 1.80 m".
    """
    kept: list[dict[str, Any]] = []
    latest = 0.0
    for event in _events(payload):
        start = float(event["tStartMs"])
        duration = float(event.get("dDurationMs", 0))
        if start < latest:
            covered = sum(
                max(
                    0.0,
                    min(start + duration, other["tStartMs"] + other.get("dDurationMs", 0))
                    - max(start, other["tStartMs"]),
                )
                for other in kept
            )
            if covered > duration / 2:
                continue
        latest = max(latest, start)
        kept.append(event)
    return sorted(kept, key=lambda event: float(event["tStartMs"]))


def _without_romanization(lines: list[list[str]]) -> list[list[str]]:
    """The rows of every line, without the pinyin that some creators write above the characters.

    Only where a good part of the track is written like this. Otherwise a second row without
    characters is something that was said.
    """
    kept = [[row for row in rows if has_unspaced_script(row)] for rows in lines]
    doubled = [bool(some) and len(some) < len(rows) for rows, some in zip(lines, kept, strict=True)]
    if sum(doubled) < ROMANIZED_SHARE * sum(map(bool, lines)):
        return lines
    return [some or rows for rows, some in zip(lines, kept, strict=True)]


def manual_units(payload: dict[str, Any]) -> list[TimedUnit]:
    """The lines of a creator, in the order in which they are shown."""
    events = _events_in_order(payload)
    lines = [
        [
            row
            for row in "".join(str(seg.get("utf8", "")) for seg in event["segs"]).splitlines()
            if _clean_caption(row)
        ]
        for event in events
    ]
    units: list[TimedUnit] = []
    speaker = ""
    for event, rows in zip(events, _without_romanization(lines), strict=True):
        text = _clean_caption(" ".join(rows))
        if mark := SPEAKER_EMOJI_RE.match(text):
            changed = speaker not in ("", mark[1])
            speaker = mark[1]
            text = (">> " if changed else "") + text[mark.end() :]
        if not text:
            continue
        start = float(event["tStartMs"]) / 1000
        end = start + max(float(event.get("dDurationMs", 0)) / 1000, 0.08)
        units.append(TimedUnit(text=text, start=start, end=end))
    units = _deduplicate_units(units)
    # Some lines stay on the screen while the next one is already spoken.
    for index, following in enumerate(units[1:]):
        if following.start > units[index].start:
            units[index] = replace(units[index], end=min(units[index].end, following.start))
    return units


def automatic_units(payload: dict[str, Any]) -> list[TimedUnit]:
    candidates: list[TimedUnit] = []
    for event in _events(payload):
        event_start = float(event["tStartMs"]) / 1000
        event_end = event_start + max(float(event.get("dDurationMs", 0)) / 1000, 0.08)
        for seg in event["segs"]:
            raw = str(seg.get("utf8", ""))
            if not raw.strip() or raw.strip() == "\n":
                continue
            text = _clean_caption(raw)
            if not text:
                continue
            start = event_start + float(seg.get("tOffsetMs", 0)) / 1000
            candidates.append(TimedUnit(text=text, start=start, end=event_end))

    candidates = _deduplicate_units(sorted(candidates, key=lambda unit: (unit.start, unit.end)))
    units: list[TimedUnit] = []
    for index, unit in enumerate(candidates):
        next_start = candidates[index + 1].start if index + 1 < len(candidates) else None
        estimated_end = min(unit.end, unit.start + 0.4)
        if next_start is not None and next_start > unit.start:
            estimated_end = min(estimated_end, next_start)
        units.append(replace(unit, end=max(unit.start + 0.08, estimated_end)))
    return units


def _deduplicate_units(units: list[TimedUnit]) -> list[TimedUnit]:
    seen: set[tuple[int, str]] = set()
    result: list[TimedUnit] = []
    for unit in units:
        key = (round(unit.start * 100), normalize_token(unit.text))
        if not key[1] or key in seen:
            continue
        seen.add(key)
        result.append(unit)
    return result


def _segment_from_units(
    video_id: str,
    video_key: str,
    source_language: str,
    track_id: str,
    units: list[TimedUnit],
    boundary_reason: str,
    video_duration: float | None,
    caption_kind: str,
) -> Segment:
    text = ""
    timed_segments: list[TimedTextSegment] = []
    for unit in _without_leading_speaker(units):
        next_text = join_text(text, unit.text, pieces=caption_kind != "manual")
        unit_start = len(text)
        while unit_start < len(next_text) and next_text[unit_start].isspace():
            unit_start += 1
        timed_segments.append(
            TimedTextSegment(
                text=next_text[unit_start:],
                start=round(unit.start, 3),
                end=round(unit.end, 3),
                char_start=unit_start,
                char_end=len(next_text),
            )
        )
        text = next_text
    text = clean_spacing(text)
    start = units[0].start
    end = max(units[-1].end, start + 0.08)
    token_count = spoken_word_count(text)
    confidence = CONFIDENCE[boundary_reason]
    duration = end - start
    duration_score = 1.0 if 2 <= duration <= 12 else max(0.0, 1 - abs(duration - 7) / 12)
    length_score = 1.0 if 5 <= token_count <= 25 else max(0.0, 1 - abs(token_count - 15) / 24)
    quality = round(0.47 * confidence + 0.29 * duration_score + 0.24 * length_score, 4)
    clip_start = max(0.0, start - 0.35)
    clip_end = end + 0.65
    if video_duration and video_duration > 0:
        clip_end = min(video_duration, clip_end)
    return Segment(
        id=segment_id(
            provider_video_id=video_id,
            source_language=source_language,
            track=track_id,
            start=start,
            end=end,
            text=text,
        ),
        video_key=video_key,
        video_id=video_id,
        source_language=source_language,
        track_id=track_id,
        text=text,
        start=round(start, 3),
        end=round(end, 3),
        clip_start=round(clip_start, 3),
        clip_end=round(max(clip_start + 0.1, clip_end), 3),
        boundary_reason=boundary_reason,
        boundary_confidence=confidence,
        quality_score=quality,
        token_count=token_count,
        has_sound_label=has_sound_label(text),
        segments=tuple(timed_segments),
    )


def _without_leading_speaker(units: list[TimedUnit]) -> list[TimedUnit]:
    """The units without a speaker sign before the first word, where it separates nobody."""
    result = list(units)
    for index, unit in enumerate(result):
        result[index] = replace(unit, text=SPEAKER_RE.sub("", unit.text))
        if spoken_word_count(unit.text):
            break
    return [unit for unit in result if unit.text]


def _starts_turn(unit: TimedUnit, caption_kind: str) -> bool:
    pattern = CREATOR_SPEAKER_RE if caption_kind == "manual" else SPEAKER_RE
    return pattern.match(unit.text) is not None


def _goes_on(unit: TimedUnit) -> bool:
    """Whether a speaker sign stands inside a sentence, where YouTube often puts it too early."""
    return SPEAKER_RE.sub("", unit.text)[:1].islower()


def _words(units: list[TimedUnit]) -> int:
    return spoken_word_count(" ".join(unit.text for unit in units))


def _merge_short_segments(
    groups: list[tuple[list[TimedUnit], str]],
    caption_kind: str,
    pause_seconds: float,
    hard_seconds: float,
    hard_tokens: int,
) -> list[tuple[list[TimedUnit], str]]:
    def fits(units: list[TimedUnit]) -> bool:
        return units[-1].end - units[0].start <= hard_seconds and _words(units) <= hard_tokens

    merged: list[tuple[list[TimedUnit], str]] = []
    index = 0
    while index < len(groups):
        units, reason = groups[index]
        count = _words(units)
        following, following_reason = groups[index + 1] if index + 1 < len(groups) else ([], "")
        close = bool(following) and following[0].start - units[-1].end < pause_seconds
        if count == 0:
            # Only labels. They lead the speech right after them, but never stretch a passage over
            # a pause: a clip must not begin with seconds of music.
            if close and fits(units + following):
                groups[index + 1] = (units + following, following_reason)
            index += 1
            continue
        next_count = _words(following)
        # A question and its answer are worth more together than as two tiny passages.
        answered = (
            close
            and units[-1].text.rstrip("\"'»”’)").endswith(("?", "？", "؟"))
            and _starts_turn(following[0], caption_kind)
            and min(count, next_count) < SHORT_WORDS
        )
        if (
            (answered or (count < SHORT_WORDS and reason != "punctuation"))
            and next_count
            and fits(units + following)
        ):
            merged.append((units + following, following_reason))
            index += 2
            continue
        if count < SHORT_WORDS and merged and merged[-1][1] != "punctuation":
            previous, previous_reason = merged[-1]
            if fits(previous + units):
                merged[-1] = (previous + units, reason if reason != "end" else previous_reason)
                index += 1
                continue
        merged.append((units, reason))
        index += 1
    return merged


def _join_short_sentences(
    groups: list[tuple[list[TimedUnit], str]],
    caption_kind: str,
    pause_seconds: float,
    hard_seconds: float,
    minimum: int,
    most: int,
    join_torn: bool,
) -> list[tuple[list[TimedUnit], str]]:
    """Passages of fewer than `minimum` words together with the next sentence, or the previous one.

    Never to more than `most` words, and never over a silence or a change of speaker, except between
    a question and its answer. Without `join_torn`, a passage that begins inside a sentence, because
    a limit cut there, is not put in front of another one.
    """

    def joinable(units: list[TimedUnit], following: list[TimedUnit]) -> bool:
        words = _words(units), _words(following)
        answered = units[-1].text.rstrip("\"'»”’)").endswith(("?", "？", "؟"))
        return (
            all(words)
            and sum(words) <= most
            and following[0].start - units[-1].end < pause_seconds
            and following[-1].end - units[0].start <= hard_seconds
            and (answered or not _starts_turn(following[0], caption_kind))
        )

    joined: list[tuple[list[TimedUnit], str]] = []
    leads: list[bool] = []  # whether each joined passage may stand in front of another sentence
    index = 0
    while index < len(groups):
        units, reason = groups[index]
        lead = join_torn or index == 0 or groups[index - 1][1] != "forced"
        index += 1
        while (
            lead
            and _words(units) < minimum
            and index < len(groups)
            and joinable(units, groups[index][0])
        ):
            units, reason = units + groups[index][0], groups[index][1]
            index += 1
        if _words(units) < minimum and joined and leads[-1] and joinable(joined[-1][0], units):
            units, lead = joined.pop()[0] + units, leads.pop()
        joined.append((units, reason))
        leads.append(lead)
    return joined


def _sentence_end(text: str, language: str, following: str) -> str | None:
    if trails_off(text):
        return None if following[:1].islower() else "ellipsis"
    return "punctuation" if ends_sentence(text, language, following) else None


Groups = list[tuple[list[TimedUnit], str]]
# From the units, the language, the caption kind and the three limits: pause, seconds and words.
Split = Callable[[list[TimedUnit], str, str, float, float, int], Groups]


def split_by_rules(
    units: list[TimedUnit],
    source_language: str,
    caption_kind: str,
    pause_seconds: float,
    hard_seconds: float,
    hard_tokens: int,
) -> Groups:
    """The units in groups, each with the reason why it ends there."""
    groups: Groups = []
    current: list[TimedUnit] = []
    text = ""
    for index, unit in enumerate(units):
        if current and not spoken_word_count(text) and not spoken_word_count(unit.text):
            # Of several labels in a row only the last one leads the speech. The others would
            # start the clip long before it.
            current, text = [], ""
        current.append(unit)
        text = join_text(text, unit.text, pieces=caption_kind != "manual")
        next_unit = units[index + 1] if index + 1 < len(units) else None
        reason = _sentence_end(text, source_language, next_unit.text if next_unit else "")
        if reason:
            pass
        elif next_unit is None:
            reason = "end"
        elif _starts_turn(next_unit, caption_kind) and not _goes_on(next_unit):
            reason = "speaker"
        elif (silence := next_unit.start - unit.end) >= pause_seconds or (
            # A label never leads speech that comes long after it, also where a pause does not cut.
            silence >= PAUSE_SECONDS and not spoken_word_count(text)
        ):
            reason = "pause"
        elif unit.end - current[0].start >= hard_seconds or spoken_word_count(text) >= hard_tokens:
            reason = "forced"
        if reason:
            groups.append((current, reason))
            current = []
            text = ""
    return groups


def is_punctuated(units: Sequence[TimedUnit], source_language: str, caption_kind: str) -> bool:
    groups = split_by_rules(
        list(units), source_language, caption_kind, PAUSE_SECONDS, HARD_SECONDS, HARD_TOKENS
    )
    ended = sum(reason in ("punctuation", "ellipsis") for _, reason in groups)
    return ended > PUNCTUATED * max(1, len(groups))


def trusts_marks(source_language: str) -> bool:
    """Not in Chinese, where creators set marks as they like, if they set any."""
    return source_language.split("-")[0] != "zh"


def split_without_model(
    units: list[TimedUnit],
    source_language: str,
    caption_kind: str,
    pause_seconds: float,
    hard_seconds: float,
    hard_tokens: int,
) -> Groups:
    """The rules. Where the captions have punctuation, a pause inside a sentence does not cut it."""
    if trusts_marks(source_language) and is_punctuated(units, source_language, caption_kind):
        pause_seconds = math.inf
    return split_by_rules(
        units, source_language, caption_kind, pause_seconds, hard_seconds, hard_tokens
    )


def segment_payload(
    payload: dict[str, Any],
    *,
    video_id: str,
    video_key: str | None = None,
    source_language: str = "und",
    track_id: str = "unknown",
    caption_kind: str,
    video_duration: float | None = None,
    pause_seconds: float = PAUSE_SECONDS,
    hard_seconds: float = HARD_SECONDS,
    hard_tokens: int = HARD_TOKENS,
    split: Split = split_without_model,
    join_below: int = JOIN_BELOW,
    joined_words: int = JOINED_WORDS,
    join_torn: bool = False,
) -> list[Segment]:
    units = manual_units(payload) if caption_kind == "manual" else automatic_units(payload)
    if not units:
        return []

    groups = split(units, source_language, caption_kind, pause_seconds, hard_seconds, hard_tokens)
    groups = _merge_short_segments(groups, caption_kind, pause_seconds, hard_seconds, hard_tokens)
    # `Cutter` says no where a neighbour is too often a badly cut piece itself.
    if join_below and getattr(split, "joins", True):
        groups = _join_short_sentences(
            groups, caption_kind, pause_seconds, hard_seconds, join_below, joined_words, join_torn
        )
    segments = [
        _segment_from_units(
            video_id,
            video_key or video_id,
            source_language,
            track_id,
            group,
            reason,
            video_duration,
            caption_kind,
        )
        for group, reason in groups
    ]
    return [segment for segment in segments if segment.token_count > 0 and segment.text]


def segments_from_files(
    metadata_path: Path, captions_path: Path, split: Split = split_without_model
) -> list[Segment]:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload = json.loads(captions_path.read_text(encoding="utf-8"))
    return segment_payload(
        payload,
        video_id=metadata["video_id"],
        video_key=metadata["video_key"],
        source_language=metadata["source_language"],
        track_id=metadata["track_id"],
        caption_kind=metadata["caption_kind"],
        video_duration=metadata.get("duration"),
        split=split,
    )
