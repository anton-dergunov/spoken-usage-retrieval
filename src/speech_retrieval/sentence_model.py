"""The model that finds sentence ends in captions without punctuation, and its stored scores.

`sat-12l-sm` reads only text. It is optional: the `sentences` extra runs it, and only an explicit
command downloads it. It takes about 5 seconds for 500 tokens on a small server, so what it says
about a caption track is kept, and a rebuild of the index asks it only about what is new.
"""

from __future__ import annotations

import ctypes
import gc
import hashlib
import importlib.util
import json
import math
import os
import shutil
import sqlite3
import tempfile
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

from .packing import pack, unpack
from .sentence_cuts import Scorer

#: The model and its tokenizer both have the MIT licence.
MODEL = "sat-12l-sm"
MODEL_SOURCE = ("segment-any-text/sat-12l-sm", "d70c72a9331b2d5a9e82baad00c64964a23a09bb")
TOKENIZER_SOURCE = ("facebookAI/xlm-roberta-base", "e73636d4f797dec63c3081bb6ed5c7b0bb3f2089")
FILES = {
    "config.json": MODEL_SOURCE,
    "model_optimized.onnx": MODEL_SOURCE,
    "tokenizer.json": TOKENIZER_SOURCE,
}
MANIFEST = "model.json"
#: Which model made a score. The tuned numbers in `sentence_cuts.py` belong to it.
IDENTITY = f"{MODEL}@{MODEL_SOURCE[1][:12]}+{TOKENIZER_SOURCE[1][:12]}"
#: The best trade between speed and memory on the server (`experiments/better-cuts`).
BLOCK_SIZE, BATCH_SIZE = 512, 4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sentence_scores (
    track_id TEXT PRIMARY KEY,
    -- What was read and by which model. A row with another value is replaced.
    input_sha256 TEXT NOT NULL,
    model TEXT NOT NULL,
    scores_packed BLOB NOT NULL
);
"""


def default_folder(data_dir: Path) -> Path:
    return data_dir / "models" / "sentences"


def _extra_installed() -> bool:
    return importlib.util.find_spec("wtpsplit_lite") is not None


def unavailable_reason(folder: Path) -> str | None:
    """Why the model in this folder cannot be used, or None if it can. Loads nothing."""
    command = "speech-retrieval models download-sentences"
    if not _extra_installed():
        return "the sentences extra is not installed"
    try:
        found = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))["identity"]
    except (OSError, ValueError, KeyError, TypeError):
        return f"the model is not downloaded; run `{command}`"
    if found != IDENTITY:
        return f"another version of the model is downloaded; run `{command}`"
    missing = [name for name in FILES if not (folder / name).is_file()]
    if missing:
        return f"{', '.join(missing)} is missing; run `{command}`"
    return None


def download_model(folder: Path) -> dict[str, Any]:
    """Fetch the model at its pinned revision. The manifest comes last and makes it count."""
    if not _extra_installed():
        raise ValueError("Install the sentences extra first: uv sync --extra sentences")
    from huggingface_hub import hf_hub_download

    folder.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="download-", dir=folder))
    try:
        for name, (repository, revision) in FILES.items():
            hf_hub_download(repository, name, revision=revision, local_dir=temporary)
        (folder / MANIFEST).unlink(missing_ok=True)
        for name in FILES:
            os.replace(temporary / name, folder / name)
        sources = {
            name: {"repository": repository, "revision": revision}
            for name, (repository, revision) in FILES.items()
        }
        manifest = {"identity": IDENTITY, "license": "MIT", "files": sources}
        (folder / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
    size = sum((folder / name).stat().st_size for name in FILES)
    return {"folder": str(folder), "model": IDENTITY, "megabytes": round(size / 1e6)}


class _Model:
    """How likely a sentence ends after each character of a text."""

    def __init__(self, folder: Path, threads: int) -> None:
        import onnxruntime
        from wtpsplit_lite import SaT

        onnxruntime.disable_telemetry_events()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self._sat: Any = SaT(
            str(folder),
            tokenizer_name_or_path=str(folder),
            ort_providers=["CPUExecutionProvider"],
            ort_kwargs={"sess_options": options},
        )

    def __call__(self, text: str, step: int) -> Any:
        return self._sat.predict_proba(
            text, stride=step, block_size=BLOCK_SIZE, batch_size=BATCH_SIZE
        )

    def close(self) -> None:
        # The library keeps every tokenizer it has loaded for as long as the process lives.
        type(self._sat.tokenizer).from_pretrained.cache_clear()
        self._sat = None


def _return_memory() -> None:
    """Without this the C library of Linux keeps about 450 MB of what the model used."""
    gc.collect()
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError, TypeError):
        pass  # Another C library, which has no such call.


class SentenceScores:
    """The scores for the caption tracks of one build. Loads the model when one is not stored.

    An update runs inside the serving process, so leaving the context gives the memory back.
    """

    def __init__(self, data_dir: Path, folder: Path | None = None, *, threads: int = 2) -> None:
        self.folder = folder or default_folder(data_dir)
        self.threads = threads
        self.path = data_dir / "derived" / "sentence_scores.sqlite3"
        self.unavailable_reason = unavailable_reason(self.folder)
        self._model: _Model | None = None
        self._store: sqlite3.Connection | None = None

    @property
    def identity(self) -> str | None:
        return None if self.unavailable_reason else IDENTITY

    def __enter__(self) -> SentenceScores:
        return self

    def __exit__(self, *_: object) -> None:
        if self._store is not None:
            self._store.close()
            self._store = None
        if self._model is not None:
            self._model.close()
            self._model = None
            _return_memory()

    def _connection(self) -> sqlite3.Connection:
        if self._store is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._store = sqlite3.connect(self.path)
            self._store.execute(_SCHEMA)
        return self._store

    def scorer(self, track_id: str) -> Scorer | None:
        """What `Cutter` asks about this track, or None without the model."""
        if self.unavailable_reason:
            return None
        return lambda text, ends, step: self._scores(track_id, text, ends, step)

    def _scores(self, track_id: str, text: str, ends: Sequence[int], step: int) -> list[float]:
        read = json.dumps([IDENTITY, step, text, list(ends)], ensure_ascii=False)
        checksum = hashlib.sha256(read.encode("utf-8")).hexdigest()
        store = self._connection()
        row = store.execute(
            "SELECT scores_packed FROM sentence_scores WHERE track_id = ? AND input_sha256 = ?",
            (track_id, checksum),
        ).fetchone()
        if row is not None:
            return unpack(row[0])
        if self._model is None:
            self._model = _Model(self.folder, self.threads)
        likely = self._model(text, step)
        # Rounded before the first use, so that a stored score cuts in the same places.
        scores = [round(float(likely[end]), 6) for end in ends]
        if not all(map(math.isfinite, scores)):
            raise ValueError(f"the sentence model gave no usable scores for {track_id}")
        with store:
            store.execute(
                "INSERT OR REPLACE INTO sentence_scores VALUES (?, ?, ?, ?)",
                (track_id, checksum, IDENTITY, pack(scores)),
            )
        return scores

    def keep_only(self, track_ids: Collection[str]) -> None:
        """Forget the tracks that are no longer cached."""
        if not self.path.exists():
            return
        store = self._connection()
        stored = {row[0] for row in store.execute("SELECT track_id FROM sentence_scores")}
        with store:
            store.executemany(
                "DELETE FROM sentence_scores WHERE track_id = ?",
                [(track_id,) for track_id in stored.difference(track_ids)],
            )
