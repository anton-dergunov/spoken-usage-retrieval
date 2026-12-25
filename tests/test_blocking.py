"""A blocked channel is never downloaded, indexed or proposed, whatever the catalogue says."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
from test_corpus_operations import catalogue_with
from test_index_search_api import add_video

from speech_retrieval import blocking
from speech_retrieval.acquisition import acquire
from speech_retrieval.blocking import digest, is_blocked_channel
from speech_retrieval.indexing import build_index
from speech_retrieval.search import Corpus

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from check_channels import check_channel  # noqa: E402

BLOCKED = "channel-Channel Two"  # the ID that `add_video` gives this channel


@pytest.fixture
def block(tmp_path, monkeypatch):
    path = tmp_path / "blocked.json"
    path.write_text(json.dumps({"youtube_channel_id_sha256": [digest(BLOCKED)]}))
    monkeypatch.setattr(blocking, "BLOCKED_CHANNELS_PATH", path)


def test_the_packaged_list_holds_digests_only():
    payload = json.loads(blocking.BLOCKED_CHANNELS_PATH.read_text(encoding="utf-8"))
    assert list(payload) == ["youtube_channel_id_sha256"]
    assert payload["youtube_channel_id_sha256"]
    assert all(re.fullmatch(r"[0-9a-f]{64}", item) for item in payload["youtube_channel_id_sha256"])


def test_only_a_listed_id_is_blocked(block):
    assert is_blocked_channel(BLOCKED)
    assert not is_blocked_channel("channel-Channel One")
    assert not is_blocked_channel(None)


@pytest.mark.parametrize("listed", [True, False])
def test_cached_clips_of_a_blocked_channel_are_not_indexed(tmp_path, block, listed):
    """Also when no catalogue lists the channel, which on its own would keep the clips."""
    data_dir, catalogue_dir = tmp_path / "data", tmp_path / "channels"
    channels = [("channel-one", True)] + ([("channel-two", True)] if listed else [])
    catalogue_with(catalogue_dir, "es", channels)
    add_video(data_dir, "video-one", "Channel One")
    add_video(data_dir, "video-two", "Channel Two")
    report = build_index(data_dir=data_dir, catalogue_dir=catalogue_dir)
    found = Corpus(data_dir, catalogue_dir).search("la verdad", source_language="es")
    assert {item["video"]["id"] for item in found["results"]} == {"video-one"}
    assert (report["video_count"], report["excluded_blocked_videos"]) == (1, 1)


def test_only_blocked_clips_is_refused_rather_than_an_empty_index(tmp_path, block):
    add_video(tmp_path / "data", "video-two", "Channel Two")
    with pytest.raises(ValueError, match="blocked channel"):
        build_index(data_dir=tmp_path / "data")


@pytest.mark.parametrize("cached", [False, True])
def test_a_blocked_channel_is_not_downloaded_even_when_enabled(
    tmp_path, block, monkeypatch, cached
):
    catalogue_with(tmp_path / "channels", "es", [("channel-two", True)])
    calls = []

    def runner(arguments):
        calls.append(arguments)
        if "--flat-playlist" in arguments:
            video = {"id": "v2", "url": "https://youtube.test/v2", "title": "T", "duration": 120}
            return json.dumps({"entries": [video]})
        if "--dump-single-json" in arguments:
            captions = {"es-orig": [{"ext": "json3"}]}
            return json.dumps(
                {"id": "v2", "channel_id": BLOCKED, "duration": 120, "automatic_captions": captions}
            )
        output = Path(arguments[arguments.index("-o") + 1].replace("%(ext)s", "es.json3"))
        event = {"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": "Una frase completa."}]}
        output.write_text(json.dumps({"events": [event]}))
        return ""

    def run():
        return acquire(
            config_path=tmp_path / "channels" / "es.json", data_dir=tmp_path / "data", runner=runner
        )

    if cached:  # its captions were fetched before the channel was blocked
        with monkeypatch.context() as patch:
            patch.setattr("speech_retrieval.acquisition.is_blocked_channel", lambda _: False)
            assert run()["successful"] == 1
    calls.clear()
    report = run()
    assert report["videos"] == []
    # A cached video is passed over. A new one is asked about, which tells its channel.
    expected = [] if cached else ["channel is blocked"]
    assert [item["error"] for item in report["failures"]] == expected
    assert not any("--sub-langs" in arguments for arguments in calls)


def test_the_channel_checker_rejects_it_and_records_no_titles(block):
    def runner(arguments):
        video = {"_type": "url", "id": "v", "title": "A title", "duration": 600}
        return json.dumps({"channel": "Name", "channel_id": BLOCKED, "entries": [video]})

    record = check_channel("https://www.youtube.com/@example", "es", runner)
    assert record["flags"] == ["blocked"]
    assert set(record) == {"input_url", "url", "language", "flags"}
