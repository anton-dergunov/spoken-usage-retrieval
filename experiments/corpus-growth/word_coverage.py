#!/usr/bin/env python3
"""How many words of a vocabulary have a passage, depending on the number of videos.

    uv run python experiments/corpus-growth/word_coverage.py es <vocabulary directory> ...

A vocabulary directory holds one YAML file per word, as in Acervo's `vocabularies/es-ES/es`. Smaller
corpora are random draws from the local index, ten for each size. Phrases are left out.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

from speech_retrieval.text import normalize_token

INDEX = Path(__file__).parents[2] / "data" / "index" / "corpus.sqlite3"
HEADWORD_RE = re.compile(r"^(?:headword|lemma|word):\s*[\"']?([^\"'\n]+)", re.MULTILINE)
SPANISH_ARTICLE_RE = re.compile(r"^(el|la|los|las|un|una)\s+")
SIZES = (31, 62, 125)
DRAWS = 10
AT_LEAST = (1, 5, 20)


def read_words(directories: list[Path]) -> list[str]:
    words = set()
    for path in (path for directory in directories for path in directory.glob("*.yaml")):
        found = HEADWORD_RE.search(path.read_text(encoding="utf-8"))
        word = (found.group(1) if found else path.stem).strip().lower()
        word = SPANISH_ARTICLE_RE.sub("", word)
        if " " not in word:
            words.add(normalize_token(word))
    return sorted(words)


def main() -> None:
    language, *directories = sys.argv[1:]
    words = read_words([Path(directory) for directory in directories])
    connection = sqlite3.connect(f"file:{INDEX}?mode=ro", uri=True)
    passages: dict[str, dict[str, int]] = defaultdict(dict)
    for word, video, count in connection.execute(
        """SELECT tokens.normalized, segments.video_key, COUNT(DISTINCT segments.segment_id)
        FROM stream_tokens tokens
        JOIN token_streams streams ON streams.stream_id = tokens.stream_id
        JOIN segments ON segments.segment_id = streams.segment_id
        WHERE tokens.source_language = ?
          AND tokens.normalized IN (SELECT value FROM json_each(?))
        GROUP BY 1, 2""",
        (language, json.dumps(words)),
    ):
        passages[word][video] = count
    videos = [
        row[0]
        for row in connection.execute(
            "SELECT video_key FROM videos WHERE source_language = ? ORDER BY video_key", (language,)
        )
    ]
    random.seed(1)
    print(f"{len(words)} words, {len(videos)} videos")
    for size in (*(size for size in SIZES if size < len(videos)), len(videos)):
        draws = DRAWS if size < len(videos) else 1
        reached = dict.fromkeys(AT_LEAST, 0)
        for _ in range(draws):
            drawn = set(random.sample(videos, size))
            for word in words:
                count = sum(n for video, n in passages[word].items() if video in drawn)
                for least in AT_LEAST:
                    reached[least] += count >= least
        shares = [f">={least}: {reached[least] / draws / len(words):.0%}" for least in AT_LEAST]
        print(size, *shares, sep="\t")


if __name__ == "__main__":
    main()
