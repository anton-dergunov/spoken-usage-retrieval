"""Cut the same cached captions with the released rules and with the current ones (Plan 23).

    uv run python experiments/passage-fixes/compare.py              # counts for every language
    uv run python experiments/passage-fixes/compare.py --read es 40 # also print 40 changed passages

The released rules are read from the Git tag, so both versions see the same files. Only captions
that the product now uses take part: automatic ones, and creator captions in Chinese.
"""

from __future__ import annotations

import argparse
import io
import json
import random
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from statistics import median
from typing import Any

REPOSITORY = Path(__file__).parents[2]
RELEASE = "v0.6.1"
SEED = 23
WORKERS = 4
ROOTS = (
    "data/raw/corpora",
    "data/experiments/passage-fixes/server/corpora",
    "data/experiments/caption-sources/step2/captions/automatic/raw/corpora",
    "data/experiments/caption-sources/step2/captions/manual/raw/corpora",
)
RESULTS = Path(__file__).with_name("results.json")
RELEASED = REPOSITORY / f"data/experiments/passage-fixes/passages-{RELEASE}.json"
CHANGES = REPOSITORY / "data/experiments/passage-fixes/changes.json"


def tracks() -> list[tuple[str, str, str]]:
    """(language, metadata file, caption file) of every cached source track, each video once."""
    from speech_retrieval.blocking import is_blocked_channel

    found: dict[tuple[str, str], tuple[str, str, str]] = {}
    for root in ROOTS:
        for path in sorted((REPOSITORY / root).glob("*/*/*/metadata.json")):
            metadata = json.loads(path.read_text(encoding="utf-8"))
            language = metadata["source_language"]
            wanted = "manual" if language == "zh" else "automatic"
            if metadata["caption_kind"] != wanted or not metadata.get("is_source", True):
                continue
            if wanted == "automatic" and not metadata["provider_track_id"].endswith("-orig"):
                continue  # Perhaps a machine translation, which older versions accepted.
            if is_blocked_channel(metadata.get("channel_id")):
                continue
            captions = str(path.with_name("subtitles.raw.json3"))
            found.setdefault((language, metadata["video_id"]), (language, str(path), captions))
    return list(found.values())


def _use(source: str) -> None:
    sys.path.insert(0, source)


def cut(track: tuple[str, str, str]) -> tuple[str, str, list[dict[str, Any]]]:
    from speech_retrieval.captions import segments_from_files

    language, metadata, captions = track
    passages = [
        {
            "id": item.id,
            "video": item.video_id,
            "text": item.text,
            "start": item.start,
            "end": item.end,
            "reason": item.boundary_reason,
            "words": item.token_count,
        }
        for item in segments_from_files(Path(metadata), Path(captions))
    ]
    return language, captions, passages


def cut_all(source: Path, chosen: list[tuple[str, str, str]]) -> dict[str, tuple[str, list]]:
    with ProcessPoolExecutor(
        WORKERS, mp_context=get_context("spawn"), initializer=_use, initargs=(str(source),)
    ) as pool:
        return {
            captions: (language, passages)
            for language, captions, passages in pool.map(cut, chosen, chunksize=4)
        }


def kind(before: list[dict[str, Any]], after: dict[str, Any]) -> str:
    """`sign`: only the speaker sign at the start went. The rest is worth reading."""
    if len(before) == 1 and before[0]["text"].lstrip("> ") == after["text"]:
        return "sign"
    return "joined" if len(before) > 1 else "cut or label"


def released(chosen: list[tuple[str, str, str]]) -> dict[str, tuple[str, list]]:
    """The released rules' passages. They never change, so each file is cut only once."""
    known = json.loads(RELEASED.read_text(encoding="utf-8")) if RELEASED.exists() else {}
    missing = [item for item in chosen if item[2] not in known]
    if missing:
        archive = subprocess.run(
            ["git", "archive", RELEASE, "src"], cwd=REPOSITORY, capture_output=True, check=True
        ).stdout
        with tempfile.TemporaryDirectory() as directory:
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(directory, filter="data")
            known.update(cut_all(Path(directory) / "src", missing))
        RELEASED.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    return known


def summary(passages: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(passages)
    return {
        "passages": count,
        "reasons": dict(sorted(Counter(item["reason"] for item in passages).items())),
        "median_words": median(item["words"] for item in passages),
        "median_seconds": round(median(item["end"] - item["start"] for item in passages), 2),
        "under_4_words": round(sum(item["words"] < 4 for item in passages) / count, 3),
        "over_10_seconds": round(
            sum(item["end"] - item["start"] > 10 for item in passages) / count, 3
        ),
        "two_speakers": round(sum(">>" in item["text"][2:] for item in passages) / count, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--read", nargs=2, metavar=("LANGUAGE", "COUNT"), action="append")
    parser.add_argument("--language", action="append")
    args = parser.parse_args()
    chosen = [item for item in tracks() if not args.language or item[0] in args.language]
    before = released(chosen)
    after = cut_all(REPOSITORY / "src", chosen)

    old_by_language: dict[str, list] = defaultdict(list)
    new_by_language: dict[str, list] = defaultdict(list)
    changes: dict[str, list] = defaultdict(list)
    for captions, (language, new) in after.items():
        old = before[captions][1]
        old_by_language[language] += old
        new_by_language[language] += new
        known = {item["id"] for item in old}
        kept = {item["id"] for item in new}
        gone = [item for item in old if item["id"] not in kept]
        for item in new:
            if item["id"] not in known:
                overlapping = [
                    other
                    for other in gone
                    if other["start"] < item["end"] and other["end"] > item["start"]
                ]
                changes[language].append(
                    {"kind": kind(overlapping, item), "before": overlapping, "after": item}
                )

    results = {}
    for language, new in sorted(new_by_language.items()):
        old = old_by_language[language]
        kept = {item["id"] for item in new}
        results[language] = {
            "videos": sum(item[0] == language for item in chosen),
            "old_passages_that_changed": round(
                sum(item["id"] not in kept for item in old) / len(old), 3
            ),
            "changed_passages_by_kind": dict(
                sorted(Counter(item["kind"] for item in changes[language]).items())
            ),
            "before": summary(old),
            "after": summary(new),
        }
        row = results[language]
        print(
            language, row["videos"], f"changed {row['old_passages_that_changed']:.1%}",
            *(f"\n   {key:7}{json.dumps(row[key])}" for key in ("before", "after")),
        )  # fmt: skip
    if not args.language:
        payload = {"release": RELEASE, "seed": SEED, "languages": results}
        RESULTS.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
        CHANGES.write_text(json.dumps(changes, ensure_ascii=False), encoding="utf-8")
    for language, count in args.read or []:
        pool = [item for item in changes[language] if item["kind"] != "sign"]
        for item in random.Random(SEED).sample(pool, min(int(count), len(pool))):
            print()
            for other in item["before"]:
                print(f"  - [{other['reason']}] {other['text']}")
            print(f"  + [{item['after']['reason']}] {item['after']['text']}")


if __name__ == "__main__":
    main()
