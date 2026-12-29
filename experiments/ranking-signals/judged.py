"""The judged clips of one part of the words, and orders compared on them. Needs no index."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from statistics import fmean
from typing import Any

import measures as M
import pool  # noqa: F401 - puts the judged clips' folder on the path
import run_clips as R

NAMES = ("ndcg@10", "ndcg@20", "good@5", "good@10", "good@20", "bad@5")


class Judged:
    def __init__(self, part: str, rules: Mapping[str, Any]) -> None:
        self.rules = rules
        self.words = {w["word"]: w for w in R.read(R.WORDS)["words"] if w["split"] == part}
        rows = [row for row in R.read_lines(R.LABELS) if row["split"] == part]
        self.labels: dict[str, dict[str, Any]] = {
            r["id"]: {**r["judge"], **{n: r[n] for n in ("id", "word", "draw", "rank")}}
            for r in rows
        }
        self.gain = {i: rules["gains"][label["counts_as"]] for i, label in self.labels.items()}
        self.of_word: dict[str, list[str]] = {word: [] for word in self.words}
        for name, label in self.labels.items():
            self.of_word[label["word"]].append(name)

    def today(self) -> dict[str, list[str]]:
        return {
            word: sorted(
                (n for n in names if self.labels[n]["draw"] == "first"),
                key=lambda n: self.labels[n]["rank"],
            )
            for word, names in self.of_word.items()
        }

    def by_word(self, order: Mapping[str, Sequence[str]]) -> dict[str, dict[str, float]]:
        return {
            word: M.of_order(
                order[word], self.labels, self.rules["gains"], [self.gain[n] for n in names]
            )
            for word, names in self.of_word.items()
        }

    def summary(self, order: Mapping[str, Sequence[str]]) -> dict[str, float]:
        found = self.by_word(order)
        covered = sum(
            M.meanings_covered(order[word], self.labels, len(entry["meanings"]))
            for word, entry in self.words.items()
        )
        return {**{n: fmean(v[n] for v in found.values()) for n in NAMES}, "meanings": covered}

    def difference(
        self, one: Mapping[str, Sequence[str]], other: Mapping[str, Sequence[str]]
    ) -> dict[str, dict[str, float]]:
        """`one` minus `other` for each measure, word by word, with its interval."""
        first, second = self.by_word(one), self.by_word(other)
        return {
            name: M.spread(
                [first[word][name] - second[word][name] for word in self.words],
                seed=self.rules["seed"],
                draws=self.rules["bootstrap"]["draws"],
            )
            for name in NAMES
        }
