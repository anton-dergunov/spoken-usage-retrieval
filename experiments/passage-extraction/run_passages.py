#!/usr/bin/env python3
"""The pilot of Plan 25: do models cut captions into better passages than the rules?

    uv run --no-sync python experiments/passage-extraction/run_passages.py <stage>

Stages, in order: scores, tune, trial, sample, cut, judge, report, publish. Each saves what it did under
`data/experiments/passage-extraction/` and continues after an interruption. `listening_task.py` gets
the audio and builds the labelling task between `judge` and `report`. `publish` copies what is worth
committing beside this file.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import threading
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import passages as P  # noqa: E402

from speech_retrieval.blocking import is_blocked_channel  # noqa: E402
from speech_retrieval.captions import (  # noqa: E402
    JOINED_WORDS,
    automatic_units,
    manual_units,
    segment_payload,
    split_by_rules,
)
from speech_retrieval.models import Segment, TimedUnit  # noqa: E402

OUTPUT = ROOT / "data/experiments/passage-extraction"
CAPTIONS = (
    ROOT / "data/raw/corpora",
    ROOT / "data/experiments/passage-fixes/server/corpora",
    OUTPUT / "captions/raw/corpora",
)
LIMITS = (0.9, 15.0, 32)
LETTERS = "ABCDEFGH"
#: Clips whose surrounding text is left out of the published file, because of what it talks about.
WITHHELD = {"10522e002fabc5"}


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v1.json").read_text(encoding="utf-8"))


def save(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(path)


def read(path: Path) -> Any:
    if not path.exists():
        raise SystemExit(f"{path.name} is missing: run the earlier stages first")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------- the tracks -------------------------------------------------------------------------


@dataclass(frozen=True)
class Track:
    language: str
    video_id: str
    video_key: str
    channel: str
    kind: str
    duration: float
    metadata: str

    @cache  # noqa: B019 - a run reads a few hundred small files once
    def payload(self) -> dict[str, Any]:
        path = Path(self.metadata).with_name("subtitles.raw.json3")
        return json.loads(path.read_text(encoding="utf-8"))

    @cache  # noqa: B019
    def units(self) -> list[TimedUnit]:
        read_units = manual_units if self.kind == "manual" else automatic_units
        return read_units(self.payload())

    def segments(
        self,
        split: P.Split,
        join_below: int = 0,
        joined_words: int = JOINED_WORDS,
        join_torn: bool = True,
    ) -> list[Segment]:
        return segment_payload(
            self.payload(),
            video_id=self.video_id,
            source_language=self.language,
            caption_kind=self.kind,
            video_duration=self.duration,
            split=split,
            join_below=join_below,
            joined_words=joined_words,
            join_torn=join_torn,
        )


def tracks(
    language: str, channels: Sequence[str] | None, roots: Sequence[Path] = CAPTIONS
) -> list[Track]:
    """The caption track that the product uses, of every cached video of these channels, or of all."""
    wanted = "manual" if language == "zh" else "automatic"
    found: dict[str, Track] = {}
    for root in roots:
        for path in sorted((root / language).glob("*/*/metadata.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            if (
                data["caption_kind"] != wanted
                or not data.get("is_source", True)
                or (channels is not None and data["channel_config_id"] not in channels)
                or is_blocked_channel(data.get("channel_id"))
                or (wanted == "automatic" and not data["provider_track_id"].endswith("-orig"))
            ):
                continue
            track = Track(
                language,
                data["video_id"],
                data["video_key"],
                data["channel_config_id"],
                wanted,
                float(data.get("duration") or 0),
                str(path),
            )
            if len(track.units()) >= 30:
                found.setdefault(track.video_id, track)
    return sorted(found.values(), key=lambda track: track.video_id)


def all_tracks(config: dict[str, Any]) -> dict[str, list[Track]]:
    return {language: tracks(language, names) for language, names in config["channels"].items()}


# ---------- SaT ---------------------------------------------------------------------------------


def probabilities(name: str) -> dict[str, list[float]]:
    return read(OUTPUT / "sat" / f"{name}.json")


def stage_scores(config: dict[str, Any]) -> None:
    """SaT's probability of a sentence end after every unit; for tuning also without marks.

    With `only_tuning` (another model or stride) nothing but the videos of `tune` is scored.
    """
    from providers import Sat

    only_tuning = config.get("only_tuning", False)
    model = Sat(
        config["sat_model"], stride=config.get("stride", 256), gpu="12l" in config["sat_model"]
    )
    started, seconds = time.monotonic(), 0.0
    tuning = {track.video_id for half in halves(config) for track in half}
    for language, found in all_tracks(config).items():
        for name in ("bare",) if only_tuning else ("bare", "plain"):
            path = OUTPUT / "sat" / f"{language}-{name}.json"
            known = json.loads(path.read_text()) if path.exists() else {}
            for track in sorted(found, key=lambda track: track.duration):
                if track.video_id in known or (name == "bare" and track.video_id not in tuning):
                    continue
                units = track.units()
                punctuated = P.is_punctuated(units, language, track.kind)
                if name == "bare":
                    units = P.without_marks(units)
                text, ends = P.model_text(units, lower=not punctuated or name == "bare")
                scores = model(text)
                known[track.video_id] = [round(float(scores[end]), 6) for end in ends]
                seconds += track.duration
                if len(known) % 20 == 0:
                    save(path, known)
                    print(f"{language} {name}: {len(known)} of {len(found)}", flush=True)
            save(path, known)
            print(language, name, len(known), "tracks", flush=True)
    spent = time.monotonic() - started
    print(f"{seconds / 3600:.1f} hours of captions in {spent:.0f} s")


# ---------- tuning -----------------------------------------------------------------------------


def halves(config: dict[str, Any]) -> tuple[list[Track], list[Track]]:
    """Punctuated videos of the learner channels, in a fixed order: to tune on, and to test on."""
    tuning = config["tuning"]
    pool = [
        track
        for track in tracks("es", tuning["channels"])
        if P.is_punctuated(track.units(), "es", track.kind)
    ]
    pool.sort(key=lambda track: P.digest(config["seed"], "tuning", track.video_id))
    cut = tuning["videos"]
    return pool[:cut], pool[cut : cut + tuning["test_videos"]]


@cache
def true_ends(track: Track) -> set[int]:
    """The sentence ends that the captions themselves mark."""
    return set(P.required_cuts(track.units(), track.language, track.kind, punctuation=True))


def pooled(found: Sequence[tuple[set[int], set[int]]]) -> dict[str, float]:
    """F1 over all videos together: each cut counts the same."""
    return P.f1(
        {(i, cut) for i, (cuts, _) in enumerate(found) for cut in cuts},  # type: ignore[misc]
        {(i, cut) for i, (_, true) in enumerate(found) for cut in true},  # type: ignore[misc]
    )


def score_all(videos: Sequence[Track], split_of: Any, *, bare: bool = True) -> dict[str, float]:
    found = []
    for track in videos:
        units = P.without_marks(track.units()) if bare else track.units()
        groups = split_of(track, units)(list(units), track.language, track.kind, *LIMITS)
        found.append((P.boundaries(groups), true_ends(track)))
    return pooled(found)


def _pause_score(task: tuple[Sequence[Track], Any, bool]) -> float:
    """F1 of the rules with this percentile of the pauses; "rules" is the product's 0.9 s."""
    videos, percentile, bare = task
    split = split_by_rules if percentile == "rules" else P.pause_split(percentile)
    return score_all(videos, lambda track, units: split, bare=bare)["f1"]


def stage_tune(config: dict[str, Any]) -> None:
    from sklearn.linear_model import LogisticRegression

    tune, test = halves(config)
    bare = probabilities("es-bare")

    percentiles = (80, 85, 88, 90, 92, 94, 95, 96, 97, 98, 99)
    choices: list[Any] = [*percentiles, None, "rules"]
    with ProcessPoolExecutor(6) as pool:
        scored = list(
            pool.map(
                _pause_score, [(tune, p, stripped) for stripped in (True, False) for p in choices]
            )
        )
    by_percentile = dict(zip(percentiles, scored, strict=False))
    percentile = max(by_percentile, key=lambda p: by_percentile[p])
    with_marks = dict(zip(choices, scored[len(choices) :], strict=True))
    rules_with_marks = with_marks.pop("rules")
    marked = max(with_marks, key=lambda p: with_marks[p])
    thresholds = (0.02, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6)
    by_threshold = {
        t: score_all(
            tune,
            lambda track, u, t=t: P.score_split(
                P.sat_scores(bare[track.video_id], t), punctuation=False
            ),
        )["f1"]
        for t in thresholds
    }
    threshold = max(by_threshold, key=lambda t: by_threshold[t])

    rows, answers = [], []
    for track in tune:
        true = true_ends(track)
        strengths = P.pause_strength(track.units(), track.kind)
        for index, (value, strength) in enumerate(
            zip(bare[track.video_id], strengths, strict=True)
        ):
            rows.append([P.logit(value), strength])
            answers.append(index in true)
    fitted = LogisticRegression(alpha=1e-6).fit(rows, answers)
    sat, pause = (float(value) for value in fitted.coef_[0])
    base = float(fitted.intercept_[0])

    def fused(offset: float) -> Any:
        return lambda track, units: P.score_split(
            P.fused_scores(
                bare[track.video_id],
                P.pause_strength(units, track.kind),
                offset,
                sat,
                pause,
            ),
            punctuation=False,
        )

    by_offset = {
        shift: score_all(tune, fused(base + shift))["f1"] for shift in (-1, -0.5, 0, 0.5, 1, 1.5)
    }
    offset = base + max(by_offset, key=lambda shift: by_offset[shift])

    settings = P.Settings(percentile, marked, threshold, offset, sat, pause)
    splits = {
        P.RULES: lambda track, units: split_by_rules,
        P.PAUSE: lambda track, units: P.pause_split(percentile),
        P.SAT: lambda track, units: P.score_split(
            P.sat_scores(bare[track.video_id], threshold), punctuation=False
        ),
        P.SAT_PAUSE: fused(offset),
    }
    result = {
        "settings": asdict(settings),
        "tuning_f1": {
            "pause_percentile": by_percentile,
            "pause_percentile_with_marks": {str(k): v for k, v in with_marks.items()},
            "rules_with_marks": rules_with_marks,
            "sat_threshold": by_threshold,
            "offset": by_offset,
        },
        "test": {name: score_all(test, split) for name, split in splits.items()},
        "videos": {"tune": [t.video_id for t in tune], "test": [t.video_id for t in test]},
    }
    save(OUTPUT / "tuning.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "videos"}, indent=1))


def settings_for(language: str) -> P.Settings:
    """What was tuned on Spanish. No Chinese track has punctuation to tune on, so there SaT keeps
    its published threshold and only the weight of a pause comes from Spanish."""
    found = P.Settings(**read(OUTPUT / "tuning.json")["settings"])
    if language == "es":
        return found
    usual = 0.25
    return replace(found, sat_threshold=usual, offset=-found.sat * P.logit(usual))


# ---------- the ceiling -------------------------------------------------------------------------


def ask_ceiling(
    vertex: Any, model: str, flex: bool, units: Sequence[TimedUnit], low: int, high: int, what: str
) -> dict[str, Any]:
    """The cuts for units `low` to `high`. An unusable answer is asked for once more."""
    system = (HERE / "ceiling-prompt.md").read_text(encoding="utf-8")
    record: dict[str, Any] = {"low": low, "high": high, "asked": model, "replies": []}
    for _ in range(2):
        reply = vertex.ask(
            model=model, flex=flex, system=system, user=P.numbered(units, low, high), what=what
        )
        record["replies"].append(reply)
        if "error" in reply:
            break
        try:
            cuts = P.valid_cuts(json.loads(reply["text"]), high - low + 1)
        except json.JSONDecodeError:
            cuts = None
        if cuts is not None:
            record["cuts"] = cuts
            break
    return record


def ask_many(
    config: dict[str, Any],
    path: Path,
    tasks: Sequence[tuple[str, str, Sequence[TimedUnit], int, int]],
) -> dict[str, Any]:
    """Ask (key, model, units, low, high) that have no answer yet, a few at a time."""
    from providers import Budget, Vertex

    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = [task for task in tasks if "cuts" not in known.get(task[0], {})]
    budget = Budget(OUTPUT / "spend.jsonl", config["budget_usd"]["cap"])
    guess = {"gemini-4-argon": 0.09, "gemini-3.1-pro-preview": 0.026}
    more = sum(guess[model] for _, model, *_ in todo)
    print(f"${budget.spent:.2f} spent; {len(todo)} calls, about ${more:.2f} more", flush=True)
    if budget.spent + more > config["budget_usd"]["approved"]:
        print(f"This may pass the approved ${config['budget_usd']['approved']}.", flush=True)
    if not todo:
        return known
    vertex = Vertex(budget)
    lock = threading.Lock()
    failed: Counter[str] = Counter()

    def one(task: tuple[str, str, Sequence[TimedUnit], int, int]) -> None:
        key, model, units, low, high = task
        if failed[model] >= 4:
            return  # refused again and again: leave it
        flex = config["ceiling"]["models"][model]["flex"]
        record = ask_ceiling(vertex, model, flex, units, low, high, f"{path.stem}/{key}")
        with lock:
            if "cuts" not in record:
                failed[model] += 1
            known[key] = record
            save(path, known)

    with ThreadPoolExecutor(config["ceiling"]["workers"]) as pool:
        list(pool.map(one, todo))
    print(f"${budget.spent:.2f} spent; without an answer: {dict(failed)}")
    return known


def stage_trial(config: dict[str, Any]) -> None:
    """Both Gemini models, and the local methods, on the same stretches with known sentence ends."""
    ceiling, tuning = config["ceiling"], config["tuning"]
    _, test = halves(config)
    windows = []
    for number in range(tuning["windows"]):
        track = test[number % len(test)]
        units = P.without_marks(track.units())
        rng = random.Random(P.digest(config["seed"], "window", number, track.video_id))
        usable = [
            i
            for i, unit in enumerate(units)
            if unit.start > units[0].start + 70 and unit.end < units[-1].end - 70
        ]
        middle = rng.choice(usable or [len(units) // 2])
        windows.append((track, units, *P.window(units, middle, middle, tuning["window_seconds"])))
    tasks = [
        (f"{model}/{number}", model, units, low, high)
        for number, (_, units, low, high) in enumerate(windows)
        for model in ceiling["models"]
    ]
    answers = ask_many(config, OUTPUT / "trial.json", tasks)

    settings = settings_for("es")
    bare = probabilities("es-bare")
    found: dict[str, dict[int, tuple[set[int], set[int]]]] = {}
    for number, (track, units, low, high) in enumerate(windows):
        # The edges stand in the middle of a sentence, which only the local methods can see.
        inner = {
            i
            for i in range(low, high)
            if units[i].start > units[low].start + 8 and units[i].end < units[high].end - 8
        }
        true = true_ends(track) & inner
        splits = P.local_splits(units, bare[track.video_id], "es", track.kind, settings)
        for name, split in splits.items():
            cuts = P.boundaries(split(list(units), "es", track.kind, *LIMITS)) & inner
            found.setdefault(name, {})[number] = (cuts, true)
        for model in ceiling["models"]:
            record = answers.get(f"{model}/{number}", {})
            if "cuts" in record:
                scores = P.ceiling_scores(len(units), low, high, record["cuts"], set())
                groups = P.cut_by_scores(units, scores, {}, *LIMITS[1:])
                found.setdefault(model, {})[number] = (P.boundaries(groups) & inner, true)
    shared = set.intersection(*(set(found.get(model, {})) for model in ceiling["models"]))
    result: dict[str, Any] = {"windows": len(windows), "answered_by_both": len(shared)}
    result["f1"] = {
        name: {"windows": len(rows), **pooled(list(rows.values()))} for name, rows in found.items()
    }
    both = {
        model: pooled([found[model][number] for number in sorted(shared)])["f1"] if shared else 0.0
        for model in ceiling["models"]
    }
    result["f1_on_shared"] = both
    lead = both[ceiling["challenger"]] - both[ceiling["default"]]
    enough = len(shared) >= 0.9 * len(windows)
    chosen = (
        ceiling["challenger"]
        if enough and lead >= ceiling["challenger_must_lead_by"]
        else ceiling["default"]
    )
    result["chosen"] = chosen
    save(OUTPUT / "trial-result.json", result)
    print(json.dumps(result, indent=1))


# ---------- the sample -------------------------------------------------------------------------


def local_segments(track: Track, scores: Sequence[float], settings: P.Settings):
    splits = P.local_splits(track.units(), scores, track.language, track.kind, settings)
    return {name: track.segments(split) for name, split in splits.items()}


def _occurrences(task: tuple[Track, list[float], P.Settings, dict[str, str], str, int, int]):
    """Up to two occurrences of a video, with what the local methods make of them."""
    track, scores, settings, bands, group, turn, count = task
    units = track.units()
    segments = local_segments(track, scores, settings)
    rows = []
    for copy in range(count):
        for attempt in range(4):
            band = P.BANDS[(turn + copy + attempt) % 4]
            seed = P.digest(25, "match", track.video_id, copy, band)
            match = P.draw_match(units, bands, band, track.language, seed)
            if match:
                break
        else:
            continue
        found = {name: P.passage_for(made, units, match) for name, made in segments.items()}
        rows.append(
            {
                "id": P.digest(track.video_id, match.first, match.last, match.char_start)[:14],
                "group": group,
                "language": track.language,
                "video_id": track.video_id,
                "channel": track.channel,
                "copy": copy,
                "match": asdict(match),
                "cards": P.cards(found),
                "cut_through": [name for name, passage in found.items() if passage is None],
            }
        )
    changed = {
        name: len(
            {(s.start, s.text) for s in segments[P.RULES]} - {(s.start, s.text) for s in made}
        )
        for name, made in segments.items()
    }
    lengths = {
        name: [
            len(made),
            sum(s.boundary_reason == "forced" for s in made),
            sum(s.end - s.start > 10 for s in made),
            round(sum(s.end - s.start for s in made), 1),
        ]
        for name, made in segments.items()
    }
    return track.video_id, group, rows, changed, lengths


def differs(row: dict[str, Any]) -> bool:
    return len(row["cards"]) > 1 or bool(row["cut_through"])


def stage_sample(config: dict[str, Any]) -> None:
    """Draw every occurrence before Gemini or the judge has said anything."""
    path = OUTPUT / "sample.json"
    if path.exists():
        raise SystemExit("sample.json is frozen; it is never drawn again")
    wanted, tuning = config["sample"], read(OUTPUT / "tuning.json")
    used = {*tuning["videos"]["tune"], *tuning["videos"]["test"]}
    tasks = []
    for language, found in all_tracks(config).items():
        counts: Counter[str] = Counter(
            word for t in found for unit in t.units() for word, _, _ in P.words_of(unit, language)
        )
        bands = P.frequency_bands(counts, language)
        scores = probabilities(f"{language}-plain")
        order = sorted(found, key=lambda t: P.digest(config["seed"], "sample", t.video_id))
        turn: Counter[str] = Counter()
        for track in order:
            if track.video_id in used:
                continue
            group = (
                "chinese"
                if language == "zh"
                else "punctuated"
                if P.is_punctuated(track.units(), language, track.kind)
                else "unpunctuated"
            )
            tasks.append(
                (
                    track,
                    scores[track.video_id],
                    settings_for(language),
                    bands,
                    group,
                    turn[group],
                    wanted["clips_per_video"],
                )
            )
            turn[group] += 1
    with ProcessPoolExecutor(6) as pool:
        made = list(pool.map(_occurrences, tasks, chunksize=2))
    sample: dict[str, Any] = {"clips": [], "reserve": [], "counts": {}}
    for group in ("unpunctuated", "punctuated", "chinese"):
        mine = [row for row in made if row[1] == group]
        # Every video once before any video twice.
        rows = sorted((row for m in mine for row in m[2]), key=lambda row: row["copy"])
        kept = [row for row in rows if group != "punctuated" or differs(row)]
        sample["clips"] += kept[: wanted[group]]
        sample["reserve"] += kept[wanted[group] :]
        lengths = {name: [sum(m[4][name][i] for m in mine) for i in range(4)] for name in P.LOCAL}
        sample["counts"][group] = {
            "videos": len(mine),
            "drawn": len(rows),
            "drawn_where_local_methods_differ": sum(map(differs, rows)),
            "passages_of_rules": lengths[P.RULES][0],
            "of_these_changed_by": {n: sum(m[3][n] for m in mine) for n in P.LOCAL[1:]},
            "passages": {
                name: {
                    "count": count,
                    "forced": forced / count,
                    "over_10_s": long / count,
                    "mean_seconds": seconds / count,
                }
                for name, (count, forced, long, seconds) in lengths.items()
            },
        }
        print(group, json.dumps(sample["counts"][group], indent=1), flush=True)
    save(path, sample)


# ---------- the cards --------------------------------------------------------------------------


def around(units: Sequence[TimedUnit], low: int, high: int) -> str:
    """What is said from unit `low` to `high`, with the silences."""
    parts = []
    for index in range(low, high + 1):
        parts.append(units[index].text)
        if index < high:
            silence = units[index + 1].start - units[index].end
            if silence >= 0.5:
                parts.append(f"({silence:.1f} s)")
            elif units[index].text and P.has_unspaced_script(units[index].text):
                parts.append("/")
    return " ".join(parts)


def stage_cut(config: dict[str, Any]) -> None:
    """Add Gemini's passage to every sampled occurrence, and make the planted controls."""
    sample = read(OUTPUT / "sample.json")
    model = read(OUTPUT / "trial-result.json")["chosen"]
    by_id = {t.video_id: t for found in all_tracks(config).values() for t in found}
    seconds = config["ceiling"]["window_seconds"]
    tasks = []
    for row in sample["clips"]:
        units = by_id[row["video_id"]].units()
        match = row["match"]
        low, high = P.window(units, match["first"], match["last"], seconds)
        tasks.append((row["id"], model, units, low, high))
    answers = ask_many(config, OUTPUT / "ceiling.json", tasks)
    clips, missing = [], []
    for row in sample["clips"]:
        track = by_id[row["video_id"]]
        units, match = track.units(), P.Match(**row["match"])
        record = answers.get(row["id"], {})
        if "cuts" not in record:
            missing.append(row["id"])
            continue
        rules = P.boundaries(split_by_rules(list(units), row["language"], track.kind, *LIMITS))
        scores = P.ceiling_scores(len(units), record["low"], record["high"], record["cuts"], rules)
        made = track.segments(P.score_split(scores, punctuation=False))
        passage = P.passage_for(made, units, match)
        cards = [dict(card, methods=list(card["methods"])) for card in row["cards"]]
        for card in P.cards({P.CEILING: passage}):
            same = [c for c in cards if (c["text"], c["start"]) == (card["text"], card["start"])]
            if same:
                same[0]["methods"].append(P.CEILING)
            else:
                cards.append(card)
        low, high = P.window(units, match.first, match.last, 25)
        clips.append(
            {
                **row,
                "cards": cards,
                "cut_through": row["cut_through"] + ([] if passage else [P.CEILING]),
                "around": around(units, low, high),
            }
        )
    controls = spanish_controls(config) + chinese_controls(config, by_id)
    save(OUTPUT / "clips.json", {"clips": clips, "missing": missing, "controls": controls})
    print(len(clips), "clips,", len(missing), "without Gemini,", len(controls), "controls")
    for group in ("unpunctuated", "punctuated", "chinese"):
        mine = [clip for clip in clips if clip["group"] == group]
        print(group, "cards per clip", dict(sorted(Counter(len(c["cards"]) for c in mine).items())))


def control(name: str, language: str, text: str, right: Any, wrong: Any, said: str) -> dict:
    cards = [
        {"methods": [kind], "text": shown, "start": 0.0, "end": round(length, 1)}
        for kind, (shown, length) in (("right", right), ("shifted", wrong))
    ]
    return {
        "id": P.digest("control", name)[:14],
        "group": f"control-{language}",
        "language": language,
        "match": {"text": text},
        "cards": cards,
        "around": said,
    }


def spanish_controls(config: dict[str, Any]) -> list[dict[str, Any]]:
    """A real sentence without its marks, and the same three words later at both ends."""
    _, test = halves(config)
    found = []
    for track in test:
        units, ends = P.without_marks(track.units()), sorted(true_ends(track))
        fitting = [
            (before + 1, end)
            for before, end in zip(ends, ends[1:], strict=False)
            if 9 <= end - before <= 24
            and units[end].end - units[before + 1].start <= 12
            and end + 6 < len(units)
            and not any(e in ends for e in (end + 1, end + 2, end + 3))
        ]
        if not fitting:
            continue
        first, last = random.Random(P.digest("control", track.video_id)).choice(fitting)

        def shown(low: int, high: int, units: list[TimedUnit] = units) -> tuple[str, float]:
            words = " ".join(unit.text for unit in units[low : high + 1])
            return words, units[high].end - units[low].start

        low, high = P.window(units, first, last, 20)
        word = units[(first + last) // 2 + 1].text
        found.append(
            control(
                track.video_id,
                "es",
                word,
                shown(first, last),
                shown(first + 3, last + 3),
                around(units, low, high),
            )
        )
    return found[: config["sample"]["controls_per_language"]]


def chinese_controls(config: dict[str, Any], by_id: dict[str, Track]) -> list[dict[str, Any]]:
    """A passage of A3, and the same with half a line lost at the start and won at the end."""
    settings = settings_for("zh")
    scores = probabilities("zh-plain")
    taken = {row["id"] for row in read(OUTPUT / "sample.json")["clips"]}
    found = []
    for row in read(OUTPUT / "sample.json")["reserve"]:
        if row["group"] != "chinese" or row["id"] in taken:
            continue
        track = by_id[row["video_id"]]
        units = track.units()
        made = local_segments(track, scores[track.video_id], settings)[P.SAT]
        starts = {round(unit.start, 3): index for index, unit in enumerate(units)}
        fitting = [
            (starts[s.segments[0].start], starts[s.segments[-1].start])
            for s in made
            if 3 <= len(s.segments) <= 6 and s.boundary_reason == "punctuation"
        ]
        fitting = [
            (a, b)
            for a, b in fitting
            if b + 1 < len(units)
            and all(len(P.words_of(units[i], "zh")) >= 2 for i in (a, b + 1))
            and units[b + 1].start - units[b].end < 1
        ]
        if not fitting:
            continue
        first, last = random.Random(P.digest("control", row["id"])).choice(fitting)
        head = P.words_of(units[first], "zh")
        tail = P.words_of(units[last + 1], "zh")
        lines = [unit.text for unit in units[first : last + 1]]
        cut = units[first].text[head[-1][1] :]
        won = units[last + 1].text[: tail[0][2]]
        length = units[last].end - units[first].start
        low, high = P.window(units, first, last, 20)
        middle = units[(first + last) // 2]
        words = P.words_of(middle, "zh")
        found.append(
            control(
                row["id"],
                "zh",
                words[0][0] if words else middle.text,
                (" ".join(lines), length),
                (" ".join([cut, *lines[1:], won]), length),
                around(units, low, high),
            )
        )
        if len(found) == config["sample"]["controls_per_language"]:
            break
    return found


# ---------- the judge --------------------------------------------------------------------------


def judge_items(clips: Sequence[dict[str, Any]], passes: int) -> list[dict[str, Any]]:
    """What the judge sees, and beside it (`order`) which card each letter was."""
    items = []
    last: dict[str, list[int]] = {}
    for number in range(passes):
        for clip in P.shuffled(clips, "judge", number):
            order = P.shuffled(range(len(clip["cards"])), "cards", clip["id"], number)
            if order == last.get(clip["id"]):
                order.reverse()  # every pass shows another order, so position can be checked
            last[clip["id"]] = order
            shown = [clip["cards"][index] for index in order]
            seen = {
                "id": P.digest(clip["id"], number)[:10],
                "language": clip["language"],
                "searched": clip["match"]["text"],
                "around": clip["around"],
                "cards": {
                    LETTERS[i]: {"text": c["text"], "seconds": round(c["end"] - c["start"], 1)}
                    for i, c in enumerate(shown)
                },
            }
            items.append({"clip": clip["id"], "pass": number, "order": order, "seen": seen})
    return items


def usable(answer: dict[str, Any], letters: Sequence[str]) -> bool:
    good, best = answer.get("good"), answer.get("best")
    return isinstance(good, list) and set(good) <= set(letters) and best in (*letters, "equal")


def stage_judge(config: dict[str, Any]) -> None:
    """Sonnet answers for every clip twice. What it says about Spanish is not printed."""
    from providers import ask_claude, json_lines

    judge, made = config["judge"], read(OUTPUT / "clips.json")
    prompt = ROOT / judge.get("prompt", "experiments/passage-extraction/judge-prompt.md")
    items = judge_items(made["clips"] + made["controls"], judge["passes"])
    path = OUTPUT / "judged.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    # An answer counts only for the order it was given for.
    known = {
        item["seen"]["id"]: known[item["seen"]["id"]]
        for item in items
        if known.get(item["seen"]["id"], {}).get("order") == item["order"]
    }
    todo = [item for item in items if item["seen"]["id"] not in known]
    size = judge["clips_per_call"]
    lock = threading.Lock()
    models: Counter[str] = Counter()

    def one(batch: list[dict[str, Any]]) -> None:
        text = "\n".join(json.dumps(item["seen"], ensure_ascii=False) for item in batch)
        try:
            reply = ask_claude(prompt, text, model=judge["model"], effort=judge["effort"])
        except Exception as error:  # noqa: BLE001 - said, and asked again by the next run
            print("a call failed:", str(error)[:200], flush=True)
            return
        answers = {row.get("id"): row for row in json_lines(reply.get("result") or "")}
        with lock:
            used = sorted(reply.get("modelUsage") or {})
            models.update(used)
            with (OUTPUT / "judge-replies.jsonl").open("a", encoding="utf-8") as out:
                kept = {name: reply.get(name) for name in ("result", "usage", "modelUsage")}
                out.write(json.dumps(kept, ensure_ascii=False) + "\n")
            for item in batch:
                answer = answers.get(item["seen"]["id"])
                if answer and usable(answer, list(item["seen"]["cards"])):
                    known[item["seen"]["id"]] = {
                        **{k: item[k] for k in ("clip", "pass", "order")},
                        **answer,
                    }
            save(path, known)

    with ThreadPoolExecutor(judge["workers"]) as pool:
        list(pool.map(one, [todo[i : i + size] for i in range(0, len(todo), size)]))
    left = sum(item["seen"]["id"] not in known for item in items)
    print(f"{len(items)} judgements, {left} still without an answer; models: {dict(models)}")


# ---------- the results ------------------------------------------------------------------------


def owner_answers(labels: Path) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The owner's answers by clip: of the first showing, and of the repeats."""
    key = read(OUTPUT / "labelling/key.json")
    first: dict[str, dict[str, Any]] = {}
    again: dict[str, dict[str, Any]] = {}
    for name, event in read(labels).items():
        value = event.get("value") or {}
        if event.get("status") != "done" or value.get("cannot") or name not in key:
            continue
        entry = key[name]
        good = [False] * len(entry["order"])
        marks: list[list[str]] = [[] for _ in good]
        for position, index in enumerate(entry["order"]):
            good[index] = bool(value["good"][LETTERS[position]])
            marks[index] = (value.get("marks") or {}).get(LETTERS[position], [])
        best = str(value.get("best") or "")
        answer = {
            "good": good,
            "best": entry["order"][LETTERS.index(best)] if best and best in LETTERS else None,
            "marks": marks,
            "note": value.get("note"),
        }
        (again if entry["copy"] else first)[entry["clip"]] = answer
    return first, again


def judge_answers(number: int) -> dict[str, dict[str, Any]]:
    """The judge's answers by clip in one of its two passes."""
    found = {}
    for row in read(OUTPUT / "judged.json").values():
        if row["pass"] != number:
            continue
        good = [False] * len(row["order"])
        marks: list[list[str]] = [[] for _ in good]
        for position, index in enumerate(row["order"]):
            good[index] = LETTERS[position] in row["good"]
            marks[index] = (row.get("marks") or {}).get(LETTERS[position], [])
        best = row["best"]
        found[row["clip"]] = {
            "good": good,
            "best": None if best == "equal" else row["order"][LETTERS.index(best)],
            "marks": marks,
        }
    return found


def by_group(
    clips: Sequence[dict[str, Any]], answers: Sequence[dict[str, dict[str, Any]]]
) -> dict[str, Any]:
    """For each group: shares of good and of best passages, differences to the rules, faults.

    With several sets of answers (the two passes of the judge) a clip counts as their mean.
    """
    result: dict[str, Any] = {}
    for group in ("unpunctuated", "punctuated", "chinese"):
        mine = [c for c in clips if c["group"] == group and all(c["id"] in a for a in answers)]
        if not mine:
            continue
        rows: list[dict[str, float]] = []
        best: Counter[str] = Counter()
        faults: dict[str, Counter[str]] = {name: Counter() for name in P.METHODS}
        for clip in mine:
            each = [P.good_by_method(clip, answer[clip["id"]]["good"]) for answer in answers]
            rows.append({m: sum(one[m] for one in each) / len(each) for m in P.METHODS})
            for answer in answers:
                chosen = answer[clip["id"]]["best"]
                if chosen is not None:
                    best.update(clip["cards"][chosen]["methods"])
                for card, marks in zip(clip["cards"], answer[clip["id"]]["marks"], strict=True):
                    for method in card["methods"]:
                        faults[method].update(marks)
        result[group] = {
            "clips": len(mine),
            "good": {m: sum(row[m] for row in rows) / len(rows) for m in P.METHODS},
            "against_rules": {m: P.paired_difference(rows, m, P.RULES) for m in P.METHODS[1:]},
            "sat_pause_against_pause": P.paired_difference(rows, P.SAT_PAUSE, P.PAUSE),
            "best": {m: best[m] / (len(mine) * len(answers)) for m in P.METHODS},
            "faults": {m: dict(faults[m]) for m in P.METHODS},
            "cut_through_the_match": {
                m: sum(m in clip["cut_through"] for clip in mine) for m in P.METHODS
            },
        }
    return result


def agreement(
    one: dict[str, dict[str, Any]], other: dict[str, dict[str, Any]]
) -> dict[str, float | int]:
    pairs = [
        pair
        for clip in sorted(set(one) & set(other))
        for pair in zip(one[clip]["good"], other[clip]["good"], strict=True)
    ]
    same = sum(a == b for a, b in pairs) / len(pairs) if pairs else 0.0
    return {"cards": len(pairs), "same": same, "kappa": P.kappa(pairs)}


def stage_report(config: dict[str, Any], labels: Path) -> None:
    made, rule = read(OUTPUT / "clips.json"), config["decision"]
    clips = made["clips"]
    owner, repeats = owner_answers(labels)
    passes = [judge_answers(number) for number in range(config["judge"]["passes"])]
    rejected: dict[str, int] = {}
    for item in made["controls"]:
        bad = [card["methods"] for card in item["cards"]].index(["shifted"])
        kept = any(item["id"] not in a or a[item["id"]]["good"][bad] for a in passes)
        rejected[item["language"]] = rejected.get(item["language"], 0) + (not kept)
    from_owner, from_judge = by_group(clips, [owner]), by_group(clips, passes)
    with_owner = agreement(owner, passes[0])
    trusted = with_owner["kappa"] >= rule["kappa"] and all(
        count >= rule["controls_rejected"] for count in rejected.values()
    )
    shares = {group: found["good"] for group, found in from_owner.items()}
    if trusted:
        shares["chinese"] = from_judge["chinese"]["good"]
    decisions = P.decide(shares, gap=rule["gap"])
    result = {
        "owner": from_owner,
        "owner_repeats": agreement(owner, repeats),
        "owner_by_words": P.good_by_length(
            (card["text"], good)
            for clip in clips
            if clip["id"] in owner
            for card, good in zip(clip["cards"], owner[clip["id"]]["good"], strict=True)
        ),
        "judge": from_judge,
        "judge_on_the_owners_clips": by_group([c for c in clips if c["id"] in owner], passes),
        "judge_with_owner": with_owner,
        "judge_with_itself": agreement(*passes),
        "planted_bad_cuts_rejected": rejected,
        "chinese_result_counts": trusted,
        "decisions": decisions,
        "decision": P.overall(decisions),
    }
    save(OUTPUT / "results.json", result)
    print(json.dumps(result, indent=1))


def stage_publish(labels: Path) -> None:
    """The results beside this file: numbers, settings, and every clip with all its answers."""
    owner, repeats = owner_answers(labels)
    passes = [judge_answers(number) for number in range(load_config()["judge"]["passes"])]
    made = read(OUTPUT / "clips.json")
    rows = []
    for clip in made["clips"] + made["controls"]:
        cards = [
            {key: card.get(key) for key in ("methods", "text", "match", "start", "end")}
            for card in clip["cards"]
        ]
        row = {key: clip.get(key) for key in ("id", "group", "language", "video_id", "around")}
        if clip["id"] in WITHHELD:
            row["around"] = None
        row |= {"searched": clip["match"]["text"], "cards": cards}
        row |= {"cut_through": clip.get("cut_through", []), "owner": owner.get(clip["id"])}
        row |= {"owner_repeat": repeats.get(clip["id"])}
        row |= {"judge": [answers.get(clip["id"]) for answers in passes]}
        rows.append(json.dumps(row, ensure_ascii=False))
    (HERE / "clips.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    for name in ("results.json", "tuning.json", "trial-result.json"):
        save(HERE / name, read(OUTPUT / name))
    print(f"{len(rows)} clips, {len(owner)} judged by the owner")


STAGES = {
    "scores": stage_scores,
    "tune": stage_tune,
    "trial": stage_trial,
    "sample": stage_sample,
    "cut": stage_cut,
    "judge": stage_judge,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=(*STAGES, "report", "publish"))
    parser.add_argument(
        "--labels", type=Path, help="report, publish: the pulled passage-cuts.latest.json"
    )
    parser.add_argument("--model", help="scores, tune: another SaT model; needs --output")
    parser.add_argument("--stride", type=int, default=256, help="scores: tokens between blocks")
    parser.add_argument("--output", type=Path, help="scores, tune: a folder of its own")
    args = parser.parse_args(argv)
    if args.output is not None:
        if args.stage not in ("scores", "tune"):
            parser.error("--output is only for scores and tune")
        global OUTPUT
        OUTPUT = args.output.resolve()
        config = load_config()
        config.update(
            sat_model=args.model or config["sat_model"], stride=args.stride, only_tuning=True
        )
        STAGES[args.stage](config)
        return 0
    if args.model or args.stride != 256:
        parser.error("--model and --stride need --output, so that the pilot's files stay")
    if args.stage in ("report", "publish"):
        if args.labels is None:
            parser.error(f"{args.stage} needs --labels")
        if args.stage == "report":
            stage_report(load_config(), args.labels)
        else:
            stage_publish(args.labels)
    else:
        STAGES[args.stage](load_config())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
