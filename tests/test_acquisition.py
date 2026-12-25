import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from test_index_search_api import add_video

from speech_retrieval.acquisition import (
    CaptionTrack,
    NoUsableCaptions,
    acquire,
    authored_tracks,
    select_caption_track,
)
from speech_retrieval.indexing import build_index
from speech_retrieval.language_check import text_is_in


def catalogue(channels):
    return {
        "schema_version": 1,
        "language": "es",
        "sections": [{"id": "test", "name": "Test", "channels": channels}],
    }


def test_clips_use_the_captions_recognized_from_the_speech():
    info: dict[str, Any] = {
        "subtitles": {"en": [{}], "es-MX": [{}], "es": [{}]},
        "automatic_captions": {"es": [{}], "es-orig": [{}]},
    }
    assert select_caption_track(info, "es") == CaptionTrack("automatic", "es-orig")
    assert select_caption_track(info, "es-AR") == CaptionTrack("automatic", "es-orig")
    assert [track.language for track in authored_tracks(info)] == ["en", "es", "es-MX"]


def refusal(info, language):
    with pytest.raises(NoUsableCaptions) as refused:
        select_caption_track(info, language)
    return refused.value.reason


def test_a_machine_translation_is_refused():
    captions = {
        "en-orig": [{"url": "https://captions.test/?kind=asr&lang=en"}],
        "es": [{"url": "https://captions.test/?kind=asr&lang=en&tlang=es"}],
    }
    assert refusal({"language": "en", "automatic_captions": captions}, "es") == (
        "no_automatic_captions"
    )
    assert refusal({"subtitles": {"es": [{}]}}, "es") == "no_automatic_captions"


def test_the_captions_of_a_dub_are_refused():
    dub: dict[str, Any] = {"automatic_captions": {"es-orig": [{}], "en-orig": [{}]}}
    marked = [{"language": "en-US", "language_preference": 10, "acodec": "opus"}]
    assert refusal({**dub, "formats": marked}, "es") == "other_original_audio"
    assert refusal({**dub, "language": "en"}, "es") == "other_original_audio"
    assert select_caption_track({**dub, "language": "es"}, "es").language == "es-orig"
    assert select_caption_track({**dub, "formats": marked}, "en").language == "en-orig"


def test_chinese_still_uses_creator_captions():
    info: dict[str, Any] = {"subtitles": {"zh-Hans": [{}]}, "automatic_captions": {"en-orig": [{}]}}
    assert select_caption_track(info, "zh") == CaptionTrack("manual", "zh-Hans")


SPANISH = "la casa de mi madre está cerca del mar y por eso vamos a la playa todos los días " * 5
ENGLISH = (
    "this is the house where my mother lives and we go to the beach every day of the week " * 5
)


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        (SPANISH, "es", True),
        (ENGLISH, "es", False),
        (ENGLISH, "en", True),
        (SPANISH, "en", False),
        (ENGLISH, "ru", False),
        ("我们每天都去海边因为妈妈的房子很近" * 20, "ja", False),
        ("母の家は海の近くにあるので毎日行きます" * 20, "ja", True),
        (ENGLISH, "vi", False),
        ("Good morning.", "es", True),  # too short to judge
        (
            SPANISH * 3 + "Thank you very much for this. " + SPANISH * 3,
            "es",
            True,
        ),  # a guest speaks English
    ],
)
def test_the_text_decides_when_a_label_is_wrong(text, language, expected):
    assert text_is_in(text, language) is expected


class Provider:
    """One channel with one video, whose captions a test can change."""

    def __init__(self, **info):
        self.info = info
        self.text = "Una frase completa."
        self.probes = 0

    def __call__(self, arguments):
        if "--flat-playlist" in arguments:
            return json.dumps({"entries": []})
        if "--dump-single-json" in arguments:
            self.probes += 1
            return json.dumps({"id": "video-one", "duration": 120, **self.info})
        language = arguments[arguments.index("--sub-langs") + 1]
        output = Path(arguments[arguments.index("-o") + 1].replace("%(ext)s", f"{language}.json3"))
        event = {"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": self.text}]}
        output.write_text(json.dumps({"events": [event]}))
        return ""


def creator_video(tmp_path, language="es"):
    """A cached video as version 0.6 left it, with creator captions as its source."""
    config = catalogue(
        [{"id": "one", "name": "One", "url": "https://one.example/videos", "enabled": True}]
    )
    config_path = tmp_path / f"{language}.json"
    config_path.write_text(json.dumps({**config, "language": language}))
    data_dir = tmp_path / "data"
    add_video(data_dir, "video-one", "One", language=language, caption_kind="manual")
    source = next((data_dir / "raw" / "corpora" / language).glob("*/*/metadata.json")).parent
    (source.parent / "manifest.json").write_text(
        json.dumps(
            {
                "manifest_schema_version": 1,
                "source_language": language,
                "video_id": "video-one",
                "video_key": source.parent.name,
                "canonical_source_track_id": source.name,
                "source_selection": "authored_source",
                "tracks": [
                    {
                        "track_id": source.name,
                        "kind": "authored",
                        "is_source": True,
                        "status": "downloaded",
                    }
                ],
                "complete": True,
                "enumerated_at": datetime.now(UTC).isoformat(),
            }
        )
    )
    return config_path, data_dir, source


def test_a_cached_video_is_switched_to_automatic_captions(tmp_path):
    config_path, data_dir, source = creator_video(tmp_path)
    with pytest.raises(ValueError, match="run an update"):
        build_index(data_dir=data_dir)
    provider = Provider(subtitles={"es": [{}]}, automatic_captions={"es-orig": [{}]})
    report = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=provider)
    assert (report["captions_switched"], report["captions_refused"]) == (1, {})
    manifest = json.loads((source.parent / "manifest.json").read_text())
    assert manifest["source_selection"] == "automatic_source"
    assert [(track["kind"], track["is_source"]) for track in manifest["tracks"]] == [
        ("automatic", True),
        ("authored", False),
    ]
    assert manifest["tracks"][1]["track_id"] == source.name
    assert build_index(data_dir=data_dir)["caption_kinds"] == {"automatic": 1}
    again = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=provider)
    assert (again["captions_switched"], provider.probes) == (0, 1)


def test_a_cached_video_without_automatic_captions_is_asked_about_once(tmp_path):
    config_path, data_dir, source = creator_video(tmp_path)
    provider = Provider(subtitles={"es": [{}]})
    for _ in range(2):
        report = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=provider)
        assert report["captions_refused"] == {"no_automatic_captions": 1}
        assert report["failures"] == []
    assert provider.probes == 1
    assert (source / "subtitles.raw.json3").exists()


def test_a_translation_cached_by_an_older_version_leaves_the_index(tmp_path):
    config_path, data_dir, source = creator_video(tmp_path)
    for path in (source / "metadata.json", source.parent / "manifest.json"):
        record = json.loads(path.read_text())
        if "tracks" in record:
            record["source_selection"] = "automatic_source"
            record["tracks"][0] |= {"kind": "automatic", "provider_track_id": "es"}
        else:
            record["caption_kind"] = "automatic"
        path.write_text(json.dumps(record))
    build_index(data_dir=data_dir)
    translated = {"en-orig": [{}], "es": [{"url": "https://captions.test/?kind=asr&tlang=es"}]}
    provider = Provider(automatic_captions=translated)
    for _ in range(2):
        report = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=provider)
        assert report["captions_refused"] == {"no_automatic_captions": 1}
    assert provider.probes == 1
    with pytest.raises(ValueError, match="no cached video has usable captions"):
        build_index(data_dir=data_dir)


def test_captions_with_the_wrong_text_are_not_stored(tmp_path):
    config_path, data_dir, source = creator_video(tmp_path)
    provider = Provider(automatic_captions={"es-orig": [{}]})
    provider.text = ENGLISH
    report = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=provider)
    assert report["captions_refused"] == {"text_in_other_language": 1}
    assert [path.name for path in source.parent.iterdir() if path.is_dir()] == [source.name]


def test_a_cached_chinese_video_keeps_its_creator_captions(tmp_path):
    config_path, data_dir, source = creator_video(tmp_path, "zh")
    provider = Provider()
    acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=provider)
    assert provider.probes == 0
    assert build_index(data_dir=data_dir)["caption_kinds"] == {"manual": 1}


def test_acquisition_is_round_robin_limited_resumable_and_enabled_only(tmp_path):
    config = catalogue(
        [
            {
                "id": "one",
                "name": "One",
                "url": "https://one.example/videos",
                "enabled": True,
                "varieties": ["Spain"],
            },
            {
                "id": "disabled",
                "name": "Disabled",
                "url": "https://disabled.example/videos",
                "enabled": False,
            },
            {
                "id": "two",
                "name": "Two",
                "url": "https://two.example/videos",
                "enabled": True,
                "varieties": ["Mexico"],
            },
        ]
    )
    config_path = tmp_path / "es.json"
    config_path.write_text(json.dumps(config))
    info_calls = []
    discovery_calls = []

    def runner(arguments):
        if "--flat-playlist" in arguments:
            url = arguments[-3]
            discovery_calls.append(url)
            channel = "one" if "one.example" in url else "two"
            return json.dumps(
                {
                    "entries": [
                        {
                            "id": f"video-{channel}",
                            "url": f"https://youtube.test/video-{channel}",
                            "title": channel,
                            "duration": 120,
                            "live_status": "not_live",
                        }
                    ]
                }
            )
        if "--dump-single-json" in arguments:
            video_id = "video-one" if "video-one" in arguments[-3] else "video-two"
            info_calls.append(video_id)
            return json.dumps(
                {
                    "id": video_id,
                    "webpage_url": f"https://youtube.test/{video_id}",
                    "title": video_id,
                    "channel": "One" if video_id.endswith("one") else "Two",
                    "duration": 120,
                    "automatic_captions": {
                        "es-orig": [{"ext": "json3", "url": "https://captions.test"}]
                    },
                }
            )
        output = Path(arguments[arguments.index("-o") + 1].replace("%(ext)s", "es.json3"))
        output.write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "tStartMs": 0,
                            "dDurationMs": 1000,
                            "segs": [{"utf8": "Una frase completa."}],
                        }
                    ]
                }
            )
        )
        return ""

    data_dir = tmp_path / "data"
    report = acquire(config_path=config_path, data_dir=data_dir, limit=2, runner=runner)
    assert report["complete"] is True
    assert report["source_language"] == "es"
    assert report["catalogue_schema_version"] == 1
    assert report["analyzer_id"] == "unicode-script-v2"
    assert [item["channel"] for item in report["videos"]] == ["one", "two"]
    assert all(item["status"] == "downloaded" for item in report["videos"])
    assert all(item["source_language"] == "es" for item in report["videos"])
    assert all(item["video_key"].startswith("vid_") for item in report["videos"])
    assert all(item["track_id"].startswith("trk_") for item in report["videos"])
    assert all("disabled.example" not in url for url in discovery_calls)

    first_video_dir = data_dir / "raw" / "corpora" / "es" / report["videos"][0]["video_key"]
    source_payload = next(first_video_dir.glob("*/subtitles.raw.json3"))
    original_bytes = source_payload.read_bytes()
    (first_video_dir / "manifest.json").unlink()
    rerun = acquire(config_path=config_path, data_dir=data_dir, limit=2, runner=runner)
    assert all(item["status"] == "cached" for item in rerun["videos"])
    assert info_calls == ["video-one", "video-two", "video-one"]
    assert source_payload.read_bytes() == original_bytes
    recreated = json.loads((first_video_dir / "manifest.json").read_text())
    assert recreated["canonical_source_track_id"] == report["videos"][0]["track_id"]
    assert recreated["source_selection"] == "automatic_source"
    assert (data_dir / "reports" / "acquisition-es.json").exists()


def test_acquisition_preserves_authored_secondary_tracks_and_excludes_generated(tmp_path):
    config_path = tmp_path / "es.json"
    config_path.write_text(
        json.dumps(
            catalogue(
                [
                    {
                        "id": "one",
                        "name": "One",
                        "url": "https://one.example/videos",
                        "enabled": True,
                    }
                ]
            )
        )
    )
    downloaded_languages = []
    fail_english = True

    def runner(arguments):
        if "--flat-playlist" in arguments:
            return json.dumps(
                {
                    "entries": [
                        {
                            "id": "video-one",
                            "url": "https://youtube.test/video-one",
                            "title": "One",
                            "duration": 120,
                        }
                    ]
                }
            )
        if "--dump-single-json" in arguments:
            return json.dumps(
                {
                    "id": "video-one",
                    "webpage_url": "https://youtube.test/video-one",
                    "title": "One",
                    "channel": "One",
                    "duration": 120,
                    "subtitles": {
                        "es": [{"name": "Spanish"}],
                        "en": [{"name": "English"}],
                        "fr": [{"name": "French"}],
                    },
                    "automatic_captions": {"es-orig": [{}], "ru": [{}]},
                }
            )
        language = arguments[arguments.index("--sub-langs") + 1]
        downloaded_languages.append(language)
        if language == "en" and fail_english:
            raise RuntimeError("temporary English subtitle failure")
        output = Path(arguments[arguments.index("-o") + 1].replace("%(ext)s", f"{language}.json3"))
        output.write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "tStartMs": 0,
                            "dDurationMs": 1000,
                            "segs": [{"utf8": "A complete sentence."}],
                        }
                    ]
                }
            )
        )
        return ""

    data_dir = tmp_path / "data"
    report = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=runner)
    assert downloaded_languages == ["es-orig", "en", "es", "fr"]
    assert report["authored_secondary_downloaded"] == 2
    assert report["authored_secondary_failed"] == 1
    assert report["successful"] == 1
    assert report["complete"] is True
    video_dir = next((data_dir / "raw" / "corpora" / "es").iterdir())
    manifest = json.loads((video_dir / "manifest.json").read_text())
    assert manifest["complete"] is False
    assert manifest["source_selection"] == "automatic_source"
    assert manifest["provenance"] == {"provider": "youtube", "acquisition": "yt-dlp"}
    assert [track["kind"] for track in manifest["tracks"]] == [
        "automatic",
        "authored",
        "authored",
        "authored",
    ]
    assert [track["language"] for track in manifest["tracks"]] == ["es", "en", "es", "fr"]
    assert [track["status"] for track in manifest["tracks"]] == [
        "downloaded",
        "failed",
        "downloaded",
        "downloaded",
    ]
    fail_english = False
    # The next check of the video, a week or more later, fetches what is missing.
    manifest["enumerated_at"] = "2026-01-01T00:00:00+00:00"
    (video_dir / "manifest.json").write_text(json.dumps(manifest))
    rerun = acquire(config_path=config_path, data_dir=data_dir, limit=1, runner=runner)
    assert downloaded_languages == ["es-orig", "en", "es", "fr", "en"]
    assert rerun["authored_secondary_cached"] == 2
    assert rerun["authored_secondary_downloaded"] == 1
    assert rerun["authored_secondary_failed"] == 0
    repaired = json.loads((video_dir / "manifest.json").read_text())
    assert (repaired["complete"], repaired["availability"]["status"]) == (True, "available")
    assert (rerun["videos"], rerun["stopped"]) == ([], "exhausted")
