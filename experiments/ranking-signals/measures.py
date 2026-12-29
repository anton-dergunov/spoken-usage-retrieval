"""The numbers that compare two orders, and how sure they are."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from statistics import fmean
from typing import Any


def dcg(gains: Sequence[float], places: int) -> float:
    return sum(gain / math.log2(place + 2) for place, gain in enumerate(gains[:places]))


def ndcg(gains: Sequence[float], every: Sequence[float], places: int) -> float:
    """The worth of the first places, against the best order of all judged clips of the word."""
    best = dcg(sorted(every, reverse=True), places)
    return dcg(gains, places) / best if best else 0.0


def share(gains: Sequence[float], places: int, least: float = 1.0) -> float:
    first = gains[:places]
    return sum(gain >= least for gain in first) / len(first) if first else 0.0


def auc(better: Sequence[float], worse: Sequence[float]) -> float | None:
    """How often a value of the first group is above one of the second. A tie counts half."""
    if not better or not worse:
        return None
    wins = sum((a > b) + 0.5 * (a == b) for a in better for b in worse)
    return wins / (len(better) * len(worse))


def spread(
    values: Sequence[float], *, seed: int, draws: int, low: float = 0.025, high: float = 0.975
) -> dict[str, float]:
    """The mean, with the interval from drawing the words again and again."""
    rng = random.Random(seed)
    means = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(draws))
    return {
        "mean": fmean(values),
        "low": means[int(low * draws)],
        "high": means[min(draws - 1, int(high * draws))],
    }


def of_order(
    order: Sequence[str],
    labels: Mapping[str, Mapping[str, Any]],
    gains: Mapping[str, float],
    every: Sequence[float],
) -> dict[str, float]:
    mine = [gains[labels[name]["counts_as"]] for name in order]
    return {
        "ndcg@10": ndcg(mine, every, 10),
        "ndcg@20": ndcg(mine, every, 20),
        "good@5": share(mine, 5),
        "good@10": share(mine, 10),
        "good@20": share(mine, 20),
        "bad@5": 1 - share(mine, 5, 0.5),
    }


def meanings_covered(
    order: Sequence[str], labels: Mapping[str, Mapping[str, Any]], meanings: int
) -> int:
    good = {labels[n]["meaning"] for n in order if labels[n]["counts_as"] == "good"}
    return sum(number in good for number in range(1, meanings + 1))
