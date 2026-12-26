#!/usr/bin/env python3
"""Do Chinese captions need forced alignment? Stages, in this order; each continues where it stopped:

    corpus      the start of the CSMSC recordings and all its time labels, about 160 MB
    download    the original audio of cached videos of the new channels (at most 10)
    recognize   Whisper on 60 seconds of each of these videos
    items       freeze the passages and sentences, their words and the reference times
    align       --system mms | xlsr-zh | qwen; qwen runs in its own environment, see qwen_align.py
    cut         cut three words out of every passage at each version's times and recognize them
    report      apply the decision rule and write results.json

    nice -n 15 uv run python experiments/chinese-word-timing/run_timing.py align --system mms

Needs the extras `alignment` and `audio-experiments`, and the ten Chinese videos of the
caption-source experiment. Results stay in data/experiments/chinese-word-timing/.
"""

from __future__ import annotations

import argparse
import json
import random
import resource
import struct
import subprocess
import sys
import time
import wave
from collections import Counter
from collections.abc import Iterator, Sequence
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "caption-sources")]

import run_step2  # noqa: E402
from caption_agreement import caption_words, choose_stretch, repeats_itself  # noqa: E402
from run_step1 import Journal, Paced, Refused, run_ytdlp  # noqa: E402
from word_timing import (  # noqa: E402
    Heard,
    choose_cut,
    decide,
    errors,
    gain_interval,
    hand_checked_starts,
    heard_characters,
    line_starts,
    locate_units,
    recognized_share,
    recognized_starts,
    shared,
    starts_from_ranges,
    summarize,
    syllable_starts,
    words_of,
)

from speech_retrieval.audio import prepare_clip  # noqa: E402
from speech_retrieval.audio_acquisition import acquire_audio, yt_dlp_version  # noqa: E402
from speech_retrieval.captions import manual_units, segments_from_files  # noqa: E402
from speech_retrieval.identity import video_key  # noqa: E402

OUTPUT = ROOT / "data/experiments/chinese-word-timing"
EARLIER = ROOT / "data/experiments/caption-sources/step2"
CAPTIONS = ROOT / "data/raw/corpora/zh"
MEMORY_LIMIT = 5 * 1024**3
RATE = 16_000
CUT_FACTS = ("text", "heard", "share", "sound_share")


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v1.json").read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def memory_used() -> int:
    """The peak so far of this process, with the GPU memory that macOS does not count in it."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    torch = sys.modules.get("torch")
    if torch is not None and torch.backends.mps.is_available():
        peak += torch.mps.driver_allocated_memory()
    return peak


# ---------- corpus ---------------------------------------------------------------------------


def fetch_corpus(config: dict[str, Any]) -> None:
    """The archive is not solid and has the labels at its end, so two parts of it are enough."""
    home, url = OUTPUT / "csmsc", config["hand_checked"]["archive"]
    home.mkdir(parents=True, exist_ok=True)
    size = 2_293_620_016
    parts = {"start.bin": f"0-{120 * 1024**2 - 1}", "end.bin": f"{size - 30 * 1024**2}-{size - 1}"}
    for name, span in parts.items():
        if not (home / name).exists():
            subprocess.run(["curl", "-sS", "-f", "-r", span, "-o", home / name, url], check=True)
    end = (home / "end.bin").read_bytes()
    first = end.index(b"PhoneLabeling\\000001.interval") - 32
    (home / "labels.rar").write_bytes((home / "start.bin").read_bytes()[:20] + end[first:])
    # The first part ends inside a recording, so tar reports an error after unpacking the rest.
    subprocess.run(["bsdtar", "-xf", home / "start.bin", "-C", home], check=False)
    subprocess.run(["bsdtar", "-xf", home / "labels.rar", "-C", home], check=True)
    print(len(list((home / "Wave").glob("*.wav"))), "recordings")


def hand_checked_items(config: dict[str, Any]) -> Iterator[dict[str, Any]]:
    home = OUTPUT / "csmsc"
    (prosody,) = (home / "ProsodyLabeling").glob("*.txt")
    texts = {
        line.split("\t")[0]: line.split("\t")[1].strip()
        for line in prosody.read_text(encoding="utf-8-sig").splitlines()
        if line and not line.startswith("\t")
    }
    names = sorted(path.stem for path in (home / "Wave").glob("*.wav"))[:-1]
    random.Random(config["seed"]).shuffle(names)
    taken, skipped = 0, 0
    for name in names:
        if taken == config["hand_checked"]["sentences"]:
            break
        text = "".join(part[1:] if i else part for i, part in enumerate(texts[name].split("#")))
        labels = (home / "PhoneLabeling" / f"{name}.interval").read_text(encoding="utf-8")
        reference = hand_checked_starts(text, syllable_starts(labels))
        if reference is None:
            skipped += 1  # an r-coloured syllable is two characters, so they do not pair
            continue
        wav = OUTPUT / "clips" / f"csmsc-{name}.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        source = str(home / "Wave" / f"{name}.wav")
        convert = ["ffmpeg", "-v", "error", "-y", "-i", source, "-ac", "1", "-ar", str(RATE)]
        subprocess.run([*convert, "-c:a", "pcm_s16le", str(wav)], check=True)
        taken += 1
        yield {
            "id": f"csmsc/{name}",
            "set": "hand",
            "wav": str(wav.relative_to(OUTPUT)),
            "text": text,
            "words": words_of(text),
            "reference": reference,
        }
    print(f"CSMSC: {taken} sentences, {skipped} passed over")


# ---------- videos ---------------------------------------------------------------------------


def source_track(folder: Path) -> tuple[dict[str, Any], Path]:
    for path in sorted(folder.glob("*/metadata.json")):
        metadata = json.loads(path.read_text(encoding="utf-8"))
        if metadata.get("is_source", True):
            return metadata, path
    raise LookupError(folder)


def new_videos(config: dict[str, Any]) -> list[dict[str, Any]]:
    wanted, taken = config["sample"], Counter[str]()
    videos = []
    for folder in sorted(path for path in CAPTIONS.iterdir() if any(path.glob("*/metadata.json"))):
        metadata, path = source_track(folder)
        channel = metadata["channel_config_id"]
        if channel in wanted["new_channels"] and taken[channel] < wanted["videos_per_new_channel"]:
            taken[channel] += 1
            videos.append(
                {
                    "video_id": metadata["video_id"],
                    "channel": channel,
                    "duration": metadata["duration"],
                    "metadata": path,
                    "audio": OUTPUT / "audio",
                }
            )
    return videos


def earlier_videos() -> list[dict[str, Any]]:
    sample = json.loads((EARLIER / "sample.json").read_text(encoding="utf-8"))["videos"]
    videos = []
    for video in sample:
        if video["language"] == "zh":
            key = video_key("youtube", "zh", video["video_id"])
            _, path = source_track(EARLIER / "captions/manual/raw/corpora/zh" / key)
            videos.append(
                {
                    "video_id": video["video_id"],
                    "channel": video["channel_id"].split("/")[1],
                    "duration": video["duration"],
                    "metadata": path,
                    "audio": EARLIER / "audio",
                }
            )
    return videos


def captions_of(video: dict[str, Any]) -> dict[str, Any]:
    path = video["metadata"].parent / "subtitles.raw.json3"
    return json.loads(path.read_text(encoding="utf-8"))


def download(config: dict[str, Any]) -> int:
    paced = Paced(partial(run_ytdlp, timeout=900), 3.0)
    journal = Journal(OUTPUT / "videos.jsonl")
    for video in new_videos(config):
        name = video["video_id"]
        if journal.rows.get(name, {}).get("status") == "ready":
            continue
        url = f"https://www.youtube.com/watch?v={name}"
        try:
            info = json.loads(paced(["--skip-download", "-J", url])[0])
            audio = acquire_audio(
                data_dir=video["audio"],
                language="zh",
                video_key=video_key("youtube", "zh", name),
                video_id=name,
                url=url,
                info=info,
                runner=lambda arguments: paced(arguments)[0],
                attempts=2,
                yt_dlp_version=yt_dlp_version(),
            )
            if paced.refusal:
                raise paced.refusal
        except Refused as error:
            print("YouTube refuses; stopped:", error)
            return 3
        status = "ready" if audio.ready else "failed"
        journal.add(name, status=status, error=audio.error, bytes=audio.size_bytes)
        print(video["channel"], name, status, audio.size_bytes, flush=True)
    return 0


def recognize(config: dict[str, Any]) -> None:
    sample, journal = config["sample"], Journal(OUTPUT / "recognized.jsonl")
    ready = Journal(OUTPUT / "videos.jsonl").rows
    whisper = run_step2.Whisper(run_step2.load_config()["step2"])
    for video in new_videos(config):
        name = video["video_id"]
        if name in journal.rows or ready.get(name, {}).get("status") != "ready":
            continue
        seconds = sample["stretch_seconds"]
        start = choose_stretch(
            [caption_words(captions_of(video), "manual", "zh")],
            duration=video["duration"],
            seconds=seconds,
            scored=seconds - 20,
            minimum_words=sample["minimum_characters_in_middle"],
            seed=config["seed"],
            key=name,
        )
        if start is None:
            journal.add(name, error="no stretch with enough speech")
            continue
        clip = stretch_clip(video, start)
        found = whisper(clip.path, None)
        journal.add(name, start=clip.effective_start, versions=whisper.versions, **found)
        print(video["channel"], name, found["detected"], found["seconds"], "s", flush=True)


def stretch_clip(video: dict[str, Any], start: float) -> Any:
    return prepare_clip(
        video["audio"],
        language="zh",
        video_key=video_key("youtube", "zh", video["video_id"]),
        start=start,
        end=start + load_config()["sample"]["stretch_seconds"],
    )


def cut_wave(source: Path, target: Path, start: float, end: float) -> float:
    """Copy a range of a 16 kHz mono recording; returns the seconds written."""
    with wave.open(str(source), "rb") as recording:
        first = max(0, min(recording.getnframes(), round(start * RATE)))
        last = max(first, min(recording.getnframes(), round(end * RATE)))
        recording.setpos(first)
        frames = recording.readframes(last - first)
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(frames)
    return len(frames) / struct.calcsize("<h") / RATE


def passage_items(config: dict[str, Any], failures: list[dict[str, str]]) -> Iterator[dict]:
    """Every passage that lies completely inside the recognized 60 seconds, as the player plays it."""
    earlier = Journal(EARLIER / "recognized.jsonl").rows
    recent = Journal(OUTPUT / "recognized.jsonl").rows
    seconds = config["sample"]["stretch_seconds"]
    for video in [*earlier_videos(), *new_videos(config)]:
        name = video["video_id"]
        heard = recent.get(name) or earlier.get(f"language/zh/{name}")
        if heard is None or "words" not in heard:
            failures.append({"video": name, "reason": (heard or {}).get("error", "no audio")})
            continue
        said = [word["word"].strip() for word in heard["words"]]
        if heard["detected"] != "zh" or repeats_itself(said) or run_step2.gave_up(heard):
            failures.append({"video": name, "reason": "no reliable text from Whisper"})
            continue
        start = heard["start"]
        clip = stretch_clip(video, start)
        lines = manual_units(captions_of(video))
        spoken = heard_characters(heard["words"], start)
        path = video["metadata"]
        for passage in segments_from_files(path, path.parent / "subtitles.raw.json3"):
            if passage.clip_start < start or passage.clip_end > start + seconds:
                continue
            words = words_of(passage.text)
            if len(words) < config["sample"]["minimum_words"]:
                continue
            wav = OUTPUT / "clips" / f"{passage.id}.wav"
            zero = passage.clip_start
            cut_wave(clip.path, wav, zero - start, passage.clip_end - start)
            nearby = heard_near(spoken, start, passage.start, passage.end)
            reference, complete = recognized_starts(passage.text, words, nearby)
            inside = [
                line for line in lines if passage.start - 0.01 <= line.start < passage.end - 0.01
            ]
            by_line = line_starts(passage.text, words, inside)
            yield {
                "id": passage.id,
                "set": "passage",
                "wav": str(wav.relative_to(OUTPUT)),
                "stretch": str(clip.path),
                "zero_in_stretch": round(zero - start, 3),
                "video": name,
                "channel": video["channel"],
                "seconds": round(passage.end - passage.start, 2),
                "line_count": len(inside),
                "text": passage.text,
                "words": words,
                "reference": [None if t is None else round(t - zero, 3) for t in reference],
                "complete": complete,
                "starts": {
                    "whole": [round(passage.start - zero, 3)] * len(words),
                    "lines": [None if t is None else round(t - zero, 3) for t in by_line],
                },
            }


def heard_near(spoken: Sequence[Heard], offset: float, begin: float, end: float) -> list[Heard]:
    """Recognized characters up to 5 seconds around the passage, by the last time before each."""
    chosen, current = [], offset
    for item in spoken:
        current = item.start if item.start is not None else current
        if begin - 5 <= current <= end + 5:
            chosen.append(item)
    return chosen


def freeze_items(config: dict[str, Any]) -> None:
    path = OUTPUT / "items.json"
    if path.exists():
        raise SystemExit(f"{path} exists; delete it by hand to draw the items again")
    failures: list[dict[str, str]] = []
    items = [*hand_checked_items(config), *passage_items(config, failures)]
    write_json(path, {"items": items, "failures": failures})
    passages = [item for item in items if item["set"] == "passage"]
    print(len(passages), "passages from", len({item["video"] for item in passages}), "videos")
    print(Counter(item["channel"] for item in passages), failures)
    timed = sum(t is not None for item in passages for t in item["reference"])
    print(timed, "of", sum(len(item["words"]) for item in passages), "words have a Whisper time")


def load_items() -> dict[str, Any]:
    return json.loads((OUTPUT / "items.json").read_text(encoding="utf-8"))


# ---------- align ----------------------------------------------------------------------------


def align(system: str, limit: int | None) -> None:
    from speech_retrieval.alignment import resolve_model
    from speech_retrieval.alignment_ctc import build_aligner

    journal = Journal(OUTPUT / f"aligned-{system}.jsonl")
    pending = [item for item in load_items()["items"] if item["id"] not in journal.rows][:limit]
    model = resolve_model("zh", profile="mms" if system == "mms" else "permissive")
    if not pending or model is None:
        print("nothing left to align")
        return
    aligner = build_aligner(model)
    for number, item in enumerate(pending, 1):
        started = time.monotonic()
        result = aligner.align(item["text"], "zh", OUTPUT / item["wav"])
        journal.add(
            item["id"],
            status=result.status,
            reason=result.reason,
            coverage=result.coverage,
            seconds=round(time.monotonic() - started, 3),
            ranges=[[g.char_start, g.char_end, g.start, g.confidence] for g in result.groups],
        )
        if memory_used() > MEMORY_LIMIT:
            raise SystemExit(f"stopped at {memory_used() / 1024**3:.1f} GB; run again to continue")
        if number % 50 == 0 or number == len(pending):
            print(f"{number}/{len(pending)}, {memory_used() / 1024**3:.1f} GB", flush=True)
    record_run(system, provenance=aligner.provenance.as_dict())


def record_run(name: str, **facts: Any) -> None:
    path = OUTPUT / "runs.json"
    runs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    runs[name] = {**facts, "peak_gb": round(memory_used() / 1024**3, 2)}
    write_json(path, runs)


def model_starts(system: str, item: dict[str, Any], row: dict[str, Any]) -> list[float | None]:
    if system == "qwen":
        ranges = locate_units(item["text"], [(unit, start) for unit, start, _ in row["units"]])
    else:
        ranges = [(first, last, start) for first, last, start, _ in row["ranges"]]
    return starts_from_ranges(item["words"], ranges)


def versions_of(config: dict[str, Any]) -> tuple[dict[str, dict[str, list]], dict[str, dict]]:
    """Every version's word starts by item, and the raw rows of the models that ran."""
    items = load_items()["items"]
    starts: dict[str, dict[str, list]] = {
        name: {item["id"]: item["starts"][name] for item in items if "starts" in item}
        for name in ("whole", "lines")
    }
    rows: dict[str, dict] = {}
    for system in config["models"]:
        journal = Journal(OUTPUT / f"aligned-{system}.jsonl")
        if not journal.rows:
            continue
        rows[system] = journal.rows
        starts[system] = {
            item["id"]: model_starts(system, item, journal.rows[item["id"]]) for item in items
        }
    return starts, rows


# ---------- cut ------------------------------------------------------------------------------


def cut(config: dict[str, Any], limit: int | None, controls: bool) -> None:
    import mlx.core
    import mlx_whisper

    rules = config["cuts"]
    journal = Journal(OUTPUT / "cuts.jsonl")
    items = [item for item in load_items()["items"] if item["set"] == "passage"]
    starts: dict[str, dict[str, list]] = {} if controls else versions_of(config)[0]
    starts.pop("whole", None)
    pending = []
    for item in items:
        first = choose_cut(
            item["text"],
            item["words"],
            item["reference"],
            item["complete"],
            rules,
            f"{config['seed']}/{item['id']}",
        )
        if first is None:
            continue
        after = first + rules["words"]
        text = item["text"][item["words"][first][0] : item["words"][after - 1][1]]
        truth = (item["reference"][first], item["reference"][after])
        shift = rules["control_shift_seconds"]
        spans = {"whisper": truth, "shifted": (truth[0] + shift, truth[1] + shift)}
        spans |= {name: (s[item["id"]][first], s[item["id"]][after]) for name, s in starts.items()}
        for name, span in spans.items():
            if f"{name}/{item['id']}" not in journal.rows:
                pending.append((name, item, text, span))
    mlx.core.set_cache_limit(256 * 1024**2)
    begun = time.monotonic()
    for number, (name, item, text, (start, end)) in enumerate(pending[:limit], 1):
        heard = ""
        if start is not None and end is not None and end > start:
            wav = OUTPUT / "clips" / "cut.wav"
            zero, margin = item["zero_in_stretch"], rules["margin_seconds"]
            cut_wave(Path(item["stretch"]), wav, zero + start - margin, zero + end + margin)
            heard = mlx_whisper.transcribe(
                str(wav),
                path_or_hf_repo=rules["recognizer"],
                language="zh",
                temperature=0.0,
                condition_on_previous_text=False,
                without_timestamps=True,
            )["text"].strip()
            mlx.core.clear_cache()
        journal.add(
            f"{name}/{item['id']}",
            text=text,
            heard=heard,
            start=start,
            end=end,
            share=recognized_share(text, heard),
            sound_share=sound_share(text, heard),
        )
        if number % 20 == 0 or number == min(len(pending), limit or len(pending)):
            minutes = (time.monotonic() - begun) / 60
            memory = mlx.core.get_peak_memory() / 1024**3
            print(f"{number}/{len(pending)}, {minutes:.1f} min, {memory:.1f} GB", flush=True)
    print(json.dumps(cut_counts(journal, rules), indent=1))


def sound_share(expected: str, heard: str) -> float:
    """The same by toneless syllable: a wrong character with the right sound is not a timing error."""
    from pypinyin import lazy_pinyin

    return shared(*(lazy_pinyin(text, errors="ignore") for text in (expected, heard)))


def cut_counts(journal: Journal, rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for key, row in journal.rows.items():
        groups.setdefault(key.rsplit("/", 1)[0], []).append(row)
    limit = rules["recognized_share"]
    return {
        name: {
            "cuts": len(rows),
            "recognized": sum(row["share"] >= limit for row in rows),
            "recognized_by_sound": sum(row["sound_share"] >= limit for row in rows),
            "mean_share": round(sum(row["share"] for row in rows) / len(rows), 3),
        }
        for name, rows in groups.items()
    }


# ---------- report ---------------------------------------------------------------------------


def against_agreeing_models(
    passages: Sequence[dict[str, Any]],
    starts: dict[str, dict[str, list]],
    tolerances: Sequence[float],
    agreement: float = 0.15,
) -> dict[str, Any]:
    """Added after the results were read, so the decision does not use it.

    Whisper's own times turned out to be the least exact ones here. The two models that did best on
    hand-checked times are a better reference, on the words where they agree.
    """
    found: dict[str, list[float | None]] = {"lines": [], "xlsr-zh": [], "whisper": []}
    channels: dict[str, list[float | None]] = {}
    words = agreed = 0
    for item in passages:
        pairs = zip(starts["mms"][item["id"]], starts["qwen"][item["id"]], strict=True)
        for index, (left, right) in enumerate(pairs):
            words += 1
            if left is None or right is None or abs(left - right) > agreement:
                continue
            agreed += 1
            middle = (left + right) / 2
            for name in ("lines", "xlsr-zh"):
                start = starts[name][item["id"]][index]
                found[name].append(None if start is None else round(start - middle, 3))
            channels.setdefault(item["channel"], []).append(found["lines"][-1])
            if item["reference"][index] is not None:
                found["whisper"].append(round(item["reference"][index] - middle, 3))
    return {
        "agreement_seconds": agreement,
        "words": words,
        "agreed": agreed,
        **{name: summarize(values, tolerances) for name, values in found.items()},
        "lines_by_channel": {
            name: summarize(values, tolerances) for name, values in sorted(channels.items())
        },
    }


def report(config: dict[str, Any]) -> None:
    frozen = load_items()
    items = frozen["items"]
    starts, rows = versions_of(config)
    tolerances, limit = config["tolerances_seconds"], config["decision"]["tolerance_seconds"]
    passages = [item for item in items if item["set"] == "passage"]
    sentences = [item for item in items if item["set"] == "hand"]

    def of(system: str, chosen: Sequence[dict[str, Any]]) -> list[float | None]:
        return [
            value
            for item in chosen
            for value in errors(starts[system][item["id"]], item["reference"])
        ]

    hand_checked = {name: summarize(of(name, sentences), tolerances) for name in rows}
    against = {name: summarize(of(name, passages), tolerances) for name in starts}
    channels = sorted({item["channel"] for item in passages})
    by_channel = {
        channel: {
            name: summarize(of(name, [i for i in passages if i["channel"] == channel]), tolerances)
            for name in starts
        }
        for channel in channels
    }
    gains = {}
    for name in rows:
        pairs = [
            (item["video"], *(e is not None and abs(e) <= limit for e in pair))
            for item in passages
            for pair in zip(
                errors(starts[name][item["id"]], item["reference"]),
                errors(starts["lines"][item["id"]], item["reference"]),
                strict=True,
            )
        ]
        gains[name] = gain_interval(pairs, seed=config["seed"])
    journal = Journal(OUTPUT / "cuts.jsonl")
    cuts = cut_counts(journal, config["cuts"])
    results = {
        "experiment_id": config["experiment_id"],
        "config_version": config["config_version"],
        "sample": {
            "sentences": len(sentences),
            "passages": len(passages),
            "videos": len({item["video"] for item in passages}),
            "passage_words": sum(len(item["words"]) for item in passages),
            "failures": frozen["failures"],
        },
        "decision": decide(
            hand_checked,
            against,
            gains,
            {name: row["recognized"] for name, row in cuts.items()},
            config["decision"],
            config["models"],
        ),
        "hand_checked": hand_checked,
        "against_whisper": against,
        "gain_over_lines": gains,
        "cuts": cuts,
        "by_channel": by_channel,
        "after_the_fact": against_agreeing_models(passages, starts, tolerances),
        "runs": json.loads((OUTPUT / "runs.json").read_text(encoding="utf-8")),
        "seconds": {
            name: {
                "computing": round(sum(row["seconds"] for row in found.values()), 1),
                "failed": sum(row.get("status") == "failed" for row in found.values()),
            }
            for name, found in rows.items()
        },
        "passages": [
            {
                "id": item["id"],
                "video": item["video"],
                "channel": item["channel"],
                "seconds": item["seconds"],
                "lines": item["line_count"],
                "words": len(item["words"]),
                "errors": {name: of(name, [item]) for name in starts},
                "cut": {
                    name: {key: journal.rows[f"{name}/{item['id']}"][key] for key in CUT_FACTS}
                    for name in cuts
                    if f"{name}/{item['id']}" in journal.rows
                },
            }
            for item in passages
        ],
    }
    write_json(HERE / "results.json", results)
    brief = {key: value for key, value in results.items() if key not in {"passages", "runs"}}
    print(json.dumps(brief, ensure_ascii=False, indent=1))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    stages = ("corpus", "download", "recognize", "items", "align", "cut", "report")
    parser.add_argument("stage", choices=stages)
    parser.add_argument("--system", choices=("mms", "xlsr-zh"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--controls", action="store_true", help="cut: only the two known cases")
    args = parser.parse_args(argv)
    config = load_config()
    if args.stage == "corpus":
        fetch_corpus(config)
    elif args.stage == "download":
        return download(config)
    elif args.stage == "recognize":
        recognize(config)
    elif args.stage == "items":
        freeze_items(config)
    elif args.stage == "align":
        if args.system is None:
            parser.error("align needs --system; qwen has its own script")
        align(args.system, args.limit)
    elif args.stage == "cut":
        cut(config, args.limit, args.controls)
    else:
        report(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
