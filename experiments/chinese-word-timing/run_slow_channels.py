#!/usr/bin/env python3
"""Second round: do the words of the slow channels light up at the right time? Stages, in order:

    download    the audio of two videos per enabled channel, one after another with pauses
    import      or take in recordings downloaded by hand into v2/incoming/
    items       freeze the passages, their words, and when each way lights them up
    align       time the passages with `mms`; qwen_align.py does it with `qwen`
    report      apply the rule of config-v2.json and write results-v2.json

    nice -n 15 uv run python experiments/chinese-word-timing/run_slow_channels.py download

The captions are a copy of the server's. Everything else stays in
data/experiments/chinese-word-timing/v2/. No Whisper, and no second download of the first round.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import statistics
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "caption-sources")]

import run_timing as first_round  # noqa: E402
from caption_agreement import caption_words, choose_stretch  # noqa: E402
from run_step1 import Journal, Refused, run_ytdlp  # noqa: E402
from slow_channels import Row, by_channel, decide, table  # noqa: E402
from word_timing import words_of  # noqa: E402

from speech_retrieval.audio_acquisition import (  # noqa: E402
    acquire_audio,
    audio_availability,
    yt_dlp_version,
)
from speech_retrieval.captions import manual_units, segments_from_files  # noqa: E402
from speech_retrieval.catalogue import load_catalogue  # noqa: E402
from speech_retrieval.identity import video_key  # noqa: E402
from speech_retrieval.word_times import pace, timed_words  # noqa: E402

ROOT = first_round.ROOT
OUTPUT = ROOT / "data/experiments/chinese-word-timing/v2"
# Recordings of the first round, which are not downloaded again. Only channels that do not decide.
EARLIER = first_round.OUTPUT
# The shared stages write where the first round's module says.
first_round.OUTPUT = OUTPUT


AUDIO_SUFFIXES = {".webm", ".m4a", ".opus", ".mp3", ".ogg", ".mp4"}


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v2.json").read_text(encoding="utf-8"))


def enabled_channels() -> list[str]:
    catalogue = load_catalogue(ROOT / "config/channels/zh.json")
    return [channel.id for channel in catalogue.channels if channel.enabled]


# ---------- videos ---------------------------------------------------------------------------


def has_audio(folder: Path, video_id: str) -> bool:
    key = video_key("youtube", "zh", video_id)
    return audio_availability(folder / "audio", language="zh", video_key=key).ready


def candidates(config: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """The cached videos of every enabled channel in a random order, with 60 seconds of each."""
    sample = config["sample"]
    found: dict[str, list[dict[str, Any]]] = {name: [] for name in enabled_channels()}
    for path in sorted((ROOT / sample["captions"]).glob("*/*/metadata.json")):
        metadata = json.loads(path.read_text(encoding="utf-8"))
        name = metadata["channel_config_id"]
        if name not in found or metadata["caption_kind"] != "manual" or not metadata["is_source"]:
            continue
        video = {
            "video_id": metadata["video_id"],
            "channel": name,
            "duration": metadata["duration"],
            "metadata": path,
            "audio": OUTPUT / "audio",
            "earlier": name in sample["only_reported"] and has_audio(EARLIER, metadata["video_id"]),
        }
        if video["earlier"]:
            video["audio"] = EARLIER / "audio"
        video["start"] = choose_stretch(
            [caption_words(first_round.captions_of(video), "manual", "zh")],
            duration=video["duration"],
            seconds=sample["stretch_seconds"],
            scored=sample["scored_middle_seconds"],
            minimum_words=sample["minimum_characters_in_middle"],
            seed=config["seed"],
            key=video["video_id"],
        )
        if video["start"] is not None:
            found[name].append(video)
    for videos in found.values():
        videos.sort(
            key=lambda v: (
                not v["earlier"],
                hashlib.sha256(f"{config['seed']}/{v['video_id']}".encode()).hexdigest(),
            )
        )
    return found


class OneByOne:
    """One call at a time, each a pause after the end of the last one, and none after a refusal."""

    def __init__(self, pause: float) -> None:
        self.pause, self.ended = pause, 0.0
        self.refusal: Refused | None = None
        self.forbidden = 0
        self.fetch = partial(run_ytdlp, timeout=1800)

    def __call__(self, arguments: Sequence[str]) -> str:
        if self.refusal:
            raise self.refusal
        time.sleep(max(0.0, self.ended + self.pause - time.monotonic()))
        try:
            return self.fetch(["--concurrent-fragments", "1", *arguments])[0]
        except Refused as error:
            self.refusal = error
            raise
        except Exception as error:
            if "403" in str(error):
                self.forbidden += 1
                # Once is one bad video. Twice without a good one in between is a pattern.
                if self.forbidden == 2:
                    self.refusal = Refused(str(error))
            raise
        finally:
            self.ended = time.monotonic()


def download(config: dict[str, Any], minutes: float) -> int:
    until = time.monotonic() + minutes * 60
    ask = OneByOne(config["download"]["pause_seconds_after_each_call"])
    journal = Journal(OUTPUT / "videos.jsonl")
    for channel, videos in candidates(config).items():
        ready = 0
        for video in videos:
            if ready == config["sample"]["videos_per_channel"]:
                break
            name = video["video_id"]
            known = journal.rows.get(name, {}).get("status")
            if known or video["earlier"]:
                ready += video["earlier"] or known == "ready"
                continue
            if time.monotonic() > until:
                print("time is up; run again to continue", flush=True)
                return 0
            url = f"https://www.youtube.com/watch?v={name}"
            began = time.monotonic()
            status, problem, size = "failed", None, None
            try:
                info = json.loads(ask(["--skip-download", "-J", url]))
                audio = acquire_audio(
                    data_dir=video["audio"],
                    language="zh",
                    video_key=video_key("youtube", "zh", name),
                    video_id=name,
                    url=url,
                    info=info,
                    runner=ask,
                    attempts=1,
                    provider_retries=1,
                    yt_dlp_version=yt_dlp_version(),
                )
                status = "ready" if audio.ready else "failed"
                problem, size = audio.error, audio.size_bytes
            except Exception as error:
                problem = str(error)
            if ask.refusal:
                print("YouTube refuses; stopped:", ask.refusal, flush=True)
                return 3
            journal.add(name, channel=channel, status=status, error=problem, bytes=size)
            if status == "ready":
                ready += 1
                ask.forbidden = 0
            print(channel, name, status, size, f"{time.monotonic() - began:.0f} s", flush=True)
        if ready < config["sample"]["videos_per_channel"]:
            print(channel, "has only", ready, "videos", flush=True)
    print("done", flush=True)
    return 0


def take_in(config: dict[str, Any]) -> None:
    """Recordings that somebody downloaded by hand into `incoming`, each with its .info.json."""
    journal = Journal(OUTPUT / "videos.jsonl")
    known = {v["video_id"]: v for videos in candidates(config).values() for v in videos}
    for path in sorted((OUTPUT / "incoming").glob("*.info.json")):
        info = json.loads(path.read_text(encoding="utf-8"))
        name = info["id"]
        if name not in known or journal.rows.get(name, {}).get("status") == "ready":
            continue
        files = [f for f in path.parent.glob(f"{name}.*") if f.suffix in AUDIO_SUFFIXES]
        if len(files) != 1:
            print(name, "has", len(files), "finished recordings", flush=True)
            continue
        chosen = [f for f in info["formats"] if f["format_id"] == info["format_id"]]

        def copy(arguments: Sequence[str], source: Path = files[0]) -> str:
            target = arguments[arguments.index("-o") + 1]
            shutil.copyfile(source, target.replace(".%(ext)s", source.suffix))
            return ""

        audio = acquire_audio(
            data_dir=known[name]["audio"],
            language="zh",
            video_key=video_key("youtube", "zh", name),
            video_id=name,
            url=f"https://www.youtube.com/watch?v={name}",
            info={**info, "formats": chosen},
            runner=copy,
            attempts=1,
            yt_dlp_version=yt_dlp_version(),
        )
        status = "ready" if audio.ready else "failed"
        channel = known[name]["channel"]
        journal.add(name, channel=channel, status=status, error=audio.error, bytes=audio.size_bytes)
        print(channel, name, status, audio.error or "", flush=True)
    for channel, videos in candidates(config).items():
        ready = sum(journal.rows.get(v["video_id"], {}).get("status") == "ready" for v in videos)
        missing = config["sample"]["videos_per_channel"] - ready
        if missing > 0 and channel not in config["sample"]["only_reported"]:
            print(channel, "still needs", missing)


def chosen_videos(config: dict[str, Any]) -> Iterator[dict[str, Any]]:
    journal = Journal(OUTPUT / "videos.jsonl").rows
    for videos in candidates(config).values():
        ready = [
            v
            for v in videos
            if v["earlier"] or journal.get(v["video_id"], {}).get("status") == "ready"
        ]
        for number, video in enumerate(ready[: config["sample"]["videos_per_channel"]]):
            yield {**video, "first_video": number == 0}


# ---------- passages -------------------------------------------------------------------------


def items_of(video: dict[str, Any], config: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Every passage that lies completely inside the 60 seconds, as the player plays it."""
    sample, start, path = config["sample"], video["start"], video["metadata"]
    clip = first_round.prepare_clip(
        video["audio"],
        language="zh",
        video_key=video_key("youtube", "zh", video["video_id"]),
        start=start,
        end=start + sample["stretch_seconds"],
    )
    for passage in segments_from_files(path, path.parent / "subtitles.raw.json3"):
        if (
            passage.clip_start < start
            or passage.clip_end > start + sample["stretch_seconds"]
            or len(words := words_of(passage.text)) < sample["minimum_words"]
        ):
            continue
        zero = passage.clip_start
        wav = OUTPUT / "clips" / f"{passage.id}.wav"
        first_round.cut_wave(clip.path, wav, zero - start, passage.clip_end - start)
        lines = [asdict(part) for part in passage.segments]
        tokens = index_words(passage.text)
        parts = timed_words(lines, tokens, slowest_pace=0.0)

        def at(chosen: list[dict[str, Any]], position: int) -> dict[str, Any]:
            return next(p for p in chosen if p["char_start"] <= position < p["char_end"])

        yield {
            "id": passage.id,
            "wav": str(wav.relative_to(OUTPUT)),
            "video": video["video_id"],
            "first_video": video["first_video"],
            "channel": video["channel"],
            "zero": zero,
            "text": passage.text,
            "words": words,
            "lines": [[ln["text"], ln["start"], ln["end"]] for ln in lines],
            "pace": [round(pace(at(lines, begin)), 3) for begin, _ in words],
            "whole": [round(at(lines, begin)["start"] - zero, 3) for begin, _ in words],
            "plain": [round(at(parts, begin)["start"] - zero, 3) for begin, _ in words],
        }


def index_words(text: str) -> list[dict[str, Any]]:
    from speech_retrieval.analysis import get_analyzer

    return [
        {"start": t.start, "end": t.end} for t in get_analyzer("zh", "jieba").analyze(text).tokens
    ]


def freeze(config: dict[str, Any]) -> None:
    path = OUTPUT / "items.json"
    if path.exists():
        raise SystemExit(f"{path} exists; delete it by hand to draw the items again")
    items = [item for video in chosen_videos(config) for item in items_of(video, config)]
    first_round.write_json(path, {"items": items})
    print(len(items), "passages from", len({item["video"] for item in items}), "videos")
    words = Counter[str]()
    for item in items:
        words[item["channel"]] += len(item["words"])
    print(words)


# ---------- report ---------------------------------------------------------------------------


def coverage(config: dict[str, Any]) -> dict[str, list[tuple[float, int]]]:
    """For every line of the cached captions its pace and its number of words, by channel."""
    found: dict[str, list[tuple[float, int]]] = {}
    for channel, videos in candidates(config).items():
        for video in videos:
            for unit in manual_units(first_round.captions_of(video)):
                line = {"text": unit.text, "start": unit.start, "end": unit.end}
                found.setdefault(channel, []).append((pace(line), len(words_of(unit.text))))
    return found


def share_timed(lines: Sequence[tuple[float, int]], limit: float) -> float:
    total = sum(words for _, words in lines)
    return round(sum(words for speed, words in lines if speed >= limit) / max(1, total), 4)


def report(config: dict[str, Any]) -> None:
    items = first_round.load_items()["items"]
    journals = {name: Journal(OUTPUT / f"aligned-{name}.jsonl").rows for name in ("mms", "qwen")}
    rows: list[Row] = []
    passages = []
    for item in items:
        starts = {
            name: first_round.model_starts(name, item, found[item["id"]])
            for name, found in journals.items()
        }
        for index in range(len(item["words"])):
            rows.append(
                Row(
                    channel=item["channel"],
                    video=item["video"],
                    first_video=item["first_video"],
                    pace=item["pace"][index],
                    whole=item["whole"][index],
                    plain=item["plain"][index],
                    models=(starts["mms"][index], starts["qwen"][index]),
                )
            )
        passages.append(
            {
                key: item[key]
                for key in ("id", "channel", "video", "first_video", "pace", "whole", "plain")
            }
            | {"words": len(item["words"]), **starts}
        )
    deciding = [row for row in rows if row.channel not in config["sample"]["only_reported"]]
    decision = decide(deciding, config)
    limit = decision["limit"]
    lines = coverage(config)
    learner = [
        x
        for name, some in lines.items()
        if name not in config["sample"]["only_reported"]
        for x in some
    ]
    paces = [(0, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 8), (8, 99)]
    results = {
        "experiment_id": config["experiment_id"],
        "config_version": config["config_version"],
        "sample": {
            "videos": len({row.video for row in rows}),
            "passages": len(items),
            "words": len(rows),
            "failed_downloads": [
                {"video": key, "channel": row["channel"], "error": row["error"]}
                for key, row in Journal(OUTPUT / "videos.jsonl").rows.items()
                if row["status"] != "ready"
            ],
        },
        "decision": decision,
        "coverage": {
            "by_limit": {name: share_timed(learner, float(name)) for name in decision["limits"]},
            "by_channel": {
                name: {
                    "median_pace": round(statistics.median(speed for speed, _ in some), 2),
                    "words": sum(words for _, words in some),
                    "timed": share_timed(some, limit) if limit is not None else None,
                }
                for name, some in lines.items()
            },
        },
        "learner_channels": table(deciding, limit, config),
        "by_channel": {name: table(some, limit, config) for name, some in by_channel(rows).items()},
        "by_pace": {
            f"{low}-{high}": table([r for r in deciding if low <= r.pace < high], None, config)
            for low, high in paces
        },
        "runs": json.loads((OUTPUT / "runs.json").read_text(encoding="utf-8")),
        "passages": passages,
    }
    first_round.write_json(HERE / "results-v2.json", results)
    brief = {key: value for key, value in results.items() if key not in {"passages", "runs"}}
    print(json.dumps(brief, ensure_ascii=False, indent=1))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=("download", "import", "items", "align", "report"))
    parser.add_argument("--minutes", type=float, default=600, help="download: stop after these")
    args = parser.parse_args(argv)
    config = load_config()
    if args.stage == "download":
        return download(config, args.minutes)
    if args.stage == "import":
        take_in(config)
    elif args.stage == "items":
        freeze(config)
    elif args.stage == "align":
        first_round.align("mms", None)
    else:
        report(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
