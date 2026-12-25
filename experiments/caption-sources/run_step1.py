#!/usr/bin/env python3
"""Step 1 of Plan 28: count which captions the videos of the catalogue channels have.

Stages, each of which continues from its journal:
    videos   list each channel, choose about five videos, read their metadata
    text     read a few caption tracks: every unclear video, all Chinese ones, a sample per language
    report   write results-step1.json from the journals (no network)

    uv run python experiments/caption-sources/run_step1.py videos --languages zh es
    uv run python experiments/caption-sources/run_step1.py text
    uv run python experiments/caption-sources/run_step1.py report

It stops with exit code 3 when YouTube refuses. Run the same command again later to continue.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))

from caption_sources import (  # noqa: E402
    AUTOMATIC,
    BOTH,
    CREATOR,
    GROUPS,
    channel_shares,
    classify,
    is_recent,
    needs_text,
    order_key,
    primary,
    punctuation,
    saved_probe_facts,
    spread_positions,
    supply,
    video_facts,
)
from check_channels import normalize_channel_url  # noqa: E402

from speech_retrieval.audio_acquisition import yt_dlp_version  # noqa: E402
from speech_retrieval.catalogue import load_catalogue  # noqa: E402

DEFAULT_OUTPUT = ROOT / "data/experiments/caption-sources/step1"
REFUSALS = ("429", "Too Many Requests", "confirm you’re not a bot", "confirm you're not a bot")
TRANSIENT = ("timed out", "Unable to download", "Connection", "HTTP Error 5", "Temporary failure")

Fetch = Callable[[Sequence[str]], tuple[str, str]]


class Refused(RuntimeError):
    """YouTube asks us to stop."""


class Unreadable(RuntimeError):
    """This video or channel cannot be read, now or later."""


class Transient(RuntimeError):
    """A network failure: nothing is recorded, so the next run tries again."""


def run_ytdlp(arguments: Sequence[str], timeout: float = 180) -> tuple[str, str]:
    """Return stdout and the log. `--verbose` is needed to learn about captions left out."""
    command = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--verbose", *arguments]
    try:
        done = subprocess.run(command, text=True, capture_output=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise Transient("yt-dlp timed out") from error
    if done.returncode:
        errors = [line for line in done.stderr.splitlines() if line.startswith("ERROR")]
        message = errors[-1] if errors else "yt-dlp failed"
        if any(mark in message for mark in REFUSALS):
            raise Refused(message)
        transient = "HTTP Error 404" not in message and any(mark in message for mark in TRANSIENT)
        raise (Transient if transient else Unreadable)(message)
    return done.stdout, done.stderr


class Paced:
    """Start requests at a fixed pace across threads, and none after a refusal."""

    def __init__(self, fetch: Fetch, interval: float) -> None:
        self.fetch = fetch
        self.interval = interval
        self.lock = threading.Lock()
        self.next_start = 0.0
        self.refusal: Refused | None = None
        self.calls = 0

    def __call__(self, arguments: Sequence[str]) -> tuple[str, str]:
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_start)
            self.next_start = start + self.interval
        time.sleep(start - now)
        if self.refusal:
            raise self.refusal
        self.calls += 1
        try:
            return self.fetch(arguments)
        except Refused as error:
            self.refusal = error
            raise


class Journal:
    """Append-only records with one key each; the last record of a key wins."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()
        self.rows: dict[str, dict[str, Any]] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue  # a line cut off when the process was stopped
                self.rows[row["key"]] = row

    def add(self, key: str, **row: Any) -> dict[str, Any]:
        record = {"key": key, **row}
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            self.rows[key] = record
        return record


def saved_checks(directory: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """The channel research's records by language and channel URL."""
    found = {}
    for path in sorted(directory.glob("*/records.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                found[(record["language"], normalize_channel_url(record["url"]))] = record
    return found


def load_channels(
    catalogues: Path, checks: dict[tuple[str, str], dict[str, Any]]
) -> list[dict[str, Any]]:
    """Every catalogue channel, and every one the research rejected for having no captions."""
    channels: list[dict[str, Any]] = []
    kept = set()
    for path in sorted(catalogues.glob("*.json")):
        catalogue = load_catalogue(path)
        for listed in catalogue.channels:
            url = normalize_channel_url(listed.url)
            kept.add((catalogue.language, url))
            channels.append(
                {"language": catalogue.language, "id": listed.id, "url": url, "kept": True}
            )
    for (language, url), record in sorted(checks.items()):
        if (language, url) not in kept and "no-source-captions" in record.get("flags", []):
            channels.append(
                {
                    "language": language,
                    "id": record.get("handle") or url,
                    "url": url,
                    "kept": False,
                }
            )
    for channel in channels:
        channel["key"] = f"{channel['language']}/{channel['id']}"
        channel["saved"] = checks.get((channel["language"], channel["url"]), {}).get("probes", [])
    return channels


def choose_videos(
    ids: list[str], saved: list[dict[str, Any]], wanted: int
) -> list[tuple[str, dict[str, Any] | None]]:
    """The two videos already read (or the newest two), then even steps to the oldest one."""
    known = {probe["video_id"]: probe for probe in saved}
    chosen = list(known)[:2]
    for position in spread_positions(len(ids), wanted)[len(chosen) :]:
        while position < len(ids) and ids[position] in chosen:
            position += 1
        if position < len(ids) and len(chosen) < wanted:
            chosen.append(ids[position])
    return [(video_id, known.get(video_id)) for video_id in chosen]


def sample_channel(
    channel: dict[str, Any],
    settings: dict[str, Any],
    fetch: Fetch,
    listings: Journal,
    probes: Journal,
) -> None:
    listing = listings.rows.get(channel["key"])
    if listing is None:
        try:
            output, _ = fetch(
                ["--flat-playlist", "--playlist-end", str(settings["listing_limit"]), "-J"]
                + [channel["url"]]
            )
        except Unreadable as error:
            listings.add(channel["key"], error=str(error), videos=[])
            return
        entries = [item for item in json.loads(output).get("entries") or [] if item]
        long = [
            item["id"]
            for item in entries
            if (item.get("duration") or 0) > settings["minimum_video_seconds"]
            and item.get("live_status") not in {"is_live", "is_upcoming"}
        ]
        listing = listings.add(channel["key"], listed=len(entries), videos=long)
    for video_id, saved in choose_videos(
        listing["videos"], channel["saved"], settings["videos_per_channel"]
    ):
        key = f"{channel['key']}/{video_id}"
        if key in probes.rows:
            continue
        facts = saved_probe_facts(saved, channel["language"]) if saved else None
        if facts is None:
            try:
                output, log = fetch(
                    ["--skip-download", "-J", f"https://www.youtube.com/watch?v={video_id}"]
                )
                facts = video_facts(json.loads(output), log)
            except Unreadable as error:
                facts = {"error": str(error)[:300]}
        probes.add(key, channel=channel["key"], video_id=video_id, facts=facts)


def work(items: Sequence[Any], action: Callable[[Any], None], workers: int, paced: Paced) -> int:
    """Run the items on a few threads. Returns 3 after a refusal, else 0."""
    transient = 0

    def guarded(item: Any) -> None:
        nonlocal transient
        if paced.refusal:
            return
        try:
            action(item)
        except Transient as error:
            transient += 1
            print(f"will be tried again: {error}", file=sys.stderr)
        except Refused:
            return

    started = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        for number, _ in enumerate(pool.map(guarded, items), 1):
            if number % 10 == 0 or number == len(items):
                minutes = (time.monotonic() - started) / 60
                print(f"{number}/{len(items)}, {paced.calls} calls, {minutes:.1f} min", flush=True)
    if paced.refusal:
        print(f"YouTube refused, run again later: {paced.refusal}", file=sys.stderr)
        return 3
    print(f"finished; {transient} network failures")
    return 0


def caption_text(payload: dict[str, Any]) -> str:
    return " ".join(
        "".join(str(seg.get("utf8", "")) for seg in event.get("segs") or [])
        for event in payload.get("events") or []
    )


class Detector:
    """Language of a text, among the catalogue languages."""

    def __init__(self, languages: Sequence[str]) -> None:
        from lingua import IsoCode639_1, LanguageDetectorBuilder

        codes = [getattr(IsoCode639_1, code.upper()) for code in languages]
        self.detector = LanguageDetectorBuilder.from_iso_codes_639_1(*codes).build()
        self.lock = threading.Lock()

    def __call__(self, text: str) -> str | None:
        with self.lock:
            # The middle, because openings mix languages on channels for learners.
            middle = max(0, len(text) // 2 - 1500)
            found = self.detector.detect_language_of(text[middle : middle + 3000])
        return found.iso_code_639_1.name.lower() if found else None


def text_tasks(
    channels: dict[str, dict[str, Any]], probes: Journal, settings: dict[str, Any], seed: int
) -> list[tuple[str, str]]:
    """(probe key, track) pairs: what must be checked, then the punctuation sample."""
    tasks: list[tuple[str, str]] = []
    automatic: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key, row in sorted(probes.rows.items(), key=lambda item: order_key(seed, item[0])):
        channel = channels.get(row["channel"])
        if channel is None:
            continue
        language = channel["language"]
        tasks += [(key, track) for track in needs_text(row["facts"], language)]
        if channel["kept"] and classify(row["facts"], language)[0] in {BOTH, AUTOMATIC}:
            track = next(
                name
                for name in sorted(
                    row["facts"]["recognized"], key=lambda k: not k.endswith("-orig")
                )
                if primary(name.removesuffix("-orig")) == primary(language)
            )
            automatic[language].append((key, track))
    for candidates in automatic.values():
        used: set[str] = set()
        for key, track in candidates:
            channel_key = probes.rows[key]["channel"]
            if channel_key not in used and len(used) < settings["text_tracks_per_language"]:
                used.add(channel_key)
                tasks.append((key, track))
    return list(dict.fromkeys(tasks))


def read_text(
    task: tuple[str, str],
    language: str,
    creator: bool,
    fetch: Fetch,
    detect: Callable[[str], str | None],
    texts: Journal,
    store: Path,
) -> None:
    key, track = task
    name = f"{key}/{track}"
    if name in texts.rows:
        return
    video_id = key.rsplit("/", 1)[-1]
    with tempfile.TemporaryDirectory() as folder:
        try:
            fetch(
                ["--skip-download", "--write-subs" if creator else "--write-auto-subs"]
                + ["--sub-langs", track, "--sub-format", "json3", "-o", f"{folder}/c.%(ext)s"]
                + [f"https://www.youtube.com/watch?v={video_id}"]
            )
        except Unreadable as error:
            texts.add(name, video=key, track=track, error=str(error)[:300])
            return
        files = list(Path(folder).glob("*.json3"))
        if not files:
            texts.add(name, video=key, track=track, error="no caption file")
            return
        raw = files[0].read_text(encoding="utf-8")
    store.mkdir(parents=True, exist_ok=True)
    (store / f"{video_id}.{track}.json3").write_text(raw, encoding="utf-8")
    text = caption_text(json.loads(raw))
    texts.add(
        name,
        video=key,
        track=track,
        creator=creator,
        detected=detect(text),
        **punctuation(text, language),
    )


def report(
    config: dict[str, Any], channels: Sequence[dict[str, Any]], output: Path
) -> dict[str, Any]:
    settings = config["step1"]
    reference = date.fromisoformat(config["reference_date"])
    listings, probes, texts = (
        Journal(output / f"{name}.jsonl") for name in ("listings", "probes", "text")
    )
    detected: dict[str, dict[str, str | None]] = defaultdict(dict)
    for row in texts.rows.values():
        if row.get("detected"):
            detected[row["video"]][row["track"]] = row["detected"]
    by_key = {channel["key"]: channel for channel in channels}
    rows = []
    for key, probe in sorted(probes.rows.items()):
        channel = by_key.get(probe["channel"])
        if channel is None:
            continue
        facts = probe["facts"]
        group, reason = classify(facts, channel["language"], detected.get(key))
        rows.append(
            {
                "language": channel["language"],
                "channel_id": channel["key"],
                "kept": channel["kept"],
                "video_id": probe["video_id"],
                "group": group,
                "reason": reason,
                "recent": is_recent(facts.get("upload_date"), reference, settings["recent_days"]),
                "text_languages": detected.get(key),
                "facts": {k: v for k, v in facts.items() if k not in {"channel", "duration"}},
            }
        )
    languages = {}
    for language in sorted({channel["language"] for channel in channels}):
        kept = [row for row in rows if row["language"] == language and row["kept"]]
        rejected = [row for row in rows if row["language"] == language and not row["kept"]]
        creators = [row for row in kept if row["group"] in {BOTH, CREATOR}]
        per_channel: dict[str, Counter[str]] = defaultdict(Counter)
        for row in kept:
            per_channel[row["channel_id"]][row["group"]] += 1
        sizes = {
            channel["key"]: len(listings.rows.get(channel["key"], {}).get("videos", []))
            for channel in channels
            if channel["language"] == language
        }
        samples = [
            {**row, "year": str(probes.rows[row["video"]]["facts"].get("upload_date"))[:4]}
            for row in texts.rows.values()
            if row["video"].split("/", 1)[0] == language
            and not row.get("creator")
            and row.get("terminals_per_100_words") is not None
            and row.get("detected") == primary(language)
            and by_key.get(probes.rows[row["video"]]["channel"], {}).get("kept")
        ]
        floor = settings["minimum_terminals_per_100_words"]
        years: dict[str, list[bool]] = defaultdict(list)
        for sample in samples:
            years[sample["year"]].append(sample["terminals_per_100_words"] < floor)
        languages[language] = {
            "all": channel_shares(kept),
            "recent": channel_shares([row for row in kept if row["recent"]]),
            "old": channel_shares([row for row in kept if row["recent"] is False]),
            "creator_captions": {
                "videos": len(creators),
                "also_automatic": sum(row["group"] == BOTH for row in creators),
                "channels_lost_without_them": sorted(
                    channel
                    for channel, counts in per_channel.items()
                    if counts[CREATOR] and not counts[BOTH] and not counts[AUTOMATIC]
                ),
            },
            "supply": supply(kept, sizes, settings["target_videos"], settings["target_channels"]),
            "without_punctuation": {
                "tracks": len(samples),
                "without": sum(s["terminals_per_100_words"] < floor for s in samples),
                "by_year": {y: [sum(v), len(v)] for y, v in sorted(years.items())},
            },
            "rejected_channels": channel_shares(rejected),
            "listing_capped_channels": sum(
                listings.rows.get(channel["key"], {}).get("listed", 0) >= settings["listing_limit"]
                for channel in channels
                if channel["language"] == language and channel["kept"]
            ),
            "channels_without_videos": sorted(
                channel["key"]
                for channel in channels
                if channel["language"] == language
                and channel["kept"]
                and channel["key"] not in per_channel
            ),
        }
    return {
        "experiment_id": config["experiment_id"],
        "config_version": config["config_version"],
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "yt_dlp_version": yt_dlp_version(),
        "languages": languages,
        "text_failures": sum("error" in row for row in texts.rows.values()),
        "videos": rows,
    }


def print_summary(results: dict[str, Any]) -> None:
    print(
        "lang  ch  vid | " + " ".join(f"{name:>14}" for name in GROUPS) + " | other  err | enough"
    )
    for language, item in results["languages"].items():
        shares, counts = item["all"], item["all"]["counts"]
        print(
            f"{language:4} {shares['channels']:3} {shares['videos']:4} | "
            + " ".join(f"{100 * shares['share'].get(name, 0):13.0f}%" for name in GROUPS)
            + f" | {counts['other_speech']:5} {counts['unavailable']:4} | "
            + f"{item['supply']['enough']} ({item['supply']['estimated_videos']})"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("stage", choices=("videos", "text", "report"))
    parser.add_argument("--languages", nargs="*", help="default: all catalogue languages")
    parser.add_argument("--channels", nargs="*", help="only these, as language/id")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--results", type=Path, default=HERE / "results-step1.json")
    args = parser.parse_args(argv)
    config = json.loads((HERE / "config-v1.json").read_text(encoding="utf-8"))
    settings = config["step1"]
    channels = load_channels(ROOT / "config/channels", saved_checks(ROOT / "data/channel-checks"))
    if args.languages:
        channels = [item for item in channels if item["language"] in args.languages]
    if args.channels:
        channels = [item for item in channels if item["key"] in args.channels]
    if args.stage == "report":
        results = report(config, channels, args.output)
        args.results.write_text(
            json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        print_summary(results)
        return 0

    paced = Paced(run_ytdlp, settings["request_interval_seconds"])
    probes = Journal(args.output / "probes.jsonl")
    if args.stage == "videos":
        listings = Journal(args.output / "listings.jsonl")
        return work(
            channels,
            lambda channel: sample_channel(channel, settings, paced, listings, probes),
            settings["workers"],
            paced,
        )
    by_key = {channel["key"]: channel for channel in channels}
    texts = Journal(args.output / "text.jsonl")
    detect = Detector(sorted({p.stem for p in (ROOT / "config/channels").glob("*.json")}))

    def one(task: tuple[str, str]) -> None:
        row = probes.rows[task[0]]
        read_text(
            task,
            by_key[row["channel"]]["language"],
            task[1] not in row["facts"]["recognized"],
            paced,
            detect,
            texts,
            args.output / "captions",
        )

    return work(
        text_tasks(by_key, probes, settings, config["seed"]), one, settings["workers"], paced
    )


if __name__ == "__main__":
    raise SystemExit(main())
