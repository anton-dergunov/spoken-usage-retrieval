"""What is said around a clip, and clips that are found by their place in a video.

Everything here reads the passages already in the index and changes nothing in it. A passage gets a
new ID when the rules for cutting change, but the words of a video and their times stay the same. So
a clip that somebody saved can be found again by its words, whatever passages hold them now.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from .packing import unpack
from .text import join_text, label_spans, spoken_word_count, tokens_with_spans
from .word_times import parts_on_show

#: About how many words come along on each side. The nearest passage comes whole, however long.
CONTEXT_WORDS = 25
#: What is said before a longer silence is no longer about the clip.
CONTEXT_SILENCE = 5.0

# How much is played before the first word and after the last one, as passages have it (captions.py).
LEAD = 0.35
TAIL = 0.65

#: How far outside the given times the words of a saved clip are looked for.
SEARCH_MARGIN = 2.0
#: Below this share of the words, something else is said there than was saved.
ENOUGH_WORDS = 0.5
#: No clip is nearly as long. It keeps a made-up ID from asking for a whole video.
LONGEST_CUT = 120.0

_CUT_ID = re.compile(r"cut_(trk_[0-9a-f]{20})_(\d{1,9})_(\d{1,9})")
_PASSAGE = "segment_id, text, start, end, clip_start, clip_end, segments_packed"


@dataclass(frozen=True)
class Piece:
    """Some consecutive timed parts of one or more passages, with their text."""

    text: str = ""
    segments: list[dict[str, Any]] = field(default_factory=list)

    @property
    def start(self) -> float:
        return self.segments[0]["start"]

    @property
    def end(self) -> float:
        return max(part["end"] for part in self.segments)


def piece_of(text: str, segments: Sequence[dict[str, Any]]) -> Piece:
    """The part of a passage's text that these consecutive timed parts cover."""
    if not segments:
        return Piece()
    first, last = segments[0]["char_start"], segments[-1]["char_end"]
    return Piece(text[first:last], _moved(segments, -first))


def joined(pieces: Iterable[Piece], caption_kind: str) -> Piece:
    result = Piece()
    for piece in pieces:
        text = join_text(result.text, piece.text, pieces=caption_kind != "manual")
        # The text of a passage is clean already, so joining changes only what is between the two.
        offset = len(text) - len(piece.text)
        result = Piece(text, result.segments + _moved(piece.segments, offset))
    return result


def _moved(segments: Sequence[dict[str, Any]], by: int) -> list[dict[str, Any]]:
    return [
        {**part, "char_start": part["char_start"] + by, "char_end": part["char_end"] + by}
        for part in segments
    ]


def context_of(
    connection: sqlite3.Connection,
    *,
    source_language: str,
    video_key: str,
    track_id: str,
    caption_kind: str,
    duration: float | None,
    segments: Sequence[dict[str, Any]],
) -> dict[str, dict[str, Any] | None]:
    """What is said just before and just after a clip with these timed parts, as the index has them."""
    start, last = segments[0]["start"], segments[-1]["start"]
    end = max(part["end"] for part in segments)
    track = (source_language, video_key, track_id)
    where = "FROM segments WHERE source_language = ? AND video_key = ? AND track_id = ?"

    columns = "SELECT text, segments_packed, analysis_packed"

    def piece(row: sqlite3.Row, parts: list[dict[str, Any]]) -> Piece:
        tokens = unpack(row["analysis_packed"])["tokens"] if caption_kind == "manual" else ()
        return piece_of(row["text"], parts_on_show(parts, tokens, caption_kind))

    def before() -> Iterable[Piece]:
        for row in connection.execute(
            f"{columns} {where} AND start < ? ORDER BY start DESC", (*track, start)
        ):
            parts = unpack(row["segments_packed"])
            yield piece(row, [part for part in parts if part["start"] < start])

    def after() -> Iterable[Piece]:
        for row in connection.execute(
            f"{columns} {where} AND end > ? ORDER BY start", (*track, last)
        ):
            parts = unpack(row["segments_packed"])
            yield piece(row, [part for part in parts if part["start"] > last])

    chosen_before = _near(before(), lambda piece, edge: edge - piece.end, start, "start")
    chosen_after = _near(after(), lambda piece, edge: piece.start - edge, end, "end")
    return {
        "context_before": _payload(joined(reversed(chosen_before), caption_kind), duration),
        "context_after": _payload(joined(chosen_after, caption_kind), duration),
    }


def _near(pieces: Iterable[Piece], silence: Any, edge: float, side: str) -> list[Piece]:
    """The nearest pieces, going away from the clip, until there are enough words or a silence."""
    chosen: list[Piece] = []
    spoken = words = 0
    for piece in pieces:
        if not piece.segments:
            continue
        if silence(piece, edge) > CONTEXT_SILENCE:
            break
        more = spoken_word_count(piece.text)
        if words and words + more > CONTEXT_WORDS:
            break
        chosen.append(piece)
        words += more
        edge = getattr(piece, side)
        if more:
            spoken = len(chosen)
    # A sound label at the far end introduces nothing.
    return chosen[:spoken]


def _payload(piece: Piece, duration: float | None) -> dict[str, Any] | None:
    if not piece.segments:
        return None
    return {"text": piece.text, "segments": piece.segments, **played(piece, duration)}


def played(piece: Piece, duration: float | None) -> dict[str, float]:
    """When the words are said, and the slightly longer time that is played."""
    end = piece.end + TAIL
    if duration and duration > 0:
        end = min(duration, end)
    start = max(0.0, piece.start - LEAD)
    return {
        "start": piece.start,
        "end": piece.end,
        "clip_start": round(start, 3),
        "clip_end": round(max(start + 0.1, end), 3),
    }


# ── a clip by its place ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class Cut:
    """Consecutive words of one caption track, whatever passages they are in."""

    track_id: str
    start: float
    end: float

    @property
    def id(self) -> str:
        return f"cut_{self.track_id}_{round(self.start * 1000)}_{round(self.end * 1000)}"


def parse_cut(clip_id: str) -> Cut | None:
    match = _CUT_ID.fullmatch(clip_id)
    if match is None:
        return None
    start, end = int(match[2]) / 1000, int(match[3]) / 1000
    return Cut(match[1], start, end) if 0 <= end - start <= LONGEST_CUT else None


def passages_of_cut(connection: sqlite3.Connection, cut: Cut) -> list[tuple[str, Piece]]:
    """The passages that hold the words of a cut, each with its part of them."""
    # Times are stored to the millisecond, so half of one allows for the arithmetic only.
    start, end = cut.start - 0.0005, cut.end + 0.0005
    found = []
    for row in connection.execute(
        f"""SELECT {_PASSAGE} FROM segments
        WHERE (source_language, video_key) =
              (SELECT source_language, video_key FROM transcripts WHERE track_id = ?)
          AND track_id = ? AND end >= ? AND start <= ? ORDER BY start""",
        (cut.track_id, cut.track_id, start, end),
    ):
        parts = [
            part
            for part in unpack(row["segments_packed"])
            if part["start"] >= start and part["end"] <= end
        ]
        if parts:
            found.append((row["segment_id"], Piece(row["text"], parts)))
    return found


def find_clip(
    connection: sqlite3.Connection, *, video_url: str, start: float, end: float, text: str
) -> str | None:
    """The ID of the clip with this text at this time of a video, or None if it is not said there.

    `start` and `end` are when the clip was played, and may be rounded to whole seconds. That is too
    coarse to find its first and last word, so the text decides where it can. The text may come from
    other captions of the same video, so its words need not all be there. Without a text, the clip is
    what is said between the two times.
    """
    best: tuple[float, str] | None = None
    for track in connection.execute(
        """SELECT t.track_id, t.source_language, t.video_key
        FROM videos v JOIN transcripts t ON t.video_key = v.video_key
        WHERE v.url = ? ORDER BY t.track_id""",
        (video_url,),
    ).fetchall():
        rows = connection.execute(
            f"""SELECT {_PASSAGE} FROM segments
            WHERE source_language = ? AND video_key = ? AND track_id = ? AND end > ? AND start < ?
            ORDER BY start""",
            (
                track["source_language"],
                track["video_key"],
                track["track_id"],
                start - SEARCH_MARGIN,
                end + SEARCH_MARGIN,
            ),
        ).fetchall()
        parts = [
            (row["segment_id"], part)
            for row in rows
            for part in unpack(row["segments_packed"])
            if part["end"] > start - SEARCH_MARGIN and part["start"] < end + SEARCH_MARGIN
        ]
        if not any(part["end"] > start and part["start"] < end for _, part in parts):
            continue
        place = _place([part for _, part in parts], text, start, end, track["source_language"])
        if place is None:
            continue
        share, first, last = place
        # Punctuation that is timed on its own belongs to the word beside it.
        while first and _is_mark(parts[first - 1], parts[first]):
            first -= 1
        while last + 1 < len(parts) and _is_mark(parts[last + 1], parts[last]):
            last += 1
        chosen = parts[first : last + 1]
        clip_id = Cut(
            track["track_id"], chosen[0][1]["start"], max(part["end"] for _, part in chosen)
        ).id
        for row in rows:
            whole = unpack(row["segments_packed"])
            if [part for _, part in chosen] == whole:
                clip_id = row["segment_id"]
        if best is None or share > best[0]:
            best = share, clip_id
    return best[1] if best else None


def _is_mark(item: tuple[str, dict[str, Any]], beside: tuple[str, dict[str, Any]]) -> bool:
    return item[0] == beside[0] and not tokens_with_spans(item[1]["text"])


def _place(
    parts: Sequence[dict[str, Any]], text: str, start: float, end: float, language: str
) -> tuple[float, int, int] | None:
    """How much of the text is there, and the first and last timed part of the saved clip."""
    if not text.strip():
        inside = [
            index
            for index, part in enumerate(parts)
            if start + LEAD <= (part["start"] + part["end"]) / 2 <= end - TAIL
        ]
        return (1.0, inside[0], inside[-1]) if inside else None
    said = [
        (token.normalized, index)
        for index, part in enumerate(parts)
        for token in tokens_with_spans(part["text"], language)
    ]
    words = [word for word, _ in said]
    saved = [token.normalized for token in tokens_with_spans(text, language)]
    # Something short may be said several times in a few seconds: then it is the nearest in time.
    middle = (start + LEAD + end - TAIL) / 2
    same = [
        (said[at][1], said[at + len(saved) - 1][1])
        for at in range(len(words) - len(saved) + 1)
        if saved and words[at : at + len(saved)] == saved
    ]
    if same:
        first, last = min(
            same, key=lambda at: abs((parts[at[0]]["start"] + parts[at[1]]["end"]) / 2 - middle)
        )
        return 1.0, first, last

    # Other captions of the same video: other wording, and labels that nobody says.
    for left, right in reversed(label_spans(text)):
        text = text[:left] + " " + text[right:]
    saved = [token.normalized for token in tokens_with_spans(text, language)]
    matcher = SequenceMatcher(None, words, saved, autojunk=False)
    blocks = [block for block in matcher.get_matching_blocks() if block.size]
    share = sum(block.size for block in blocks) / len(saved) if saved else 0.0
    if share < ENOUGH_WORDS:
        return None
    blocks = _without_strays(_without_strays(blocks)[::-1])[::-1]
    # A misheard first or last word matches nothing, but its place is known.
    first = max(0, blocks[0].a - blocks[0].b)
    after = len(saved) - (blocks[-1].b + blocks[-1].size)
    last = min(len(said) - 1, blocks[-1].a + blocks[-1].size - 1 + after)
    return share, said[first][1], said[last][1]


def _without_strays(blocks: list[Any]) -> list[Any]:
    """Without a word or two at the edge that only happen to be the same, further away."""
    while len(blocks) > 1:
        edge, inner = blocks[0], blocks[1]
        if edge.size > 2 or abs((edge.a - edge.b) - (inner.a - inner.b)) <= 3:
            break
        blocks = blocks[1:]
    return blocks
