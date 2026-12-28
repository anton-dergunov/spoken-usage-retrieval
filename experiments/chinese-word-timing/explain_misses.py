#!/usr/bin/env python3
"""After the result of the second round: why words miss, and whether punctuation should count more.

    uv run python experiments/chinese-word-timing/explain_misses.py

Reads the frozen passages and results-v2.json, and writes misses-v2.json. No decision uses it.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ITEMS = HERE.parents[1] / "data/experiments/chinese-word-timing/v2/items.json"
MARKS = (0, 1, 1.5, 2, 2.5, 3, 4, 5)  # how many characters a mark or space inside a line counts
END_MARKS = (0, 1, 2, 3)  # the same for the marks at the end of the line


def size(text: str, mark: float) -> float:
    """The length of a text where every run of marks and spaces counts as `mark` characters."""
    runs = re.split(r"([^\w]+)", text)
    return sum(len(run) if index % 2 == 0 else mark for index, run in enumerate(runs))


def words_of_passage(item: dict[str, Any], timed: dict[str, Any], agreement: float) -> list[dict]:
    lines, cursor = [], 0
    for text, start, end in item["lines"]:
        first = item["text"].index(text, cursor)
        cursor = first + len(text)
        lines.append((first, cursor, start - item["zero"], end - item["zero"], text))
    words = []
    for index, (begin, _) in enumerate(item["words"]):
        left, right = timed["mms"][index], timed["qwen"][index]
        if left is None or right is None or abs(left - right) > agreement:
            continue
        line = next(line for line in lines if line[0] <= begin < line[1])
        words.append(
            {
                "channel": item["channel"],
                "first_video": item["first_video"],
                "line": (item["id"], line),
                "before": line[4][: begin - line[0]],
                "said": (left + right) / 2,
                "error": item["plain"][index] - (left + right) / 2,
            }
        )
    return words


def reasons(words: list[dict], tolerance: float) -> dict[str, int]:
    """A line whose first word is wrong in the same direction is mistimed as a whole."""
    lines: dict[Any, list[dict]] = defaultdict(list)
    for word in words:
        lines[word["line"]].append(word)
    found: Counter[str] = Counter()
    for some in lines.values():
        first = some[0]["error"] if not re.search(r"\w", some[0]["before"]) else None
        for word in some:
            if abs(word["error"]) <= tolerance:
                found["on time"] += 1
            elif first is None:
                found["first word of the line has no reference"] += 1
            elif abs(first) > tolerance and first * word["error"] > 0:
                found["the line is mistimed"] += 1
            else:
                found["uneven pace inside the line"] += 1
    return dict(found)


def share(words: list[dict], mark: float, end_mark: float, tolerance: float) -> float:
    good = 0
    for word in words:
        _, (_, _, start, end, text) = word["line"]
        lead = len(text) - len(re.sub(r"^[^\w]+", "", text))
        core = re.sub(r"[^\w]+$", "", text[lead:])
        whole = size(core, mark) + (end_mark if len(core) < len(text) - lead else 0)
        at = start + (end - start) * size(word["before"][lead:], mark) / max(whole, 1)
        good += abs(at - word["said"]) <= tolerance
    return round(good / len(words), 4)


def main() -> None:
    config = json.loads((HERE / "config-v2.json").read_text(encoding="utf-8"))
    results = json.loads((HERE / "results-v2.json").read_text(encoding="utf-8"))
    timed = {passage["id"]: passage for passage in results["passages"]}
    tolerance = config["decision"]["tolerance_seconds"]
    words = [
        word
        for item in json.loads(ITEMS.read_text(encoding="utf-8"))["items"]
        if item["channel"] not in config["sample"]["only_reported"]
        for word in words_of_passage(
            item, timed[item["id"]], config["reference"]["agreement_seconds"]
        )
    ]
    halves = {
        "first videos": [word for word in words if word["first_video"]],
        "second videos": [word for word in words if not word["first_video"]],
        "all": words,
    }
    ways: list[dict[str, float]] = [
        {"inside": mark, "at_the_end": end}
        | {name: share(some, mark, end, tolerance) for name, some in halves.items()}
        for mark in MARKS
        for end in END_MARKS
    ]
    report = {"reasons": reasons(words, tolerance), "marks_count_as_characters": ways}
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    (HERE / "misses-v2.json").write_text(text, encoding="utf-8")
    print(report["reasons"])
    print(*sorted(ways, key=lambda way: -way["all"])[:4], sep="\n")


if __name__ == "__main__":
    main()
