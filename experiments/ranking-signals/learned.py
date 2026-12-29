"""A pairwise logistic model: which of two clips of the same word is better?

For a pair, the model sees only the difference of the signals. So what makes a whole word easy or
hard cancels out, and there is one weight per signal to read.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Any

import measures as M
import numpy as np

Pairs = tuple[Any, Any]


def pairs(signals: Any, gains: Sequence[float]) -> Pairs:
    """Better minus worse for each pair of different grades. Together they weigh 1 per word."""
    rows = [
        signals[a] - signals[b] if gains[a] > gains[b] else signals[b] - signals[a]
        for a, b in combinations(range(len(gains)), 2)
        if gains[a] != gains[b]
    ]
    if not rows:
        return np.zeros((0, signals.shape[1])), np.zeros(0)
    return np.array(rows), np.full(len(rows), 1 / len(rows))


def fit(parts: Sequence[Pairs], penalty: float, steps: int = 50) -> Any:
    """Newton's method on the logistic loss with a penalty on large weights."""
    x = np.concatenate([part[0] for part in parts])
    weight = np.concatenate([part[1] for part in parts])
    beta = np.zeros(x.shape[1])
    for _ in range(steps):
        wrong = 1 / (1 + np.exp(np.clip(x @ beta, -30, 30)))
        gradient = penalty * beta - x.T @ (weight * wrong)
        curve = (x * (weight * wrong * (1 - wrong))[:, None]).T @ x
        step = np.linalg.solve(curve + penalty * np.eye(len(beta)), gradient)
        beta = beta - step
        if np.abs(step).max() < 1e-7:
            break
    return beta


def quality(beta: Any, signals: Any, gains: Sequence[float]) -> float:
    order = np.argsort(-(signals @ beta), kind="stable")
    return M.ndcg([gains[i] for i in order], gains, 10)


def left_out(
    words: Mapping[str, tuple[Any, Sequence[float]]], penalties: Sequence[float]
) -> dict[str, dict[str, Any]]:
    """For each word, a model that never saw it. The penalty is chosen among the others only."""
    names = sorted(words)
    parts = {name: pairs(*words[name]) for name in names}
    # A model without two words serves both, once as the outer and once as the inner one left out.
    found = {name: np.zeros(len(penalties)) for name in names}
    for a, b in combinations(names, 2):
        rest = [parts[name] for name in names if name not in (a, b)]
        for place, penalty in enumerate(penalties):
            beta = fit(rest, penalty)
            found[a][place] += quality(beta, *words[b])
            found[b][place] += quality(beta, *words[a])
    made = {}
    for name in names:
        penalty = penalties[int(found[name].argmax())]
        beta = fit([parts[other] for other in names if other != name], penalty)
        made[name] = {"penalty": penalty, "weights": beta.tolist()}
    return made


def on_all(
    words: Mapping[str, tuple[Any, Sequence[float]]], penalties: Sequence[float]
) -> dict[str, Any]:
    """The model that would ship, trained on every word."""
    parts = {name: pairs(*words[name]) for name in sorted(words)}
    scores = []
    for penalty in penalties:
        total = 0.0
        for name in parts:
            beta = fit([part for other, part in parts.items() if other != name], penalty)
            total += quality(beta, *words[name])
        scores.append(total / len(parts))
    penalty = penalties[int(np.argmax(scores))]
    beta = fit(list(parts.values()), penalty)
    return {
        "penalty": penalty,
        "weights": beta.tolist(),
        "ndcg@10 by penalty": dict(zip(map(str, penalties), scores, strict=True)),
    }
