"""Measure whether searching a word finds it, per language. See README.md beside this file.

`starters`: an index of the example sentences in Acervo's starter articles; every headword is
searched and must find its own sentences. `captions`: an index of real captions; about 100 headwords
per language are searched and compared with a plain substring search.

To measure another revision, put its `src` first on PYTHONPATH.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
import sqlite3
import statistics
import tempfile
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from speech_retrieval.identity import CACHE_SCHEMA_VERSION, track_id, video_key
from speech_retrieval.indexing import build_index
from speech_retrieval.search import Corpus, SearchError
from speech_retrieval.settings import Settings

SEED = 22
CAPTION_WORDS = 100
SPACING = 60  # seconds between starter sentences: closer ones could be joined into a passage
REVIEWED = 30
ALL = 4_000  # more than any index here has passages


def text_of(value: Any, fallback: str) -> str:
    # YAML reads the words "no" and "true" as booleans.
    return value if isinstance(value, str) else fallback


def starters(vocabularies: Path, name: str) -> tuple[str, list[dict[str, Any]]]:
    import yaml  # type: ignore[import-untyped]

    rows = []
    language = ""
    for path in sorted((vocabularies / name).glob("*/*.yaml")):
        if path.parent.name in ("loops", "stories"):
            continue
        article = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.CSafeLoader)
        language = article["language"]
        sentences = [
            example["text"]
            for sense in article.get("senses", [])
            for example in sense.get("examples") or []
            if isinstance(example["text"], str)
        ]
        if language == "ar":  # Captions have no vowel marks; these sentences do.
            sentences = [
                "".join(char for char in text if unicodedata.category(char) != "Mn")
                for text in sentences
            ]
        rows.append({"word": text_of(article["lemma"], path.stem), "sentences": sentences})
    return language, rows


def write_corpus(data_dir: Path, language: str, sentences: list[str]) -> None:
    """One authored caption per sentence, far enough apart that none are joined."""
    video = video_key("youtube", language, "starters")
    track = track_id(video, "manual", language)
    folder = data_dir / "raw" / "corpora" / language / video / track
    folder.mkdir(parents=True)
    events = [
        {"tStartMs": index * SPACING * 1000, "dDurationMs": 4_000, "segs": [{"utf8": text}]}
        for index, text in enumerate(sentences)
    ]
    payload = json.dumps({"events": events}, ensure_ascii=False).encode()
    (folder / "subtitles.raw.json3").write_bytes(payload)
    metadata = {
        "cache_schema_version": CACHE_SCHEMA_VERSION,
        "catalogue_schema_version": 1,
        "source_language": language,
        "video_key": video,
        "track_id": track,
        "video_id": "starters",
        "provider": "youtube",
        "url": "https://example.test/",
        "title": "Starters",
        "channel_config_id": "starters",
        "caption_kind": "manual",
        "caption_language": language,
        "content_sha256": hashlib.sha256(payload).hexdigest(),
    }
    (folder / "metadata.json").write_text(json.dumps(metadata))


def corpus_at(data_dir: Path) -> Corpus:
    corpus = Corpus(Settings(data_dir=data_dir))
    # The service answers with at most 50; counting needs every match.
    object.__setattr__(corpus.settings, "max_search_limit", ALL)
    return corpus


def measure_starters(job: tuple[str, str]) -> dict[str, Any]:
    vocabularies, name = job
    language, rows = starters(Path(vocabularies), name)
    data_dir = Path(tempfile.mkdtemp(prefix=f"word-search-{name}-"))
    try:
        order = [(row["word"], text) for row in rows for text in row["sentences"]]
        write_corpus(data_dir, language, [text for _, text in order])
        build_index(data_dir=data_dir)
        corpus = corpus_at(data_dir)
        found = 0
        rejected, missed = [], []
        answers: dict[str, set[int]] = {}
        for index, (word, text) in enumerate(order):
            if word not in answers:
                try:
                    answer = corpus.search(word, source_language=language, limit=len(order))
                    answers[word] = {
                        round(row["sentence_start"] / SPACING) for row in answer["results"]
                    }
                except SearchError:
                    answers[word] = set()
                    rejected.append(word)
            if index in answers[word]:
                found += 1
            else:
                missed.append([word, text])
    finally:
        shutil.rmtree(data_dir)
    return {
        "starter": name,
        "language": language,
        "words": len(rows),
        "sentences": len(order),
        "found": found,
        "found_share": round(found / len(order), 4),
        "rejected_words": rejected,
        "missed": missed,
    }


def plain(value: str) -> str:
    # Arabic vowel marks (U+064B-U+0652) are in the headwords but not in captions.
    value = re.sub("[\u064b-\u0652]", "", unicodedata.normalize("NFC", value))
    return re.sub(r"\s+", "", value.casefold())


def excerpt(row: Any) -> str:
    """The match in brackets with a few characters around it."""
    text, start, end = row["sentence"], row["match"]["char_start"], row["match"]["char_end"]
    return f"{text[max(0, start - 10) : start]}[{text[start:end]}]{text[end : end + 10]}"


def crosses_words(row: Any) -> bool:
    """Whether the match begins or ends inside a word, as the analyzer divided the passage."""
    tokens, match = row["token_analysis"], row["match"]
    return row["match_type"] == "exact" and not (
        tokens
        and tokens[0]["start"] == match["char_start"]
        and tokens[-1]["end"] == match["char_end"]
    )


def measure_captions(job: tuple[str, str, str]) -> dict[str, Any]:
    vocabularies, name, data = job
    language, rows = starters(Path(vocabularies), name)
    data_dir = Path(data)
    with sqlite3.connect(f"file:{data_dir}/index/corpus.sqlite3?mode=ro", uri=True) as connection:
        texts = dict(
            connection.execute(
                "SELECT segment_id, text FROM segments WHERE source_language = ?", (language,)
            )
        )
    squeezed = {key: plain(text) for key, text in texts.items()}
    # Only words these videos contain can say anything, so sample from those.
    present = [
        row["word"] for row in rows if any(plain(row["word"]) in t for t in squeezed.values())
    ]
    words = random.Random(SEED).sample(sorted(present), min(CAPTION_WORDS, len(present)))
    corpus = corpus_at(data_dir)
    corpus.search(words[0], source_language=language)  # loads the analyzer, which is not timed
    result: list[dict[str, Any]] = []
    for word in words:
        substring = {key for key, text in squeezed.items() if plain(word) in text}
        try:
            started = time.perf_counter()
            corpus.search(word, source_language=language, limit=20)
            elapsed = time.perf_counter() - started
            answer = corpus.search(word, source_language=language, limit=ALL)["results"]
        except SearchError as error:
            result.append({"word": word, "error": str(error), "substring": len(substring)})
            continue
        ids = [row["segment_id"] for row in answer]
        result.append(
            {
                "word": word,
                "substring": len(substring),
                "found": len(ids),
                "substring_found": len(substring & set(ids)),
                "exact": sum(row["match_type"] == "exact" for row in answer),
                "ms": round(elapsed * 1000, 1),
                "crossing_words": sum(crosses_words(row) for row in answer),
                "best_and_worst": [excerpt(row) for row in [*answer[:1], *answer[-1:]]],
            }
        )
    answered = [row for row in result if "ms" in row]
    return {
        "starter": name,
        "language": language,
        "passages": len(texts),
        "words": len(result),
        "words_with_a_result": sum(row["found"] > 0 for row in answered),
        "passages_with_the_substring": sum(row["substring"] for row in result),
        "of_those_found": sum(row["substring_found"] for row in answered),
        "passages_found": sum(row["found"] for row in answered),
        "median_ms": statistics.median(row["ms"] for row in answered),
        "max_ms": max(row["ms"] for row in answered),
        "queries": result,
        "to_review": to_review(corpus, language, words),
    }


def to_review(corpus: Corpus, language: str, words: list[str]) -> list[list[str]]:
    """The least certain kind of match, one per word: those crossing a word boundary where the
    script has no spaces, and those by dictionary form elsewhere."""
    pool = []
    for word in words:
        try:
            answer = corpus.search(word, source_language=language, limit=ALL)["results"]
        except SearchError:
            continue
        for row in answer:
            uncertain = (
                crosses_words(row)
                if language in ("zh", "ja", "th")
                else row["match_type"] == "lemma"
            )
            if uncertain:
                pool.append((word, excerpt(row)))
    random.Random(SEED).shuffle(pool)
    sample: dict[str, str] = {}
    for word, text in pool:
        sample.setdefault(word, text)
    return [[word, text] for word, text in list(sample.items())[:REVIEWED]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=("starters", "captions"))
    parser.add_argument("--vocabularies", required=True, help="Acervo's vocabularies folder")
    parser.add_argument("--data-dir", help="an indexed data folder, for captions")
    parser.add_argument("--only", nargs="*", help="starter folders, such as ja-JP")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    names = args.only or sorted(
        path.name
        for path in Path(args.vocabularies).iterdir()
        if path.is_dir() and path.name != "pictures"
    )
    with ProcessPoolExecutor(args.workers) as pool:
        if args.part == "starters":
            rows = list(pool.map(measure_starters, [(args.vocabularies, name) for name in names]))
            for row in rows:
                print(row["starter"], f"{row['found_share']:.1%}", len(row["rejected_words"]))
        else:
            jobs = [(args.vocabularies, name, args.data_dir) for name in names]
            rows = list(pool.map(measure_captions, jobs))
            for row in rows:
                print(
                    {
                        key: value
                        for key, value in row.items()
                        if key not in ("queries", "to_review")
                    }
                )
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
