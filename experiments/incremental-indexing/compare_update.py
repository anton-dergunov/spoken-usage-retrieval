"""Compare an updated index with a full rebuild of the same captions, on the local corpus.

It works in a temporary directory that links to the cached captions, so `data/` is only read.

    uv run python experiments/incremental-indexing/compare_update.py

The two starting indexes are built side by side. Everything that is timed runs alone.

With `--sentence-model` the captions without punctuation are cut by the model. `--scores` takes the
`sentence_scores.sqlite3` of an earlier build, so that it does not read everything again.
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import shutil
import sqlite3
import statistics
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from speech_retrieval.cached_videos import cached_videos
from speech_retrieval.catalogue import load_catalogue_directory
from speech_retrieval.identity import DATABASE_SCHEMA_VERSION
from speech_retrieval.indexing import build_index
from speech_retrieval.search import Corpus

ROOT = Path(__file__).resolve().parents[2]
TABLES = {
    "videos": "*",
    "transcripts": "*",
    "segments": "*",
    "analyzers": "*",
    "form_lexicon": "source_language, normalized, lemma, upos, frequency",
    "language_stats": "*",
    "video_totals": "*",
    "ngram_stats": "source_language, normalized, n, total_count, video_count",
    "ngram_stats, with spelling": "*",
}
STREAMS = """SELECT segment_id, name, token_count, source_language, kind, position, normalized,
    char_start, char_end FROM {0}.token_streams JOIN {0}.stream_tokens USING (stream_id)"""


def link(data: Path, videos: list[Path]) -> None:
    for video in videos:
        target = data / "raw" / "corpora" / video.parent.name / video.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(video, target_is_directory=True)


def unlink(data: Path, videos: list[Path]) -> None:
    for video in videos:
        (data / "raw" / "corpora" / video.parent.name / video.name).unlink()


def build(data: Path, model: Path | None = None, *, incremental: bool = False) -> dict[str, Any]:
    return build_index(data_dir=data, sentence_model_dir=model, incremental=incremental)


def differences(updated: Path, rebuilt: Path) -> dict[str, int]:
    """Rows that only one of the two indexes has, per table."""
    result = {}
    with closing(sqlite3.connect(f"file:{updated}?mode=ro", uri=True)) as connection:
        connection.execute("ATTACH ? AS rebuilt", (f"file:{rebuilt}?mode=ro",))
        queries = {
            name: "SELECT " + columns + " FROM {0}." + name.split(",")[0]
            for name, columns in TABLES.items()
        }
        for name, query in {**queries, "token streams": STREAMS}.items():
            one, other = query.format("main"), query.format("rebuilt")
            result[name] = connection.execute(
                f"""SELECT (SELECT COUNT(*) FROM ({one} EXCEPT {other}))
                         + (SELECT COUNT(*) FROM ({other} EXCEPT {one}))"""
            ).fetchone()[0]
    return result


def questions(database: Path, count: int, seed: int) -> list[tuple[str, str]]:
    """Words and phrases of the corpus: half random, half among the most common ones."""
    chosen: list[tuple[str, str]] = []
    generator = random.Random(seed)
    with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as connection:
        languages = [row[0] for row in connection.execute("SELECT source_language FROM analyzers")]
        for language in languages:
            rows = [
                (language, row[0])
                for row in connection.execute(
                    """SELECT surface FROM ngram_stats WHERE source_language = ?
                    ORDER BY video_count DESC, total_count DESC, n, normalized""",
                    (language,),
                )
            ]
            part = count // len(languages) // 2
            chosen += rows[:part] + generator.sample(rows, part)
    return chosen


def answers(data: Path, asked: list[tuple[str, str]]) -> tuple[list[Any], float]:
    corpus = Corpus(data, ROOT / "config" / "channels")
    found: list[Any] = []
    times = []
    for language, query in asked:
        for mode in ("auto", "exact"):
            started = time.perf_counter()
            found.append(corpus.search(query, source_language=language, match_mode=mode, limit=20))
            times.append((time.perf_counter() - started) * 1000)
    for language in {language for language, _ in asked}:
        found.append(corpus.suggestions(source_language=language, limit=30))
    return found, round(statistics.median(times), 2)


def short(report: dict[str, Any]) -> dict[str, Any]:
    names = ("mode", "seconds", "videos_added", "videos_removed", "videos_unchanged", "cut_by")
    return {name: report[name] for name in (*names, "video_count", "segment_count")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--added", type=int, default=20)
    parser.add_argument("--removed", type=int, default=5)
    parser.add_argument("--small", type=int, default=50, help="videos in the small index")
    parser.add_argument("--searches", type=int, default=300)
    parser.add_argument("--seed", type=int, default=32)
    parser.add_argument("--videos", type=int, help="only so many videos of the corpus")
    parser.add_argument("--sentence-model", type=Path, help="the folder of the model")
    parser.add_argument("--scores", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("results.json"))
    args = parser.parse_args()

    videos = sorted(
        video.directory.resolve()
        for catalogue in load_catalogue_directory(ROOT / "config" / "channels")
        for video in cached_videos(args.data_dir, catalogue)
        if video.exclusion in (None, "disabled")
    )
    random.Random(args.seed).shuffle(videos)
    videos = videos[: args.videos]
    model = args.sentence_model and args.sentence_model.resolve()
    added, others = videos[: args.added], videos[args.added :]
    removed = others[: args.removed]

    with tempfile.TemporaryDirectory(prefix="incremental-indexing-") as directory:
        small, large = Path(directory, "small"), Path(directory, "large")
        link(small, others[: args.small])
        link(large, others)
        for data in (small, large):
            if args.scores:
                (data / "derived").mkdir()
                shutil.copyfile(args.scores, data / "derived" / "sentence_scores.sqlite3")
        with ProcessPoolExecutor(2) as pool:
            list(pool.map(build, (small, large), (model, model)))

        results: dict[str, Any] = {
            "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
            "database_schema_version": DATABASE_SCHEMA_VERSION,
            "seed": args.seed,
        }
        for name, data in (("small", small), ("large", large)):
            before = (data / "index" / "corpus.sqlite3").stat().st_size
            link(data, added)
            results[f"add to the {name} index"] = {
                **short(build(data, model, incremental=True)),
                "index_mb_before": round(before / 1e6, 1),
            }
        unlink(large, removed)
        results["remove from the large index"] = short(build(large, model, incremental=True))
        results["nothing to do"] = short(build(large, model, incremental=True))

        updated = Path(directory, "updated")
        (updated / "index").mkdir(parents=True)
        shutil.copyfile(large / "index/corpus.sqlite3", updated / "index/corpus.sqlite3")
        results["full rebuild"] = short(build(large, model))
        one, other = updated / "index/corpus.sqlite3", large / "index/corpus.sqlite3"
        results["index_mb"] = {
            "updated": round(one.stat().st_size / 1e6, 1),
            "rebuilt": round(other.stat().st_size / 1e6, 1),
        }
        results["rows_that_differ"] = differences(one, other)
        asked = questions(other, args.searches // 2, args.seed)
        answers(updated, asked[:20])  # so that neither index is measured on a cold start
        found, median = answers(updated, asked)
        expected, expected_median = answers(large, asked)
        for item in (*found, *expected):
            if hasattr(item, "built_at"):
                item.built_at = None
        results["searches"] = {
            "compared": 2 * len(asked),
            "different": sum(a != b for a, b in zip(found, expected, strict=True)),
            "with_results": sum(bool(getattr(item, "returned", 0)) for item in expected),
            "median_ms_updated": median,
            "median_ms_rebuilt": expected_median,
        }
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
