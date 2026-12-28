#!/usr/bin/env python3
"""Step 5 of Plan 38: the product's cuts in English and Russian, and joining where the model cuts.

    uv run --no-sync python experiments/better-cuts/run_checks.py <stage> <test>

The tests are independent, so all four can run at the same time:

- `en`, `ru`: captions without punctuation. The model against the rules, which would cut there
  instead, and against version 0.9.0. Half of the clips are real, the others had punctuation.
- `es`, `zh`: the model's cuts with short sentences joined, against the same cuts without.

The stages, in this order: `scores` (runs the model), `draw`, `judge`, `result`. Then `publish`,
without a test. `config-v3.json` holds the rules, fixed before any clip was drawn. The judge, its
prompt and the weights of the faults are those of `run_tests.py`.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, fields
from functools import cache
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import run_tests as T  # noqa: E402

from speech_retrieval.captions import split_by_rules  # noqa: E402
from speech_retrieval.sentence_cuts import Cutter, Scorer  # noqa: E402
from speech_retrieval.sentence_model import SentenceScores  # noqa: E402

P, pilot = T.P, T.pilot
OUTPUT = T.ROOT / "data/experiments/better-cuts/step5"
MODEL = T.ROOT / "data/experiments/better-cuts/model"
PROMPT = "experiments/better-cuts/judge-prompt-v2.md"
TESTS = ("en", "ru", "es", "zh")
WAYS = {"language": ("new", "rules", "before"), "joining": ("joined", "alone")}
#: How the product joins, where it does.
JOINING: dict[str, Any] = {"join_below": 8, "join_torn": False}
TURN_RE = re.compile(r">>+\s*")


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v3.json").read_text(encoding="utf-8"))


# ---------- the rules ----------------------------------------------------------------------------


def language_decision(all_clips: float, real: float, trusted: bool) -> str:
    """How captions without punctuation are cut, from `new` minus `rules` in points."""
    if not trusted:
        return "undecided"
    return "model" if all_clips > T.EPSILON and real > -T.EPSILON else "rules"


def joining_decision(joined_minus_alone: float, trusted: bool) -> str:
    if not trusted:
        return "undecided"
    return "joined" if joined_minus_alone > -T.EPSILON else "alone"


# ---------- captions without their punctuation ---------------------------------------------------


def bare_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """The caption file without marks, capitals and speaker signs. Every time stays."""

    def bare(text: str) -> str:
        return P.MARKS_RE.sub("", TURN_RE.sub("", text)).lower()

    events = [
        {**event, "segs": [{**seg, "utf8": bare(seg.get("utf8", ""))} for seg in event["segs"]]}
        if event.get("segs")
        else event
        for event in payload.get("events", [])
    ]
    return {**payload, "events": events}


@dataclass(frozen=True)
class BareTrack(pilot.Track):
    @cache  # noqa: B019 - as in Track
    def payload(self) -> dict[str, Any]:
        return bare_payload(pilot.Track.payload(self))


def without_punctuation(track: pilot.Track) -> BareTrack:
    return BareTrack(**{field.name: getattr(track, field.name) for field in fields(pilot.Track)})


# ---------- the videos and the model -------------------------------------------------------------


def by_turns(found: Sequence[pilot.Track], *seed: Any) -> list[pilot.Track]:
    """In random order, but every channel once before any channel comes twice."""
    turn: Counter[str] = Counter()
    ordered: list[tuple[int, int, pilot.Track]] = []
    for track in sorted(found, key=lambda track: P.digest(*seed, track.video_id)):
        ordered.append((turn[track.channel], len(ordered), track))
        turn[track.channel] += 1
    return [track for *_, track in sorted(ordered, key=lambda row: row[:2])]


def usable_tracks(name: str) -> dict[str, pilot.Track]:
    config = load_config()
    language = config["tests"][name]["language"]
    found = pilot.tracks(language, None, T.CAPTIONS)
    return {t.video_id: t for t in found if t.video_id not in config["excluded_videos"][language]}


def videos(name: str) -> dict[str, list[pilot.Track]]:
    """The tracks of a test as `scores` chose them: `real` ones, and `bare` ones."""
    chosen, known = pilot.read(OUTPUT / name / "videos.json"), usable_tracks(name)
    return {
        "real": [known[video] for video in chosen["real"]],
        "bare": [without_punctuation(known[video]) for video in chosen["bare"]],
    }


def choose_videos(name: str) -> None:
    config = load_config()
    test, seed, known = config["tests"][name], config["seed"], usable_tracks(name)
    if name == "zh":  # step 2 read these with the same model; none of them was used for tuning
        read = pilot.read(T.OUTPUT / "steps/scores.json")
        chosen = {"real": [video for video in known if video in read], "bare": []}
    else:
        marked = {v for v, t in known.items() if P.is_punctuated(t.units(), t.language, t.kind)}
        ordered = by_turns([known[video] for video in marked], seed, "bare")
        bare = [track.video_id for track in ordered[: test.get("bare_videos", 0)]]
        chosen = {"real": [video for video in known if video not in marked], "bare": bare}
    pilot.save(OUTPUT / name / "videos.json", chosen)


def scorer_for(name: str, track: pilot.Track, scores: SentenceScores) -> Scorer:
    if name == "zh":
        known = _chinese_scores()[track.video_id]
        return lambda _text, _ends, step: known[str(step)]
    kind = "bare" if isinstance(track, BareTrack) else "real"
    found = scores.scorer(f"{track.video_id}/{kind}")
    if found is None:
        raise SystemExit(f"the model does not run: {scores.unavailable_reason}")
    return found


@cache
def _chinese_scores() -> dict[str, dict[str, list[float]]]:
    return pilot.read(T.OUTPUT / "steps/scores.json")


def passages(name: str, track: pilot.Track, scores: SentenceScores) -> dict[str, Sequence[Any]]:
    """What each way of the test makes of a video."""
    cutter = Cutter(scorer_for(name, track, scores))

    def always_joined(*args: Any) -> Any:  # without `joins`, which came out of this experiment
        return cutter(*args)

    made = track.segments(always_joined, **JOINING)
    if cutter.cut_by != "model":
        raise SystemExit(f"{track.video_id} was not cut by the model but by {cutter.cut_by}")
    if load_config()["tests"][name]["kind"] == "joining":
        return {"joined": made, "alone": track.segments(cutter)}
    return {
        "new": made,
        "rules": track.segments(Cutter(), **JOINING),
        "before": track.segments(split_by_rules),
    }


def stage_scores(name: str) -> None:
    """Choose the videos and let the model read them. A second run only reads what is missing."""
    if not (OUTPUT / name / "videos.json").exists():
        choose_videos(name)
    started = time.monotonic()
    with SentenceScores(OUTPUT / name, MODEL, threads=3) as scores:
        for kind, found in videos(name).items():
            for number, track in enumerate(found, 1):
                passages(name, track, scores)
                spent = time.monotonic() - started
                print(name, kind, number, "of", len(found), f"{spent:.0f} s", flush=True)


# ---------- the clips ----------------------------------------------------------------------------


def _clips(task: tuple[str, pilot.Track, dict[str, str], int]):
    name, track, bands, turn = task
    P.words_of = cache(P.words_of)  # type: ignore[assignment]  # every draw reads the whole video
    config = load_config()
    with SentenceScores(OUTPUT / name, MODEL) as scores:
        made = passages(name, track, scores)
    rows, drawn, differing = T.differing_clips(
        track,
        made,
        bands,
        seed=(config["seed"], name),
        turn=turn,
        draws=config["tests"][name]["draws_per_video"],
        group="bare" if isinstance(track, BareTrack) else "real",
    )
    ended = {(s.text, s.start): s.boundary_reason for found in made.values() for s in found}
    for row in rows:
        for card in row["cards"]:
            card["ended"] = ended[card["text"], card["start"]]
    counts = {
        way: Counter(
            passages=len(found),
            under_8=sum(s.token_count < 8 for s in found),
            over_25=sum(s.token_count > 25 for s in found),
            forced=sum(s.boundary_reason == "forced" for s in found),
        )
        for way, found in made.items()
    }
    return rows, drawn, differing, counts


def made_controls(
    language: str, found: Sequence[pilot.Track], clips: Sequence[Mapping[str, Any]], count: int
) -> list[dict[str, Any]]:
    """Real sentences without their marks, and the same three words later at both ends."""
    result: list[dict[str, Any]] = []
    for track in found:
        marked = track.units()
        true = set(P.required_cuts(marked, language, track.kind, punctuation=True))
        units, known = T.bare_track(marked, true)
        shown_already = [
            (min(c["start"] for c in clip["cards"]), max(c["end"] for c in clip["cards"]))
            for clip in clips
            if clip["video_id"] == track.video_id
        ]
        fitting = sentences_to_shift(units, known, shown_already)
        if not fitting:
            continue
        first, last = random.Random(P.digest("control", track.video_id)).choice(fitting)
        right, wrong = (
            (" ".join(u.text for u in units[a : b + 1]), units[b].end - units[a].start)
            for a, b in ((first, last), (first + 3, last + 3))
        )
        low, high = P.window(units, first, last, 20)
        word = units[(first + last) // 2 + 1].text
        said = pilot.around(units, low, high)
        result.append(pilot.control(track.video_id, language, word, right, wrong, said))
        if len(result) == count:
            break
    return result


def sentences_to_shift(
    units: Sequence[Any], ends: set[int], taken: Sequence[tuple[float, float]]
) -> list[tuple[int, int]]:
    """Sentences of 9 to 24 words that are wrong when they begin and end three words later."""
    ordered = sorted(ends)
    return [
        (before + 1, end)
        for before, end in zip(ordered, ordered[1:], strict=False)
        if 9 <= end - before <= 24
        and units[end].end - units[before + 1].start <= 12
        and end + 6 < len(units)
        and not ends & {end + 1, end + 2, end + 3}
        and not any(units[before + 1].start < b and a < units[end + 3].end for a, b in taken)
    ]


def stage_draw(name: str) -> None:
    config, folder = load_config(), OUTPUT / name
    if (folder / "clips.json").exists():
        raise SystemExit("clips.json is frozen; it is never drawn again")
    test, chosen = config["tests"][name], videos(name)
    language, found = test["language"], chosen["real"] + chosen["bare"]
    words: Counter[str] = Counter(
        word for t in found for unit in t.units() for word, _, _ in P.words_of(unit, language)
    )
    bands = P.frequency_bands(words, language)
    found.sort(key=lambda track: P.digest(config["seed"], name, track.video_id))
    tasks = [(name, track, bands, turn) for turn, track in enumerate(found)]
    with ProcessPoolExecutor(2) as pool:
        made = list(pool.map(_clips, tasks))
    clips, summary = [], {}
    for group, size in (
        ("real", test.get("clips") or test["clips_per_half"]),
        ("bare", test.get("clips_per_half", 0)),
    ):
        mine = [
            result
            for track, result in zip(found, made, strict=True)
            if isinstance(track, BareTrack) == (group == "bare")
        ]
        if not mine or not size:
            continue
        # First one clip of every video, then a second one, and so on.
        rows = sorted((row for part, *_ in mine for row in part), key=lambda row: row["copy"])
        clips += rows[:size]
        summary[group] = {
            "videos": len(mine),
            "drawn": sum(drawn for _, drawn, _, _ in mine),
            "differ": sum(differing for _, _, differing, _ in mine),
            "different_passages": len(rows),
            "clips": len(rows[:size]),
            "videos_with_a_clip": len({row["video_id"] for row in rows[:size]}),
            "counts": {
                way: dict(sum((counts[way] for *_, counts in mine), Counter()))
                for way in WAYS[test["kind"]]
            },
        }
    if test["kind"] == "joining":
        controls = T.controls(language)
    else:
        known = usable_tracks(name)
        marked = [t for t in known.values() if P.is_punctuated(t.units(), language, t.kind)]
        # Those that gave no clip come first.
        used = {clip["video_id"] for clip in clips}
        marked = sorted(
            by_turns(marked, config["seed"], "controls"), key=lambda t: t.video_id in used
        )
        controls = made_controls(language, marked, clips, config["controls"])
    pilot.save(folder / "clips.json", {"clips": clips, "controls": controls, "summary": summary})
    print(name, len(controls), "controls", json.dumps(summary, indent=1))


def stage_judge(name: str) -> None:
    if not pilot.read(T.OUTPUT / "prompt/result.json")["weighed"]:
        raise SystemExit("the prompt with two weights did not pass its check")
    T.ask_judge(OUTPUT / name, PROMPT, workers=load_config()["judge_workers"])


# ---------- the results --------------------------------------------------------------------------


def by_ending(
    rows: Sequence[Mapping[str, Any]], clips: Mapping[str, Mapping[str, Any]], way: str
) -> dict[str, dict[str, float]]:
    """The points of one way, apart for each reason why its passages ended."""
    found: dict[str, list[float]] = {}
    for row in rows:
        cards = [card for card in clips[row["id"]]["cards"] if way in card["methods"]]
        ended = cards[0]["ended"] if cards else "cut through the match"
        found.setdefault(ended, []).append(row[way])
    return {
        ended: {"clips": len(values), "score": sum(values) / len(values)}
        for ended, values in sorted(found.items())
    }


def stage_result(name: str) -> None:
    config = load_config()
    kind, seed = config["tests"][name]["kind"], config["seed"]
    ways = WAYS[kind]
    rows, said = T.judged_rows(name, ways, OUTPUT)
    if said["judged"] != said["clips"]:
        raise SystemExit("some clips have no answer yet: run `judge` again")
    made = pilot.read(OUTPUT / name / "clips.json")
    clips = {clip["id"]: clip for clip in made["clips"]}
    plain = [{**row, **row["good"]} for row in rows]

    def compared(mine: Sequence[dict[str, Any]]) -> dict[str, Any]:
        one = ways[0]
        return {
            f"{one}-{other}": T.difference(mine, one, other, seed=seed)
            | {
                "better": sum(row[one] > row[other] + T.EPSILON for row in mine),
                "worse": sum(row[one] < row[other] - T.EPSILON for row in mine),
            }
            for other in ways[1:]
        }

    result = {
        "sample": made["summary"],
        **said,
        "differences": compared(rows),
        "good_differences": compared(plain),
        "by_ending": {way: by_ending(rows, clips, way) for way in ways},
    }
    if kind == "language":
        result["halves"] = {}
        for group in ("real", "bare"):
            mine = [row for row in rows if row["group"] == group]
            result["halves"][group] = {
                "clips": len(mine),
                "videos": len({row["video_id"] for row in mine}),
                "score": {way: sum(row[way] for row in mine) / len(mine) for way in ways},
                "differences": compared(mine),
            }
        result["decision"] = language_decision(
            result["differences"]["new-rules"]["difference"],
            result["halves"]["real"]["differences"]["new-rules"]["difference"],
            said["trusted"],
        )
    else:
        result["decision"] = joining_decision(
            result["differences"]["joined-alone"]["difference"], said["trusted"]
        )
    pilot.save(OUTPUT / name / "result.json", result)
    pilot.save(OUTPUT / name / "rows.json", rows)
    print(json.dumps(result, indent=1))


def stage_publish() -> None:
    """The numbers, every clip with both answers, and what the judge wrote."""
    pilot.save(
        HERE / "results-step5.json",
        {name: pilot.read(OUTPUT / name / "result.json") for name in TESTS},
    )
    rows, replies = [], []
    for name in TESTS:
        folder = OUTPUT / name
        made, passes = pilot.read(folder / "clips.json"), T.answers_of(folder)
        for clip in made["clips"] + made["controls"]:
            row: dict[str, Any] = {"test": name}
            row |= {key: clip.get(key) for key in ("id", "group", "language", "video_id", "around")}
            row["searched"] = clip["match"]["text"]
            row["cards"] = [
                {key: card.get(key) for key in ("methods", "text", "start", "end", "ended")}
                for card in clip["cards"]
            ]
            row["cut_through"] = clip.get("cut_through", [])
            row["judge"] = [answers.get(clip["id"]) for answers in passes]
            rows.append(json.dumps(row, ensure_ascii=False))
        for line in (folder / "judge-replies.jsonl").read_text(encoding="utf-8").splitlines():
            replies.append(json.dumps({"test": name, **json.loads(line)}, ensure_ascii=False))
    (HERE / "clips-step5.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (HERE / "judge-replies-step5.jsonl").write_text("\n".join(replies) + "\n", encoding="utf-8")
    print(len(rows), "clips,", len(replies), "replies")


def main(argv: Sequence[str] | None = None) -> int:
    stages = {
        "scores": stage_scores,
        "draw": stage_draw,
        "judge": stage_judge,
        "result": stage_result,
    }
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=(*stages, "publish"))
    parser.add_argument("test", nargs="?", choices=TESTS)
    args = parser.parse_args(argv)
    if (args.stage == "publish") == bool(args.test):
        parser.error("every stage but `publish` needs a test")
    if args.stage == "publish":
        stage_publish()
    else:
        stages[args.stage](args.test)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
