#!/usr/bin/env python3
"""Step 3 of Plan 28: score the owner's answers from the listening task.

    uv run python experiments/caption-sources/run_step3.py collect <folder with the pulled labels>
    uv run python experiments/caption-sources/run_step3.py score     # needs only the committed file

`collect` joins the labels from Goldset with the clips and the key into `listening-answers.json`. `score` turns that
file into `results-step3.json`. The first three answers count as they were before Whisper's text appeared.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from caption_agreement import default_normalization, get_normalizer  # noqa: E402
from run_step2 import DEFAULT_OUTPUT, EXPERIMENT, load_config, read  # noqa: E402

from speech_retrieval.audio_scoring import align_sequences  # noqa: E402

ANSWERS = HERE / "listening-answers.json"
RESULTS = HERE / "results-step3.json"
QUESTIONS = ("said", "text", "easy")
SOUND_LABEL = re.compile(r"\[[^\]]*\]|\([^)]*\)|♪")
SENTENCE_MARK = re.compile(r"[.!?…]")

Clip = dict[str, Any]
Test = Callable[[Clip], bool]

#: What may count as a bad clip. The plan said "wrong or hard to understand", which leaves room, so all are shown.
FLAWS: dict[str, Test] = {
    "text is not fully right": lambda clip: clip["first"]["text"] != "yes",
    "text wrong, or not easy to understand": lambda clip: (
        clip["first"]["text"] == "no" or clip["first"]["easy"] != "yes"
    ),
    "text wrong, or cannot be understood": lambda clip: (
        clip["first"]["text"] == "no" or clip["first"]["easy"] == "no"
    ),
}


def difference(caption: str, heard: str, language: str) -> float:
    """Word differences between the two texts, per word that Whisper heard."""
    normalizer = get_normalizer(default_normalization(language))
    said, shown = normalizer.tokenize(heard), normalizer.tokenize(caption)
    wrong = sum(
        max(
            chunk.reference_end - chunk.reference_start,
            chunk.hypothesis_end - chunk.hypothesis_start,
        )
        for chunk in align_sequences(said, shown).alignment
        if chunk.operation != "equal"
    )
    return round(wrong / max(1, len(said)), 4)


def answers(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "first": value.get("first") or {name: value.get(name) for name in QUESTIONS},
        "final": {name: value.get(name) for name in QUESTIONS},
        "closer": value.get("closer"),
        "closer_filled_in": bool(value.get("closer_auto")),
        "cannot_judge": bool(value.get("cannot")),
        "note": value.get("note"),
    }


def collect(
    labels: dict[str, Any],
    key: dict[str, Any],
    clips: Iterable[dict[str, Any]],
    uploaded: dict[str, str],
) -> list[Clip]:
    by_id = {clip["id"]: clip for clip in clips}
    rows: dict[str, Clip] = {}
    for item, entry in sorted(key.items(), key=lambda pair: pair[1]["copy"]):
        given = {"item": item, **answers(labels[item]["value"])}
        if entry["copy"]:
            rows[entry["clip"]]["repeat"] = given
            continue
        clip = by_id[entry["clip"]]
        heard = entry["whisper_text"]
        rows[clip["id"]] = {
            **{name: clip[name] for name in ("id", "kind", "language", "channel_id", "video_id")},
            **{name: clip[name] for name in ("word", "match", "start", "end", "boundary")},
            "uploaded": uploaded[clip["video_id"]],
            "caption": clip["text"],
            "whisper": heard,
            "difference": difference(clip["text"], heard, clip["language"]),
            **given,
        }
    return [rows[name] for name in sorted(rows)]


def interval(count: int, total: int, z: float = 1.96) -> list[float] | None:
    """95% Wilson interval of a share."""
    if not total:
        return None
    share = count / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return [round((middle - spread) / scale, 3), round((middle + spread) / scale, 3)]


def describe(clips: Sequence[Clip]) -> dict[str, Any]:
    judged = [clip for clip in clips if not clip["cannot_judge"]]
    said = sum(clip["first"]["said"] == "yes" for clip in judged)
    closer = Counter(clip["closer"] for clip in judged)
    return {
        "clips": len(judged),
        "cannot_judge": len(clips) - len(judged),
        "videos": len({clip["video_id"] for clip in judged}),
        "channels": len({clip["channel_id"] for clip in judged}),
        **{name: dict(Counter(clip["first"][name] for clip in judged)) for name in QUESTIONS},
        "said_at_the_right_time": {
            "share": round(said / len(judged), 4) if judged else None,
            "interval": interval(said, len(judged)),
        },
        "closer": dict(closer),
        "closer_filled_in": sum(clip["closer_filled_in"] for clip in judged),
        "whisper_lead_points": round(
            100 * (closer["whisper"] - closer["captions"]) / len(judged), 1
        )
        if judged
        else None,
    }


def split(clips: Sequence[Clip], chosen: Test) -> dict[str, Any]:
    """How common each flaw is among the chosen clips and among the others, as [flawed, clips]."""
    groups = [clip for clip in clips if chosen(clip)], [clip for clip in clips if not chosen(clip)]
    result = {}
    for name, flawed in FLAWS.items():
        counts = [[sum(map(flawed, group)), len(group)] for group in groups]
        shares = [bad / size if size else 0.0 for bad, size in counts]
        result[name] = {
            "chosen": counts[0],
            "others": counts[1],
            "ratio": round(shares[0] / shares[1], 1) if shares[1] else None,
        }
    return result


def score(clips: Sequence[Clip]) -> dict[str, Any]:
    groups = {}
    for kind in ("automatic", "manual"):
        mine = [clip for clip in clips if clip["kind"] == kind]
        groups[kind] = describe(mine)
        for language in sorted({clip["language"] for clip in mine}):
            groups[f"{kind}/{language}"] = describe([c for c in mine if c["language"] == language])

    automatic = [clip for clip in clips if clip["kind"] == "automatic" and not clip["cannot_judge"]]
    quarter = {
        clip["id"]
        for clip in sorted(automatic, key=lambda clip: (-clip["difference"], clip["id"]))[
            : len(automatic) // 4
        ]
    }

    def unpunctuated(clip: Clip) -> bool:
        return not SENTENCE_MARK.search(clip["caption"])

    def before_2026(clip: Clip) -> bool:
        return clip["uploaded"] < "2026"

    repeated = [clip for clip in clips if "repeat" in clip]
    return {
        "groups": groups,
        "planned_ranking_test": split(automatic, lambda clip: clip["id"] in quarter),
        "tried_after_seeing_the_labels": {
            "no sentence mark in the clip": split(automatic, unpunctuated),
            **{
                f"no sentence mark in the clip, {language}": split(
                    [clip for clip in automatic if clip["language"] == language], unpunctuated
                )
                for language in sorted({clip["language"] for clip in automatic})
            },
            "no sentence mark in the clip, uploaded before 2026": split(
                list(filter(before_2026, automatic)), unpunctuated
            ),
            "uploaded before 2026": split(automatic, before_2026),
            **{
                f"uploaded before 2026, {language}": split(
                    [clip for clip in automatic if clip["language"] == language], before_2026
                )
                for language in sorted({clip["language"] for clip in automatic})
            },
            "sound label or bracket": split(
                automatic, lambda clip: bool(SOUND_LABEL.search(clip["caption"]))
            ),
        },
        "repeats": {
            "clips": len(repeated),
            "same_answer": {
                **{
                    name: sum(c["first"][name] == c["repeat"]["first"][name] for c in repeated)
                    for name in QUESTIONS
                },
                "closer": sum(clip["closer"] == clip["repeat"]["closer"] for clip in repeated),
            },
        },
        "answers_changed_after_the_second_text": sum(c["first"] != c["final"] for c in clips),
    }


def write(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {path}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    commands = parser.add_subparsers(dest="stage", required=True)
    joining = commands.add_parser("collect")
    joining.add_argument("labels", type=Path)
    commands.add_parser("score")
    args = parser.parse_args(argv)
    if args.stage == "collect":
        key = read(EXPERIMENT / "labelling" / "key.json")
        clips = read(DEFAULT_OUTPUT / "clips.json")["clips"]
        uploaded = {
            video["video_id"]: video["facts"]["upload_date"]
            for video in read(HERE / "results-step1.json")["videos"]
            if video["facts"].get("upload_date")
        }
        labels = read(args.labels / "caption-listening.latest.json")
        write(ANSWERS, collect(labels, key, clips, uploaded))
        return 0
    config = load_config()
    write(
        RESULTS,
        {
            "experiment_id": config["experiment_id"],
            "config_version": config["config_version"],
            "limits": config["limits"],
            **score(json.loads(ANSWERS.read_text(encoding="utf-8"))),
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
