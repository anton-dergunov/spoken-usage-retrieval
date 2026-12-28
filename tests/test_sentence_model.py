"""The scores of the sentence model, with a stand-in for the model itself."""

from __future__ import annotations

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from speech_retrieval import cli, sentence_model
from speech_retrieval.sentence_model import FILES, IDENTITY, MANIFEST, SentenceScores
from speech_retrieval.settings import Settings


class FakeModel:
    """Sure of a sentence end after the words in `ends`. Notes what it reads and if it is closed."""

    ends: tuple[str, ...] = ("calle",)
    fails_on: str | None = None
    read: list[tuple[str, int]] = []
    open = 0

    def __init__(self, folder: Path, threads: int) -> None:
        type(self).open += 1

    def __call__(self, text: str, step: int) -> list[float]:
        if self.fails_on and self.fails_on in text:
            raise RuntimeError("the model failed")
        self.read.append((text, step))
        return [
            0.9912345678 if text[: i + 1].endswith(self.ends) else 0.001 for i in range(len(text))
        ]

    def close(self) -> None:
        type(self).open -= 1


def install(folder: Path, identity: str = IDENTITY) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        (folder / name).write_text("{}")
    (folder / MANIFEST).write_text(json.dumps({"identity": identity}))


@pytest.fixture
def model(monkeypatch):
    """The extra is installed, and the stand-in is what it runs."""
    monkeypatch.setattr(sentence_model, "_extra_installed", lambda: True)
    monkeypatch.setattr(sentence_model, "_Model", FakeModel)
    monkeypatch.setattr(FakeModel, "read", [])
    monkeypatch.setattr(FakeModel, "open", 0)
    return FakeModel


def score(scores: SentenceScores, track: str, text: str = "en la calle ya", step: int = 384):
    scorer = scores.scorer(track)
    assert scorer is not None
    return scorer(text, [1, 4, 10, 13], step)


def test_a_score_is_asked_for_once(model, tmp_path):
    install(tmp_path / "models" / "sentences")
    with SentenceScores(tmp_path) as scores:
        first = score(scores, "one")
        assert first == [0.001, 0.001, 0.991235, 0.001]  # rounded, as it is stored
        assert score(scores, "one") == first
    with SentenceScores(tmp_path) as scores:
        assert score(scores, "one") == first
        assert model.open == 0, "stored scores need no model"
    assert len(model.read) == 1


def test_other_captions_another_step_or_another_model_are_read_again(model, tmp_path, monkeypatch):
    install(tmp_path / "models" / "sentences")
    with SentenceScores(tmp_path) as scores:
        score(scores, "one")
        score(scores, "one", "en la plaza ya")
        score(scores, "one", "en la plaza ya", 256)
        scorer = scores.scorer("one")
        assert scorer is not None
        scorer("en la plaza ya", [4, 13], 256)  # the same text, in other units
        monkeypatch.setattr(sentence_model, "IDENTITY", "a newer one")
        scorer("en la plaza ya", [4, 13], 256)
    assert len(model.read) == 5
    with closing(sqlite3.connect(tmp_path / "derived" / "sentence_scores.sqlite3")) as store:
        assert store.execute("SELECT track_id, model FROM sentence_scores").fetchall() == [
            ("one", "a newer one")
        ]


def test_what_was_read_before_a_failure_is_kept_and_the_model_is_closed(
    model, tmp_path, monkeypatch
):
    install(tmp_path / "models" / "sentences")
    monkeypatch.setattr(model, "fails_on", "plaza")
    with pytest.raises(RuntimeError), SentenceScores(tmp_path) as scores:
        score(scores, "one")
        assert model.open == 1
        score(scores, "two", "en la plaza ya")
    assert model.open == 0
    monkeypatch.setattr(model, "fails_on", None)
    with SentenceScores(tmp_path) as scores:
        score(scores, "one")
        score(scores, "two", "en la plaza ya")
    assert [text for text, _ in model.read] == ["en la calle ya", "en la plaza ya"]


def test_an_answer_that_is_no_number_is_refused(model, tmp_path, monkeypatch):
    install(tmp_path / "models" / "sentences")
    monkeypatch.setattr(model, "__call__", lambda self, text, step: [float("nan")] * len(text))
    with pytest.raises(ValueError, match="no usable scores"), SentenceScores(tmp_path) as scores:
        score(scores, "one")


def test_tracks_that_left_the_cache_are_forgotten(model, tmp_path):
    install(tmp_path / "models" / "sentences")
    with SentenceScores(tmp_path) as scores:
        score(scores, "one")
        score(scores, "two")
        scores.keep_only({"two", "three"})
        score(scores, "two")
        score(scores, "one")
    assert len(model.read) == 3


def test_why_the_model_cannot_be_used(model, tmp_path, monkeypatch):
    folder = tmp_path / "models" / "sentences"

    def reason() -> str:
        scores = SentenceScores(tmp_path)
        assert scores.identity is None and scores.scorer("one") is None
        assert scores.unavailable_reason is not None
        return scores.unavailable_reason

    assert "not downloaded" in reason()
    install(folder, "sat-12l-sm@older")
    assert "another version" in reason()
    install(folder)
    assert SentenceScores(tmp_path).identity == IDENTITY
    (folder / "tokenizer.json").unlink()
    assert "tokenizer.json is missing" in reason()
    monkeypatch.setattr(sentence_model, "_extra_installed", lambda: False)
    assert "extra is not installed" in reason()
    with SentenceScores(tmp_path) as scores:
        scores.keep_only(set())
    assert not (tmp_path / "derived").exists(), "nothing is created without the model"


def fake_hub(monkeypatch, *, broken: str | None = None) -> list[tuple[str, str, str]]:
    asked = []

    def download(repository, name, *, revision, local_dir):
        asked.append((repository, name, revision))
        if name == broken:
            raise OSError("no connection")
        (Path(local_dir) / name).write_text("new")

    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=download))
    return asked


def test_the_command_downloads_the_pinned_files(model, tmp_path, monkeypatch, capsys):
    asked = fake_hub(monkeypatch)
    monkeypatch.setenv("SPEECH_RETRIEVAL_SENTENCE_MODEL_DIR", str(tmp_path / "elsewhere"))
    arguments = ["--data-dir", str(tmp_path / "data"), "--json"]
    assert cli.main(["models", "download-sentences", *arguments]) == 0
    assert json.loads(capsys.readouterr().out)["model"] == IDENTITY
    assert asked == [(source, name, revision) for name, (source, revision) in FILES.items()]
    assert sorted(path.name for path in (tmp_path / "elsewhere").iterdir()) == sorted(
        [*FILES, MANIFEST]
    )
    assert sentence_model.unavailable_reason(tmp_path / "elsewhere") is None
    assert cli.main(["models", "list", "--data-dir", str(tmp_path / "data")]) == 0
    assert "sentences\tinstalled\tsat-12l-sm" in capsys.readouterr().out


def test_a_download_that_stops_leaves_what_was_there(model, tmp_path, monkeypatch):
    install(tmp_path)
    fake_hub(monkeypatch, broken="tokenizer.json")
    with pytest.raises(OSError):
        sentence_model.download_model(tmp_path)
    assert sentence_model.unavailable_reason(tmp_path) is None
    assert (tmp_path / "config.json").read_text() == "{}"
    assert sorted(path.name for path in tmp_path.iterdir()) == sorted([*FILES, MANIFEST])


def test_the_download_needs_the_extra(tmp_path, monkeypatch):
    monkeypatch.setattr(sentence_model, "_extra_installed", lambda: False)
    with pytest.raises(ValueError, match="uv sync --extra sentences"):
        sentence_model.download_model(tmp_path)


def test_the_settings(tmp_path, monkeypatch):
    assert Settings(data_dir=tmp_path).resolved_sentence_model_dir == (
        tmp_path.resolve() / "models" / "sentences"
    )
    monkeypatch.setenv("SPEECH_RETRIEVAL_SENTENCE_MODEL_DIR", "")
    monkeypatch.setenv("SPEECH_RETRIEVAL_SENTENCE_MODEL_THREADS", "3")
    settings = Settings.from_env()
    assert (settings.sentence_model_dir, settings.sentence_model_threads) == (None, 3)
    with pytest.raises(ValueError):
        Settings(sentence_model_threads=0)
