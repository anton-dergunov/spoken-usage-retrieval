"""Plan 28, step 1: sorting videos by the captions they have. No network and no model."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments/caption-sources"))

from caption_sources import (  # noqa: E402
    channel_shares,
    classify,
    is_recent,
    needs_text,
    punctuation,
    saved_probe_facts,
    spread_positions,
    supply,
    video_facts,
)
from run_step1 import (  # noqa: E402
    Journal,
    Paced,
    Refused,
    Unreadable,
    choose_videos,
    sample_channel,
    work,
)

ASR = "https://www.youtube.com/api/timedtext?kind=asr&lang="


def info(
    declared: str | None,
    *,
    recognized: Sequence[str] = (),
    translated: Sequence[str] = (),
    creator: Sequence[str] = (),
    original: str | None = None,
) -> dict[str, Any]:
    automatic = {f"{key}-orig": [{"url": ASR + key}] for key in recognized}
    automatic |= {key: [{"url": f"{ASR}en&tlang={key}"}] for key in translated}
    formats = [{"vcodec": "none", "acodec": "opus", "language": "en", "language_preference": -1}]
    if original:
        formats.append(
            {
                "vcodec": "none",
                "acodec": "opus",
                "language": original,
                "language_preference": 10,
            }
        )
    return {
        "upload_date": "20261201",
        "language": declared,
        "subtitles": {key: [{}] for key in creator},
        "automatic_captions": automatic,
        "formats": formats,
    }


@pytest.mark.parametrize(
    ("record", "language", "group"),
    [
        (info("es", recognized=["es"], creator=["es-419"]), "es", "both"),
        (info("es", recognized=["es"]), "es", "automatic_only"),
        (info("es", creator=["es"]), "es", "creator_only"),
        (info("es", creator=["en"]), "es", "neither"),
        # A machine translation into the target language is not a caption of the speech.
        (info("zh", translated=["zh-Hans"]), "zh", "neither"),
        # The captions of an English dub, and their translation into Chinese.
        (
            info("zh-Hant", recognized=["en"], translated=["zh-Hant"], original="zh-Hant"),
            "zh",
            "neither",
        ),
        (
            info("zh-Hant", recognized=["en"], creator=["zh-Hans"], original="zh-Hant"),
            "zh",
            "creator_only",
        ),
        # Target-language captions of a dub over foreign speech.
        (info("es", recognized=["es"], original="en"), "es", "other_speech"),
        (info("en", recognized=["en"], creator=["zh"]), "zh", "unclear"),
        (info("zh", recognized=["en"]), "zh", "unclear"),
        (info(None), "es", "neither"),
        (info(None, creator=["es"]), "es", "creator_only"),
        (info(None, recognized=["en"]), "es", "unclear"),
        (info(None, recognized=["en", "es"]), "es", "unclear"),
        (info(None, recognized=["es"]), "es", "automatic_only"),
    ],
)
def test_groups_from_metadata(record, language, group):
    assert classify(video_facts(record), language)[0] == group


def test_text_rescues_chinese_labelled_as_english_and_rejects_real_english():
    facts = video_facts(info("en", recognized=["en"], translated=["zh-Hans"]))
    assert needs_text(facts, "zh") == ["en-orig"]
    assert classify(facts, "zh", {"en-orig": "zh"})[0] == "automatic_only"
    assert classify(facts, "zh", {"en-orig": "en"})[0] == "other_speech"


def test_text_never_rescues_the_captions_of_a_dub():
    facts = video_facts(info("zh", recognized=["en"], original="zh"))
    assert classify(facts, "zh", {"en-orig": "zh"})[0] == "neither"


def test_captions_left_out_for_a_token_are_unclear_not_missing():
    log = "[debug] x: Some web client subtitles require a PO Token which was not provided."
    assert classify(video_facts(info("es"), log), "es")[0] == "unclear"
    assert classify(video_facts(info("es")), "es")[0] == "neither"


def test_signed_urls_are_not_kept():
    assert "http" not in json.dumps(video_facts(info("es", recognized=["es"])))


def test_only_conclusive_saved_probes_are_reused():
    saved = {"declared_language": "de", "automatic": ["de-orig", "de"], "manual": ["de"]}
    facts = saved_probe_facts(saved, "de")
    assert facts is not None and classify(facts, "de")[0] == "both"
    assert saved_probe_facts({**saved, "automatic": ["de"]}, "de") is None
    assert saved_probe_facts({**saved, "declared_language": None}, "de") is None
    assert saved_probe_facts({**saved, "declared_language": "en"}, "de") is None


def test_videos_are_spread_from_newest_to_oldest():
    assert spread_positions(3, 5) == [0, 1, 2]
    assert spread_positions(100, 5) == [0, 1, 34, 67, 99]
    ids = [f"v{i}" for i in range(100)]
    saved = [{"video_id": "v0"}, {"video_id": "v2"}]
    chosen = choose_videos(ids, saved, 5)
    assert len({video for video, _ in chosen}) == 5
    assert [video for video, probe in chosen if probe] == ["v0", "v2"]
    assert "v99" in {video for video, _ in chosen}


def test_channels_weigh_the_same_and_foreign_speech_is_left_out():
    rows = [{"channel_id": "a", "group": "both"}] * 4
    rows += [{"channel_id": "b", "group": "neither"}, {"channel_id": "b", "group": "other_speech"}]
    shares = channel_shares(rows)
    assert (shares["channels"], shares["videos"]) == (2, 5)
    assert shares["share"]["both"] == shares["share"]["neither"] == 0.5
    assert shares["counts"]["other_speech"] == 1


def test_supply_needs_several_channels():
    rows = [{"channel_id": name, "group": "automatic_only"} for name in "abcde"]
    assert supply(rows, dict.fromkeys("abcde", 50), 250, 5)["enough"]
    assert not supply(rows, {"a": 500, "b": 40}, 250, 5)["enough"]


def test_punctuation_and_age():
    assert punctuation("Hola. ¿Qué tal? Bien", "es")["terminals_per_100_words"] == 50.0
    assert punctuation("你好世界。" * 2, "zh") == {"words": 2, "terminals_per_100_words": 100.0}
    assert punctuation("", "es")["terminals_per_100_words"] is None
    assert is_recent("20261201", date(2026, 12, 24), 365) is True
    assert is_recent("20200101", date(2026, 12, 24), 365) is False
    assert is_recent(None, date(2026, 12, 24), 365) is None


SETTINGS = {"listing_limit": 500, "minimum_video_seconds": 180, "videos_per_channel": 2}
CHANNEL = {"key": "es/a", "language": "es", "url": "https://c", "saved": [], "kept": True}


def test_a_refusal_stops_the_run_and_the_next_one_continues(tmp_path: Path):
    entries = [{"id": f"v{i}", "duration": 900} for i in range(2)]
    calls: list[str] = []
    refuse = True

    def fetch(arguments: Sequence[str]) -> tuple[str, str]:
        url = arguments[-1]
        calls.append(url)
        if url == "https://c":
            return json.dumps({"entries": entries}), ""
        if url.endswith("v1") and refuse:
            raise Refused("HTTP Error 429")
        if url.endswith("v1"):
            raise Unreadable("Private video")
        return json.dumps(info("es", recognized=["es"])), ""

    def run() -> tuple[int, Journal]:
        listings = Journal(tmp_path / "listings.jsonl")
        probes = Journal(tmp_path / "probes.jsonl")
        paced = Paced(fetch, 0)
        code = work(
            [CHANNEL], lambda c: sample_channel(c, SETTINGS, paced, listings, probes), 1, paced
        )
        return code, probes

    code, probes = run()
    assert code == 3 and list(probes.rows) == ["es/a/v0"]
    refuse = False
    calls.clear()
    code, probes = run()
    assert code == 0 and len(calls) == 1 and calls[0].endswith("v1")
    assert classify(probes.rows["es/a/v1"]["facts"], "es")[0] == "unavailable"


def test_a_cut_off_journal_line_is_ignored(tmp_path: Path):
    path = tmp_path / "j.jsonl"
    Journal(path).add("a", value=1)
    with path.open("a", encoding="utf-8") as handle:
        handle.write('{"key": "b", "val')
    assert list(Journal(path).rows) == ["a"]
