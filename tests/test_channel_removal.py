"""Removing a channel: off the list, its downloads off the disk, its clips out of the next index."""

from __future__ import annotations

import json
import shutil

import pytest
from fastapi.testclient import TestClient
from test_corpus_operations import TOKEN, catalogue_with
from test_index_search_api import add_video

from speech_retrieval.api import create_app
from speech_retrieval.cached_videos import SkippedVideos
from speech_retrieval.catalogue import load_catalogue, seed_catalogues
from speech_retrieval.channels import ChannelRepository
from speech_retrieval.cli import main
from speech_retrieval.contracts import ChannelCreate
from speech_retrieval.indexing import build_index
from speech_retrieval.search import Corpus
from speech_retrieval.service import Indexer
from speech_retrieval.settings import Settings

ROUTE = "/api/v1/channels/es/channel-two"


@pytest.fixture
def settings(tmp_path):
    data_dir, catalogue_dir = tmp_path / "data", tmp_path / "channels"
    catalogue_with(catalogue_dir, "es", [("channel-one", True), ("channel-two", True)])
    for number in ("one", "two"):
        add_video(data_dir, f"video-{number}", f"Channel {number.title()}")
    build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)
    return Settings(
        data_dir=data_dir,
        catalogue_dir=catalogue_dir,
        enable_channel_mutations=True,
        operator_token=TOKEN,
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        test_client.headers["Authorization"] = f"Bearer {TOKEN}"
        yield test_client


def cached(settings):
    """The videos on disk, by id."""
    paths = settings.data_dir.glob("raw/corpora/es/*/*/metadata.json")
    return {json.loads(path.read_text())["video_id"] for path in paths}


def video_dir(settings, video_id):
    for path in settings.data_dir.glob("raw/corpora/es/*/*/metadata.json"):
        if json.loads(path.read_text())["video_id"] == video_id:
            return path.parents[1]
    raise AssertionError(video_id)


def found(settings):
    corpus = Corpus(settings.data_dir, settings.catalogue_dir)
    results = corpus.search("la verdad", source_language="es", match_mode="exact")["results"]
    return {item["video"]["id"] for item in results}


def test_a_removed_channel_takes_its_downloads_with_it_and_leaves_the_next_index(client, settings):
    key = video_dir(settings, "video-two").name
    clips = settings.data_dir / "derived" / "audio" / "clips" / "es" / key / "clip"
    clips.mkdir(parents=True)
    skipped = SkippedVideos(settings.data_dir, "es")
    skipped.add("a", channel="channel-one", reason="none")
    skipped.add("b", channel="channel-two", reason="none")

    answer = client.delete(ROUTE)

    assert answer.status_code == 200
    assert answer.json()["videos_deleted"] == 1
    assert answer.json()["channel"]["id"] == "channel-two"
    assert [item["id"] for item in client.get("/api/v1/channels").json()] == ["channel-one"]
    assert cached(settings) == {"video-one"}
    assert not clips.parent.exists()
    assert not (settings.data_dir / "raw" / "removed").exists()
    assert set(SkippedVideos(settings.data_dir, "es").videos) == {"a"}
    # The index is what it was until the next build, like after a channel is disabled.
    assert found(settings) == {"video-one", "video-two"}
    build_index(data_dir=settings.data_dir, catalogue_dir=settings.catalogue_dir)
    assert found(settings) == {"video-one"}


def test_only_an_operator_removes_a_channel(client, settings):
    client.headers.pop("Authorization")
    assert client.delete(ROUTE).status_code == 401
    assert cached(settings) == {"video-one", "video-two"}


def test_a_channel_that_is_not_listed_is_not_found_and_keeps_its_videos(client, settings):
    catalogue_with(settings.catalogue_dir, "es", [("channel-one", True)])
    answer = client.delete(ROUTE)
    assert answer.status_code == 404
    assert answer.json()["error"]["code"] == "channel_not_found"
    assert cached(settings) == {"video-one", "video-two"}


def test_nothing_is_removed_while_an_update_is_running(client, settings):
    indexer = Indexer(settings)
    _started, state = indexer._start("update")
    try:
        answer = client.delete(ROUTE)
    finally:
        indexer._finish(state, [])
    assert answer.status_code == 409
    assert answer.json()["error"]["code"] == "corpus_busy"
    assert "when the update has finished" in answer.json()["error"]["message"]
    assert cached(settings) == {"video-one", "video-two"}
    assert client.delete(ROUTE).status_code == 200


def test_a_removal_that_fails_leaves_the_channel_listed_and_can_be_repeated(
    client, settings, monkeypatch
):
    def full(_path):
        raise PermissionError(13, "Permission denied")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", full)
        answer = client.delete(ROUTE)
    assert answer.status_code == 500
    assert answer.json()["error"]["message"].endswith("could not be deleted: Permission denied")
    assert len(client.get("/api/v1/channels").json()) == 2
    # What is left in the cache is whole, so an index can still be built.
    build_index(data_dir=settings.data_dir, catalogue_dir=settings.catalogue_dir)

    assert client.delete(ROUTE).status_code == 200
    assert not (settings.data_dir / "raw" / "removed").exists()


def test_the_last_channel_of_a_language_can_go_and_the_packaged_list_does_not_return(settings):
    channels = ChannelRepository(settings.catalogue_dir)
    for channel in ("channel-one", "channel-two"):
        Indexer(settings).remove_channel(channels, "es", channel)
    assert channels.list("es") == []
    assert "es.json" not in {path.name for path in seed_catalogues(settings.catalogue_dir)}

    section = load_catalogue(settings.catalogue_dir / "es.json").sections[0].id
    channels.add(
        ChannelCreate(
            source_language="es",
            section_id=section,
            id="another",
            name="Another",
            url="https://example.test/another",
        )
    )
    assert [channel.id for channel in channels.list("es")] == ["another"]


def test_the_command_removes_a_channel_too(settings, capsys):
    arguments = ["channels", "remove", "--language", "es", "--id", "channel-two", "--json"]
    places = ["--data-dir", str(settings.data_dir), "--catalogue-dir", str(settings.catalogue_dir)]
    assert main([*arguments, *places]) == 0
    assert json.loads(capsys.readouterr().out)["videos_deleted"] == 1
    assert cached(settings) == {"video-one"}
