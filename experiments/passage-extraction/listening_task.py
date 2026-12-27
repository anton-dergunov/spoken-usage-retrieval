#!/usr/bin/env python3
"""Get the audio of the owner's clips and build the judging task as a Goldset task folder.

    uv run --no-sync python experiments/passage-extraction/listening_task.py audio
    uv run --no-sync python experiments/passage-extraction/listening_task.py build
    <goldset>/bin/goldset push data/experiments/passage-extraction/labelling/passage-cuts

Nothing in the task says which method made a card, that a clip is a repeat, or what the judge
answered: names are digests, and `key.json`, which maps them back, stays beside the task folder.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import passages as P  # noqa: E402
from run_passages import OUTPUT, all_tracks, load_config, read, save  # noqa: E402

from speech_retrieval.audio import audio_availability  # noqa: E402

TASK_ID = "passage-cuts"
#: Where audio of these videos may already be: the product's cache and earlier experiments.
AUDIO = (
    OUTPUT / "audio",
    ROOT / "data",
    ROOT / "data/experiments/caption-sources/step2/audio",
)


def audio_of(video_key: str) -> Path | None:
    for root in AUDIO:
        record = audio_availability(root, language="es", video_key=video_key)
        if record.ready and record.source_path is not None:
            return record.source_path
    return None


def refused_before(video_key: str) -> bool:
    record = audio_availability(OUTPUT / "audio", language="es", video_key=video_key)
    return record.status == "failed"


def owner_clips(
    config: dict[str, Any], ready: Any, source: str = "clips.json"
) -> list[dict[str, Any]]:
    """The first clips of each Spanish group whose video has audio, in the order of the sample."""
    chosen = []
    for group in ("unpunctuated", "punctuated"):
        mine = [clip for clip in read(OUTPUT / source)["clips"] if clip["group"] == group]
        chosen += [clip for clip in mine if ready(clip)][: config["sample"]["owner"][group]]
    return chosen


def fetch(config: dict[str, Any], limit: int | None) -> int:
    """Download what is missing, one video at a time, and stop at the first refusal."""
    sys.path.insert(0, str(ROOT / "experiments/caption-sources"))
    from run_step1 import Paced, Refused, Transient, Unreadable, run_ytdlp

    from speech_retrieval.audio_acquisition import acquire_audio, yt_dlp_version

    keys = {t.video_id: t.video_key for t in all_tracks(config)["es"]}
    path = OUTPUT / "audio-failures.json"
    failed: dict[str, str] = json.loads(path.read_text()) if path.exists() else {}
    # Two requests a video. YouTube answers 403 after 7 or 8 videos at 8 seconds apart, and after
    # 0 to 9 at 45 seconds. Running this stage again 15 minutes later carries on.
    paced = Paced(partial(run_ytdlp, timeout=900), 45)
    asked = 0
    while True:
        # The sample is enough to know the videos; Gemini's passages may still be missing.
        wanted = owner_clips(config, lambda c: c["video_id"] not in failed, "sample.json")
        todo = [clip for clip in wanted if audio_of(keys[clip["video_id"]]) is None]
        # One stubborn video must not hold up the others.
        todo.sort(key=lambda clip: refused_before(keys[clip["video_id"]]))
        print(f"{len(wanted)} clips, {len(todo)} without audio", flush=True)
        if not todo or (limit is not None and asked >= limit):
            return 0
        asked += 1
        video = todo[0]["video_id"]
        url = f"https://www.youtube.com/watch?v={video}"
        try:
            info = json.loads(paced(["--skip-download", "-J", url])[0])
            result = acquire_audio(
                data_dir=OUTPUT / "audio",
                language="es",
                video_key=keys[video],
                video_id=video,
                url=url,
                info=info,
                runner=lambda arguments: paced(arguments)[0],
                attempts=1,
                yt_dlp_version=yt_dlp_version(),
            )
            if paced.refusal:
                raise paced.refusal
            if "403" in str(result.error):
                # YouTube turns this computer away, not this video, so it stays in the sample.
                raise Refused(str(result.error))
            if not result.ready:
                failed[video] = str(result.error)[:200]
        except (Refused, Transient) as error:
            print(f"stopped: {type(error).__name__}: {str(error)[:200]}")
            return 1
        except Unreadable as error:
            failed[video] = str(error)[:200]
        save(path, failed)


def build_items(clips: Sequence[dict[str, Any]], repeats: int, seed: int, durations: Any):
    """The screens as the page sees them, and the key that stays here."""
    again = P.shuffled([clip["id"] for clip in clips], seed, "repeats")[:repeats]
    first = P.shuffled([(clip["id"], 0) for clip in clips], seed, "screens")
    # A repeat comes in the second half, and never soon after its first showing.
    early = [pair for pair in first if pair[0] in again]
    late = [pair for pair in first if pair[0] not in again]
    half = (len(first) + len(again)) // 2
    order = P.shuffled(early + late[: half - len(early)], seed, "front")
    order += P.shuffled(late[half - len(early) :] + [(name, 1) for name in again], seed, "back")
    by_id = {clip["id"]: clip for clip in clips}
    items, key = [], {}
    for clip_id, copy in order:
        clip = by_id[clip_id]
        name = P.digest(seed, "screen", clip_id, copy)[:14]
        shown = P.shuffled(range(len(clip["cards"])), seed, clip_id, copy)
        cards = [clip["cards"][index] for index in shown]
        low = max(0.0, min(card["clip_start"] for card in cards) - 4)
        high = min(durations(clip), max(card["clip_end"] for card in cards) + 4)
        audio = f"data/a-{P.digest(name, low, high)[:14]}.m4a"
        items.append(
            {
                "id": name,
                "language": clip["language"],
                "searched": clip["match"]["text"],
                "audio": audio,
                "cards": [
                    {
                        "text": card["text"],
                        "match": card["match"],
                        "from": round(card["clip_start"] - low, 3),
                        "to": round(card["clip_end"] - low, 3),
                        "seconds": round(card["end"] - card["start"], 1),
                        "timing": [[a, b, round(at - low, 3)] for a, b, at in card["timing"]],
                    }
                    for card in cards
                ],
            }
        )
        key[name] = {
            "clip": clip_id,
            "copy": copy,
            "order": shown,
            "video_id": clip["video_id"],
            "audio": audio,
            "audio_from": low,
            "audio_to": high,
        }
    return items, key


def build(config: dict[str, Any]) -> int:
    sys.path.insert(0, str(ROOT / "experiments/caption-sources"))
    from goldset_task import cut_audio  # type: ignore[attr-defined]

    found = {t.video_id: t for t in all_tracks(config)["es"]}
    clips = owner_clips(
        config, lambda clip: audio_of(found[clip["video_id"]].video_key) is not None
    )
    items, key = build_items(
        clips,
        config["sample"]["owner"]["repeats"],
        config["seed"],
        lambda clip: found[clip["video_id"]].duration or 1e9,
    )
    folder = OUTPUT / "labelling" / TASK_ID
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "data").mkdir(parents=True)
    shutil.copytree(HERE / "goldset_ui", folder / "ui")
    save(
        folder / "task.json",
        {
            "id": TASK_ID,
            "title": "Where should a passage start and end?",
            "description": "Listen to a stretch of Spanish and compare up to five ways to cut a "
            "passage out of it for a learner.",
            "source_repo": "spoken-usage-retrieval",
            "state": "active",
            "order": "file",
            "created": "2026-12-26",
        },
    )
    (folder / "items.jsonl").write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items), encoding="utf-8"
    )
    for entry in key.values():
        source = audio_of(found[entry["video_id"]].video_key)
        assert source is not None
        cut_audio(source, folder / entry["audio"], entry["audio_from"], entry["audio_to"])
    save(folder.parent / "key.json", key)
    print(f"{len(items)} screens of {len(clips)} clips in {folder}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=("audio", "build"))
    parser.add_argument("--limit", type=int, help="audio: ask YouTube for at most this many videos")
    args = parser.parse_args(argv)
    config = load_config()
    return fetch(config, args.limit) if args.stage == "audio" else build(config)


if __name__ == "__main__":
    raise SystemExit(main())
