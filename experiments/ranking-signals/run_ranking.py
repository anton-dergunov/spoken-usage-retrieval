#!/usr/bin/env python3
"""Which cheap signals put good examples first?

    uv run --no-sync python experiments/ranking-signals/run_ranking.py <stage>

Stages, in order: random, signals, adjusted, learned, structure, features, shipped, aside, report.
Those up to `features` ran with the search of version 0.13.0, whose order is "today" in all numbers. `random`, `adjusted`,
`learned` and `structure` write their first 20 clips to `orders.json`, and the clips that nobody
judged to the ignored `data/experiments/ranking-signals/new-clips.jsonl`. After each of them:

    run_clips.py add <that file> --unwanted <private word list>
    run_clips.py judge
    run_clips.py report

`aside` does the same for the 12 words kept aside, once. `report` needs only committed files.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import judged as J  # noqa: E402
import learned as L  # noqa: E402
import measures as M  # noqa: E402
import pool as P  # noqa: E402
import run_clips as R  # noqa: E402
import signals as S  # noqa: E402

OUTPUT = P.ROOT / "data/experiments/ranking-signals"
ORDERS = HERE / "orders.json"
FEATURES = HERE / "features.jsonl"
RESULTS = HERE / "results.json"
MODEL = HERE / "learned.json"
NEW = OUTPUT / "new-clips.jsonl"
OWNER_PASSAGES = P.ROOT / "experiments/passage-extraction/clips.jsonl"
LANGUAGE = "es"
Row = dict[str, Any]


def config() -> Row:
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def load(path: Path) -> Row:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def words_of(split: str) -> list[str]:
    return [row["word"] for row in R.read(R.WORDS)["words"] if row["split"] == split]


# ---------- pools, orders and the clips to judge -------------------------------------------------


class ChosenCorpus(P.Corpus):
    """A corpus that answers with the passages asked for, as a search would show them."""

    wanted: frozenset[str] = frozenset()

    def _diversify(self, candidates: Any, limit: int) -> Any:  # type: ignore[override]
        return [row for row in candidates if row["segment_id"] in self.wanted]


def pools(
    words: Sequence[str], variety: str | None, rules: Mapping[str, Any]
) -> dict[str, list[Row]]:
    """Every word's candidates with their signals."""
    made = {}
    corpus = P.open_pool()
    with corpus:
        for word in words:
            made[word] = corpus.pool(word, language=LANGUAGE, variety=variety)
    with closing(sqlite3.connect(f"file:{P.DATABASE}?mode=ro", uri=True)) as connection:
        for rows in made.values():
            P.fill(rows)
            fixed = S.fixed_expressions(rows, connection, rules)
            for row, more in zip(rows, fixed, strict=True):
                row["signals"] = {**S.of_passage(row, rules), **more}
    return made


def save_order(name: str, chosen: Mapping[str, Sequence[Row]], part: str = "work") -> None:
    """Keeps the first 20 of every word, and writes down the clips that nobody has judged."""
    orders = load(ORDERS)
    orders.setdefault(part, {})[name] = {
        word: [P.clip_id(word, row) for row in rows] for word, rows in chosen.items()
    }
    R.save(ORDERS, orders)
    known = {row["id"] for row in R.read_lines(R.CANDIDATES)}
    waiting = {row["id"]: row for row in R.read_lines(NEW)}
    corpus = ChosenCorpus(P.Settings(data_dir=R.OUTPUT / "data"))
    with corpus:
        for word, rows in chosen.items():
            missing = [r["segment_id"] for r in rows if P.clip_id(word, r) not in known]
            if not missing:
                continue
            corpus.wanted = frozenset(missing)
            found = corpus.search(
                word, source_language=LANGUAGE, variety=config()["variety"], limit=20
            ).model_dump(mode="json")["results"]
            assert {row["segment_id"] for row in found} == set(missing)
            for row in found:
                made = R.candidate(word, row, f"plan27-{name}")
                waiting.setdefault(made["id"], made)
    fresh = [row for row in waiting.values() if row["id"] not in known]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    R.save_lines(NEW, fresh)
    print(f"{name}: {len(fresh)} clips to judge in {NEW.relative_to(P.ROOT)}")


def random_order(words: Sequence[str], rules: Mapping[str, Any]) -> dict[str, list[Row]]:
    """20 at random for each word, with the speakers from Spain first as in every search."""
    chosen = {}
    with P.open_pool() as corpus:
        for word in words:
            chosen[word] = corpus.search(
                word,
                source_language=LANGUAGE,
                variety=rules["variety"],
                order="random",
                seed=rules["random_order_seed"],
                limit=20,
            ).model_dump(mode="json")["results"]
    return chosen


def stage_random(rules: Row) -> None:
    save_order("random", random_order(words_of("work"), rules))


# ---------- each signal alone ----------------------------------------------------------------------


def write_features(part: str, rules: Row) -> None:
    """The signals of every judged clip, so that the report needs no index."""
    context = {r["id"]: r for r in R.read_lines(R.CANDIDATES)}
    kept = [row for row in R.read_lines(FEATURES) if row["part"] != part]
    # Without a variety, because some judged clips are of any speaker. The signals are the same.
    for word, rows in pools(words_of(part), rules["variety"], rules["signals"]).items():
        for row in rows:
            name = P.clip_id(word, row)
            if name not in context:
                continue
            near = [context[name][side] for side in ("context_before", "context_after")]
            row["signals"]["sound_near"] = float(
                bool(row["signals"]["sound"])
                or any(c and S.has_sound_label(c["text"]) for c in near)
            )
            kept.append(
                {
                    "id": name,
                    "part": part,
                    "word": word,
                    "channel": row["channel"],
                    "exact": row["match_type"] == "exact",
                    "in_variety": row["in_variety"],
                    "words": row["token_count"],
                    "today": row["quality_score"],
                    "signals": {k: round(v, 4) for k, v in row["signals"].items()},
                }
            )
    R.save_lines(FEATURES, sorted(kept, key=lambda row: (row["part"], row["word"], row["id"])))


def inside(
    rows: Sequence[Row], name: str, good: Callable[[Row], bool], groups: Callable[[Row], Any]
) -> dict[Any, float]:
    """The AUC of the absence of a fault, inside every group that has clips of both kinds."""
    found: dict[Any, tuple[list[float], list[float]]] = {}
    for row in rows:
        found.setdefault(groups(row), ([], []))[not good(row)].append(-row["signals"][name])
    made = {group: M.auc(*pair) for group, pair in found.items()}
    return {group: value for group, value in made.items() if value is not None}


def owner_passages(rules: Row) -> list[Row]:
    """The Spanish passages the owner judged in the passage experiment. No model gave these labels."""
    rows = []
    for clip in R.read_lines(OWNER_PASSAGES):
        if clip["language"] != LANGUAGE or not clip["owner"]:
            continue
        for card, good in zip(clip["cards"], clip["owner"]["good"], strict=True):
            row = {
                "text": card["text"],
                "start": card["start"],
                "end": card["end"],
                "char_start": card["match"][0],
                "char_end": card["match"][1],
                "token_count": S.spoken_word_count(card["text"]),
                "boundary_reason": "",
            }
            signals = S.of_passage(row, rules["signals"])
            rows.append({"clip": clip["id"], "good": bool(good), "signals": signals})
    return rows


def test_signals(rows: Sequence[Row], labels: Mapping[str, Row], rules: Row) -> dict[str, Row]:
    def good(row: Row) -> bool:
        return labels[row["id"]]["counts_as"] == "good"

    owner = owner_passages(rules)
    result: dict[str, Row] = {}
    for name in sorted({key for row in rows for key in row["signals"]}):
        by_word = inside(rows, name, good, lambda row: row["word"])
        by_channel = inside(rows, name, good, lambda row: (row["word"], row["channel"]))
        words = sorted(by_word)
        band = M.spread(
            [by_word[w] for w in words],
            seed=rules["seed"],
            draws=rules["bootstrap"]["draws"],
            low=0.1,
            high=0.9,
        )
        faulty = [row for row in rows if row["signals"][name] >= 0.5]
        clean = [row for row in rows if row["signals"][name] < 0.5]
        by_owner = None
        if any(name in row["signals"] and row["signals"][name] for row in owner):
            # Whole passages, not pairs of one sentence: those differ in nothing but the cut.
            by_owner = M.auc(
                [-row["signals"][name] for row in owner if row["good"]],
                [-row["signals"][name] for row in owner if not row["good"]],
            )
        inner = sum(by_channel.values()) / len(by_channel)
        result[name] = {
            "clips_with_it": len(faulty),
            "good_with_it": sum(map(good, faulty)) / len(faulty) if faulty else None,
            "good_without_it": sum(map(good, clean)) / len(clean) if clean else None,
            "auc": band["mean"],
            "auc_p10": band["low"],
            "auc_p90": band["high"],
            "auc_inside_a_channel": inner,
            "auc_owner": by_owner,
            "kept": band["low"] > 0.5 and inner > 0.5 and (by_owner is None or by_owner >= 0.45),
        }
    for variants in rules["signals"]["variants"].values():
        best = max(variants, key=lambda name: result[name]["auc"])
        for name in variants:
            result[name]["kept"] = result[name]["kept"] and name == best
    return result


def stage_signals(rules: Row) -> None:
    write_features("work", rules)
    rows = [row for row in R.read_lines(FEATURES) if row["part"] == "work"]
    judged = J.Judged("work", rules)
    result = test_signals(rows, judged.labels, rules)
    R.save(HERE / "signals.json", result)
    print(f"{len(rows)} clips; owner {len(owner_passages(rules))}")
    for name, r in sorted(result.items(), key=lambda item: -item[1]["auc"]):
        shown = [
            r["clips_with_it"],
            r["good_with_it"],
            r["good_without_it"],
            r["auc"],
            r["auc_p10"],
        ]
        shown += [r["auc_inside_a_channel"], r["auc_owner"]]
        cells = [
            "    -" if v is None else f"{v:5.2f}" if isinstance(v, float) else f"{v:5}"
            for v in shown
        ]
        print(f"{name:18}", *cells, "kept" if r["kept"] else "")


# ---------- the two rankings ----------------------------------------------------------------------


def kept_signals() -> list[str]:
    return [name for name, found in load(HERE / "signals.json").items() if found["kept"]]


def adjusted_score(kept: Sequence[str]) -> Callable[[Row], float]:
    """Every signal that was kept counts the same."""
    return lambda row: 1 - sum(row["signals"][name] for name in kept) / len(kept)


def stage_adjusted(rules: Row) -> None:
    kept = kept_signals()
    print("kept:", ", ".join(kept))
    made = pools(words_of("work"), rules["variety"], rules["signals"])
    score = adjusted_score(kept)
    save_order("adjusted", {word: P.ordered(rows, score) for word, rows in made.items()})


def learned_score(names: Sequence[str], weights: Sequence[float]) -> Callable[[Row], float]:
    pairs = list(zip(names, weights, strict=True))
    return lambda row: sum(weight * row["signals"][name] for name, weight in pairs)


def stage_learned(rules: Row) -> None:
    """Trains once, on what is judged now, and keeps the weights."""
    if MODEL.exists():
        raise SystemExit("learned.json exists: the model is trained once, before its own clips")
    write_features("work", rules)
    judged = J.Judged("work", rules)
    rows = [row for row in R.read_lines(FEATURES) if row["part"] == "work"]
    # What needs the context is not known while searching.
    names = sorted(name for name in rows[0]["signals"] if name != "sound_near")
    words = {}
    for word in judged.words:
        mine = [row for row in rows if row["word"] == word]
        signals = L.np.array([[row["signals"][name] for name in names] for row in mine])
        words[word] = (signals, [judged.gain[row["id"]] for row in mine])
    penalties = rules["learned_order"]["penalties"]
    model: Row = {
        "clips": len(rows),
        "signals": names,
        "without_each_word": L.left_out(words, penalties),
        "on_all_words": L.on_all(words, penalties),
    }
    R.save(MODEL, model)
    for name, weight in zip(names, model["on_all_words"]["weights"], strict=True):
        print(f"{name:20}{weight:6.2f}")
    print({k: v for k, v in model["on_all_words"].items() if k != "weights"})


def stage_structure(rules: Row) -> None:
    """The first 20 of the learned order, and of both without a tier for exact matches or with a
    limit on channels."""
    model = load(MODEL)
    made = pools(words_of("work"), rules["variety"], rules["signals"])
    scores: dict[str, dict[str, Callable[[Row], float]]] = {
        "adjusted": {word: adjusted_score(kept_signals()) for word in made},
        "learned": {
            word: learned_score(model["signals"], model["without_each_word"][word]["weights"])
            for word in made
        },
    }
    ways: dict[str, Row] = {
        "": {},
        ", any form": {"exact_first": False},
        ", at most 10 a channel": {"per_channel": 10},
    }
    for name, by_word in scores.items():
        for way, options in ways.items():
            if name + way != "adjusted":
                save_order(
                    name + way,
                    {w: P.ordered(rows, by_word[w], **options) for w, rows in made.items()},
                )
    save_order(
        "today, any form",
        {
            word: P.ordered(rows, lambda row: row["quality_score"], exact_first=False)
            for word, rows in made.items()
        },
    )


def stage_features(rules: Row) -> None:
    """The signals of all clips judged by now, for the report. Tests nothing."""
    write_features("work", rules)


def product_order(words: Sequence[str], rules: Row) -> dict[str, list[Row]]:
    """What `Corpus.search` answers now. This is what ships, not a copy of it."""
    with P.Corpus(P.Settings(data_dir=R.OUTPUT / "data")) as corpus:
        return {
            word: corpus.search(
                word, source_language=LANGUAGE, variety=rules["variety"], limit=20
            ).model_dump(mode="json")["results"]
            for word in words
        }


def stage_shipped(rules: Row) -> None:
    save_order("shipped", product_order(words_of("work"), rules))


def stage_aside(rules: Row) -> None:
    """The words kept aside, once, for the order that ships."""
    if "aside" in load(ORDERS):
        raise SystemExit("the words kept aside were looked at already")
    save_order("shipped", product_order(words_of("aside"), rules), part="aside")


# ---------- the report ----------------------------------------------------------------------------


def all_speakers(judged: J.Judged, rows: Sequence[Row], model: Row) -> Row:
    """Every judged clip of a word put in order, whoever speaks. It hints at a larger choice."""
    kept = kept_signals()
    told = {"long", "short", "fast", "very_few_words"}
    scores: dict[str, Callable[[str], Callable[[Row], float]]] = {
        "today": lambda word: lambda row: row["today"],
        "adjusted": lambda word: adjusted_score(kept),
        "learned": lambda word: learned_score(
            model["signals"], model["without_each_word"][word]["weights"]
        ),
        "adjusted, without length and speed": lambda word: adjusted_score(
            [name for name in kept if name not in told]
        ),
    }
    found: dict[str, list[float]] = {name: [] for name in scores}
    for word in judged.words:
        mine = [row for row in rows if row["word"] == word]
        gains = [judged.gain[row["id"]] for row in mine]
        for name, score in scores.items():
            order = sorted(mine, key=lambda row: (-score(word)(row), row["id"]))
            found[name].append(M.ndcg([judged.gain[row["id"]] for row in order], gains, 10))
    rules = judged.rules
    return {
        name: {
            "ndcg@10": M.fmean(values),
            "minus today": M.spread(
                [a - b for a, b in zip(values, found["today"], strict=True)],
                seed=rules["seed"],
                draws=rules["bootstrap"]["draws"],
            ),
        }
        for name, values in found.items()
    }


def by_owner(rows: Sequence[Row]) -> Row:
    """Does the score agree with the owner's own answers? Pairs across words, as there are few."""
    owner = {r["id"]: r["owner"] for r in R.read_lines(R.LABELS) if r["owner"]}
    mine = [row for row in rows if row["id"] in owner]
    scores: dict[str, Callable[[Row], float]] = {
        "today": lambda row: row["today"],
        "adjusted": adjusted_score(kept_signals()),
    }
    result: Row = {"clips": len(mine)}
    for question, wanted in (("good", {"good"}), ("good or usable", {"good", "usable"})):
        result[question] = {
            name: M.auc(
                [score(row) for row in mine if owner[row["id"]]["counts_as"] in wanted],
                [score(row) for row in mine if owner[row["id"]]["counts_as"] not in wanted],
            )
            for name, score in scores.items()
        }
    return result


def compared(judged: J.Judged, orders: Mapping[str, Any]) -> Row:
    every = {"today": judged.today(), **orders}
    against = [
        name for name in ("today", "random", "adjusted", "adjusted, any form") if name in every
    ]
    return {
        name: {
            **judged.summary(order),
            "minus": {b: judged.difference(order, every[b]) for b in against if b != name},
        }
        for name, order in every.items()
    }


def overlap(rows: Sequence[Row], kept: Sequence[str]) -> Row:
    """The correlation (Pearson's r) of every two signals that were kept, over the judged clips."""
    values = L.np.array([[row["signals"][name] for name in kept] for row in rows])
    found = L.np.corrcoef(values.T)
    return {
        f"{one}, {other}": round(float(found[i, j]), 3)
        for i, one in enumerate(kept)
        for j, other in enumerate(kept)
        if i < j
    }


def stage_report(rules: Row) -> None:
    orders = load(ORDERS)
    judged = J.Judged("work", rules)
    rows = [row for row in R.read_lines(FEATURES) if row["part"] == "work"]
    result: Row = {
        "clips": len(judged.labels),
        "orders": compared(judged, orders["work"]),
        "all_speakers": all_speakers(judged, rows, load(MODEL)),
        "owner": by_owner(rows),
        "overlap": overlap(rows, kept_signals()),
        "by_word": {
            name: {word: found["ndcg@10"] for word, found in judged.by_word(order).items()}
            for name, order in {"today": judged.today(), **orders["work"]}.items()
        },
    }
    if "aside" in orders:
        result["aside"] = compared(J.Judged("aside", rules), orders["aside"])
    R.save(RESULTS, result)
    for part in ("orders", "aside"):
        for name, found in result.get(part, {}).items():
            cells = [f"{key} {found[key]:.3f}" for key in ("ndcg@10", "good@5", "good@20", "bad@5")]
            gain = found["minus"].get("today", {}).get("ndcg@10")
            shown = f"{gain['mean']:+.3f} [{gain['low']:+.3f}, {gain['high']:+.3f}]" if gain else ""
            print(f"{part:7}{name:32}", *cells, "meanings", found["meanings"], shown)
    print(json.dumps({"all": result["all_speakers"], "owner": result["owner"]}, indent=1))


STAGES: dict[str, Callable[[Row], None]] = {
    "random": stage_random,
    "signals": stage_signals,
    "adjusted": stage_adjusted,
    "learned": stage_learned,
    "structure": stage_structure,
    "features": stage_features,
    "shipped": stage_shipped,
    "aside": stage_aside,
    "report": stage_report,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=tuple(STAGES))
    STAGES[parser.parse_args(argv).stage](config())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
