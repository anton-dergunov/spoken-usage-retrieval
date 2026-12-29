from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")
HERE = Path(__file__).resolve().parents[1] / "experiments/ranking-signals"
sys.path.insert(0, str(HERE))

import judged as J  # noqa: E402
import learned as L  # noqa: E402
import measures as M  # noqa: E402
import pool as P  # noqa: E402

RULES = json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def test_ndcg_worked_out_by_hand() -> None:
    # 1/log2(2) + 0.5/log2(4) = 1.25 against the best order, 1 + 0.5/log2(3) = 1.3155.
    assert M.ndcg([1, 0, 0.5], [0, 0.5, 1], 3) == pytest.approx(1.25 / 1.31546, abs=1e-4)
    assert M.ndcg([1, 0.5, 0], [0, 0.5, 1], 3) == 1
    assert M.ndcg([0, 0], [0, 0], 10) == 0


def test_auc_counts_a_tie_as_half() -> None:
    assert M.auc([3, 1], [1, 0]) == 0.875
    assert M.auc([1], []) is None


def test_no_model_has_seen_the_word_it_ranks(monkeypatch: pytest.MonkeyPatch) -> None:
    words = {
        name: (np.array([[float(place)], [0.0], [1.0]]), [0.0, 0.5, 1.0])
        for place, name in enumerate("abcd", 2)
    }
    seen: list[set[float]] = []
    real = L.fit

    def fit(parts: Any, penalty: float) -> Any:
        seen.append({float(part[0].min()) for part in parts})
        return real(parts, penalty)

    monkeypatch.setattr(L, "fit", fit)
    models = L.left_out(words, [1.0])
    own = {name: float(L.pairs(*words[name])[0].min()) for name in words}
    # The last four fits are the models of a, b, c and d. The ones before choose the penalty.
    assert list(models) == list("abcd")
    for name, used in zip("abcd", seen[-4:], strict=True):
        assert used == {value for other, value in own.items() if other != name}
    assert all(len(used) == 2 for used in seen[:-4])


def test_a_pairwise_model_learns_a_direction() -> None:
    signals = np.array([[0.0], [0.5], [1.0]])
    assert L.fit([L.pairs(signals, [1.0, 0.5, 0.0])], 0.1)[0] < 0


def test_the_speakers_asked_for_stay_first() -> None:
    def row(name: str, variety: bool, score: float) -> dict[str, Any]:
        return {
            "segment_id": name,
            "video_key": name,
            "channel": "one",
            "clip_start": 0,
            "char_start": 0,
            "match_type": "exact",
            "splits_words": False,
            "in_variety": variety,
            "s": score,
        }

    rows = [row("far", False, 0.9), row("near", True, 0.1)]
    assert [r["segment_id"] for r in P.ordered(rows, lambda r: r["s"])] == ["near", "far"]


def test_every_clip_of_every_order_is_judged_and_the_numbers_are_the_committed_ones() -> None:
    orders = json.loads((HERE / "orders.json").read_text(encoding="utf-8"))
    results = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    for part, key in (("work", "orders"), ("aside", "aside")):
        judged = J.Judged(part, RULES)
        for name, order in {"today": judged.today(), **orders[part]}.items():
            found = judged.summary(order)
            assert {n: results[key][name][n] for n in found} == pytest.approx(found)
