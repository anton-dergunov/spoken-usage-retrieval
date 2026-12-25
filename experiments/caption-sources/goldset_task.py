#!/usr/bin/env python3
"""Build the listening task of Plan 28, step 3, as a Goldset task folder.

    uv run python experiments/caption-sources/goldset_task.py
    <goldset>/bin/goldset push data/experiments/caption-sources/labelling/caption-listening

Needs the listening clips recognized (`run_step2.py recognize`). Nothing in the task says which kind
of captions a clip has, or that a clip is a repeat: names are digests, and `key.json`, which maps
them back, stays beside the task folder. Whisper's text is a separate file per clip, which the page
asks for only after the first three answers are saved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from caption_agreement import listening_order, passage_text, same_text  # noqa: E402
from run_step1 import Journal  # noqa: E402
from run_step2 import DEFAULT_OUTPUT, EXPERIMENT, load_config, read  # noqa: E402

from speech_retrieval.audio import audio_availability  # noqa: E402
from speech_retrieval.identity import video_key  # noqa: E402

TASK_ID = "caption-listening"


def digest(*parts: Any) -> str:
    return hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest()[:14]


def heard_text(clip: dict[str, Any], heard: dict[str, Any]) -> str:
    return passage_text(
        heard.get("forced", heard)["words"],
        heard["start"],
        passage=(clip["start"], clip["end"]),
        clip=(clip["clip_start"], clip["clip_end"]),
        caption=clip["text"],
        language=clip["language"],
    )


def build_items(
    clips: Sequence[dict[str, Any]],
    heard: dict[str, dict[str, Any]],
    durations: dict[str, float],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """The items as the page sees them, the text files, and the key that stays here."""
    seed, step3 = config["seed"], config["step3"]
    by_id = {clip["id"]: clip for clip in clips}
    items, texts, key = [], {}, {}
    order = listening_order(list(by_id), repeats=step3["repeated_clips"], seed=seed)
    for clip_id, copy in order:
        clip = by_id[clip_id]
        name = digest(seed, clip_id, copy)
        low = max(0.0, clip["clip_start"] - step3["wider_seconds"])
        high = min(
            durations[f"{clip['language']}/{clip['video_id']}"],
            clip["clip_end"] + step3["wider_seconds"],
        )
        other = heard_text(clip, heard[f"listen/{clip_id}"])
        text = {"text": other, "same": same_text(other, clip["text"], clip["language"])}
        text_path = f"data/t-{digest(name, text)}.json"
        audio_path = f"data/a-{digest(name, low, high)}.m4a"
        texts[text_path] = text
        segments = clip["segments"]
        items.append(
            {
                "id": name,
                "language": clip["language"],
                "text": clip["text"],
                "match": clip["match"],
                # As in the product: a line with a single time does not light up word by word.
                "timing": [
                    [item["char_start"], item["char_end"], round(item["start"] - low, 3)]
                    for item in segments
                ]
                if len(segments) > 1
                else [],
                "audio": audio_path,
                "from": round(clip["clip_start"] - low, 3),
                "to": round(clip["clip_end"] - low, 3),
                "other": text_path,
            }
        )
        key[name] = {
            "clip": clip_id,
            "copy": copy,
            "kind": clip["kind"],
            "word": clip["word"],
            "video_id": clip["video_id"],
            "channel_id": clip["channel_id"],
            "audio": audio_path,
            "audio_from": low,
            "audio_to": high,
            "whisper_text": other,
        }
    return items, texts, key


def cut_audio(source: Path, target: Path, start: float, end: float) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{end - start:.3f}",
        ]
        + ["-i", str(source), "-vn", "-map_metadata", "-1", "-c:a", "aac", "-b:a", "96k"]
        + ["-movflags", "+faststart", str(target)],
        check=True,
    )


def write_task(
    folder: Path,
    items: Sequence[dict[str, Any]],
    texts: dict[str, dict[str, Any]],
    key: dict[str, dict[str, Any]],
    source_of: Callable[[str], Path],
) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "data").mkdir(parents=True)
    shutil.copytree(HERE / "goldset_ui", folder / "ui")
    task = {
        "id": TASK_ID,
        "title": "Do the captions match the speech?",
        "description": "Listen to a short clip. Is the marked word really said, does the text match, "
        "and is it easy to understand? Then compare the text with a second version.",
        "source_repo": "spoken-usage-retrieval",
        "state": "active",
        "order": "file",
        "progress_by": "language",
        "created": "2026-12-24",
    }
    (folder / "task.json").write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
    (folder / "items.jsonl").write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items), encoding="utf-8"
    )
    for path, text in texts.items():
        (folder / path).write_text(json.dumps(text, ensure_ascii=False), encoding="utf-8")
    for name, entry in key.items():
        cut_audio(source_of(name), folder / entry["audio"], entry["audio_from"], entry["audio_to"])
    (folder.parent / "key.json").write_text(
        json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("--input", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--to", type=Path, default=EXPERIMENT / "labelling" / TASK_ID)
    args = parser.parse_args(argv)
    clips = read(args.input / "clips.json")["clips"]
    heard = Journal(args.input / "recognized.jsonl").rows
    waiting = [clip["id"] for clip in clips if f"listen/{clip['id']}" not in heard]
    if waiting:
        raise SystemExit(f"{len(waiting)} listening clips are not recognized yet")
    durations = {
        name: row["duration"]
        for name, row in Journal(args.input / "videos.jsonl").rows.items()
        if row["status"] == "ready"
    }
    items, texts, key = build_items(clips, heard, durations, load_config())
    languages = {item["id"]: item["language"] for item in items}

    def source_of(name: str) -> Path:
        language = languages[name]
        record = audio_availability(
            args.input / "audio",
            language=language,
            video_key=video_key("youtube", language, key[name]["video_id"]),
        )
        assert record.source_path is not None
        return record.source_path

    write_task(args.to, items, texts, key, source_of)
    print(f"{len(items)} items in {args.to}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
