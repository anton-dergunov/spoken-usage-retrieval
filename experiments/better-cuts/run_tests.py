#!/usr/bin/env python3
"""Step 2 of Plan 38: three tests that decide how the better cuts go into the product.

    uv run --no-sync python experiments/better-cuts/run_tests.py <stage> [names]

- `prompt`: does the new prompt of the judge agree with the owner? Run it first.
- `ends [languages]`: test a. The larger step, the smaller one and today's rules against real sentence
  ends, in captions whose punctuation was removed. `ends-result` puts the languages together.
- `steps`: test b. Draws Chinese clips where the two steps differ.
- `joining`: test c. Draws Spanish clips where three ways of joining short sentences differ.
- `torn`: after test c. Draws Spanish clips where the torn-off end of a sentence was joined.
- `judge <test>` and `result <test>`: for `steps`, `joining` and `torn`.
- `publish`: copies what is worth committing beside this file.

`config-v2.json` holds the rules, fixed before any result. `run_cuts.py` is the first round.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from functools import cache
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "passage-extraction"))

import passages as P  # noqa: E402
import run_cuts as first_round  # noqa: E402
import run_passages as pilot  # noqa: E402

from speech_retrieval.captions import SPEAKER_RE, split_by_rules  # noqa: E402
from speech_retrieval.models import TimedUnit  # noqa: E402

OUTPUT = ROOT / "data/experiments/better-cuts/step2"
PILOT_OUTPUT = ROOT / "data/experiments/passage-extraction"
CAPTIONS = (
    ROOT / "data/raw/corpora",
    first_round.SERVER,
    ROOT / "data/experiments/passage-fixes/server/corpora",
    ROOT / "data/experiments/caption-sources/step2/captions/automatic/raw/corpora",
    ROOT / "data/experiments/caption-sources/step2/captions/manual/raw/corpora",
)
STEPS = (256, 384)
EPSILON = 1e-9
#: Clips whose surrounding text is left out of the published file, because of what it talks about.
WITHHELD = {"c27f833c0b8694"}


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v2.json").read_text(encoding="utf-8"))


def settings_for(language: str, step: int) -> P.Settings:
    """What was tuned on Spanish for this step. Chinese has the pilot's settings for both."""
    path = HERE / "tuning-384.json"
    if step == 256 or language == "zh":
        path = HERE.parent / "passage-extraction/tuning.json"
    found = P.Settings(**pilot.read(path)["settings"])
    if language != "zh":
        return found
    usual = 0.25
    return replace(found, sat_threshold=usual, offset=-found.sat * P.logit(usual))


# ---------- the rules ----------------------------------------------------------------------------


def score(good: bool, marks: Sequence[str], small: Sequence[str], half: float) -> float:
    """1 without a fault, `half` with only small faults, 0 with a serious one or without a reason."""
    if not marks:
        return float(good)
    return half if set(marks) <= set(small) else 0.0


def ends_decision(rules: float, smaller: float, larger: float, largest_loss: float) -> str:
    """How a language is cut: with a step of 384 or 256, or by the rules."""
    step, best = ("256", smaller) if smaller - larger > largest_loss + EPSILON else ("384", larger)
    return step if best > rules else "rules"


def steps_decision(low: float, trusted: bool, ends: str, limit: float) -> str:
    return "384" if low > limit and trusted and ends == "384" else "256"


def joining_decision(
    differences: Mapping[str, Mapping[str, float]], trusted: bool, limit: float, lead: float
) -> str:
    """`differences` holds "all-today", "gently-today" and "gently-all"."""

    def ships(name: str) -> bool:
        found = differences[f"{name}-today"]
        return found["difference"] > 0 and found["low"] > limit

    if not trusted:
        return "today"
    if ships("all"):
        ahead = differences["gently-all"]
        better = ahead["difference"] >= lead - EPSILON and ahead["low"] > 0
        return "gently" if better else "all"
    return "gently" if ships("gently") else "today"


def difference(
    rows: Sequence[Mapping[str, Any]], one: str, other: str, *, seed: int, draws: int = 5000
) -> dict[str, float]:
    """The mean of `one` minus the mean of `other`, with a 95% interval that resamples videos."""
    videos: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        videos[row["video_id"]].append(row[one] - row[other])
    sums = [(sum(values), len(values)) for values in videos.values()]
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        drawn = rng.choices(sums, k=len(sums))
        means.append(sum(total for total, _ in drawn) / sum(count for _, count in drawn))
    means.sort()
    return {
        "difference": sum(total for total, _ in sums) / len(rows),
        "low": means[int(0.025 * draws)],
        "high": means[int(0.975 * draws) - 1],
    }


# ---------- the prompt and the judge -------------------------------------------------------------


def controls(language: str) -> list[dict[str, Any]]:
    """The pilot's 10 right and wrong cuts of this language."""
    made = pilot.read(PILOT_OUTPUT / "clips.json")["controls"]
    return [item for item in made if item["language"] == language]


def owner_answers() -> dict[str, list[bool]]:
    lines = (HERE.parent / "passage-extraction/clips.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in lines.splitlines()]
    return {row["id"]: row["owner"]["good"] for row in rows if row.get("owner")}


def ask_judge(folder: Path, prompt: str, **changed: Any) -> None:
    pilot.OUTPUT = folder
    pilot.stage_judge({"judge": {**load_config()["judge"], "prompt": prompt, **changed}})


def answers_of(folder: Path) -> list[dict[str, dict[str, Any]]]:
    pilot.OUTPUT = folder
    return [pilot.judge_answers(number) for number in range(load_config()["judge"]["passes"])]


def rejected(folder: Path, passes: Sequence[Mapping[str, Any]]) -> int:
    """How many wrong cuts the judge refused in every pass."""
    count = 0
    for item in pilot.read(folder / "clips.json")["controls"]:
        wrong = [card["methods"] for card in item["cards"]].index(["shifted"])
        count += all(item["id"] in a and not a[item["id"]]["good"][wrong] for a in passes)
    return count


def stage_prompt() -> None:
    """The 40 clips that the owner judged, and 10 wrong cuts, with the new prompt."""
    config, folder, owner = load_config(), OUTPUT / "prompt", owner_answers()
    clips = [c for c in pilot.read(PILOT_OUTPUT / "clips.json")["clips"] if c["id"] in owner]
    pilot.save(folder / "clips.json", {"clips": clips, "controls": controls("es")})
    ask_judge(folder, config["prompt"]["new"])
    passes = answers_of(folder)
    given = {name: {"good": good} for name, good in owner.items()}
    with_owner = [pilot.agreement(given, answers) for answers in passes]
    refused = rejected(folder, passes)
    small, half = config["small_faults"], config["small_fault_score"]
    weighed: dict[str, Counter[str]] = {"accepted by the owner": Counter(), "refused": Counter()}
    for name, good in owner.items():
        for answers in passes:
            answer = answers[name]
            for mine, theirs, marks in zip(good, answer["good"], answer["marks"], strict=True):
                group = "accepted by the owner" if mine else "refused"
                weighed[group][str(score(theirs, marks, small, half))] += 1
    use = (
        with_owner[0]["kappa"] >= config["prompt"]["kappa"] - EPSILON
        and refused >= config["controls_rejected"]
    )
    result = {
        "clips": len(clips),
        "judge_with_owner": with_owner,
        "judge_with_itself": pilot.agreement(*passes),
        "wrong_cuts_refused": refused,
        "scores": {name: dict(found) for name, found in weighed.items()},
        "prompt": config["prompt"]["new" if use else "old"],
        "weighed": use,
    }
    pilot.save(folder / "result.json", result)
    print(json.dumps(result, indent=1))


def stage_judge(name: str) -> None:
    ask_judge(OUTPUT / name, pilot.read(OUTPUT / "prompt/result.json")["prompt"])


def judged_rows(
    name: str, ways: Sequence[str], root: Path = OUTPUT
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """For every clip the mean score of each way over the passes, and what else the judge said."""
    config, folder = load_config(), root / name
    weighed = pilot.read(OUTPUT / "prompt/result.json")["weighed"]
    small, half = config["small_faults"], config["small_fault_score"]
    passes = answers_of(folder)
    clips = pilot.read(folder / "clips.json")["clips"]
    rows = []
    best: Counter[str] = Counter()
    faults: dict[str, Counter[str]] = {way: Counter() for way in ways}
    for clip in clips:
        if any(clip["id"] not in answers for answers in passes):
            continue
        row: dict[str, Any] = {"id": clip["id"], "video_id": clip["video_id"]}
        row |= {"group": clip["group"], **dict.fromkeys(ways, 0.0)}
        row["good"] = dict.fromkeys(ways, 0.0)
        for answers in passes:
            answer = answers[clip["id"]]
            chosen = answer["best"]
            best.update(["equal"] if chosen is None else clip["cards"][chosen]["methods"])
            for card, good, marks in zip(
                clip["cards"], answer["good"], answer["marks"], strict=True
            ):
                value = score(good, marks, small, half) if weighed else float(good)
                for way in card["methods"]:
                    row[way] += value / len(passes)
                    row["good"][way] += good / len(passes)
                    faults[way].update(marks)
        rows.append(row)
    refused = rejected(folder, passes)
    said = {
        "clips": len(clips),
        "judged": len(rows),
        "videos": len({row["video_id"] for row in rows}),
        "score": {way: sum(row[way] for row in rows) / len(rows) for way in ways},
        "good": {way: sum(row["good"][way] for row in rows) / len(rows) for way in ways},
        "best_of_all_answers": dict(best),
        "faults": {way: dict(found) for way, found in faults.items()},
        "judge_with_itself": pilot.agreement(*passes),
        "wrong_cuts_refused": refused,
        "trusted": refused >= config["controls_rejected"],
    }
    return rows, said


# ---------- test a: real sentence ends -----------------------------------------------------------


def bare_track(
    units: Sequence[TimedUnit], true: Sequence[int] | set[int]
) -> tuple[list[TimedUnit], set[int]]:
    """The units as a track without punctuation has them, and where its sentences end.

    Speaker signs go too, since such tracks have almost none. A unit of nothing but marks belongs to
    the word before it, and a sentence end moves there with it.
    """
    bare: list[TimedUnit] = []
    ends: set[int] = set()
    for index, unit in enumerate(units):
        text = P.MARKS_RE.sub("", SPEAKER_RE.sub("", unit.text)).strip().lower()
        if text:
            bare.append(replace(unit, text=text))
        if index in true and bare:
            ends.add(len(bare) - 1)
    ends.discard(len(bare) - 1)
    return bare, ends


def fused_split(
    units: Sequence[TimedUnit], probabilities: Sequence[float], language: str, kind: str, step: int
) -> P.Split:
    found = settings_for(language, step)
    pauses = P.pause_strength(units, kind)
    scores = P.fused_scores(probabilities, pauses, found.offset, found.sat, found.pause)
    return P.score_split(scores, punctuation=True)


def ends_videos(language: str, config: dict[str, Any]) -> list[pilot.Track]:
    """Punctuated videos, from every channel one before any channel gives two."""
    if language == "es":
        return pilot.halves(pilot.load_config())[1]
    turn: Counter[str] = Counter()
    ordered: list[tuple[int, int, pilot.Track]] = []
    found = pilot.tracks(language, None, CAPTIONS)
    found.sort(key=lambda track: P.digest(config["seed"], "ends", track.video_id))
    for track in found:
        ordered.append((turn[track.channel], len(ordered), track))
        turn[track.channel] += 1
    chosen: list[pilot.Track] = []
    for _, _, track in sorted(ordered, key=lambda row: row[:2]):
        if P.is_punctuated(track.units(), language, track.kind):
            chosen.append(track)
        if len(chosen) == config["ends"]["videos"]:
            break
    return chosen


def stage_ends(languages: Sequence[str]) -> None:
    from providers import Sat

    config = load_config()
    model = Sat("sat-12l-sm")
    for language in languages or config["ends"]["languages"]:
        path = OUTPUT / "ends" / f"{language}.json"
        if path.exists():
            continue
        started = time.monotonic()
        videos = []
        known: dict[str, list[tuple[set[int], set[int]]]] = defaultdict(list)
        for track in ends_videos(language, config):
            units, kind = track.units(), track.kind
            true = set(P.required_cuts(units, language, kind, punctuation=True))
            bare, ends = bare_track(units, true)
            cuts = {"rules": P.boundaries(split_by_rules(bare, language, kind, *pilot.LIMITS))}
            readings = [("", bare, ends)]
            if language == "es":  # as the pilot did it: the same numbers must come out again
                readings.append(("pilot-", P.without_marks(units), pilot.true_ends(track)))
            for prefix, stripped, wanted in readings:
                text, places = P.model_text(stripped, lower=True)
                for step in STEPS:
                    model.stride = step
                    values = model(text)
                    scores = [float(values[place]) for place in places]
                    split = fused_split(stripped, scores, language, kind, step)
                    groups = split(list(stripped), language, kind, *pilot.LIMITS)
                    cuts[f"{prefix}{step}"] = P.boundaries(groups)
                    if prefix:
                        known[f"{prefix}{step}"].append((cuts[f"{prefix}{step}"], wanted))
            videos.append(
                {
                    "video_id": track.video_id,
                    "channel": track.channel,
                    "minutes": round(track.duration / 60, 1),
                    "words": [unit.text for unit in bare],
                    "true": sorted(ends),
                    "cuts": {name: sorted(cuts[name]) for name in ("rules", "256", "384")},
                }
            )
        again = {name: pilot.pooled(rows) for name, rows in known.items()}
        pilot.save(path, {"videos": videos, "as_the_pilot": again})
        spent = time.monotonic() - started
        print(language, len(videos), "videos,", f"{spent:.0f} s", {k: v["f1"] for k, v in again.items()}, flush=True)  # noqa: E501  # fmt: skip


def ends_summary(videos: Sequence[Mapping[str, Any]], seed: int) -> dict[str, Any]:
    """F1 of the three ways over all videos together, and how sure their differences are."""
    names = ("rules", "256", "384")
    counts: list[dict[str, Any]] = [
        {
            name: (len({*video["true"]} & {*video["cuts"][name]}), len(video["cuts"][name]))
            for name in names
        }
        | {"true": len(video["true"])}
        for video in videos
    ]

    def f1(rows: Sequence[Mapping[str, Any]], name: str) -> float:
        hits, found = (sum(row[name][place] for row in rows) for place in (0, 1))
        return 2 * hits / max(1, found + sum(row["true"] for row in rows))

    rng = random.Random(seed)
    draws = [rng.choices(counts, k=len(counts)) for _ in range(2000)]
    result: dict[str, Any] = {
        "videos": len(videos),
        "channels": len({video["channel"] for video in videos}),
        "sentence_ends": sum(row["true"] for row in counts),
        "f1": {name: f1(counts, name) for name in names},
        "precision": {},
        "recall": {},
    }
    for name in names:
        hits, found = (sum(row[name][place] for row in counts) for place in (0, 1))
        result["precision"][name] = hits / max(1, found)
        result["recall"][name] = hits / max(1, result["sentence_ends"])
    for one, other in (("384", "256"), ("384", "rules"), ("256", "rules")):
        values = sorted(f1(rows, one) - f1(rows, other) for rows in draws)
        result[f"{one}-{other}"] = {
            "difference": result["f1"][one] - result["f1"][other],
            "low": values[50],
            "high": values[1949],
        }
    return result


def stage_ends_result() -> None:
    config = load_config()
    result = {}
    for language in config["ends"]["languages"]:
        made = pilot.read(OUTPUT / "ends" / f"{language}.json")
        row = ends_summary(made["videos"], config["seed"])
        scores = row["f1"]
        row["decision"] = ends_decision(
            scores["rules"], scores["256"], scores["384"], config["ends"]["largest_loss"]
        )
        row["video_ids"] = [video["video_id"] for video in made["videos"]]
        if made["as_the_pilot"]:
            row["as_the_pilot"] = made["as_the_pilot"]
        result[language] = row
        low, high = row["384-256"]["low"], row["384-256"]["high"]
        print(
            f"{language} {row['videos']:3} {row['sentence_ends']:6}",
            *(f"{scores[name]:.3f}" for name in ("rules", "256", "384")),
            f"{row['384-256']['difference']:+.3f} ({low:+.3f} to {high:+.3f})",
            row["decision"],
        )
    pilot.save(OUTPUT / "ends/result.json", result)


# ---------- test b: the larger step in Chinese ---------------------------------------------------


def unused_chinese() -> list[pilot.Track]:
    """Videos on the server without punctuation that the pilot did not have."""
    pilot.OUTPUT = PILOT_OUTPUT
    known = pilot.probabilities("zh-plain")
    return [
        track
        for track in first_round.server_tracks("zh")
        if track.video_id not in known and not P.is_punctuated(track.units(), "zh", track.kind)
    ]


def differing_clips(
    track: pilot.Track,
    made: Mapping[str, Sequence[Any]],
    bands: Mapping[str, str],
    *,
    seed: Sequence[Any],
    turn: int,
    draws: int,
    group: str,
) -> tuple[list[dict[str, Any]], int, int]:
    """Occurrences of a video whose passage depends on the way, never two from one passage.

    Also how many were drawn, and for how many of them the ways differ.
    """
    units = track.units()
    rows: list[dict[str, Any]] = []
    taken: list[tuple[float, float]] = []
    drawn = differing = 0
    for copy in range(draws):
        band = P.BANDS[(turn + copy) % 4]
        match = P.draw_match(
            units, bands, band, track.language, P.digest(*seed, track.video_id, copy, band)
        )
        if match is None:
            continue
        found = {name: P.passage_for(segments, units, match) for name, segments in made.items()}
        cards = P.cards(found)
        cut = [name for name, passage in found.items() if passage is None]
        drawn += 1
        if not cards or (len(cards) < 2 and not cut):
            continue
        differing += 1
        start, end = min(c["start"] for c in cards), max(c["end"] for c in cards)
        if any(start < high and low < end for low, high in taken):
            continue
        taken.append((start, end))
        low, high = P.window(units, match.first, match.last, 25)
        rows.append(
            {
                "id": P.digest(track.video_id, match.first, match.last, match.char_start)[:14],
                "group": group,
                "language": track.language,
                "video_id": track.video_id,
                "channel": track.channel,
                "copy": len(rows),
                "match": asdict(match),
                "cards": cards,
                "cut_through": cut,
                "around": pilot.around(units, low, high),
            }
        )
    return rows, drawn, differing


def _chinese_clips(task: tuple[pilot.Track, dict[str, list[float]], dict[str, str], int, Any]):
    track, scores, bands, turn, config = task
    P.words_of = cache(P.words_of)  # type: ignore[assignment]  # every draw reads the whole video
    units = track.units()
    made = {
        str(step): track.segments(fused_split(units, scores[str(step)], "zh", track.kind, step))
        for step in STEPS
    }
    learner = track.channel in config["steps"]["learner_channels"]
    return differing_clips(
        track,
        made,
        bands,
        seed=(config["seed"], "steps"),
        turn=turn,
        draws=config["steps"]["draws_per_video"],
        group="learner" if learner else "other",
    )


def stage_steps() -> None:
    """Read the unused Chinese videos with both steps, then draw the clips."""
    config, folder = load_config(), OUTPUT / "steps"
    if (folder / "clips.json").exists():
        raise SystemExit("clips.json is frozen; it is never drawn again")
    found = unused_chinese()
    path = folder / "scores.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if any(track.video_id not in known for track in found):
        from providers import Sat

        model = Sat("sat-12l-sm")
        for track in found:
            if track.video_id in known:
                continue
            text, places = P.model_text(track.units(), lower=True)
            known[track.video_id] = {}
            for step in STEPS:
                model.stride = step
                values = model(text)
                known[track.video_id][str(step)] = [round(float(values[p]), 6) for p in places]
        pilot.save(path, known)
    words: Counter[str] = Counter(
        word for t in found for unit in t.units() for word, _, _ in P.words_of(unit, "zh")
    )
    bands = P.frequency_bands(words, "zh")
    found.sort(key=lambda track: P.digest(config["seed"], "steps", track.video_id))
    tasks = [(t, known[t.video_id], bands, turn, config) for turn, t in enumerate(found)]
    with ProcessPoolExecutor(4) as pool:
        made = list(pool.map(_chinese_clips, tasks))
    clips, summary = [], {}
    for group in ("learner", "other"):
        mine = [
            (rows, drawn, differing)
            for track, (rows, drawn, differing) in zip(found, made, strict=True)
            if (track.channel in config["steps"]["learner_channels"]) == (group == "learner")
        ]
        rows = sorted((row for part, _, _ in mine for row in part), key=lambda row: row["copy"])
        kept = rows[: config["steps"]["clips_per_group"]]
        clips += kept
        summary[group] = {
            "videos": len(mine),
            "drawn": sum(drawn for _, drawn, _ in mine),
            "differ": sum(differing for _, _, differing in mine),
            "clips": len(kept),
            "videos_with_a_clip": len({row["video_id"] for row in kept}),
        }
    pilot.save(
        folder / "clips.json", {"clips": clips, "controls": controls("zh"), "summary": summary}
    )
    print(json.dumps(summary, indent=1))


def result_steps() -> None:
    config = load_config()
    rows, said = judged_rows("steps", ("256", "384"))
    groups = {}
    for group in ("learner", "other"):
        mine = [row for row in rows if row["group"] == group]
        groups[group] = {
            "clips": len(mine),
            "score": {way: sum(row[way] for row in mine) / len(mine) for way in ("256", "384")},
            "difference": difference(mine, "384", "256", seed=config["seed"]),
        }
    found = difference(rows, "384", "256", seed=config["seed"])
    ends = pilot.read(OUTPUT / "ends/result.json")["zh"]["decision"]
    result = {
        "sample": pilot.read(OUTPUT / "steps/clips.json")["summary"],
        **said,
        "difference": found,
        "good_difference": difference(
            [{**row, **row["good"]} for row in rows], "384", "256", seed=config["seed"]
        ),
        "groups": groups,
        "test_a": ends,
        "decision": steps_decision(found["low"], said["trusted"], ends, config["steps"]["limit"]),
    }
    pilot.save(OUTPUT / "steps/result.json", result)
    print(json.dumps(result, indent=1))


# ---------- test c: short sentences --------------------------------------------------------------


def _joining_clips(task: tuple[pilot.Track, dict[str, str], int, Any]):
    """What the three ways make of a video, and two occurrences drawn from it."""
    track, bands, turn, config = task
    units = track.units()
    made = {
        name: track.segments(P.pause_split(None), **limits)
        for name, limits in config["joining"]["ways"].items()
    }
    rows = []
    for copy in range(config["joining"]["clips_per_video"]):
        for attempt in range(4):
            band = P.BANDS[(turn + copy + attempt) % 4]
            seed = P.digest(config["seed"], "joining", track.video_id, copy, band)
            match = P.draw_match(units, bands, band, "es", seed)
            if match:
                break
        else:
            continue
        found = {name: P.passage_for(segments, units, match) for name, segments in made.items()}
        low, high = P.window(units, match.first, match.last, 25)
        rows.append(
            {
                "id": P.digest(track.video_id, match.first, match.last, match.char_start)[:14],
                "group": "joining",
                "language": "es",
                "video_id": track.video_id,
                "channel": track.channel,
                "copy": copy,
                "match": asdict(match),
                "cards": P.cards(found),
                "cut_through": [name for name, passage in found.items() if passage is None],
                "around": pilot.around(units, low, high),
            }
        )
    counts = {
        name: Counter(
            passages=len(segments),
            under_6=sum(s.token_count < 6 for s in segments),
            under_8=sum(s.token_count < 8 for s in segments),
            over_25=sum(s.token_count > 25 for s in segments),
            words=sum(s.token_count for s in segments),
        )
        for name, segments in made.items()
    }
    return rows, counts


def unused_spanish() -> list[pilot.Track]:
    """Punctuated videos on the server that neither round 1, the owner nor a control has used."""
    owner = owner_answers()
    used = {
        clip["video_id"]
        for clip in pilot.read(PILOT_OUTPUT / "clips.json")["clips"]
        if clip["id"] in owner
    }
    used |= {clip["video_id"] for clip in pilot.read(first_round.OUTPUT / "clips.json")["clips"]}
    wrong = {item["id"] for item in controls("es")}
    return [
        track
        for track in first_round.server_tracks("es")
        if track.video_id not in used
        and P.digest("control", track.video_id)[:14] not in wrong
        and P.is_punctuated(track.units(), "es", track.kind)
    ]


def stage_joining() -> None:
    config, folder = load_config(), OUTPUT / "joining"
    if (folder / "clips.json").exists():
        raise SystemExit("clips.json is frozen; it is never drawn again")
    found = unused_spanish()
    words: Counter[str] = Counter(
        word for t in found for unit in t.units() for word, _, _ in P.words_of(unit, "es")
    )
    bands = P.frequency_bands(words, "es")
    found.sort(key=lambda track: P.digest(config["seed"], "joining", track.video_id))
    tasks = [(track, bands, turn, config) for turn, track in enumerate(found)]
    with ProcessPoolExecutor(4) as pool:
        made = list(pool.map(_joining_clips, tasks, chunksize=8))
    drawn = sorted((row for rows, _ in made for row in rows), key=lambda row: row["copy"])
    differ = [row for row in drawn if pilot.differs(row)]
    clips = differ[: config["joining"]["clips"]]
    summary = {
        "videos": len(found),
        "drawn": len(drawn),
        "differ": len(differ),
        "clips": len(clips),
        "all_and_gently_differ_in": sum(
            not any({"all", "gently"} <= set(card["methods"]) for card in clip["cards"])
            for clip in clips
        ),
        "counts": {
            name: dict(sum((count[name] for _, count in made), Counter()))
            for name in config["joining"]["ways"]
        },
    }
    pilot.save(
        folder / "clips.json", {"clips": clips, "controls": controls("es"), "summary": summary}
    )
    print(json.dumps(summary, indent=1))


def result_joining() -> None:
    config, seed = load_config(), load_config()["seed"]
    rows, said = judged_rows("joining", tuple(config["joining"]["ways"]))
    pairs = (("all", "today"), ("gently", "today"), ("gently", "all"))
    found = {f"{one}-{other}": difference(rows, one, other, seed=seed) for one, other in pairs}
    plain = [{**row, **row["good"]} for row in rows]
    result = {
        "sample": pilot.read(OUTPUT / "joining/clips.json")["summary"],
        **said,
        "differences": found,
        "good_differences": {
            f"{one}-{other}": difference(plain, one, other, seed=seed) for one, other in pairs
        },
        "decision": joining_decision(
            found,
            said["trusted"],
            config["joining"]["limit"],
            config["joining"]["gently_must_lead_by"],
        ),
    }
    pilot.save(OUTPUT / "joining/result.json", result)
    print(json.dumps(result, indent=1))


# ---------- after test c: torn-off ends ----------------------------------------------------------


def torn_decision(low: float, trusted: bool) -> str:
    return "whole" if low > 0 and trusted else "all"


def _torn_clips(task: tuple[pilot.Track, dict[str, str], int, Any]):
    track, bands, turn, config = task
    P.words_of = cache(P.words_of)  # type: ignore[assignment]  # every draw reads the whole video
    made = {
        name: track.segments(P.pause_split(None), **limits)
        for name, limits in config["torn"]["ways"].items()
    }
    drawn = differing_clips(
        track,
        made,
        bands,
        seed=(config["seed"], "torn"),
        turn=turn,
        draws=config["torn"]["draws_per_video"],
        group="torn",
    )
    known = {(segment.start, segment.text) for segment in made["all"]}
    counts = Counter(
        passages_all=len(made["all"]),
        passages_whole=len(made["whole"]),
        new=sum((segment.start, segment.text) not in known for segment in made["whole"]),
    )
    return *drawn, counts


def stage_torn() -> None:
    """Clips where it matters that the end of a cut sentence is not put in front of another one."""
    config, folder = load_config(), OUTPUT / "torn"
    if (folder / "clips.json").exists():
        raise SystemExit("clips.json is frozen; it is never drawn again")
    used = {clip["video_id"] for clip in pilot.read(OUTPUT / "joining/clips.json")["clips"]}
    found = [track for track in unused_spanish() if track.video_id not in used]
    words: Counter[str] = Counter(
        word for t in found for unit in t.units() for word, _, _ in P.words_of(unit, "es")
    )
    bands = P.frequency_bands(words, "es")
    found.sort(key=lambda track: P.digest(config["seed"], "torn", track.video_id))
    tasks = [(track, bands, turn, config) for turn, track in enumerate(found)]
    with ProcessPoolExecutor(5) as pool:
        made = list(pool.map(_torn_clips, tasks, chunksize=4))
    rows = sorted((row for part, *_ in made for row in part), key=lambda row: row["copy"])
    clips = rows[: config["torn"]["clips"]]
    summary = {
        "videos": len(found),
        "drawn": sum(drawn for _, drawn, _, _ in made),
        "differ": sum(differing for _, _, differing, _ in made),
        "different_passages": len(rows),
        "clips": len(clips),
        "videos_with_a_clip": len({clip["video_id"] for clip in clips}),
        "counts": dict(sum((counts for *_, counts in made), Counter())),
    }
    pilot.save(
        folder / "clips.json", {"clips": clips, "controls": controls("es"), "summary": summary}
    )
    print(json.dumps(summary, indent=1))


def result_torn() -> None:
    seed = load_config()["seed"]
    rows, said = judged_rows("torn", ("all", "whole"))
    found = difference(rows, "whole", "all", seed=seed)
    plain = [{**row, **row["good"]} for row in rows]
    result = {
        "sample": pilot.read(OUTPUT / "torn/clips.json")["summary"],
        **said,
        "difference": found,
        "good_difference": difference(plain, "whole", "all", seed=seed),
        "better": sum(row["whole"] > row["all"] for row in rows),
        "worse": sum(row["whole"] < row["all"] for row in rows),
        "decision": torn_decision(found["low"], said["trusted"]),
    }
    pilot.save(OUTPUT / "torn/result.json", result)
    print(json.dumps(result, indent=1))


# ---------- what is committed --------------------------------------------------------------------


def stage_publish() -> None:
    """The numbers, and every clip with its answers. The owner's clips appear only by ID."""
    names = ("prompt", "ends", "steps", "joining", "torn")
    results = {name: pilot.read(OUTPUT / name / "result.json") for name in names}
    pilot.save(HERE / "results-step2.json", results)
    rows, replies = [], []
    for name in ("prompt", "steps", "joining", "torn"):
        folder = OUTPUT / name
        made, passes = pilot.read(folder / "clips.json"), answers_of(folder)
        for clip in made["clips"] + made["controls"]:
            row: dict[str, Any] = {"test": name, "id": clip["id"], "group": clip["group"]}
            if name != "prompt":
                row |= {key: clip.get(key) for key in ("language", "video_id", "around")}
                if clip["id"] in WITHHELD:
                    row["around"] = None
                row["searched"] = clip["match"]["text"]
                row["cards"] = [
                    {key: card.get(key) for key in ("methods", "text", "match", "start", "end")}
                    for card in clip["cards"]
                ]
                row["cut_through"] = clip.get("cut_through", [])
            row["judge"] = [answers.get(clip["id"]) for answers in passes]
            rows.append(json.dumps(row, ensure_ascii=False))
        for line in (folder / "judge-replies.jsonl").read_text(encoding="utf-8").splitlines():
            replies.append(json.dumps({"test": name, **json.loads(line)}, ensure_ascii=False))
    (HERE / "clips-step2.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (HERE / "judge-replies-step2.jsonl").write_text("\n".join(replies) + "\n", encoding="utf-8")
    print(len(rows), "clips,", len(replies), "replies")


def main(argv: Sequence[str] | None = None) -> int:
    stages: dict[str, Any] = {
        "prompt": stage_prompt,
        "ends-result": stage_ends_result,
        "steps": stage_steps,
        "joining": stage_joining,
        "torn": stage_torn,
        "publish": stage_publish,
    }
    results = {"steps": result_steps, "joining": result_joining, "torn": result_torn}
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=(*stages, "ends", "judge", "result"))
    parser.add_argument("names", nargs="*", help="ends: languages; judge, result: a test")
    args = parser.parse_args(argv)
    if args.stage == "ends":
        stage_ends(args.names)
    elif args.stage in ("judge", "result"):
        if len(args.names) != 1 or args.names[0] not in results:
            parser.error(f"{args.stage} needs one of: {', '.join(results)}")
        if args.stage == "judge":
            stage_judge(args.names[0])
        else:
            results[args.names[0]]()
    else:
        stages[args.stage]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
