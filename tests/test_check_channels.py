"""The Plan 20 channel checker: flags from yt-dlp metadata, pacing and resumable output."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from check_channels import (  # noqa: E402
    PacedRunner,
    check_channel,
    normalize_channel_url,
    original_audio_language,
    read_candidates,
    recognized_tracks,
    run,
    title_matches,
)

from speech_retrieval.acquisition import AcquisitionError  # noqa: E402

TODAY = date(2026, 12, 22)


def listing(handle: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "channel": handle.title(),
        "uploader_id": f"@{handle}",
        "channel_id": f"UC{handle}",
        "channel_url": f"https://www.youtube.com/channel/UC{handle}",
        "entries": entries,
    }


def entry(video_id: str, title: str, duration: int | None) -> dict[str, Any]:
    return {"_type": "url", "id": video_id, "title": title, "duration": duration}


def video(
    *,
    upload_date: str = "20261201",
    language: str | None = "de",
    manual: Sequence[str] = (),
    automatic: Sequence[str] = ("de-orig", "de", "en"),
    embed: bool | None = True,
) -> dict[str, Any]:
    return {
        "playable_in_embed": embed,
        "upload_date": upload_date,
        "language": language,
        "subtitles": {key: [{}] for key in manual},
        "automatic_captions": {key: [{}] for key in automatic},
    }


class FakeRunner:
    """Answers yt-dlp calls by URL, the last argument before the JSON options."""

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        url = [value for value in arguments if value.startswith("http")][-1]
        self.calls.append(url)
        response = self.responses[url]
        if isinstance(response, list):
            response = response.pop(0)
        if isinstance(response, Exception):
            raise response
        return json.dumps(response)


def watch(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def test_a_clean_german_channel_has_no_flags_and_probes_two_long_videos():
    entries = [entry(f"v{i}", f"Wie ist das Leben in Berlin? Teil {i}", 600) for i in range(60)]
    runner = FakeRunner(
        {
            "https://www.youtube.com/@clean/videos": listing("clean", entries),
            watch("v0"): video(manual=("de",)),
            watch("v1"): video(),
        }
    )
    record = check_channel("https://www.youtube.com/@clean", "de", runner, today=TODAY)
    assert record["flags"] == []
    assert record["url"] == "https://www.youtube.com/@clean/videos"
    assert record["listing_capped"] is True
    assert [probe["video_id"] for probe in record["probes"]] == ["v0", "v1"]
    assert record["probes"][0]["manual"] == ["de"]
    assert record["probes"][1]["automatic"] == ["de-orig", "de"]
    assert record["probes"][1]["automatic_is_source"] is True
    assert record["latest_probed_upload"] == "2026-12-01"
    assert len(record["title_sample"]) == 30


def test_empty_and_unreachable_channels():
    runner = FakeRunner(
        {
            "https://www.youtube.com/@empty/videos": listing("empty", []),
            "https://www.youtube.com/@gone/videos": AcquisitionError("ERROR: channel not found"),
        }
    )
    assert check_channel("https://www.youtube.com/@empty", "de", runner)["flags"] == ["empty"]
    gone = check_channel("https://www.youtube.com/@gone/videos", "de", runner)
    assert gone["flags"] == ["unreachable"]
    assert "not found" in gone["error"]


def test_shorts_only_channel_is_flagged_and_not_probed():
    entries = [entry(f"s{i}", f"Was ist das? {i}", 40) for i in range(20)]
    runner = FakeRunner({"https://www.youtube.com/@shorts/videos": listing("shorts", entries)})
    record = check_channel("https://www.youtube.com/@shorts", "de", runner, today=TODAY)
    assert "shorts-or-music" in record["flags"]
    assert record["probes"] == []
    # The default listing and the target-language titles listing; no probes.
    assert runner.calls == ["https://www.youtube.com/@shorts/videos"] * 2


def test_audio_in_another_language_is_wrong_language_even_with_matching_titles():
    entries = [entry(f"v{i}", f"Ein Tag in München {i}", 900) for i in range(10)]
    runner = FakeRunner(
        {
            "https://www.youtube.com/@dub/videos": listing("dub", entries),
            watch("v0"): video(language="en", automatic=("en-orig", "en", "de")),
            watch("v1"): video(language="en", automatic=("en-orig", "en", "de")),
        }
    )
    record = check_channel("https://www.youtube.com/@dub", "de", runner, today=TODAY)
    assert "wrong-language" in record["flags"]
    # The German automatic track is a machine translation of English audio, so it is no source.
    assert "no-source-captions" in record["flags"]


def test_english_titles_over_german_audio_are_informational_only():
    entries = [entry(f"v{i}", f"What Germans think about {i} things", 900) for i in range(10)]
    runner = FakeRunner(
        {
            "https://www.youtube.com/@easy/videos": listing("easy", entries),
            watch("v0"): video(),
            watch("v1"): video(),
        }
    )
    record = check_channel("https://www.youtube.com/@easy", "de", runner, today=TODAY)
    assert record["flags"] == ["titles-other-language"]


def test_no_source_captions_and_inactive():
    entries = [entry(f"v{i}", f"Unser Urlaub in Wien {i}", 1200) for i in range(12)]
    runner = FakeRunner(
        {
            "https://www.youtube.com/@old/videos": listing("old", entries),
            watch("v0"): video(upload_date="20230105", automatic=()),
            watch("v1"): video(upload_date="20221201", automatic=()),
        }
    )
    record = check_channel("https://www.youtube.com/@old", "de", runner, today=TODAY)
    assert record["flags"] == ["inactive", "no-source-captions"]


def test_paced_runner_backs_off_on_429_then_succeeds():
    sleeps: list[float] = []
    responses: list[AcquisitionError | str] = [
        AcquisitionError("HTTP Error 429: Too Many Requests"),
        "{}",
    ]

    def flaky(arguments: Sequence[str]) -> str:
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    runner = PacedRunner(flaky, delay=1.5, backoff=(30, 60), sleep=sleeps.append)
    assert runner(["x"]) == "{}"
    assert runner.rate_limited == 1
    assert sleeps == [30, 1.5]


def test_paced_runner_gives_up_after_the_last_back_off_and_does_not_retry_other_errors():
    def always_429(arguments: Sequence[str]) -> str:
        raise AcquisitionError("HTTP Error 429: Too Many Requests")

    runner = PacedRunner(always_429, backoff=(1, 2), sleep=lambda seconds: None)
    with pytest.raises(AcquisitionError):
        runner(["x"])
    assert runner.calls == 3

    def broken(arguments: Sequence[str]) -> str:
        raise AcquisitionError("Video unavailable")

    other = PacedRunner(broken, sleep=lambda seconds: None)
    with pytest.raises(AcquisitionError):
        other(["x"])
    assert other.calls == 1


@pytest.mark.parametrize(
    ("title", "language", "expected"),
    [
        ("Как живут люди в Сибири", "ru", True),
        ("How people live in Siberia", "ru", False),
        ("東京の生活について話します", "ja", True),
        ("北京的生活", "ja", False),
        ("Wie viel verdienst du?", "de", True),
        ("Ganhei um presente da minha mãe", "pt", True),
        ("Ganhei um presente", "en", False),
        ("🔥🔥", "en", None),
    ],
)
def test_title_language_heuristic(title, language, expected):
    assert title_matches(title, language) is expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.youtube.com/@EasyGerman", "https://www.youtube.com/@EasyGerman/videos"),
        ("https://www.youtube.com/@EasyGerman/", "https://www.youtube.com/@EasyGerman/videos"),
        (
            "https://www.youtube.com/@EasyGerman/videos",
            "https://www.youtube.com/@EasyGerman/videos",
        ),
        ("https://www.youtube.com/channel/UCabc", "https://www.youtube.com/channel/UCabc/videos"),
        (
            "https://www.youtube.com/QuantumFracture",
            "https://www.youtube.com/QuantumFracture/videos",
        ),
        (
            "https://www.youtube.com/playlist?list=PL123",
            "https://www.youtube.com/playlist?list=PL123",
        ),
    ],
)
def test_channel_urls_point_at_the_uploads_tab(url, expected):
    assert normalize_channel_url(url) == expected


def test_run_resumes_from_the_journal_and_writes_counts(tmp_path: Path):
    candidates_file = tmp_path / "candidates.txt"
    candidates_file.write_text(
        "# German candidates\nhttps://www.youtube.com/@empty  # nothing there\n"
        "https://www.youtube.com/@gone\n"
    )
    language, candidates = read_candidates(candidates_file, "de")
    assert language == "de"
    assert [url for url, _ in candidates] == [
        "https://www.youtube.com/@empty",
        "https://www.youtube.com/@gone",
    ]
    runner = FakeRunner(
        {
            "https://www.youtube.com/@empty/videos": listing("empty", []),
            "https://www.youtube.com/@gone/videos": AcquisitionError("gone"),
        }
    )
    run(candidates[:1], language, tmp_path / "out", runner, echo=lambda line: None)
    records = run(candidates, language, tmp_path / "out", runner, echo=lambda line: None)
    assert runner.calls == [
        "https://www.youtube.com/@empty/videos",
        "https://www.youtube.com/@gone/videos",
    ]
    assert [record["flags"] for record in records] == [["empty"], ["unreachable"]]
    payload = json.loads((tmp_path / "out" / "check.json").read_text())
    assert payload["counts"]["empty"] == 1
    assert payload["counts"]["unreachable"] == 1
    assert payload["counts"]["channels"] == 2


def test_a_catalogue_source_carries_channel_ids():
    language, candidates = read_candidates(
        Path(__file__).parents[1] / "config" / "channels" / "es.json", None
    )
    assert language == "es"
    assert ("https://www.youtube.com/@EasySpanish/videos", "easy-spanish") in candidates


def test_dubbed_videos_take_the_declared_language_among_many_orig_tracks():
    # A video with AI-dubbed audio lists one `-orig` track per dub, the original not first.
    dubbed = video(
        language="en-US", automatic=("ar-orig", "bn-orig", "en-orig", "de-orig", "en", "de")
    )
    entries = [entry(f"v{i}", f"What happened in {i} days", 900) for i in range(10)]
    runner = FakeRunner(
        {
            "https://www.youtube.com/@dubbed/videos": listing("dubbed", entries),
            watch("v0"): dubbed,
            watch("v1"): dubbed,
        }
    )
    english = check_channel("https://www.youtube.com/@dubbed", "en", runner, today=TODAY)
    assert english["audio_languages"] == ["en", "en"]
    assert english["flags"] == []
    assert english["probes"][0]["automatic_is_source"] is True
    runner.responses[watch("v0")] = dubbed
    german = check_channel("https://www.youtube.com/@dubbed/videos", "de", runner, today=TODAY)
    assert "wrong-language" in german["flags"]
    assert "no-source-captions" in german["flags"]


def dubbed_chinese_video() -> dict[str, Any]:
    """A Chinese video with an English dub: YouTube recognized the dub and translated it."""
    asr = "https://www.youtube.com/api/timedtext?kind=asr&lang=en"
    return {
        "upload_date": "20261224",
        "language": "zh-Hant",
        "subtitles": {},
        "automatic_captions": {
            "zh-Hant": [{"url": f"{asr}&tlang=zh-Hant"}],
            "en-orig": [{"url": asr}],
            "en": [{"url": asr}],
        },
        "formats": [
            {"acodec": "opus", "language": "en-US", "language_preference": -1},
            {"acodec": "opus", "language": "zh-Hant", "language_preference": 10},
        ],
    }


def test_captions_of_a_dub_and_their_translations_are_not_source_captions():
    info = dubbed_chinese_video()
    assert original_audio_language(info) == "zh-Hant"
    assert recognized_tracks(info) == ["en-orig", "en"]
    entries = [entry("v0", "一条视频的标题", 900)]
    runner = FakeRunner(
        {"https://www.youtube.com/@yit/videos": listing("yit", entries), watch("v0"): info}
    )
    record = check_channel("https://www.youtube.com/@yit", "zh", runner, today=TODAY)
    assert record["audio_languages"] == ["zh-Hant"]
    assert record["probes"][0]["automatic"] == ["zh-Hant"]
    assert record["probes"][0]["automatic_is_source"] is False
    assert record["flags"] == ["no-source-captions"]


def test_titles_come_from_the_target_locale_and_durations_from_the_default_one():
    # The Indonesian locale writes 53:48 as "53.48", which yt-dlp reads as 53.48 seconds.
    default = listing("id", [entry(f"v{i}", f"English title {i}", 3228) for i in range(4)])
    localized = listing("id", [entry(f"v{i}", f"Judul yang asli {i}", 53) for i in range(4)])
    seen: list[Sequence[str]] = []

    def runner(arguments: Sequence[str]) -> str:
        seen.append(arguments)
        if any(value.startswith("--extractor-args=youtube:lang=") for value in arguments):
            assert "--extractor-args=youtube:lang=id" in arguments
            return json.dumps(localized)
        if "--flat-playlist" in arguments:
            return json.dumps(default)
        return json.dumps(video(language="id", automatic=("id-orig", "id")))

    record = check_channel("https://www.youtube.com/@id", "id", runner, today=TODAY)
    assert record["title_sample"][0] == "Judul yang asli 0"
    assert record["short_share"] == 0.0
    assert "shorts-or-music" not in record["flags"]
    assert len(record["probes"]) == 2


def test_a_failed_localized_listing_falls_back_to_default_titles():
    def runner(arguments: Sequence[str]) -> str:
        if any(value.startswith("--extractor-args") for value in arguments):
            raise AcquisitionError("HTTP Error 500")
        if "--flat-playlist" in arguments:
            return json.dumps(listing("x", [entry("v0", "Ein Tag in Wien", 30)]))
        raise AssertionError("no probe expected")

    record = check_channel("https://www.youtube.com/@x", "de", runner, today=TODAY)
    assert record["title_sample"] == ["Ein Tag in Wien"]


@pytest.mark.parametrize(
    ("answers", "flagged"),
    [((False, False), True), ((False, True), False), ((None, None), False), ((False, "x"), True)],
)
def test_a_channel_is_flagged_when_every_answered_probe_forbids_embedding(answers, flagged):
    entries = [entry(f"v{i}", f"Wie ist das Leben in Berlin? Teil {i}", 600) for i in range(60)]
    responses: dict[str, Any] = {
        "https://www.youtube.com/@talk/videos": listing("talk", entries),
    }
    for number, answer in enumerate(answers):
        failed = isinstance(answer, str)
        responses[watch(f"v{number}")] = (
            AcquisitionError("HTTP Error 500") if failed else video(embed=answer)
        )
    record = check_channel(
        "https://www.youtube.com/@talk", "de", FakeRunner(responses), today=TODAY
    )
    assert ("not-embeddable" in record["flags"]) is flagged
    assert record["probes"][0]["playable_in_embed"] is answers[0]
