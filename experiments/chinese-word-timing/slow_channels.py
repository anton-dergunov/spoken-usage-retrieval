"""Pure logic of the second round: which way lights up the words of slow channels well enough.

A *row* is one word: its channel, whether its video is the first one of the channel, how fast its
line is, when it lights up in each way, and when the two models say that it is said.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from word_timing import summarize


@dataclass(frozen=True, slots=True)
class Row:
    channel: str
    video: str
    first_video: bool
    pace: float
    whole: float
    plain: float
    models: tuple[float | None, float | None]


def said_at(row: Row, agreement: float) -> float | None:
    """The mean of the two models, or None where they disagree or one of them has no time."""
    left, right = row.models
    if left is None or right is None or abs(left - right) > agreement:
        return None
    return (left + right) / 2


def errors_of(rows: Sequence[Row], way: str, agreement: float) -> list[float]:
    """Positive when a word lights up too late. Words without a reference are left out."""
    return [
        round(getattr(row, way) - said, 3)
        for row in rows
        if (said := said_at(row, agreement)) is not None
    ]


def by_channel(rows: Sequence[Row]) -> dict[str, list[Row]]:
    groups: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        groups[row.channel].append(row)
    return dict(sorted(groups.items()))


def check(rows: Sequence[Row], config: dict[str, Any]) -> dict[str, Any]:
    """Whether spreading is good enough on these words, over all and in every channel."""
    rule, agreement = config["decision"], config["reference"]["agreement_seconds"]

    def share(chosen: Sequence[Row]) -> tuple[int, float]:
        found = errors_of(chosen, "plain", agreement)
        good = sum(abs(error) <= rule["tolerance_seconds"] for error in found)
        return len(found), round(good / len(found), 4) if found else 0.0

    words, overall = share(rows)
    channels = {name: share(chosen) for name, chosen in by_channel(rows).items()}
    failing = sorted(
        name
        for name, (count, value) in channels.items()
        if count >= rule["minimum_words_of_a_channel"]
        and value < rule["minimum_share_in_every_channel"]
    )
    return {
        "words": words,
        "share": overall,
        "channels": channels,
        "failing_channels": failing,
        "passes": words > 0 and overall >= rule["minimum_share"] and not failing,
    }


def pace_limits(rule: dict[str, float]) -> list[float]:
    count = round((rule["to"] - rule["from"]) / rule["step"])
    return [round(rule["from"] + index * rule["step"], 4) for index in range(count + 1)]


def decide(rows: Sequence[Row], config: dict[str, Any]) -> dict[str, Any]:
    """Apply the rule of the config, which was written before any result."""
    plain = check(rows, config)
    found: dict[str, Any] = {"plain": plain, "limits": {}, "limit": None, "checked": None}
    first = [row for row in rows if row.first_video]
    second = [row for row in rows if not row.first_video]
    for limit in pace_limits(config["decision"]["pace_limits"]):
        tried = check([row for row in first if row.pace >= limit], config)
        found["limits"][str(limit)] = tried
        if tried["passes"] and found["limit"] is None:
            found["limit"] = limit
    if found["limit"] is not None:
        found["checked"] = check([row for row in second if row.pace >= found["limit"]], config)
    if plain["passes"]:
        way = "plain"
    elif found["checked"] is not None and found["checked"]["passes"]:
        way = "safe"
    else:
        way = "whole"
    return {"way": way, **found}


def table(rows: Sequence[Row], limit: float | None, config: dict[str, Any]) -> dict[str, Any]:
    """What the report says about some words, whatever was decided."""
    agreement, tolerances = config["reference"]["agreement_seconds"], config["tolerances_seconds"]
    tolerance = config["decision"]["tolerance_seconds"]
    plain = errors_of(rows, "plain", agreement)
    missing = len(rows) - len(plain)
    result = {
        "words": len(rows),
        "disagree": missing,
        "whole": summarize(errors_of(rows, "whole", agreement), tolerances),
        "plain": summarize(plain, tolerances),
        "plain_if_disagreement_is_a_miss": round(
            sum(abs(error) <= tolerance for error in plain) / len(rows), 4
        )
        if rows
        else None,
    }
    if limit is not None:
        fast = [row for row in rows if row.pace >= limit]
        result["safe"] = summarize(errors_of(fast, "plain", agreement), tolerances)
        result["safe_timed_words"] = len(fast)
    return result
