"""Corpus operations over HTTP, and indexing that honours a disabled channel."""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_index_search_api import add_video, indexed_data, write_catalogue

from speech_retrieval.api import create_app
from speech_retrieval.contracts import UpdateSummary
from speech_retrieval.indexing import build_index
from speech_retrieval.operations import CorpusOperations
from speech_retrieval.search import Corpus
from speech_retrieval.settings import Settings

TOKEN = "operator-token-for-tests"


class FakeIndexer:
    """Stands in for `Indexer`: records what ran, and can be held until a test releases it."""

    runs: list[str] = []
    numbers: list[tuple[int, int]] = []
    gate: threading.Event | None = None
    fail: Exception | None = None

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _hold(self) -> None:
        if FakeIndexer.gate is not None:
            FakeIndexer.gate.wait(5)
        if FakeIndexer.fail is not None:
            raise FakeIndexer.fail

    def update_once(self) -> UpdateSummary:
        FakeIndexer.runs.append("update")
        FakeIndexer.numbers.append((self.settings.target_videos, self.settings.acquisition_limit))
        self._hold()
        return UpdateSummary(
            started_at="2026-09-17T02:00:00+00:00",
            completed_at="2026-09-17T02:05:00+00:00",
            successful=True,
            downloaded=3,
            cached=10,
            failures=0,
            languages=[],
            index=None,
        )

    def reindex(self) -> dict:
        FakeIndexer.runs.append("reindex")
        self._hold()
        return {"video_count": 2}


@pytest.fixture(autouse=True)
def fresh_fake():
    FakeIndexer.runs, FakeIndexer.gate, FakeIndexer.fail = [], None, None
    FakeIndexer.numbers = []
    yield
    if FakeIndexer.gate is not None:
        FakeIndexer.gate.set()


def settings_for(tmp_path, **overrides):
    data_dir, catalogue_dir = indexed_data(tmp_path)
    return Settings(
        data_dir=data_dir,
        catalogue_dir=catalogue_dir,
        enable_channel_mutations=True,
        operator_token=TOKEN,
        **overrides,
    )


@pytest.fixture
def client(tmp_path):
    settings = settings_for(tmp_path)
    app = create_app(settings)
    with TestClient(app) as test_client:
        app.state.operations = CorpusOperations(settings, indexer=FakeIndexer)
        test_client.headers["Authorization"] = f"Bearer {TOKEN}"
        yield test_client


def follow(client, operation_id):
    for _ in range(200):
        body = client.get(f"/api/v1/corpus/operations/{operation_id}").json()
        if body["status"] not in ("queued", "running"):
            return body
        threading.Event().wait(0.02)
    raise AssertionError("the operation never finished")


def test_an_update_is_started_and_followed_to_its_end(client):
    started = client.post("/api/v1/corpus/operations", json={"operation": "update"})
    assert started.status_code == 202
    assert started.json()["status"] == "queued"
    finished = follow(client, started.json()["operation_id"])
    assert finished["status"] == "completed"
    assert finished["successful"] is True
    assert finished["summary"]["downloaded"] == 3
    assert FakeIndexer.runs == ["update"]


def test_a_reindex_reports_the_index_it_built(client):
    started = client.post("/api/v1/corpus/operations", json={"operation": "reindex"})
    finished = follow(client, started.json()["operation_id"])
    assert finished["index"] == {"video_count": 2}
    assert FakeIndexer.runs == ["reindex"]


def test_a_second_request_while_one_is_active_is_answered_with_it(client):
    FakeIndexer.gate = threading.Event()
    first = client.post("/api/v1/corpus/operations", json={"operation": "update"})
    second = client.post("/api/v1/corpus/operations", json={"operation": "reindex"})
    assert second.status_code == 200
    assert second.json()["operation_id"] == first.json()["operation_id"]
    FakeIndexer.gate.set()
    follow(client, first.json()["operation_id"])
    assert FakeIndexer.runs == ["update"]
    listed = client.get("/api/v1/corpus/operations").json()
    assert [item["operation_id"] for item in listed] == [first.json()["operation_id"]]


def test_a_failure_is_recorded_on_the_operation(client):
    FakeIndexer.fail = RuntimeError("another corpus operation is already running")
    started = client.post("/api/v1/corpus/operations", json={})
    finished = follow(client, started.json()["operation_id"])
    assert finished["status"] == "failed"
    assert finished["successful"] is False
    assert "already running" in finished["error"]


def test_operations_need_the_operator_token(client):
    client.headers.pop("Authorization")
    assert client.post("/api/v1/corpus/operations", json={}).status_code == 401
    assert client.get("/api/v1/corpus/operations").status_code == 401
    assert FakeIndexer.runs == []


def test_operations_are_off_where_management_is(tmp_path):
    app = create_app(
        settings_for(tmp_path).with_overrides(enable_channel_mutations=False, operator_token=None)
    )
    with TestClient(app) as test_client:
        assert test_client.post("/api/v1/corpus/operations", json={}).status_code == 404


def test_an_unknown_operation_is_not_found_and_an_unknown_kind_refused(client):
    assert client.get("/api/v1/corpus/operations/nope").status_code == 404
    assert client.post("/api/v1/corpus/operations", json={"operation": "delete"}).status_code == 422


def test_an_operation_active_when_the_process_stopped_is_recorded_as_interrupted(tmp_path):
    settings = settings_for(tmp_path)
    reports = settings.data_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "corpus-operations.json").write_text(
        json.dumps(
            [
                {
                    "operation_id": "left-running",
                    "operation": "update",
                    "status": "running",
                    "created_at": "2026-09-17T02:00:00+00:00",
                    "started_at": "2026-09-17T02:00:01+00:00",
                }
            ]
        )
    )
    operations = CorpusOperations(settings, indexer=FakeIndexer)
    record = operations.get("left-running")
    assert record.status == "interrupted"
    assert operations.active() is None

    async def start():
        started, fresh = await operations.start("update")
        await operations.wait()
        return started, fresh

    started, fresh = asyncio.run(start())
    assert fresh is True
    assert operations.get(started.operation_id).status == "completed"


# ── what is kept of every update ────────────────────────────────────────────


def language(name="es", **values):
    return {
        "source_language": name,
        "downloaded": 0,
        "cached": 0,
        "failures": 0,
        "complete": True,
        **values,
    }


def ended(identifier, *languages, at="2026-12-28T02:00:00+00:00", **values):
    """An update as `corpus-operations.json` holds it."""
    return {
        "operation_id": identifier,
        "operation": "update",
        "status": "completed",
        "successful": True,
        "created_at": at,
        "started_at": at,
        "completed_at": at,
        "summary": {
            "started_at": at,
            "completed_at": at,
            "successful": True,
            "downloaded": sum(item["downloaded"] for item in languages),
            "cached": 0,
            "failures": 0,
            "languages": list(languages),
            "index": {},
        },
        **values,
    }


def stored(settings, name, *records):
    reports = settings.data_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / name).write_text(json.dumps(list(records)), encoding="utf-8")


def recently(days=1):
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def test_an_update_is_done_with_the_numbers_it_was_given(client):
    started = client.post(
        "/api/v1/corpus/operations", json={"target_videos": 700, "acquisition_limit": 30}
    )
    follow(client, started.json()["operation_id"])
    follow(client, client.post("/api/v1/corpus/operations", json={}).json()["operation_id"])
    assert FakeIndexer.numbers == [(700, 30), (500, 100)]
    body = client.get("/api/v1/corpus/updates").json()
    assert (body["target_videos"], body["acquisition_limit"]) == (500, 100)
    assert [(item["target_videos"], item["acquisition_limit"]) for item in body["updates"]] == [
        (500, 100),
        (700, 30),
    ]


@pytest.mark.parametrize(
    "body", [{"acquisition_limit": 0}, {"operation": "reindex", "target_videos": 700}]
)
def test_numbers_that_make_no_sense_are_refused(client, body):
    assert client.post("/api/v1/corpus/operations", json=body).status_code == 422
    assert FakeIndexer.runs == []


def test_the_history_needs_the_operator_token(client):
    client.headers.pop("Authorization")
    assert client.get("/api/v1/corpus/updates").status_code == 401


def test_only_updates_are_remembered_and_a_failed_one_says_why(client):
    follow(client, client.post("/api/v1/corpus/operations", json={}).json()["operation_id"])
    reindex = client.post("/api/v1/corpus/operations", json={"operation": "reindex"})
    follow(client, reindex.json()["operation_id"])
    FakeIndexer.fail = RuntimeError("another corpus operation is already running")
    follow(client, client.post("/api/v1/corpus/operations", json={}).json()["operation_id"])
    failed, completed = client.get("/api/v1/corpus/updates").json()["updates"]
    assert (failed["status"], failed["downloaded"]) == ("failed", 0)
    assert "already running" in failed["error"]
    assert (completed["status"], completed["downloaded"]) == ("completed", 3)


def test_the_history_begins_with_the_updates_still_recorded_in_full(tmp_path):
    settings = settings_for(tmp_path)
    stored(
        settings,
        "corpus-operations.json",
        ended(
            "refused",
            language(downloaded=11, videos=11, target=1500, stopped="limit"),
            language("de", downloaded=3, videos=3, target=1500, stopped="refused", complete=False),
            at=recently(1),
        ),
        ended("before-0.10", language(downloaded=1, cached=9), at=recently(30)),
        ended("nothing-listed", language(complete=False, failures=9), at=recently(31)),
        ended("too-old", language(downloaded=5), at=recently(400)),
        ended("rebuilt", at=recently(2), operation="reindex", summary=None),
    )
    refused, older, unlisted = CorpusOperations(settings, indexer=FakeIndexer).updates().updates
    assert (refused.downloaded, refused.videos, refused.refused) == (14, 14, True)
    assert [(item.source_language, item.stopped) for item in refused.languages] == [
        ("es", "limit"),
        ("de", "refused"),
    ]
    # Those counts were of the few videos an update looked at, not of the corpus.
    assert (older.downloaded, older.videos, older.refused) == (1, None, False)
    assert older.languages[0].stopped is None
    assert unlisted.languages[0].stopped == "failed"
    # Starting again adds nothing twice.
    assert len(CorpusOperations(settings, indexer=FakeIndexer).updates().updates) == 3


def test_an_interrupted_update_is_remembered_and_a_year_is_kept(tmp_path):
    settings = settings_for(tmp_path)
    stored(settings, "corpus-operations.json", ended("last-year", at=recently(364)))
    CorpusOperations(settings, indexer=FakeIndexer)
    kept = json.loads((settings.data_dir / "reports" / "corpus-updates.json").read_text())
    stored(settings, "corpus-updates.json", *kept, {**kept[0], "completed_at": recently(366)})
    stored(
        settings,
        "corpus-operations.json",
        ended("cut-off", at=recently(0), status="running", summary=None, completed_at=None),
    )
    cut_off, last_year = CorpusOperations(settings, indexer=FakeIndexer).updates().updates
    assert (cut_off.operation_id, cut_off.status) == ("cut-off", "interrupted")
    assert "stopped" in (cut_off.error or "")
    assert last_year.operation_id == "last-year"


# ── a status costs nothing ──────────────────────────────────────────────────


def test_a_status_loads_no_analyzer_and_scans_no_captions(client, monkeypatch):
    from speech_retrieval import audio, search

    def loaded(*_args, **_kwargs):
        raise AssertionError("a status loaded something")

    monkeypatch.setattr(search, "recorded_analyzer", loaded)
    monkeypatch.setattr(audio, "audio_storage", loaded)
    status = client.get("/api/v1/status").json()
    assert (status["ready"], status["error"]) == (True, None)
    assert status["audio"]["enabled"] is False
    corpus = Corpus(client.app.state.settings)
    with contextlib.closing(corpus._connect()) as connection:
        passages = connection.execute("SELECT COUNT(*) FROM segments").fetchone()[0]
    assert status["segments"] == passages > 0


def test_a_status_still_says_when_an_analyzer_has_changed(client, monkeypatch):
    from speech_retrieval import analysis

    monkeypatch.setattr(analysis, "version", lambda _name: "0.0.0")
    status = client.get("/api/v1/status").json()
    assert status["ready"] is False
    assert "rebuild" in status["error"]


def test_the_history_is_bounded(tmp_path):
    settings = settings_for(tmp_path)
    operations = CorpusOperations(settings, indexer=FakeIndexer)

    async def run_many():
        for _ in range(55):
            await operations.start("reindex")
            await operations.wait()

    asyncio.run(run_many())
    assert len(operations.list(50)) == 50


# ── indexing honours `enabled` ──────────────────────────────────────────────


def catalogue_with(catalogue_dir, language, channels):
    catalogue_dir.mkdir(parents=True, exist_ok=True)
    (catalogue_dir / f"{language}.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "language": language,
                "sections": [
                    {
                        "id": "fixtures",
                        "name": "Fixtures",
                        "channels": [
                            {
                                "id": identifier,
                                "name": identifier,
                                "url": f"https://example.test/{identifier}",
                                "enabled": enabled,
                            }
                            for identifier, enabled in channels
                        ],
                    }
                ],
            }
        )
    )


def test_a_disabled_channels_clips_leave_search_at_the_next_build(tmp_path):
    data_dir = tmp_path / "data"
    catalogue_dir = tmp_path / "channels"
    catalogue_with(catalogue_dir, "es", [("channel-one", True), ("channel-two", True)])
    add_video(data_dir, "video-one", "Channel One")
    add_video(data_dir, "video-two", "Channel Two")
    build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)
    before = Corpus(data_dir, catalogue_dir).search(
        "la verdad", source_language="es", match_mode="exact"
    )
    assert {item["video"]["id"] for item in before["results"]} == {"video-one", "video-two"}

    catalogue_with(catalogue_dir, "es", [("channel-one", True), ("channel-two", False)])
    report = build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)
    after = Corpus(data_dir, catalogue_dir).search(
        "la verdad", source_language="es", match_mode="exact"
    )
    assert {item["video"]["id"] for item in after["results"]} == {"video-one"}
    assert report["excluded_disabled_channels"] == {"es/channel-two": 1}
    assert report["video_count"] == 1
    # The captions stay cached: switching it back on needs no download.
    assert (data_dir / "raw" / "corpora" / "es").exists()
    catalogue_with(catalogue_dir, "es", [("channel-one", True), ("channel-two", True)])
    assert build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)["video_count"] == 2


def test_a_channel_no_longer_listed_keeps_its_clips(tmp_path):
    data_dir = tmp_path / "data"
    catalogue_dir = tmp_path / "channels"
    catalogue_with(catalogue_dir, "es", [("channel-one", True)])
    add_video(data_dir, "video-one", "Channel One")
    add_video(data_dir, "video-two", "Channel Two")
    assert build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)["video_count"] == 2


def test_without_a_catalogue_everything_cached_is_indexed(tmp_path):
    data_dir = tmp_path / "data"
    add_video(data_dir, "video-one", "Channel One")
    assert build_index(data_dir=data_dir)["excluded_disabled_channels"] == {}


def test_every_channel_disabled_is_refused_rather_than_an_empty_index(tmp_path):
    data_dir = tmp_path / "data"
    catalogue_dir = tmp_path / "channels"
    catalogue_with(catalogue_dir, "es", [("channel-one", False)])
    add_video(data_dir, "video-one", "Channel One")
    with pytest.raises(ValueError, match="disabled channel"):
        build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)


def test_the_indexer_passes_its_catalogue_to_the_build(tmp_path, monkeypatch):
    from speech_retrieval import Indexer
    from speech_retrieval import service as service_module

    seen = {}
    monkeypatch.setattr(service_module, "build_index", lambda **kwargs: seen.update(kwargs) or {})
    settings = settings_for(tmp_path)
    write_catalogue(settings.catalogue_dir, "es")
    Indexer(settings).reindex()
    assert seen["catalogue_dir"] == settings.catalogue_dir
