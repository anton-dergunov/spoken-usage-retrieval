"""The corpus of the README's quick start: it builds from a clean clone, and shows the ranking."""

from __future__ import annotations

import shutil
from pathlib import Path

from speech_retrieval import Corpus, Settings
from speech_retrieval.indexing import build_index

ROOT = Path(__file__).resolve().parents[1]


def test_the_quick_start_finds_every_form_and_puts_the_bad_passages_last(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "examples" / "corpus" / "raw", tmp_path / "raw")
    build_index(data_dir=tmp_path)
    with Corpus(Settings(data_dir=tmp_path, catalogue_dir=ROOT / "config" / "channels")) as corpus:
        results = corpus.search("correr", source_language="es", limit=20).results

    sentences = [result.sentence for result in results]
    assert {"correr", "corrimos", "corrió", "corriendo"} <= {
        word.strip(".,").lower() for sentence in sentences for word in sentence.split()
    }
    assert {sentence.split(",")[0] for sentence in sentences[-3:]} == {
        "Y bueno",
        "Corre brunalto semiclo",
        "Corre",
    }
