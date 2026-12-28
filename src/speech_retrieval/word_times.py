"""When each word of a creator's caption line is said, estimated from the time of the line.

Creators time only their lines. People speak a line at a fairly even pace, so its time is shared
evenly among its characters. In slow channels 83% of the words are then within 0.3 seconds and 94%
within 0.5 (`experiments/chinese-word-timing`). That is good enough to follow a clip, not to cut
one there. It is done when a clip is served: passages, their IDs and the index
keep the lines.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

#: Characters per second. A slower line probably holds a pause, so it stays whole.
SLOWEST_PACE = 1.75


def pace(line: dict[str, Any]) -> float:
    """Letters and characters per second, without marks and spaces."""
    said = sum(char.isalnum() for char in line["text"])
    return said / max(line["end"] - line["start"], 0.001)


def timed_words(
    lines: Sequence[dict[str, Any]],
    tokens: Sequence[dict[str, Any]],
    slowest_pace: float = SLOWEST_PACE,
) -> list[dict[str, Any]]:
    """The lines divided where the words of the index begin. Together they have the same text.

    Lines and tokens have offsets into the same text. What stands between two words belongs to the
    first of them, and what stands before the first word of a line belongs to that word.
    """
    starts = sorted({token["start"] for token in tokens})
    parts: list[dict[str, Any]] = []
    for line in lines:
        text, first = line["text"], line["char_start"]
        if pace(line) < slowest_pace:
            parts.append(line)
            continue
        cuts = [0]
        for start in starts:
            at = start - first
            if 0 < at < len(text) and any(char.isalnum() for char in text[cuts[-1] : at]):
                cuts.append(at)
        cuts.append(len(text))
        length = line["end"] - line["start"]
        times = [round(line["start"] + length * at / len(text), 3) for at in cuts[:-1]]
        times.append(line["end"])
        parts += [
            {
                "text": text[left:right],
                "start": times[index],
                "end": times[index + 1],
                "char_start": first + left,
                "char_end": first + right,
            }
            for index, (left, right) in enumerate(zip(cuts, cuts[1:], strict=False))
        ]
    return parts


def parts_on_show(
    parts: Sequence[dict[str, Any]], tokens: Sequence[dict[str, Any]], caption_kind: str
) -> list[dict[str, Any]]:
    """The timed parts of a passage as they are served. Automatic captions time words already."""
    return timed_words(parts, tokens) if caption_kind == "manual" else list(parts)
