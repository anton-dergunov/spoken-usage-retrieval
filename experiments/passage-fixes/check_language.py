"""How well `text_is_in` tells the languages of the cached automatic captions apart.

    uv run python experiments/passage-fixes/check_language.py

Every track is judged as its own language, and up to ten tracks of each language as every other.
"""

from __future__ import annotations

import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from compare import tracks

from speech_retrieval.captions import automatic_units
from speech_retrieval.language_check import text_is_in
from speech_retrieval.text import LABEL_RE

RESULTS = Path(__file__).with_name("language-check.json")


def judge(language: str, paths: list[str], languages: list[str]) -> tuple[str, dict, list[str]]:
    texts = {}
    for path in paths:
        units = automatic_units(json.loads(Path(path).read_text(encoding="utf-8")))
        texts[path] = LABEL_RE.sub(" ", " ".join(unit.text for unit in units))
    refused = [
        Path(path).parents[1].name for path in paths if not text_is_in(texts[path], language)
    ]
    taken = {
        other: sum(text_is_in(text, other) for text in list(texts.values())[:10])
        for other in languages
        if other != language
    }
    return language, {key: value for key, value in taken.items() if value}, refused


def main() -> None:
    paths: dict[str, list[str]] = defaultdict(list)
    for language, _metadata, captions in tracks():
        if language != "zh":
            paths[language].append(captions)
    languages = sorted([*paths, "zh"])
    results = {}
    with ProcessPoolExecutor(3, mp_context=get_context("spawn")) as pool:
        jobs = [pool.submit(judge, item, paths[item], languages) for item in sorted(paths)]
        for job in jobs:
            language, taken, refused = job.result()
            results[language] = {
                "tracks": len(paths[language]),
                "refused_as_own": refused,
                "accepted_as_other_of_10": taken,
            }
            print(language, results[language])
    RESULTS.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
