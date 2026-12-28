#!/usr/bin/env python3
"""Plan 38: what the new cuts cost on the server, and whether short sentences should be joined.

    uv run --no-sync python experiments/better-cuts/run_cuts.py <stage>

It reads a copy of the server's captions in `data/experiments/better-cuts/server/corpora`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "passage-extraction"))

import passages as P  # noqa: E402
import run_passages as pilot  # noqa: E402

OUTPUT = ROOT / "data/experiments/better-cuts"
SERVER = OUTPUT / "server/corpora"
LANGUAGES = ("en", "es", "ru", "zh")


def server_tracks(language: str) -> list[pilot.Track]:
    return pilot.tracks(language, None, [SERVER])


# ---------- the work for the model -------------------------------------------------------------


def _model_text(track: pilot.Track) -> tuple[bool, str]:
    """Whether the new cuts need the model for this track, and what it would read."""
    units = track.units()
    punctuated = P.is_punctuated(units, track.language, track.kind)
    text, _ = P.model_text(units, lower=not punctuated)
    return track.language == "zh" or not punctuated, text


def blocks_of(tokens: int, stride: int) -> int:
    return math.ceil(max(tokens - min(510, tokens), 0) / stride) + 1


def stage_blocks() -> None:
    """Count the blocks SaT has to read, per language, and write a text to time it with."""
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(
        hf_hub_download("facebookAI/xlm-roberta-base", "tokenizer.json")
    )
    result: dict[str, Any] = {}
    longest = ""
    for language in LANGUAGES:
        found = server_tracks(language)
        with ProcessPoolExecutor(4) as pool:
            texts = list(pool.map(_model_text, found, chunksize=8))
        row: dict[str, Any] = {"videos": len(found)}
        row["hours"] = round(sum(track.duration for track in found) / 3600, 1)
        need = [(track, text) for track, (needed, text) in zip(found, texts, strict=True) if needed]
        sizes = [
            len(item.ids)
            for item in tokenizer.encode_batch([t for _, t in need], add_special_tokens=False)
        ]
        row["need_the_model"] = len(need)
        row["their_hours"] = round(sum(track.duration for track, _ in need) / 3600, 1)
        row["blocks"] = {stride: sum(blocks_of(n, stride) for n in sizes) for stride in (256, 384)}
        if language == "es":
            longest = max((text for _, text in need), key=len)
        result[language] = row
    pilot.save(OUTPUT / "blocks.json", result)
    (OUTPUT / "text.txt").write_text(longest, encoding="utf-8")
    print(json.dumps(result, indent=1))


def stage_chinese() -> None:
    """Whether the larger step cuts Chinese worse. The pilot's videos have no known sentence ends.

    So both steps are compared with a denser reading of 128, which sees every word in more context.
    """
    from providers import Sat

    settings = pilot.settings_for("zh")
    known = pilot.probabilities("zh-plain")  # the pilot's, with a step of 256
    tracks = [t for t in pilot.all_tracks(pilot.load_config())["zh"] if t.video_id in known]
    model = Sat("sat-12l-sm")
    cuts: dict[int, set[Any]] = {step: set() for step in (128, 256, 384)}
    for track in tracks:
        units = track.units()
        text, ends = P.model_text(units, lower=not P.is_punctuated(units, "zh", track.kind))
        for step, found in cuts.items():
            scores = known[track.video_id]
            if step != 256:
                model.stride = step
                values = model(text)
                scores = [float(values[end]) for end in ends]
            split = P.local_splits(units, scores, "zh", track.kind, settings)[P.SAT_PAUSE]
            groups = split(list(units), "zh", track.kind, *pilot.LIMITS)
            found.update((track.video_id, cut) for cut in P.boundaries(groups))
    result = {
        "videos": len(tracks),
        "cuts": {step: len(found) for step, found in cuts.items()},
        "f1_against_step_128": {step: P.f1(cuts[step], cuts[128])["f1"] for step in (256, 384)},
        "f1_384_against_256": P.f1(cuts[384], cuts[256])["f1"],
    }
    pilot.save(OUTPUT / "chinese-steps.json", result)
    print(result)


# ---------- short sentences --------------------------------------------------------------------


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v1.json").read_text(encoding="utf-8"))


def _cut_both_ways(task: tuple[pilot.Track, dict[str, str], dict[str, Any], int]):
    """What both ways of joining make of a video, and two occurrences drawn from it."""
    track, bands, config, turn = task
    units = track.units()
    made = {
        name: track.segments(P.pause_split(None), join_below=words)
        for name, words in config["join"].items()
    }
    rows = []
    for copy in range(config["sample"]["clips_per_video"]):
        for attempt in range(4):
            band = P.BANDS[(turn + copy + attempt) % 4]
            seed = P.digest(config["seed"], "match", track.video_id, copy, band)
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
                "group": "short-sentences",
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
    counts: dict[str, Counter[str]] = {}
    known = {(s.start, s.text) for s in made["today"]}
    for name, segments in made.items():
        counts[name] = Counter(
            passages=len(segments),
            under_6=sum(s.token_count < 6 for s in segments),
            under_8=sum(s.token_count < 8 for s in segments),
            over_25=sum(s.token_count > 25 for s in segments),
            words=sum(s.token_count for s in segments),
            new=sum((s.start, s.text) not in known for s in segments),
        )
    return rows, counts


def stage_sample() -> None:
    """Draw the clips before anybody has judged one, and count what joining changes."""
    config, path = load_config(), OUTPUT / "clips.json"
    if path.exists():
        raise SystemExit("clips.json is frozen; it is never drawn again")
    found = [t for t in server_tracks("es") if P.is_punctuated(t.units(), "es", t.kind)]
    words: Counter[str] = Counter(
        word for t in found for unit in t.units() for word, _, _ in P.words_of(unit, "es")
    )
    bands = P.frequency_bands(words, "es")
    found.sort(key=lambda t: P.digest(config["seed"], "sample", t.video_id))
    tasks = [(track, bands, config, turn) for turn, track in enumerate(found)]
    with ProcessPoolExecutor(5) as pool:
        made = list(pool.map(_cut_both_ways, tasks, chunksize=8))
    drawn = sorted((row for rows, _ in made for row in rows), key=lambda row: row["copy"])
    differ = [row for row in drawn if pilot.differs(row)]
    counts = {
        name: dict(sum((count[name] for _, count in made), Counter())) for name in config["join"]
    }
    controls = pilot.spanish_controls(pilot.load_config())[: config["sample"]["controls"]]
    summary = {"videos": len(found), "drawn": len(drawn), "differ": len(differ), "counts": counts}
    pilot.save(
        path,
        {"clips": differ[: config["sample"]["clips"]], "controls": controls, "summary": summary},
    )
    print(json.dumps(summary, indent=1))


def stage_judge() -> None:
    pilot.OUTPUT = OUTPUT
    pilot.stage_judge(load_config())


def stage_result() -> None:
    """Shares of good passages, the difference, and the decision fixed in the config."""
    config, made = load_config(), pilot.read(OUTPUT / "clips.json")
    pilot.OUTPUT = OUTPUT
    names = tuple(config["join"])
    passes = [pilot.judge_answers(number) for number in range(config["judge"]["passes"])]
    clips = [c for c in made["clips"] if all(c["id"] in answers for answers in passes)]
    rows, faults = [], {name: Counter[str]() for name in names}
    best: Counter[str] = Counter()
    for clip in clips:
        each = [P.good_by_method(clip, a[clip["id"]]["good"], names) for a in passes]
        rows.append({name: sum(one[name] for one in each) / len(each) for name in names})
        for answers in passes:
            answer = answers[clip["id"]]
            chosen = answer["best"]
            best.update(["equal"] if chosen is None else clip["cards"][chosen]["methods"])
            for card, marks in zip(clip["cards"], answer["marks"], strict=True):
                for name in card["methods"]:
                    faults[name].update(marks)
    difference = P.paired_difference(rows, "joined", "today", seed=config["seed"])
    rejected = sum(
        not any(
            a[c["id"]]["good"][[card["methods"] for card in c["cards"]].index(["shifted"])]
            for a in passes
        )
        for c in made["controls"]
        if all(c["id"] in a for a in passes)
    )
    rule = config["decision"]
    result = {
        **made["summary"],
        "judged": len(clips),
        "good": {name: sum(row[name] for row in rows) / len(rows) for name in names},
        "difference": difference,
        "best": dict(best),
        "faults": {name: dict(found) for name, found in faults.items()},
        "judge_with_itself": pilot.agreement(*passes),
        "planted_bad_cuts_rejected": f"{rejected} of {len(made['controls'])}",
        "ship": difference["difference"] >= rule["gain"]
        and difference["low"] > 0
        and rejected >= rule["controls_rejected"],
    }
    pilot.save(OUTPUT / "short-sentences.json", result)
    print(json.dumps(result, indent=1))


def stage_publish() -> None:
    """Copy what is worth committing beside this file: numbers, and every clip with its answers."""
    speed = (OUTPUT / "bench.log").read_text(encoding="utf-8").splitlines()
    models = {
        "sat-12l-sm, step 256": HERE.parent / "passage-extraction/tuning.json",
        "sat-12l-sm, step 384": OUTPUT / "sat12l-384/tuning.json",
        "sat-3l-sm, step 256": OUTPUT / "sat3l/tuning.json",
    }
    tuned = {name: pilot.read(path) for name, path in models.items()}
    results = {
        "blocks": pilot.read(OUTPUT / "blocks.json"),
        "speed_on_the_server": [json.loads(line) for line in speed if line.startswith("{")],
        "chinese_steps": pilot.read(OUTPUT / "chinese-steps.json"),
        "sentence_ends": {
            name: {"settings": found["settings"], "test": found["test"]}
            for name, found in tuned.items()
        },
        "short_sentences": pilot.read(OUTPUT / "short-sentences.json"),
    }
    pilot.save(HERE / "results.json", results)
    pilot.save(HERE / "tuning-384.json", tuned["sat-12l-sm, step 384"])
    made = pilot.read(OUTPUT / "clips.json")
    pilot.OUTPUT = OUTPUT
    passes = [pilot.judge_answers(number) for number in range(load_config()["judge"]["passes"])]
    rows = []
    for clip in made["clips"] + made["controls"]:
        row = {key: clip.get(key) for key in ("id", "group", "language", "video_id", "around")}
        row["searched"] = clip["match"]["text"]
        row["cards"] = [
            {key: card.get(key) for key in ("methods", "text", "match", "start", "end")}
            for card in clip["cards"]
        ]
        row["judge"] = [answers.get(clip["id"]) for answers in passes]
        rows.append(json.dumps(row, ensure_ascii=False))
    (HERE / "clips.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    replies = (OUTPUT / "judge-replies.jsonl").read_text(encoding="utf-8")
    (HERE / "judge-replies.jsonl").write_text(replies, encoding="utf-8")
    print(len(rows), "clips")


STAGES = {
    "blocks": stage_blocks,
    "chinese": stage_chinese,
    "sample": stage_sample,
    "judge": stage_judge,
    "result": stage_result,
    "publish": stage_publish,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=STAGES)
    STAGES[parser.parse_args(argv).stage]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
