#!/usr/bin/env python3
"""Draw the owner's clips and build the judging task as a Goldset task folder.

    uv run --no-sync python evaluation/clips-v1/owner_task.py
    <goldset>/bin/goldset push data/evaluation/clips-v1/labelling/judged-clips

Needs every clip judged. Nothing in the task says what the judge answered, how a clip was drawn or
where search ranked it: names are digests, and `key.json`, which maps them back, stays outside.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from typing import Any

from run_clips import (
    CANDIDATES,
    HERE,
    JUDGEMENTS,
    OUTPUT,
    ROOT,
    WORDS,
    answers_of,
    differ,
    digest,
    load_config,
    prompt_version,
    read,
    read_lines,
    save,
    save_lines,
    shuffled,
)

TASK_ID = "judged-clips"
VIDEO = (
    "video_key",
    "provider",
    "id",
    "url",
    "title",
    "channel_id",
    "channel",
    "source_language",
    "varieties",
    "regions",
    "speech_style",
    "duration",
    "thumbnail",
    "track_id",
    "caption_kind",
    "caption_language",
)


def draw(
    clips: Sequence[Mapping[str, Any]],
    unsure: set[str],
    sizes: Mapping[str, int],
    seed: int,
) -> dict[str, str]:
    """Clip IDs with how they were drawn.

    The random clips measure the judge, one half (`random-a`) also to improve its prompt if it
    fails, the other (`random-b`) then to check that. The unsure ones are
    where its two passes differed, so a label teaches most.
    """
    names = shuffled(sorted(clip["id"] for clip in clips), seed, "owner")
    drawn = {
        name: "random-a" if place % 2 else "random-b"
        for place, name in enumerate(names[: sizes["random"]])
    }
    rest = [name for name in names[sizes["random"] :] if name in unsure]
    return drawn | dict.fromkeys(rest[: sizes["unsure"]], "unsure")


def build_items(
    clips: Mapping[str, Mapping[str, Any]],
    words: Mapping[str, Mapping[str, Any]],
    drawn: Mapping[str, str],
    seed: int,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    """The screens as the page sees them, and the key that stays here."""
    items, key = [], {}
    for name in shuffled(sorted(drawn), seed, "screens"):
        clip = clips[name]
        word = words[clip["word"]]
        screen = digest(seed, "screen", name)[:14]
        shown = ("sentence", "match", "sentence_start", "sentence_end", "clip_start", "clip_end")
        items.append(
            {
                "id": screen,
                "word": word["headword"],
                "meanings": [
                    {
                        "number": meaning["number"],
                        "label": ", ".join(meaning["glosses"][:3]),
                        "definition": meaning["definition"],
                    }
                    for meaning in word["meanings"]
                ],
                "clip": {
                    "segment_id": screen,
                    "source_language": clip["video"]["source_language"],
                    **{field: clip[field] for field in (*shown, "segments")},
                    "video": {field: clip["video"][field] for field in VIDEO},
                },
            }
        )
        key[screen] = {"clip": name, "draw": drawn[name]}
    return items, key


def main() -> int:
    config = load_config()
    prompt = (HERE / "judge-prompt.md").read_text(encoding="utf-8")
    known = answers_of(read_lines(JUDGEMENTS), prompt_version(config, prompt))
    clips = {row["id"]: row for row in read_lines(CANDIDATES) if row["draw"] in ("first", "others")}
    if any(len(known.get(name, [])) < 2 for name in clips):
        raise SystemExit("some clips have no answer yet: run `judge` first")
    folder = OUTPUT / "labelling" / TASK_ID
    key_path = OUTPUT / "labelling/key.json"
    # Drawn once: building the page again must not change which clips the owner sees.
    if key_path.exists():
        drawn = {entry["clip"]: entry["draw"] for entry in read(key_path).values()}
    else:
        unsure = {name for name in clips if differ(known[name][:2])}
        drawn = draw(list(clips.values()), unsure, config["owner"], config["seed"])
        print(f"{len(unsure)} of {len(clips)} clips got different answers")
    words = {row["word"]: row for row in read(WORDS)["words"]}
    items, key = build_items(clips, words, drawn, config["seed"])
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "ui").mkdir(parents=True)
    shutil.copy(HERE / "goldset_ui/index.html", folder / "ui")
    subprocess.run(
        [
            str(ROOT / "web/node_modules/.bin/vite"),
            "build",
            "--config",
            str(HERE / "goldset_ui/vite.config.mjs"),
        ],
        env={**os.environ, "OUT": str(folder / "ui")},
        cwd=ROOT / "web",
        check=True,
    )
    save(
        folder / "task.json",
        {
            "id": TASK_ID,
            "title": "Is this clip a good example?",
            "description": "Hear a short Spanish clip, say which meaning the word has in it, and "
            "whether it is a good example for a learner.",
            "source_repo": "spoken-usage-retrieval",
            "state": "active",
            "order": "file",
            "created": "2026-12-28",
        },
    )
    save_lines(folder / "items.jsonl", items)
    save(key_path, key)
    size = (folder / "items.jsonl").stat().st_size
    print(f"{len(items)} screens in {folder}, {json.dumps(size)} bytes of items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
