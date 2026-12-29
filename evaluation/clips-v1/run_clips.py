#!/usr/bin/env python3
"""One set of search results in which every clip is judged: is it a good example, of which meaning?

    uv run --no-sync python evaluation/clips-v1/run_clips.py <stage>

Stages, in order: words, candidates, judge, then `owner_task.py` for the owner's clips, then
report, which also writes `labels.jsonl`: one row for each clip with what counts in the end. `add FILE` takes further candidates, for example what a new ranking brings up; run `judge`
again after it. Every stage goes on after an interruption. The search runs over a copy of the
server's index in the ignored `data/evaluation/clips-v1/data/`, never over the local one.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import random
import sqlite3
import sys
import threading
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "experiments/passage-extraction"))

from passages import digest, kappa, shuffled  # noqa: E402

from speech_retrieval.search import Corpus  # noqa: E402
from speech_retrieval.settings import Settings  # noqa: E402

OUTPUT = ROOT / "data/evaluation/clips-v1"
WORDS = HERE / "words.json"
CANDIDATES = HERE / "candidates.jsonl"
JUDGEMENTS = HERE / "judgements.jsonl"
REPLIES = HERE / "judge-replies.jsonl"
OWNER = HERE / "owner-labels.json"
LABELS = HERE / "labels.jsonl"
GRADES = ("bad", "usable", "good")
FLAGS = (
    "misheard",
    "hard_to_follow",
    "needs_context",
    "cut_badly",
    "too_long",
    "too_short",
    "song_or_noise",
)
NONE = "none"
#: How the owner's clips were drawn, see `owner_task.py`.
OWNER_DRAWS = ("random-a", "random-b", "unsure")


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def read(path: Path) -> Any:
    if not path.exists():
        raise SystemExit(f"{path.name} is missing: run the earlier stages first")
    return json.loads(path.read_text(encoding="utf-8"))


def read_lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def save(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(path)


def save_lines(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    temporary.replace(path)


# ---------- the words --------------------------------------------------------------------------


class CountingCorpus(Corpus):
    """A corpus that also says how many different passages a search had to choose from."""

    found = 0

    def _diversify(self, candidates: Any, limit: int) -> Any:  # type: ignore[override]
        # Called once for every tier, with all of its passages, each passage once.
        self.found += len(candidates)
        return Corpus._diversify(candidates, limit)

    def passages(self, query: str, language: str) -> int:
        self.found = 0
        self.search(query, source_language=language, limit=1)
        return self.found


def open_corpus() -> CountingCorpus:
    return CountingCorpus(Settings(data_dir=OUTPUT / "data"))


def articles(folder: Path) -> list[dict[str, Any]]:
    """The starter vocabulary's words with what a judge needs to tell their meanings apart."""
    import yaml  # type: ignore[import-untyped]

    rows = []
    for path in sorted(folder.glob("*.yaml")):
        # BaseLoader reads everything as text: otherwise the Spanish word "no" becomes False.
        article = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        rows.append(
            {
                "word": article["lemma"],
                "headword": article["headword"],
                "pos": article.get("pos"),
                "file": path.name,
                "meanings": [
                    {
                        "number": number,
                        "definition": sense["definition"],
                        "domain": sense.get("domain"),
                        "glosses": [t for g in sense.get("glosses", []) for t in g["terms"]],
                        "examples": [e["text"] for e in sense.get("examples", [])],
                    }
                    for number, sense in enumerate(article["senses"], 1)
                ],
            }
        )
    # Two articles with one dictionary form (el padre, los padres) get the same clips.
    times = Counter(row["word"] for row in rows)
    return [row for row in rows if times[row["word"]] == 1]


def band_of(passages: int, bands: Mapping[str, Sequence[int | None]]) -> str | None:
    for name, (low, high) in bands.items():
        if passages >= (low or 0) and (high is None or passages <= high):
            return name
    return None


def draw_words(rows: Sequence[dict[str, Any]], config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The words of every group, with the ones that are kept aside, by a fixed seed."""
    rules, seed = config["words"], config["seed"]
    chosen = []
    for band, wanted in rules["draw"].items():
        for kind, count in wanted.items():
            group = [
                row
                for row in rows
                if band_of(row["passages"], rules["bands"]) == band
                and (len(row["meanings"]) > 1) == (kind == "several")
            ]
            if len(group) < count:
                raise SystemExit(f"only {len(group)} words for {band}/{kind}, {count} wanted")
            group.sort(key=lambda row: row["word"])
            for place, row in enumerate(shuffled(group, seed, "words", band, kind)[:count]):
                part = "aside" if place < rules["aside"][kind] else "work"
                chosen.append({**row, "band": band, "split": part})
    return sorted(chosen, key=lambda row: row["word"])


def stage_words(config: dict[str, Any], vocabulary: Path) -> None:
    if WORDS.exists():
        raise SystemExit("words.json exists. The words are drawn once; delete it by hand to redraw")
    rows = articles(vocabulary)
    database = OUTPUT / "data/index/corpus.sqlite3"
    corpus = open_corpus()
    with corpus:
        for row in rows:
            row["passages"] = corpus.passages(row["word"], config["language"])
    with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as connection:
        meta = dict(connection.execute("SELECT key, value FROM meta"))
        videos, passages = connection.execute(
            "SELECT COUNT(DISTINCT video_key), COUNT(*) FROM segments WHERE source_language = ?",
            (config["language"],),
        ).fetchone()
    with database.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    index = {
        "sha256": sha256,
        **{k: meta[k] for k in ("built_at", "package_version", "indexing_code", "sentence_model")},
        "videos": videos,
        "passages": passages,
    }
    chosen = draw_words(rows, config)
    save(WORDS, {"vocabulary": "es-ES", "index": index, "words": chosen})
    for row in chosen:
        print(row["split"], row["band"], row["passages"], row["word"], len(row["meanings"]))


# ---------- the candidates ---------------------------------------------------------------------


def candidate(word: str, result: Mapping[str, Any], draw: str) -> dict[str, Any]:
    """One search result as a row: what Acervo reads of it, and what a ranking can use.

    `draw` is "first" for what Acervo gets, "others" for the random rest, and any other name for
    candidates added later. Only for "first" does `rank` mean a place in the ranking.
    """
    kept = (
        "segment_id",
        "occurrence_id",
        "sentence",
        "match",
        "match_type",
        "matched_lemma",
        "sentence_start",
        "sentence_end",
        "clip_start",
        "clip_end",
        "boundary",
        "score",
        "segments",
        "video",
    )
    around = {
        side: context and {name: context[name] for name in ("text", "start", "end")}
        for side in ("context_before", "context_after")
        for context in (result[side],)
    }
    return {
        "id": digest(word, result["segment_id"])[:14],
        "word": word,
        "draw": draw,
        "rank": result["rank"] if draw == "first" else None,
        **{name: result[name] for name in kept},
        **around,
    }


def others(
    first: Sequence[Mapping[str, Any]], drawn: Sequence[Mapping[str, Any]], count: int
) -> list[Mapping[str, Any]]:
    """The first `count` of a random order that are not among Acervo's results already."""
    known = {row["segment_id"] for row in first}
    return [row for row in drawn if row["segment_id"] not in known][:count]


def screen(path: Path) -> Any:
    """Whether a row holds something the owner does not want in this repository.

    The words themselves stay out of the repository too, so they are read from a private file.
    """
    spec = importlib.util.spec_from_file_location("private_words", path)
    if spec is None or spec.loader is None or not path.exists():
        raise SystemExit(f"{path} is missing: nothing is saved without this check")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return lambda row: bool(
        module.W.search(json.dumps(row, ensure_ascii=False)) or module.is_bad(row["video"])
    )


def stage_candidates(config: dict[str, Any], unwanted: Any) -> None:
    if CANDIDATES.exists():
        raise SystemExit("candidates.jsonl exists. Clips are drawn once; `add` takes more")
    made, sizes, dropped = read(WORDS), config["candidates"], 0
    rows = []
    with open_corpus() as corpus:
        for entry in made["words"]:
            word = entry["word"]
            first = corpus.search(
                word,
                source_language=config["language"],
                limit=sizes["first"],
                variety=config["variety"],
            ).model_dump(mode="json")["results"]
            # No variety here: in random order too, its speakers would come before all others.
            drawn = corpus.search(
                word,
                source_language=config["language"],
                order="random",
                seed=config["seed"],
                limit=50,
            ).model_dump(mode="json")["results"]
            found = [candidate(word, row, "first") for row in first]
            found += [
                candidate(word, row, "others") for row in others(first, drawn, sizes["others"])
            ]
            kept = [row for row in found if not unwanted(row)]
            dropped += len(found) - len(kept)
            rows += kept
    save_lines(CANDIDATES, rows)
    made["left_out_for_their_content"] = dropped
    save(WORDS, made)
    print(f"{len(rows)} clips, {dropped} left out; {Counter(row['draw'] for row in rows)}")


def stage_add(path: Path, unwanted: Any) -> None:
    """More clips to judge, as rows made by `candidate` with a `draw` of their own."""
    rows = read_lines(CANDIDATES)
    known, words = {row["id"] for row in rows}, {w["word"] for w in read(WORDS)["words"]}
    new = [
        row
        for row in {row["id"]: row for row in read_lines(path)}.values()
        if row["id"] not in known and row["word"] in words and not unwanted(row)
    ]
    if any(row["draw"] in ("first", "others") for row in new):
        raise SystemExit("clips added later need a `draw` name of their own")
    save_lines(CANDIDATES, [*rows, *new])
    print(f"{len(new)} clips added")


# ---------- the judge --------------------------------------------------------------------------


def seen_by_judge(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "text": row["sentence"],
        "said": row["match"]["text"],
        "seconds": round(row["sentence_end"] - row["sentence_start"], 1),
        "before": (row["context_before"] or {}).get("text", ""),
        "after": (row["context_after"] or {}).get("text", ""),
    }


def usable(answer: Mapping[str, Any], meanings: int) -> bool:
    meaning = answer.get("meaning")
    return (
        (meaning == NONE or (type(meaning) is int and 1 <= meaning <= meanings))
        and answer.get("grade") in GRADES
        and isinstance(answer.get("sure"), bool)
        and isinstance(answer.get("flags"), list)
        and set(answer["flags"]) <= set(FLAGS)
    )


def differ(answers: Sequence[Mapping[str, Any]]) -> bool:
    return len({(a["meaning"], a["grade"]) for a in answers}) > 1


def verdict(answers: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What two passes say, or three where the first two differ.

    A majority decides. Three different grades are "usable", the one in the middle, and three
    different meanings are none. A clip that shows none of the meanings counts as bad.
    """
    meanings = Counter(a["meaning"] for a in answers).most_common()
    meaning = meanings[0][0] if meanings[0][1] * 2 > len(answers) else NONE
    grade = sorted((a["grade"] for a in answers), key=GRADES.index)[len(answers) // 2]
    flags = Counter(flag for a in answers for flag in set(a["flags"]))
    return {
        "meaning": meaning,
        "grade": grade,
        "counts_as": "bad" if meaning == NONE else grade,
        "flags": [flag for flag in FLAGS if flags[flag] * 2 >= len(answers)],
        "sure": all(a["sure"] for a in answers) and not differ(answers),
    }


def prompt_version(config: Mapping[str, Any], prompt: str) -> str:
    return digest(prompt, config["judge"]["model"], config["judge"]["effort"])[:8]


def answers_of(rows: Iterable[Mapping[str, Any]], version: str) -> dict[str, list[dict[str, Any]]]:
    """The judge's answers for each clip, by pass, for one version of the prompt."""
    found: dict[str, list[dict[str, Any]]] = {}
    for row in sorted(rows, key=lambda row: row["pass"]):
        if row["prompt"] == version:
            found.setdefault(row["id"], []).append(dict(row))
    return found


def batches(
    clips: Sequence[Mapping[str, Any]], size: int, seed: int, number: int
) -> list[list[Mapping[str, Any]]]:
    """The clips of each word in another order in every pass, in calls of about the same size."""
    made = []
    for word in sorted({row["word"] for row in clips}):
        mine = shuffled([row for row in clips if row["word"] == word], seed, "judge", word, number)
        calls = -(-len(mine) // size)
        made += [mine[place::calls] for place in range(calls)]
    return made


def stage_judge(config: dict[str, Any], only: Sequence[str]) -> None:
    from providers import ask_claude, json_lines

    judge, prompt = config["judge"], HERE / "judge-prompt.md"
    version = prompt_version(config, prompt.read_text(encoding="utf-8"))
    words = {row["word"]: row for row in read(WORDS)["words"]}
    clips = [row for row in read_lines(CANDIDATES) if not only or row["word"] in only]
    lock = threading.Lock()

    def one(task: tuple[int, list[Mapping[str, Any]]]) -> None:
        number, batch = task
        entry = words[batch[0]["word"]]
        asked = {
            "word": entry["headword"],
            "language": config["language"],
            "meanings": entry["meanings"],
            "clips": [seen_by_judge(row) for row in batch],
        }
        try:
            reply = ask_claude(
                prompt,
                json.dumps(asked, ensure_ascii=False, indent=1),
                model=judge["model"],
                effort=judge["effort"],
            )
        except Exception as error:  # noqa: BLE001 - said, and asked again by the next run
            print("a call failed:", str(error)[:200], flush=True)
            return
        found = {row.get("id"): row for row in json_lines(reply.get("result") or "")}
        rows = [
            {
                "id": row["id"],
                "source": "judge",
                "model": judge["model"],
                "prompt": version,
                "pass": number,
                **{name: answer[name] for name in ("meaning", "sure", "grade", "flags")},
            }
            for row in batch
            if (answer := found.get(row["id"])) and usable(answer, len(entry["meanings"]))
        ]
        kept = {name: reply.get(name) for name in ("result", "usage", "modelUsage")}
        with lock:
            with REPLIES.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"prompt": version, "pass": number, **kept}) + "\n")
            with JUDGEMENTS.open("a", encoding="utf-8") as out:
                out.writelines(json.dumps(row) + "\n" for row in rows)

    def ask(number: int, wanted: Sequence[Mapping[str, Any]]) -> list[Any]:
        return [
            (number, batch)
            for batch in batches(wanted, judge["clips_per_call"], config["seed"], number)
        ]

    def missing(number: int) -> list[Mapping[str, Any]]:
        known = answers_of(read_lines(JUDGEMENTS), version)
        has = {name for name, rows in known.items() if any(r["pass"] == number for r in rows)}
        if number < 2:
            return [row for row in clips if row["id"] not in has]
        split = {name for name, rows in known.items() if len(rows) == 2 and differ(rows)}
        return [row for row in clips if row["id"] in split - has]

    with ThreadPoolExecutor(judge["workers"]) as pool:
        list(pool.map(one, ask(0, missing(0)) + ask(1, missing(1))))
        if not missing(0) and not missing(1):
            list(pool.map(one, ask(2, missing(2))))
    left = [len(missing(number)) for number in range(3)]
    known = answers_of(read_lines(JUDGEMENTS), version)
    mine = [known[row["id"]] for row in clips if row["id"] in known]
    print(f"prompt {version}: {len(mine)} of {len(clips)} clips; still to ask by pass: {left}")
    print(f"{sum(len(rows) > 2 for rows in mine)} clips needed a third pass")


# ---------- the report -------------------------------------------------------------------------


def owner_answers(labels: Mapping[str, Any], key: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The owner's answers by clip, in the order given. A video that did not play is no answer.

    `place` counts from 1 by the time of the last answer to each clip.
    """
    found: dict[str, dict[str, Any]] = {}
    for screen, event in sorted(labels.items(), key=lambda item: item[1].get("cts") or ""):
        value = event.get("value") or {}
        if event.get("status") != "done" or value.get("broken") or screen not in key:
            continue
        found[key[screen]["clip"]] = {
            "draw": key[screen]["draw"],
            "place": len(found) + 1,
            "meaning": value["meaning"],
            "grade": value["grade"],
            "counts_as": "bad" if value["meaning"] == NONE else value["grade"],
            "flags": value.get("flags", []),
            "note": value.get("note"),
        }
    return found


def agreement(pairs: Sequence[tuple[bool, bool]], *, seed: int = 26, draws: int = 5000) -> Any:
    """How often two judges say the same, and Cohen's kappa with a 95% bootstrap interval."""
    if not pairs:
        return {"clips": 0}
    rng = random.Random(seed)
    spread = sorted(kappa(rng.choices(pairs, k=len(pairs))) for _ in range(draws))
    return {
        "clips": len(pairs),
        "same": sum(a == b for a, b in pairs) / len(pairs),
        "kappa": kappa(pairs),
        "low": spread[int(0.025 * draws)],
        "high": spread[int(0.975 * draws) - 1],
    }


def compared(
    one: Mapping[str, Mapping[str, Any]], other: Mapping[str, Mapping[str, Any]], names: Any
) -> dict[str, Any]:
    both = [(one[name], other[name]) for name in names if name in one and name in other]
    told = [(a["meaning"], b["meaning"]) for a, b in both if a["meaning"] != "cannot"]
    return {
        "good_or_usable": agreement(
            [(a["counts_as"] != "bad", b["counts_as"] != "bad") for a, b in both]
        ),
        "good": agreement([(a["counts_as"] == "good", b["counts_as"] == "good") for a, b in both]),
        "same_meaning": {"clips": len(told), "same": sum(a == b for a, b in told)},
        "grades": dict(Counter(f"{a['counts_as']} / {b['counts_as']}" for a, b in both)),
    }


def share_of_all(rows: Sequence[Mapping[str, Any]], is_good: Any, passages: int) -> float:
    """The share of good clips among all passages of a word.

    Every one of the first results was judged, but of the rest only some, so those stand for all.
    """
    first = [row for row in rows if row["draw"] == "first"]
    rest = [row for row in rows if row["draw"] == "others"]
    good = float(sum(map(is_good, first)))
    if rest:
        good += sum(map(is_good, rest)) / len(rest) * (passages - len(first))
    return good / passages


def corpus_size(
    words: Sequence[Mapping[str, Any]],
    clips: Mapping[str, Sequence[Mapping[str, Any]]],
    judged: Mapping[str, Mapping[str, Any]],
    videos: int,
    target: int,
) -> list[dict[str, Any]]:
    """For every meaning, how many passages one good clip takes 19 times out of 20, and how many
    a corpus of the target size gives."""
    rows = []
    for word in words:
        for meaning in word["meanings"]:

            def is_good(row: Mapping[str, Any], number: int = meaning["number"]) -> bool:
                found = judged[row["id"]]
                return found["counts_as"] == "good" and found["meaning"] == number

            share = share_of_all(clips[word["word"]], is_good, word["passages"])
            rows.append(
                {
                    "word": word["word"],
                    "band": word["band"],
                    "meaning": meaning["number"],
                    "passages": word["passages"],
                    "share": round(share, 4),
                    "needed": round(3 / share) if share else None,
                    "at_target": round(word["passages"] * target / videos),
                }
            )
    return rows


def places(
    words: Sequence[Mapping[str, Any]],
    clips: Mapping[str, Sequence[Mapping[str, Any]]],
    judged: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Where the good clips are, and how many meanings have one."""
    groups = {"1-5": (1, 5), "6-10": (6, 10), "11-20": (11, 20)}
    grades: dict[str, Counter[str]] = {name: Counter() for name in (*groups, "others")}
    by_word, meanings = {}, []
    for word in words:
        mine = clips[word["word"]]
        for row in mine:
            place = "others"
            if row["draw"] == "first":
                place = next(n for n, (low, high) in groups.items() if low <= row["rank"] <= high)
            grades[place][judged[row["id"]]["counts_as"]] += 1
        first = [judged[row["id"]] for row in mine if row["draw"] == "first"]
        by_word[word["word"]] = dict(Counter(found["counts_as"] for found in first))
        for meaning in word["meanings"]:
            number = meaning["number"]
            top = {f["counts_as"] for f in first if f["meaning"] == number}
            every = {
                f["counts_as"] for f in (judged[r["id"]] for r in mine) if f["meaning"] == number
            }
            meanings.append(
                {
                    "word": word["word"],
                    "band": word["band"],
                    "meaning": number,
                    "best_in_first_20": max(top, key=GRADES.index, default=None),
                    "best_of_all": max(every, key=GRADES.index, default=None),
                }
            )
    return {
        "words": len(words),
        "meanings": len(meanings),
        "with_a_good_clip_in_first_20": sum(m["best_in_first_20"] == "good" for m in meanings),
        "with_a_good_clip_of_all": sum(m["best_of_all"] == "good" for m in meanings),
        "grades_by_rank": {name: dict(found) for name, found in grades.items()},
        "first_20_by_word": by_word,
        "by_meaning": meanings,
    }


def stage_report(config: dict[str, Any], labels: Path | None) -> None:
    if labels is not None:
        key = read(OUTPUT / "labelling/key.json")
        save(OWNER, owner_answers(read(labels), key))
    owner, made = read(OWNER), read(WORDS)
    version = prompt_version(config, (HERE / "judge-prompt.md").read_text(encoding="utf-8"))
    known = answers_of(read_lines(JUDGEMENTS), version)
    rows = read_lines(CANDIDATES)
    judged = {row["id"]: verdict(known[row["id"]]) for row in rows}
    drawn = {row["id"]: row for row in rows if row["draw"] in ("first", "others")}
    clips = {
        w["word"]: [r for r in drawn.values() if r["word"] == w["word"]] for w in made["words"]
    }
    work = [word for word in made["words"] if word["split"] == "work"]
    parts = {name: [n for n, a in owner.items() if a["draw"] == name] for name in OWNER_DRAWS}
    drawn_at_random = sorted(
        parts["random-a"] + parts["random-b"], key=lambda name: owner[name]["place"]
    )
    middle = len(drawn_at_random) // 2
    unheard = [n for n, a in owner.items() if {"hard_to_hear", "misheard"} & set(a["flags"])]
    passes = [{n: {**a[p], "counts_as": a[p]["grade"]} for n, a in known.items()} for p in (0, 1)]
    meanings = corpus_size(
        made["words"], clips, judged, made["index"]["videos"], config["corpus"]["target_videos"]
    )
    result = {
        "prompt": version,
        "limit": config["trust"]["kappa"],
        "owner_and_judge": {
            "random": compared(owner, judged, drawn_at_random),
            **{name: compared(owner, judged, names) for name, names in parts.items()},
        },
        # Not planned: the owner said afterwards that the first answers were less certain.
        "random_by_time": {
            "first_half": compared(owner, judged, drawn_at_random[:middle]),
            "second_half": compared(owner, judged, drawn_at_random[middle:]),
        },
        "judge_with_itself": compared(passes[0], passes[1], drawn),
        "judge_flags_on_the_owners_clips": {
            "hard_to_hear_or_misheard": flags_of(judged, unheard),
            "others": flags_of(judged, [name for name in owner if name not in unheard]),
        },
        "working_words": places(work, clips, judged),
        "corpus_size": {
            "good_share_of_all_passages": sum(
                share_of_all(
                    clips[w["word"]],
                    lambda r: judged[r["id"]]["counts_as"] == "good",
                    w["passages"],
                )
                for w in made["words"]
            )
            / len(made["words"]),
            "meanings": len(meanings),
            "enough_now": sum(bool(m["needed"]) and m["passages"] >= m["needed"] for m in meanings),
            "enough_at_target": sum(
                bool(m["needed"]) and m["at_target"] >= m["needed"] for m in meanings
            ),
            "no_good_clip_found": sum(m["needed"] is None for m in meanings),
            "by_meaning": meanings,
        },
    }
    save(HERE / "results.json", result)
    split = {word["word"]: word["split"] for word in made["words"]}
    save_lines(
        LABELS,
        (
            {
                "id": row["id"],
                "word": row["word"],
                "split": split[row["word"]],
                "draw": row["draw"],
                "rank": row["rank"],
                "judge": judged[row["id"]],
                "owner": owner.get(row["id"]),
            }
            for row in rows
        ),
    )
    shown = {name: part for name, part in result.items() if name != "working_words"}
    print(json.dumps(shown["owner_and_judge"], indent=1))


def flags_of(judged: Mapping[str, Mapping[str, Any]], names: Sequence[str]) -> dict[str, Any]:
    return {
        "clips": len(names),
        "counts_as": dict(Counter(judged[name]["counts_as"] for name in names)),
        "flags": dict(Counter(flag for name in names for flag in judged[name]["flags"])),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=("words", "candidates", "add", "judge", "report"))
    parser.add_argument("file", nargs="?", type=Path, help="add: the candidates, one per line")
    parser.add_argument("--vocabulary", type=Path, help="words: the starter's folder of articles")
    parser.add_argument("--unwanted", type=Path, help="candidates, add: the private word list")
    parser.add_argument("--only", nargs="*", default=[], help="judge: only these words")
    parser.add_argument("--labels", type=Path, help="report: the answers pulled from Goldset")
    args = parser.parse_args(argv)
    config = load_config()
    if args.stage == "words":
        if args.vocabulary is None:
            parser.error("words needs --vocabulary")
        stage_words(config, args.vocabulary)
    elif args.stage == "judge":
        stage_judge(config, args.only)
    elif args.stage == "report":
        stage_report(config, args.labels)
    elif args.unwanted is None:
        parser.error(f"{args.stage} needs --unwanted")
    elif args.stage == "candidates":
        stage_candidates(config, screen(args.unwanted))
    elif args.file is None:
        parser.error("add needs a file")
    else:
        stage_add(args.file, screen(args.unwanted))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
