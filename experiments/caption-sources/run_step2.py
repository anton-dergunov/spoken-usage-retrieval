#!/usr/bin/env python3
"""Steps 2 and 3 of Plan 28: compare captions with recognized speech, and choose the listening clips.

Stages, in this order; each continues where it stopped:
    sample      freeze the videos (no network)
    download    captions and original audio of these videos; exit code 3 when YouTube refuses
    clips       freeze the listening clips and all 60-second stretches, before anything is recognized
    recognize   run Whisper on the stretches, the listening clips first
    score       compare the captions with Whisper; the numbers go to a file and are not printed

    nice -n 15 uv run python experiments/caption-sources/run_step2.py recognize --limit 10

The numbers of step 2 stay in the ignored output directory until the owner has labelled step 3.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from caption_agreement import (  # noqa: E402
    around,
    caption_words,
    choose_clips,
    choose_stretch,
    compare,
    in_turn,
    lookup_words,
    recognized_words,
    repeats_itself,
    spread,
    summarize,
)
from caption_sources import (  # noqa: E402
    AUTOMATIC,
    BOTH,
    CREATOR,
    classify,
    primary,
    video_facts,
)
from run_step1 import (  # noqa: E402
    Journal,
    Paced,
    Refused,
    Transient,
    Unreadable,
    run_ytdlp,
    work,
)

from speech_retrieval.acquisition import (  # noqa: E402
    CaptionTrack,
    _download_track,
    _provider_language,
    _valid_cache,
)
from speech_retrieval.audio import prepare_clip  # noqa: E402
from speech_retrieval.audio_acquisition import acquire_audio, yt_dlp_version  # noqa: E402
from speech_retrieval.audio_scoring import CHARACTER_SCORED_LANGUAGES  # noqa: E402
from speech_retrieval.catalogue import load_catalogue  # noqa: E402
from speech_retrieval.identity import video_key  # noqa: E402
from speech_retrieval.indexing import build_index  # noqa: E402
from speech_retrieval.search import Corpus  # noqa: E402
from speech_retrieval.text import normalize_token  # noqa: E402

EXPERIMENT = ROOT / "data/experiments/caption-sources"
DEFAULT_OUTPUT = EXPERIMENT / "step2"
STEP1_CAPTIONS = EXPERIMENT / "step1/captions"
KINDS = ("automatic", "manual")


def load_config() -> dict[str, Any]:
    return json.loads((HERE / "config-v1.json").read_text(encoding="utf-8"))


def write_frozen(path: Path, payload: dict[str, Any]) -> str:
    """Write a sample once. A frozen sample is never replaced silently."""
    if path.exists():
        raise SystemExit(f"{path} exists; delete it by hand to draw a new sample")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode()).hexdigest()


def read(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"{path} is missing; run the earlier stage first")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------- sample ---------------------------------------------------------------------------


def draw_sample(
    videos: Sequence[dict[str, Any]], durations: dict[str, float], config: dict[str, Any]
) -> dict[str, Any]:
    """Every video with the caption kinds it is needed for, and what it is needed for."""
    seed, step2, step3 = config["seed"], config["step2"], config["step3"]
    low, high = step2["video_seconds"]
    pool = [
        row
        for row in videos
        if row["kept"] and low <= durations.get(f"{row['channel_id']}/{row['video_id']}", 0) <= high
    ]
    both = [row for row in pool if row["group"] == BOTH]
    recognized = [row for row in pool if row["group"] in {BOTH, AUTOMATIC}]
    creator_only = [row for row in pool if row["group"] == CREATOR]
    main = in_turn(
        both,
        step2["main_languages"],
        step2["videos_with_both"],
        step2["videos_per_channel"],
        seed,
    )
    needs: dict[tuple[str, str], dict[str, Any]] = {}

    def need(row: dict[str, Any], use: str, kinds: Sequence[str]) -> None:
        key = (row["language"], row["video_id"])
        entry = needs.setdefault(
            key,
            {
                "language": row["language"],
                "channel_id": row["channel_id"],
                "video_id": row["video_id"],
                "group": row["group"],
                "text_languages": row.get("text_languages"),
                "duration": durations[f"{row['channel_id']}/{row['video_id']}"],
                "uses": [],
                "kinds": [],
            },
        )
        entry["uses"].append(use)
        entry["kinds"] = sorted({*entry["kinds"], *kinds})

    for row in main:
        need(row, "main", KINDS)
    for language in sorted({row["language"] for row in pool} - set(step3["automatic_clips"])):
        by_creator = language in step2["creator_only_languages"]
        rows = [
            r for r in (creator_only if by_creator else recognized) if r["language"] == language
        ]
        for row in spread(
            rows, step2["stretches_per_other_language"], step2["videos_per_channel"], seed
        ):
            need(row, "language", ["manual" if by_creator else "automatic"])
    for language in step3["automatic_clips"]:
        rows = [row for row in recognized if row["language"] == language]
        for row in spread(rows, step3["videos_per_language"], 2, seed):
            need(row, "listen_automatic", ["automatic"])
    for language in step3["creator_clips_by_language"]:
        rows = [row for row in both if row["language"] == language]
        for row in spread(rows, step3["videos_per_language"], 3, seed):
            need(row, "listen_manual", ["manual"])
    return {
        "seed": seed,
        "videos": sorted(needs.values(), key=lambda v: (v["language"], v["video_id"])),
    }


# ---------- download -------------------------------------------------------------------------


def choose_track(facts: dict[str, Any], kind: str, language: str) -> str | None:
    """The recognized or creator track of the original speech, never a translation."""
    target = primary(language)
    if kind == "manual":
        keys = [k for k in facts["creator"] if primary(_provider_language(k)) == target]
        return sorted(keys, key=lambda k: (k != language, k))[0] if keys else None
    keys = [k for k in facts["recognized"] if primary(_provider_language(k)) == target]
    # A wrong label (Chinese speech declared English) leaves one recognized track in another name.
    keys = keys or list(facts["recognized"])
    return sorted(keys, key=lambda k: (not k.endswith("-orig"), k))[0] if keys else None


def captions_root(output: Path, kind: str) -> Path:
    return output / "captions" / kind / "raw" / "corpora"


def copy_cached_track(
    cache: Path, target: Path, *, language: str, key: str, kind: str, track: str
) -> bool:
    """Take a track the Acervo server already has, if it is exactly the wanted one."""
    for metadata_path in (cache / language / key).glob("*/metadata.json"):
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if (
            metadata.get("caption_kind") == kind
            and metadata.get("caption_language") == track
            and _valid_cache(metadata_path.parent, source_language=language, expected_video_key=key)
        ):
            shutil.copytree(metadata_path.parent, target / metadata_path.parent.name)
            return True
    return False


def download_video(
    video: dict[str, Any],
    output: Path,
    paced: Paced,
    videos: Journal,
    catalogues: dict[str, Any],
    caption_cache: Path | None,
) -> None:
    language, video_id = video["language"], video["video_id"]
    name = f"{language}/{video_id}"
    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        raw, log = paced(["--skip-download", "-J", url])
    except Unreadable as error:
        videos.add(name, status="failed", stage="metadata", error=str(error)[:300])
        return
    info = json.loads(raw)
    facts = video_facts(info, log)
    group, reason = classify(facts, language, video["text_languages"])
    record: dict[str, Any] = {"group": group, "reason": reason, "facts": facts, "tracks": {}}
    key = video_key("youtube", language, video_id)
    catalogue = catalogues[language]
    channel = next(c for c in catalogue.channels if f"{language}/{c.id}" == video["channel_id"])

    def runner(arguments: Sequence[str]) -> str:
        """Serve a caption file that step 1 already read; everything else goes to YouTube."""
        if "--sub-langs" in arguments:
            wanted = arguments[arguments.index("--sub-langs") + 1]
            saved = STEP1_CAPTIONS / f"{video_id}.{wanted}.json3"
            if saved.exists():
                template = Path(arguments[arguments.index("-o") + 1])
                shutil.copy(saved, template.parent / f"caption.{wanted}.json3")
                return ""
        return paced(arguments)[0]

    for kind in video["kinds"]:
        track = choose_track(facts, kind, language)
        if track is None:
            videos.add(name, status="failed", stage=f"{kind} captions", error=reason, **record)
            return
        target = captions_root(output, kind) / language / key
        present = target.exists() and any(target.iterdir())
        source = "earlier run" if present else "server"
        try:
            if not present and not (
                caption_cache
                and copy_cached_track(
                    caption_cache, target, language=language, key=key, kind=kind, track=track
                )
            ):
                source = "youtube"
                _download_track(
                    track=CaptionTrack(kind, track),
                    is_source=True,
                    info=info,
                    candidate={"id": video_id, "url": url, "title": video_id},
                    channel=channel,
                    catalogue=catalogue,
                    video_dir=target,
                    stable_video_key=key,
                    raw_root=captions_root(output, kind),
                    runner=runner,
                )
        except (Refused, Transient):
            raise
        except Exception as error:  # noqa: BLE001 - recorded against the video, never hidden
            videos.add(
                name, status="failed", stage=f"{kind} captions", error=str(error)[:300], **record
            )
            return
        record["tracks"][kind] = {"track": track, "source": source}
    audio = acquire_audio(
        data_dir=output / "audio",
        language=language,
        video_key=key,
        video_id=video_id,
        url=url,
        info=info,
        runner=lambda arguments: paced(arguments)[0],
        attempts=2,
        yt_dlp_version=yt_dlp_version(),
    )
    if paced.refusal:
        raise paced.refusal
    if not audio.ready:
        videos.add(name, status="failed", stage="audio", error=audio.error, **record)
        return
    videos.add(name, status="ready", duration=audio.duration, bytes=audio.size_bytes, **record)


# ---------- clips ----------------------------------------------------------------------------


def track_payload(output: Path, kind: str, language: str, video_id: str) -> dict[str, Any]:
    folder = captions_root(output, kind) / language / video_key("youtube", language, video_id)
    (path,) = folder.glob("*/subtitles.raw.json3")
    return json.loads(path.read_text(encoding="utf-8"))


def small_index(output: Path, kind: str, videos: Sequence[dict[str, Any]]) -> Corpus:
    """An index of these videos only, with captions of one kind, built as the product builds it."""
    home = output / "index" / kind
    raw = home / "raw" / "corpora"
    shutil.rmtree(raw, ignore_errors=True)
    for video in videos:
        key = video_key("youtube", video["language"], video["video_id"])
        link = raw / video["language"] / key
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to((captions_root(output, kind) / video["language"] / key).resolve())
    build_index(data_dir=home, analyzer="simplemma")
    return Corpus(home, ROOT / "config/channels")


def draw_clips(
    output: Path, sample: dict[str, Any], ready: Journal, config: dict[str, Any]
) -> list[dict[str, Any]]:
    import simplemma

    step3, seed = config["step3"], config["seed"]
    channels = {(v["language"], v["video_id"]): v["channel_id"] for v in sample["videos"]}
    clips: list[dict[str, Any]] = []
    for kind, wanted in (
        ("automatic", step3["automatic_clips"]),
        ("manual", step3["creator_clips_by_language"]),
    ):
        videos = [
            video
            for video in sample["videos"]
            if f"listen_{kind}" in video["uses"]
            and ready.rows.get(f"{video['language']}/{video['video_id']}", {}).get("status")
            == "ready"
        ]
        with small_index(output, kind, videos) as corpus:
            for language, count in wanted.items():
                lemmas = {
                    token["lemma"]
                    for line in gzip.decompress(
                        (
                            output
                            / "index"
                            / kind
                            / "derived/corpora"
                            / language
                            / "segments.jsonl.gz"
                        ).read_bytes()
                    )
                    .decode()
                    .splitlines()
                    for token in json.loads(line)["analysis"]["tokens"]
                    if token["lemma"]
                }

                def top(word: str, language: str = language, kind: str = kind) -> dict | None:
                    found = corpus.search(word, source_language=language, limit=1).results
                    if not found:
                        return None
                    hit = found[0].model_dump(mode="json")
                    return {
                        "kind": kind,
                        "language": language,
                        "video_id": hit["video"]["id"],
                        "channel_id": channels[language, hit["video"]["id"]],
                        "segment_id": hit["segment_id"],
                        "text": hit["sentence"],
                        "match": [hit["match"]["char_start"], hit["match"]["char_end"]],
                        "start": hit["sentence_start"],
                        "end": hit["sentence_end"],
                        "clip_start": hit["clip_start"],
                        "clip_end": hit["clip_end"],
                        "boundary": hit["boundary"]["reason"],
                        "segments": hit["segments"],
                    }

                clips += choose_clips(
                    lookup_words(
                        lemmas,
                        language,
                        minimum_letters=step3["minimum_word_letters"],
                        seed=seed,
                        known=partial(simplemma.is_known, lang=language),
                    ),
                    top,
                    wanted=count,
                    per_video=step3["clips_per_video"],
                    taken=[clip for clip in clips if clip["language"] == language],
                )
    for clip in clips:
        clip["id"] = f"{clip['kind']}/{clip['language']}/{clip['segment_id']}"
    return clips


def draw_stretches(
    output: Path,
    sample: dict[str, Any],
    ready: Journal,
    clips: Sequence[dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The stretches to recognize, the listening clips first, and what has no usable stretch."""
    step2 = config["step2"]
    seconds, scored = step2["recognized_seconds"], step2["scored_seconds"]
    stretches: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for clip in clips:
        duration = ready.rows[f"{clip['language']}/{clip['video_id']}"]["duration"]
        stretches.append(
            {
                "id": f"listen/{clip['id']}",
                "use": f"listen_{clip['kind']}",
                "language": clip["language"],
                "video_id": clip["video_id"],
                "channel_id": clip["channel_id"],
                "kinds": [clip["kind"]],
                "start": around(
                    clip["clip_start"], clip["clip_end"], duration=duration, seconds=seconds
                ),
            }
        )
    for use in ("main", "language"):
        for video in sample["videos"]:
            if use not in video["uses"]:
                continue
            language, video_id = video["language"], video["video_id"]
            row = ready.rows.get(f"{language}/{video_id}", {})
            name = f"{use}/{language}/{video_id}"
            if row.get("status") != "ready":
                missing.append({"id": name, "reason": row.get("stage", "not downloaded")})
                continue
            by_creator = language in step2["creator_only_languages"]
            kinds = list(KINDS) if use == "main" else ["manual" if by_creator else "automatic"]
            characters = primary(language) in CHARACTER_SCORED_LANGUAGES
            start = choose_stretch(
                [
                    caption_words(track_payload(output, kind, language, video_id), kind, language)
                    for kind in kinds
                ],
                duration=row["duration"],
                seconds=seconds,
                scored=scored,
                minimum_words=step2[
                    "minimum_scored_characters" if characters else "minimum_scored_words"
                ],
                seed=config["seed"],
                key=name,
            )
            if start is None:
                missing.append({"id": name, "reason": "no stretch with enough speech"})
                continue
            stretches.append(
                {
                    "id": name,
                    "use": use,
                    "language": language,
                    "video_id": video_id,
                    "channel_id": video["channel_id"],
                    "kinds": kinds,
                    "start": start,
                }
            )
    return stretches, missing


# ---------- recognize ------------------------------------------------------------------------


class Whisper:
    """Whisper on the GPU of an Apple computer. It decodes greedily: this backend has no beam search."""

    def __init__(self, step2: dict[str, Any]) -> None:
        import mlx.core
        import mlx_whisper

        settings = step2["asr_settings"]
        # A pass that repeats itself is decoded again at the next, higher temperature.
        self.settings = {
            **settings,
            "temperature": tuple(settings["temperature"]),
            "path_or_hf_repo": step2["asr_weights"],
        }
        self.run = mlx_whisper.transcribe
        # Freed GPU memory is otherwise kept for reuse, and grew past 6 GB in a long run.
        mlx.core.set_cache_limit(256 * 1024**2)
        self.free_memory = mlx.core.clear_cache
        self.set_seed = mlx.core.random.seed
        self.memory = mlx.core.get_active_memory
        self.versions = {name: version(name) for name in ("mlx-whisper", "mlx")}

    def __call__(
        self, path: Path, language: str | None, single_pass: bool = False
    ) -> dict[str, Any]:
        started = time.monotonic()
        self.set_seed(0)
        settings = dict(self.settings)
        if single_pass:
            settings |= {"temperature": 0.0, "compression_ratio_threshold": None}
        found = self.run(str(path), language=language, **settings)
        self.free_memory()
        segments = found["segments"]
        return {
            "detected": found["language"],
            "text": found["text"].strip(),
            "segments": [
                {
                    "start": round(segment["start"], 2),
                    "end": round(segment["end"], 2),
                    "temperature": segment["temperature"],
                    "avg_logprob": round(segment["avg_logprob"], 3),
                    "no_speech_prob": round(segment["no_speech_prob"], 3),
                    "compression_ratio": round(segment["compression_ratio"], 2),
                }
                for segment in segments
            ],
            "words": [
                {
                    "word": word["word"],
                    "start": round(float(word["start"]), 2),
                    "end": round(float(word["end"]), 2),
                    "p": round(float(word["probability"]), 3),
                }
                for segment in segments
                for word in segment.get("words", [])
            ],
            "seconds": round(time.monotonic() - started, 1),
        }


def gave_up(row: dict[str, Any]) -> bool:
    """Whether Whisper rejected every pass and kept the last, most random one."""
    return any(item["temperature"] >= 1 for item in row["segments"])


def heard_words(row: dict[str, Any]) -> list[str]:
    return [word["word"].strip() for word in row["words"]]


def recognize(
    stretches: Sequence[dict[str, Any]],
    output: Path,
    journal: Journal,
    config: dict[str, Any],
    limit: int | None,
) -> None:

    def unfinished(stretch: dict[str, Any]) -> bool:
        row = journal.rows.get(stretch["id"])
        if row is None:
            return True
        # The text of a listening clip is already part of the published task, so it stays.
        return gave_up(row) and "single_pass" not in row and not stretch["use"].startswith("listen")

    pending = [stretch for stretch in stretches if unfinished(stretch)][:limit]
    if not pending:
        print("nothing left to recognize")
        return
    whisper = Whisper(config["step2"])
    started = time.monotonic()
    for number, stretch in enumerate(pending, 1):
        language = stretch["language"]
        clip = prepare_clip(
            output / "audio",
            language=language,
            video_key=video_key("youtube", language, stretch["video_id"]),
            start=stretch["start"],
            end=stretch["start"] + config["step2"]["recognized_seconds"],
        )
        result = whisper(clip.path, None)
        if gave_up(result) and not stretch["use"].startswith("listen"):
            # Whisper looks for repetition by compressing the bytes, and normal Thai or Hindi text
            # compresses as well as a loop does. The first pass is better unless it really loops.
            plain = whisper(clip.path, None, single_pass=True)
            kept = not repeats_itself(heard_words(plain))
            result = {**(plain if kept else result), "single_pass": kept}
        result["matches_language"] = primary(result["detected"]) == primary(language)
        if not result["matches_language"] and stretch["use"].startswith("listen"):
            result["forced"] = whisper(clip.path, primary(language))
        journal.add(stretch["id"], start=clip.effective_start, versions=whisper.versions, **result)
        minutes = (time.monotonic() - started) / 60
        memory = whisper.memory() / 1024**3
        print(f"{number}/{len(pending)}, {minutes:.1f} min, {memory:.1f} GB", flush=True)
        if memory > 4:
            print("stopped because of its memory; run the same command again to continue")
            return


def spelling_only(alignment: Sequence[Sequence[Any]], language: str) -> int:
    """Substitutions between two spellings that search treats as one word, such as Arabic الى and إلى.

    Added after the results were read, so the main error rate does not use it.
    """
    return sum(
        operation == "substitute"
        and normalize_token(said, language) == normalize_token(shown, language)
        for operation, said, shown, _ in alignment
    )


# ---------- score ----------------------------------------------------------------------------


def score(
    stretches: Sequence[dict[str, Any]],
    missing: Sequence[dict[str, Any]],
    output: Path,
    journal: Journal,
    config: dict[str, Any],
) -> dict[str, Any]:
    step2 = config["step2"]
    edge = (step2["recognized_seconds"] - step2["scored_seconds"]) / 2
    nearby = step2["nearby_seconds"]
    rows, failures = [], [dict(item) for item in missing]
    for stretch in stretches:
        heard = journal.rows.get(stretch["id"])
        if heard is None or not heard["matches_language"]:
            reason = "not recognized yet" if heard is None else f"heard as {heard['detected']}"
            failures.append({"id": stretch["id"], "reason": reason})
            continue
        if repeats_itself(heard_words(heard)) or (gave_up(heard) and not heard.get("single_pass")):
            failures.append({"id": stretch["id"], "reason": "no reliable text from Whisper"})
            continue
        language, start = stretch["language"], heard["start"]
        end = start + step2["recognized_seconds"]
        spoken = recognized_words(heard["words"], start, language)
        for kind in stretch["kinds"]:
            words = caption_words(
                track_payload(output, kind, language, stretch["video_id"]), kind, language
            )
            shown = [word for word in words if start - nearby <= word.start < end + nearby]
            compared = compare(
                shown,
                spoken,
                window=(start + edge, end - edge),
                tolerance=step2["on_time_tolerance_seconds"],
                nearby=nearby,
            )
            rows.append(
                {
                    **{key: stretch[key] for key in ("id", "use", "language", "video_id")},
                    "channel_id": stretch["channel_id"],
                    "kind": kind,
                    "start": start,
                    "repetition": max(
                        (item["compression_ratio"] for item in heard["segments"]), default=0
                    ),
                    **compared,
                    "spelling_only": spelling_only(compared["alignment"], language),
                }
            )
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[f"{row['use']}/{row['kind']}"].append(row)
        groups[f"{row['use']}/{row['kind']}/{row['language']}"].append(row)
    return {
        "experiment_id": config["experiment_id"],
        "config_version": config["config_version"],
        "failures": failures,
        "summary": {name: summarize(items) for name, items in sorted(groups.items())},
        "stretches": rows,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("stage", choices=("sample", "download", "clips", "recognize", "score"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--limit", type=int, help="only this many videos or stretches")
    parser.add_argument("--retry-failed", action="store_true", help="download: try failures again")
    parser.add_argument(
        "--caption-cache", type=Path, help="a copy of the Acervo caption cache (raw/corpora)"
    )
    args = parser.parse_args(argv)
    config, output = load_config(), args.output
    ready = Journal(output / "videos.jsonl")
    if args.stage == "sample":
        videos = read(HERE / "results-step1.json")["videos"]
        probes = Journal(EXPERIMENT / "step1/probes.jsonl")
        durations = {key: row["facts"].get("duration") or 0 for key, row in probes.rows.items()}
        sample = draw_sample(videos, durations, config)
        print("sha256", write_frozen(output / "sample.json", sample))
        uses = Counter((use, v["language"]) for v in sample["videos"] for use in v["uses"])
        print(len(sample["videos"]), "videos", dict(sorted(uses.items())))
        return 0

    sample = read(output / "sample.json")
    if args.stage == "download":
        catalogues = {
            language: load_catalogue(ROOT / "config/channels" / f"{language}.json")
            for language in {video["language"] for video in sample["videos"]}
        }
        paced = Paced(partial(run_ytdlp, timeout=900), config["step1"]["request_interval_seconds"])
        done = {
            name
            for name, row in ready.rows.items()
            if row["status"] == "ready" or not args.retry_failed
        }
        # The listening clips wait for their videos, so those come first.
        todo = sorted(
            (v for v in sample["videos"] if f"{v['language']}/{v['video_id']}" not in done),
            key=lambda v: not any(use.startswith("listen") for use in v["uses"]),
        )[: args.limit]
        return work(
            todo,
            lambda v: download_video(v, output, paced, ready, catalogues, args.caption_cache),
            4,  # the pace of requests stays that of step 1; audio only takes longer to arrive
            paced,
        )
    if args.stage == "clips":
        clips = draw_clips(output, sample, ready, config)
        stretches, missing = draw_stretches(output, sample, ready, clips, config)
        print(
            "sha256",
            write_frozen(
                output / "clips.json", {"clips": clips, "stretches": stretches, "missing": missing}
            ),
        )
        for kind, language in sorted({(c["kind"], c["language"]) for c in clips}):
            mine = [c for c in clips if (c["kind"], c["language"]) == (kind, language)]
            print(
                f"{kind} {language}: {len(mine)} clips, {len({c['video_id'] for c in mine})} videos, "
                f"{len({c['channel_id'] for c in mine})} channels"
            )
        print(Counter(s["use"] for s in stretches), "missing:", len(missing))
        return 0

    frozen = read(output / "clips.json")
    journal = Journal(output / "recognized.jsonl")
    if args.stage == "recognize":
        recognize(frozen["stretches"], output, journal, config, args.limit)
        return 0
    results = score(frozen["stretches"], frozen["missing"], output, journal, config)
    path = output / "results-step2.json"
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # The committed copy leaves out the words themselves: together they are whole transcripts.
    words = {"alignment", "words", "line_leads"}
    brief = {
        **results,
        "stretches": [
            {name: value for name, value in row.items() if name not in words}
            for row in results["stretches"]
        ],
    }
    (HERE / "results-step2.json").write_text(
        json.dumps(brief, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    reasons = Counter(
        re.sub(r" as \w+$", " as another language", f["reason"]) for f in results["failures"]
    )
    print(f"{len(results['stretches'])} comparisons in {path}; failures: {dict(reasons)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
