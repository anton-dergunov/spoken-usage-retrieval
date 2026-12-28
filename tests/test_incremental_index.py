"""An update of the index gives the same index as building it again from the same captions."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from test_corpus_operations import catalogue_with
from test_index_search_api import add_video
from test_sentence_model import FakeModel, install, model  # noqa: F401 - `model` is a fixture

from speech_retrieval import indexing
from speech_retrieval import service as service_module
from speech_retrieval.analysis import InvalidAnalysisError, SimplemmaAnalyzer, clear_analyzer_cache
from speech_retrieval.search import Corpus
from speech_retrieval.service import Indexer
from speech_retrieval.settings import Settings

CASAS = ["Las casas son bonitas.", "Vivo en una casa vieja [risas] y bonita.", "¿Qué casa es esa?"]
PERROS = ["El perro corre por la casa.", "Los perros son bonitos.", "La verdad es que no sé."]
GATOS = ["Mi gato duerme.", "La verdad, mi gato no corre.", "Que casa tan bonita."]


class Site:
    """A caption cache with its catalogues, and the index built from it."""

    def __init__(self, root: Path):
        self.data = root / "data"
        self.catalogues = root / "channels"
        self.database = self.data / "index" / "corpus.sqlite3"
        self.channels("es", one=True, two=True)

    def channels(self, language: str, **enabled: bool) -> None:
        catalogue_with(self.catalogues, language, list(enabled.items()))

    def tracks(self, video: str) -> list[Path]:
        return [
            path.parent
            for path in self.data.glob("raw/corpora/*/*/*/metadata.json")
            if json.loads(path.read_text())["video_id"] == video
        ]

    def add(self, video: str, texts: list[str], *, channel: str = "one", **options: str) -> None:
        add_video(self.data, video, channel, **options)
        self.write(video, texts)

    def write(self, video: str, texts: list[str], **metadata: object) -> None:
        events = [
            {"tStartMs": 1000 + i * 6000, "dDurationMs": 3000, "segs": [{"utf8": text}]}
            for i, text in enumerate(texts)
        ]
        captions = json.dumps({"events": events}, ensure_ascii=False).encode()
        for track in self.tracks(video):
            (track / "subtitles.raw.json3").write_bytes(captions)
            checksum = hashlib.sha256(captions).hexdigest()
            self.relabel(track, content_sha256=checksum, **{"duration": 100, **metadata})

    @staticmethod
    def relabel(track: Path, **metadata: object) -> None:
        path = track / "metadata.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | metadata))

    def remove(self, video: str) -> None:
        shutil.rmtree(self.tracks(video)[0].parent)

    def build(self, **options: Any) -> dict:
        return indexing.build_index(data_dir=self.data, catalogue_dir=self.catalogues, **options)

    def update(self, **options: Any) -> dict:
        return self.build(incremental=True, **options)

    def contents(self, *, spelling: bool = True) -> dict[str, list]:
        """Everything in the index except when it was built and the numbers of its streams."""
        queries = {
            "meta": "SELECT * FROM meta WHERE key != 'built_at'",
            "streams": """SELECT segment_id, name, token_count, source_language, kind, position,
                normalized, char_start, char_end
                FROM token_streams JOIN stream_tokens USING (stream_id)""",
            "ngram_stats": f"""SELECT source_language, normalized, n, total_count, video_count
                {", surface" if spelling else ""} FROM ngram_stats""",
        }
        for table in (
            "videos transcripts segments analyzers form_lexicon language_stats video_totals"
        ).split():
            queries[table] = f"SELECT * FROM {table}"
        with closing(sqlite3.connect(self.database)) as connection:
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
            assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            return {
                name: sorted(connection.execute(query).fetchall(), key=repr)
                for name, query in queries.items()
            }

    def answers(self) -> list:
        """What a host sees: searches in every mode, suggestions and the status."""
        corpus = Corpus(self.data, self.catalogues)
        status = corpus.status().model_dump()
        status.pop("built_at")
        found: list[Any] = [status]
        for language in status["indexed_languages"]:
            found.append(corpus.suggestions(source_language=language, limit=30))
            words: tuple[str, ...] = (
                "casa",
                "la verdad",
                "perro",
                "gato",
                "bonito",
                "corre",
                "house",
            )
            modes: tuple[str, ...] = ("auto", "exact", "lemma")
            if language == "zh":  # Chinese has no lemmas.
                words, modes = ("学习", "中文", "上写", "高兴"), ("auto", "exact")
            found += [
                corpus.search(word, source_language=language, match_mode=mode)
                for word in words
                for mode in modes
            ]
        return found


@pytest.fixture
def site(tmp_path):
    site = Site(tmp_path)
    site.add("casas", CASAS)
    site.add("perros", PERROS, channel="two")
    site.build()
    return site


def counts(report: dict) -> tuple[str, int, int, int, int]:
    names = ("videos_added", "videos_updated", "videos_removed", "videos_unchanged")
    added, updated, removed, unchanged = (report[name] for name in names)
    return report["mode"], added, updated, removed, unchanged


def updated_like_rebuilt(site: Site, *, spelling: bool = True) -> tuple[str, int, int, int, int]:
    """Update, compare with a full build, and return what the update did."""
    report = site.update()
    contents, answers = site.contents(spelling=spelling), site.answers()
    rebuilt = site.build()
    assert contents == site.contents(spelling=spelling)
    assert answers == site.answers()
    differing = {"built_at", "mode", "rebuild_reason", "seconds"}
    differing |= {name for name in report if name.startswith("videos_")}
    assert {k: v for k, v in report.items() if k not in differing} == {
        k: v for k, v in rebuilt.items() if k not in differing
    }
    return counts(report)


# ── what can change ──────────────────────────────────────────────────────────


def test_a_new_video(site):
    site.add("gatos", GATOS)
    assert updated_like_rebuilt(site) == ("incremental", 1, 0, 0, 2)


def test_a_removed_video(site):
    site.add("gatos", GATOS)
    site.build()
    site.remove("casas")
    assert updated_like_rebuilt(site, spelling=False) == ("incremental", 0, 0, 1, 2)


def test_new_captions_of_a_video(site):
    site.write("casas", GATOS)
    assert updated_like_rebuilt(site, spelling=False) == ("incremental", 0, 1, 0, 1)
    assert Corpus(site.data).search("vieja", source_language="es").total_occurrences == 0


def test_a_new_duration_moves_the_end_of_the_last_clip(site):
    site.write("casas", CASAS, duration=16.2)
    assert updated_like_rebuilt(site) == ("incremental", 0, 1, 0, 1)


def test_all_at_once(site):
    site.add("gatos", GATOS)
    site.remove("casas")
    site.write("perros", [*PERROS, "Una frase nueva."])
    assert updated_like_rebuilt(site, spelling=False) == ("incremental", 1, 1, 1, 0)


def test_new_labels_do_not_analyze_the_video_again(site, monkeypatch):
    path = site.catalogues / "es.json"
    catalogue = json.loads(path.read_text())
    catalogue["sections"][0]["channels"][0] |= {
        "varieties": ["es-MX"],
        "regions": ["MX"],
        "speech_style": ["street interviews"],
    }
    path.write_text(json.dumps(catalogue))
    site.relabel(site.tracks("perros")[0], title="Otro título", playable_in_embed=True)
    monkeypatch.setattr(indexing, "_insert_video", None)
    report = site.update()
    monkeypatch.undo()
    assert counts(report) == ("incremental", 0, 2, 0, 0)
    contents = site.contents()
    site.build()
    assert contents == site.contents()
    found = Corpus(site.data, site.catalogues).search(
        "casas", source_language="es", variety="es-MX"
    )
    assert found.variety_occurrences
    assert found.results[0].video.speech_style == ["street interviews"]


def test_a_disabled_channel_leaves_and_returns(site):
    site.channels("es", one=True, two=False)
    assert updated_like_rebuilt(site, spelling=False) == ("incremental", 0, 0, 1, 1)
    site.channels("es", one=True, two=True)
    assert updated_like_rebuilt(site) == ("incremental", 1, 0, 0, 1)


def test_a_language_arrives_and_disappears(site):
    english = ["This house is old.", "The houses are nice.", "The truth is out there."]
    site.channels("en", one=True)
    site.add("houses", english, language="en")
    assert updated_like_rebuilt(site) == ("incremental", 1, 0, 0, 2)
    site.remove("houses")
    assert updated_like_rebuilt(site) == ("incremental", 0, 0, 1, 2)
    assert Corpus(site.data, site.catalogues).status().indexed_languages == ["es"]


def test_a_language_without_spaces(site):
    site.channels("zh", one=True)
    site.add("uno", ["我喜欢学习中文。", "他在墙上写字。"], language="zh", caption_kind="manual")
    site.build()
    site.add("dos", ["我们学习中文很高兴。"], language="zh", caption_kind="manual")
    assert updated_like_rebuilt(site) == ("incremental", 1, 0, 0, 3)
    site.remove("uno")
    assert updated_like_rebuilt(site, spelling=False) == ("incremental", 0, 0, 1, 3)


def test_a_video_with_two_tracks_is_one_video(site):
    site.add("gatos", GATOS)
    # Before manifests existed, a video could have several tracks.
    track = site.tracks("gatos")[0]
    second = track.with_name("trk_second")
    shutil.copytree(track, second)
    site.relabel(second, track_id="trk_second")
    assert updated_like_rebuilt(site) == ("incremental", 1, 0, 0, 2)
    shutil.rmtree(second)
    assert updated_like_rebuilt(site) == ("incremental", 0, 1, 0, 2)


# ── what must not happen ─────────────────────────────────────────────────────


def test_nothing_new_leaves_the_index_alone(site):
    before = site.database.read_bytes()
    built_at = Corpus(site.data, site.catalogues).status().built_at
    report = site.update()
    assert counts(report) == ("incremental", 0, 0, 0, 2)
    assert report["built_at"] == built_at
    assert report["segment_count"] == 6
    assert site.database.read_bytes() == before


def test_only_the_new_video_is_analyzed(site, monkeypatch):
    analyzed = []
    analyze = SimplemmaAnalyzer.analyze

    def counted(self, text):
        analyzed.append(text)
        return analyze(self, text)

    monkeypatch.setattr(SimplemmaAnalyzer, "analyze", counted)
    site.add("gatos", GATOS)
    site.update()
    assert analyzed == GATOS


def test_a_failure_keeps_the_index(site, monkeypatch):
    before = site.database.read_bytes()

    def fail(self, text):
        raise InvalidAnalysisError("broken")

    monkeypatch.setattr(SimplemmaAnalyzer, "analyze", fail)
    site.add("gatos", GATOS)
    site.remove("casas")
    with pytest.raises(InvalidAnalysisError):
        site.update()
    assert site.database.read_bytes() == before
    assert list(site.database.parent.iterdir()) == [site.database]


def test_damaged_captions_of_a_new_video_are_refused(site):
    site.add("gatos", GATOS)
    (site.tracks("gatos")[0] / "subtitles.raw.json3").write_text("{}")
    with pytest.raises(ValueError, match="checksum"):
        site.update()


# ── when everything is built again ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ({"max_ngram": 3}, "max_ngram changed"),
        ({"analyzer": "unicode"}, "analyzer_selection changed"),
    ],
)
def test_other_settings_need_a_full_build(site, options, reason):
    report = site.update(**options)
    assert (counts(report), report["rebuild_reason"]) == (("full", 2, 0, 0, 0), reason)
    assert site.update(**options)["mode"] == "incremental"


def test_other_code_needs_a_full_build(site, monkeypatch):
    monkeypatch.setattr(indexing, "indexing_code", lambda: "other")
    assert site.update()["rebuild_reason"] == "indexing_code changed"


def test_an_index_that_is_missing_or_unreadable_is_built(site):
    site.database.write_bytes(b"not a database, but long enough to look at" * 50)
    assert site.update()["rebuild_reason"] == "the index could not be read"
    site.database.unlink()
    assert site.update()["rebuild_reason"] == "there was no index"
    assert site.build()["rebuild_reason"] == "it was asked for"


def test_an_index_of_version_0_8_is_searched_until_it_is_built_again(site):
    answers = site.answers()
    with closing(sqlite3.connect(site.database)) as connection:
        connection.execute("DROP TABLE video_totals")
        connection.execute("DELETE FROM meta WHERE key IN ('indexing_code', 'sentence_model')")
        connection.commit()
    dump = site.data / "derived" / "corpora" / "es" / "segments.jsonl.gz"
    dump.parent.mkdir(parents=True)
    dump.write_bytes(b"")
    old = site.answers()
    assert old[0]["sentence_model"].pop("cut_by") == {}
    assert answers[0]["sentence_model"]["cut_by"] == {"punctuation": 2}
    assert old[1:] == answers[1:]
    assert site.update()["rebuild_reason"] == "indexing_code changed"
    assert site.answers() == answers
    assert not dump.exists()


def test_another_analyzer_touches_only_its_language(site, monkeypatch):
    site.channels("en", one=True)
    site.add("houses", ["This house is old."], language="en")
    site.build()
    initialize = SimplemmaAnalyzer.__init__

    def upgraded(self, language):
        initialize(self, language)
        if language == "es":
            self.provenance.settings["adapter_version"] = 2

    monkeypatch.setattr(SimplemmaAnalyzer, "__init__", upgraded)
    clear_analyzer_cache()
    try:
        assert updated_like_rebuilt(site) == ("incremental", 0, 2, 0, 1)
    finally:
        monkeypatch.undo()
        clear_analyzer_cache()


# ── with the sentence model ──────────────────────────────────────────────────

BARE = ["hoy hace mucho frío en la calle", "la verdad es que mi perro no corre por la calle"]


@pytest.fixture
def bare(site, model):  # noqa: F811
    """A corpus with captions the model is needed for, before it is installed."""
    site.add("bare", BARE)
    site.write("bare", [" ".join(BARE)])
    site.build()
    return site


def sentences(site: Site) -> list[str]:
    with closing(sqlite3.connect(site.database)) as connection:
        rows = connection.execute(
            "SELECT text FROM segments JOIN videos USING (video_key) WHERE video_id = 'bare'"
        )
        return [row[0] for row in rows]


def test_the_model_comes_and_goes_with_a_full_build(bare, monkeypatch):
    without = bare.contents()
    report = bare.update()
    assert (report["mode"], report["sentence_model"]) == ("incremental", None)
    assert report["cut_by"] == {"model_missing": 1, "punctuation": 2}
    assert "not downloaded" in report["sentence_model_unavailable_reason"]

    install(bare.data / "models" / "sentences")
    report = bare.update()
    assert (report["mode"], report["rebuild_reason"]) == ("full", "sentence_model changed")
    assert report["languages"]["es"]["cut_by"] == {"model": 1, "punctuation": 2}
    status = Corpus(bare.data, bare.catalogues).status().sentence_model
    assert (status.installed, status.used_by_index) == (True, True)
    assert status.cut_by == {"model": 1, "punctuation": 2}
    assert FakeModel.open == 0

    (bare.data / "models" / "sentences" / "model.json").unlink()
    assert bare.update()["rebuild_reason"] == "sentence_model changed"
    assert bare.contents() == without


def test_an_update_with_the_model_is_like_a_full_build(bare):
    install(bare.data / "models" / "sentences")
    bare.build()
    read = len(FakeModel.read)
    assert read == 1
    bare.add("more", ["una casa vieja en la calle mi gato duerme mucho"])
    bare.remove("casas")
    assert updated_like_rebuilt(bare, spelling=False) == ("incremental", 1, 0, 1, 2)
    assert len(FakeModel.read) == read + 1, "only the new captions were read, and only once"
    bare.remove("bare")
    bare.update()
    with closing(sqlite3.connect(bare.data / "derived" / "sentence_scores.sqlite3")) as store:
        assert store.execute("SELECT COUNT(*) FROM sentence_scores").fetchone() == (1,)


def test_the_model_decides_the_passages(bare, monkeypatch):
    install(bare.data / "models" / "sentences")
    long = "hoy hace mucho mucho frío en la calle"
    bare.write("bare", [f"{long} la verdad es que mi perro no corre"])
    for track in bare.tracks("bare"):
        path = track / "subtitles.raw.json3"
        words = f"{long} la verdad es que mi perro no corre".split()
        events = [
            {"tStartMs": i * 400, "dDurationMs": 400, "segs": [{"utf8": word}]}
            for i, word in enumerate(words)
        ]
        path.write_text(json.dumps({"events": events}))
        bare.relabel(track, content_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    bare.build()
    assert sorted(sentences(bare)) == [long, "la verdad es que mi perro no corre"]


def test_a_model_that_fails_changes_nothing(bare, monkeypatch):
    before = bare.database.read_bytes()
    install(bare.data / "models" / "sentences")
    monkeypatch.setattr(FakeModel, "fails_on", "calle")
    with pytest.raises(RuntimeError):
        bare.update()
    assert bare.database.read_bytes() == before
    assert list(bare.database.parent.iterdir()) == [bare.database]
    assert FakeModel.open == 0


# ── through the indexer ──────────────────────────────────────────────────────


def test_an_update_is_incremental_and_a_reindex_is_not(site, monkeypatch):
    monkeypatch.setattr(
        service_module,
        "acquire",
        lambda **_: {"videos": [], "failures": [], "complete": True, "stopped": "exhausted"},
    )
    leftover = site.database.with_name("corpus-killed.sqlite3")
    leftover.write_bytes(b"half an index")
    indexer = Indexer(Settings(data_dir=site.data, catalogue_dir=site.catalogues))
    site.add("gatos", GATOS)
    summary = indexer.update_once()
    assert summary.index is not None
    assert counts(summary.index) == ("incremental", 1, 0, 0, 2)
    assert not leftover.exists()
    assert counts(indexer.reindex()) == ("full", 3, 0, 0, 0)
