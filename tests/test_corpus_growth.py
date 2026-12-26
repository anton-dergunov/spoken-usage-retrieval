"""How updates fill a language, against a YouTube that a test can change."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from speech_retrieval import Settings
from speech_retrieval.acquisition import NOT_EMBEDDABLE_LIMIT, RECHECKS, acquire
from speech_retrieval.indexing import build_index
from speech_retrieval.provider_answers import is_refusal, unavailable_reason
from speech_retrieval.search import Corpus
from speech_retrieval.service import Indexer

TOO_MANY = (
    "ERROR: Unable to download video subtitles for 'es-orig': HTTP Error 429: Too Many Requests"
)
PRIVATE = "ERROR: [youtube] x: Private video. Sign in if you've been granted access to this video"
MEMBERS = "ERROR: [youtube] x: Join this channel to get access to members-only content like this"


class YouTube:
    """Channels with videos, newest first. `answers` replaces the answer about one video."""

    def __init__(self, **channels: int):
        self.channels = {
            name: [f"{name}-{number:03}" for number in range(count)]
            for name, count in channels.items()
        }
        self.listing: dict[str, dict] = {}
        self.answers: dict[str, dict | str] = {}
        self.refuse: str | None = None  # "listing", "video", "captions" or "extra"
        self.listed: list[int] = []
        self.asked: list[str] = []
        self.requests = 0

    def __call__(self, arguments):
        arguments = list(arguments)
        self.requests += 1
        if "--flat-playlist" in arguments:
            self._refuse("listing")
            depth = int(arguments[arguments.index("--playlist-end") + 1])
            self.listed.append(depth)
            name = arguments[-3].split("/")[2].split(".")[0]
            if name not in self.channels:
                raise RuntimeError("HTTP Error 404: Not Found")
            videos = self.channels[name][:depth]
            return json.dumps(
                {"entries": [{"id": v, "duration": 600} | self.listing.get(v, {}) for v in videos]}
            )
        video = next(a for a in arguments if "watch?v=" in a).split("=")[1]
        if "--dump-single-json" in arguments:
            self._refuse("video")
            self.asked.append(video)
            answer = self.answers.get(video, {})
            if isinstance(answer, str):
                raise RuntimeError(answer)
            info = {"id": video, "duration": 600, "upload_date": "20260101"}
            return json.dumps(info | {"automatic_captions": {"es-orig": [{}]}} | answer)
        language = arguments[arguments.index("--sub-langs") + 1]
        self._refuse("captions" if language == "es-orig" else "extra")
        output = Path(arguments[arguments.index("-o") + 1].replace("%(ext)s", "x.json3"))
        event = {"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": "Una frase completa."}]}
        output.write_text(json.dumps({"events": [event]}))
        return ""

    def _refuse(self, stage):
        if self.refuse == stage:
            raise RuntimeError(TOO_MANY)


class Host:
    """A data directory and its catalogues."""

    def __init__(self, root: Path, youtube: YouTube):
        self.youtube = youtube
        self.data = root / "data"
        self.catalogues = root / "channels"
        self.catalogues.mkdir()

    def language(self, language, *channels):
        listed = [
            {"id": name, "name": name, "url": f"https://{name}.example/videos", "enabled": True}
            for name in channels
        ]
        section = {"id": "all", "name": "All", "channels": listed}
        (self.catalogues / f"{language}.json").write_text(
            json.dumps({"schema_version": 1, "language": language, "sections": [section]})
        )

    def acquire(self, **options):
        return acquire(
            config_path=self.catalogues / "es.json",
            data_dir=self.data,
            runner=self.youtube,
            **{"limit": 4, **options},
        )

    def update(self, **settings):
        chosen = Settings(data_dir=self.data, catalogue_dir=self.catalogues, **settings)
        return Indexer(chosen, runner=self.youtube).update_once()

    def manifest(self, video):
        for path in self.data.glob("raw/corpora/*/*/manifest.json"):
            if json.loads(path.read_text())["video_id"] == video:
                return path
        raise AssertionError(video)

    def grow_old(self):
        """Let every cached video wait long enough to be checked again."""
        old = (datetime.now(UTC) - timedelta(days=30)).isoformat()
        for path in self.data.glob("raw/corpora/*/*/manifest.json"):
            manifest = json.loads(path.read_text())
            manifest["enumerated_at"] = old
            if checked := manifest.get("availability", {}).get("checked_at"):
                manifest["availability"]["checked_at"] = min(checked, old)
            path.write_text(json.dumps(manifest))

    def searchable(self):
        build_index(data_dir=self.data, catalogue_dir=self.catalogues)
        found = Corpus(self.data, self.catalogues).search("frase", source_language="es", limit=50)
        return {result.video.id for result in found.results}


@pytest.fixture
def host(tmp_path):
    host = Host(tmp_path, YouTube(one=80, two=80))
    host.language("es", "one", "two")
    return host


def ids(report):
    return [video["video_id"] for video in report["videos"]]


def test_every_update_adds_new_videos_although_nothing_is_published(host):
    assert ids(host.acquire()) == ["one-000", "two-000", "one-001", "two-001"]
    second = host.acquire()
    assert ids(second) == ["one-002", "two-002", "one-003", "two-003"]
    assert (second["cached"], second["usable"], second["stopped"]) == (4, 8, "limit")
    assert second["complete"] is True


def test_a_language_at_its_target_lists_nothing(host):
    assert host.acquire(target=3)["stopped"] == "target"
    host.youtube.requests = 0
    report = host.acquire(target=3)
    assert (report["videos"], report["stopped"], report["complete"]) == ([], "target", True)
    assert host.youtube.requests == 0


def test_a_channel_is_listed_further_back_only_when_needed(host):
    host.language("es", "one")
    host.acquire(limit=1)
    assert host.youtube.listed == [30]
    host.youtube.listing = {f"one-{n:03}": {"duration": 20} for n in range(1, 70)}
    host.youtube.listed.clear()
    report = host.acquire(limit=2)
    assert host.youtube.listed == [31, 62, 124]
    assert ids(report) == ["one-070", "one-071"]
    assert (report["skipped"], report["failures"]) == ({"short": 69}, [])


def test_the_end_of_the_channels_is_a_success(host):
    host.language("es", "one")
    report = host.acquire(limit=100, scan_limit=5)
    assert (len(report["videos"]), report["stopped"], report["complete"]) == (5, "exhausted", True)


def test_the_channel_with_fewer_videos_goes_first(host):
    host.language("es", "one")
    host.acquire(limit=3)
    host.language("es", "one", "two")
    assert ids(host.acquire(limit=1)) == ["two-000"]
    assert host.acquire(limit=3)["usable_by_channel"] == {"one": 4, "two": 3}


def test_a_video_without_captions_is_asked_about_once(host):
    host.youtube.answers["one-000"] = {"automatic_captions": {}}
    host.youtube.answers["two-000"] = MEMBERS
    report = host.acquire(limit=2)
    assert ids(report) == ["one-001", "two-001"]
    assert report["captions_refused"] == {"no_automatic_captions": 1}
    assert (report["skipped"], report["failures"]) == ({"members_only": 1}, [])
    host.youtube.asked.clear()
    host.acquire(limit=2)
    assert host.youtube.asked == ["one-002", "two-002"]


def test_a_new_video_is_asked_about_again_because_captions_come_later(host):
    today = datetime.now(UTC).strftime("%Y%m%d")
    host.youtube.answers["one-000"] = {"automatic_captions": {}, "upload_date": today}
    assert "one-000" not in ids(host.acquire())
    host.youtube.answers.clear()
    assert "one-000" in ids(host.acquire())


def test_a_failed_request_is_tried_again(host):
    host.youtube.answers["one-000"] = "ERROR: Unable to download webpage: timed out"
    assert [failure["video_id"] for failure in host.acquire()["failures"]] == ["one-000"]
    host.youtube.answers.clear()
    assert "one-000" in ids(host.acquire())


def test_channels_without_captions_do_not_use_up_a_night(host):
    host.youtube.answers = {v: {"automatic_captions": {}} for v in host.youtube.channels["one"]}
    host.youtube.answers |= {v: {"automatic_captions": {}} for v in host.youtube.channels["two"]}
    report = host.acquire(limit=2)
    assert (len(host.youtube.asked), report["stopped"]) == (8, "limit")


def test_one_missing_channel_is_reported_and_all_missing_is_a_failure(host):
    del host.youtube.channels["one"]
    report = host.acquire(limit=2)
    assert (ids(report), report["complete"]) == (["two-000", "two-001"], True)
    assert [failure["channel"] for failure in report["failures"]] == ["one"]
    host.youtube.channels.clear()
    report = host.acquire(limit=2)
    assert (report["stopped"], report["complete"]) == ("failed", False)


@pytest.mark.parametrize("stage", ["listing", "video", "captions"])
def test_a_refusal_stops_the_run_and_the_next_one_continues(host, stage):
    host.acquire(limit=2)
    host.youtube.refuse = stage
    host.youtube.requests = 0
    report = host.acquire()
    assert (report["stopped"], report["complete"], report["usable"]) == ("refused", False, 2)
    assert "429" in report["failures"][-1]["error"]
    assert host.youtube.requests <= 3  # nothing more after the refusal
    host.youtube.refuse = None
    assert ids(host.acquire(limit=2)) == ["one-001", "two-001"]


def test_a_refused_extra_track_keeps_the_video_and_is_fetched_later(host):
    host.youtube.answers["one-000"] = {"subtitles": {"en": [{}], "fr": [{}]}}
    host.youtube.refuse = "extra"
    report = host.acquire()
    assert (ids(report), report["stopped"], report["usable"]) == (["one-000"], "refused", 1)
    assert json.loads(host.manifest("one-000").read_text())["complete"] is False
    host.youtube.refuse = None
    host.grow_old()
    assert host.acquire(limit=1)["authored_secondary_downloaded"] == 2
    assert json.loads(host.manifest("one-000").read_text())["complete"] is True


def test_a_private_video_leaves_search_and_returns_when_restored(host):
    host.acquire(limit=2)
    host.youtube.answers["one-000"] = PRIVATE
    host.grow_old()
    report = host.acquire(limit=2, target=2)
    assert (report["rechecked"], report["unavailable"]) == (2, 1)
    assert ids(report) == ["one-001"]  # its place is filled
    assert host.searchable() == {"two-000", "one-001"}
    captions = host.manifest("one-000").parent.glob("*/subtitles.raw.json3")
    assert len(list(captions)) == 1

    host.youtube.answers.clear()
    host.grow_old()
    host.acquire(limit=0)
    assert host.searchable() == {"one-000", "two-000", "one-001"}


def test_embedding_switched_off_takes_a_video_out(host):
    host.acquire(limit=2)
    host.youtube.answers["one-000"] = {"playable_in_embed": False}
    host.grow_old()
    assert host.acquire(limit=0)["unavailable"] == 1
    assert host.searchable() == {"two-000"}


def test_a_video_that_forbids_embedding_is_not_asked_about_again(host):
    host.acquire(limit=2)
    host.youtube.answers = {"one-000": {"playable_in_embed": False}, "two-000": PRIVATE}
    host.grow_old()
    assert host.acquire(limit=0)["unavailable"] == 2
    host.grow_old()
    host.youtube.asked.clear()
    assert host.acquire(limit=0)["rechecked"] == 1
    assert host.youtube.asked == ["two-000"]  # a private one may come back
    host.youtube.asked.clear()
    assert "one-000" not in ids(host.acquire(limit=2))
    assert "one-000" not in host.youtube.asked


def forbid_embedding(host, videos):
    host.youtube.answers |= {video: {"playable_in_embed": False} for video in videos}


def test_a_channel_that_forbids_embedding_is_passed_over(host):
    forbid_embedding(host, host.youtube.channels["one"])
    report = host.acquire(limit=8)
    assert ids(report) == [f"two-{number:03}" for number in range(8)]
    assert report["skipped"] == {"not_embeddable": NOT_EMBEDDABLE_LIMIT}
    assert report["channels_not_embeddable"] == ["one"]
    host.youtube.asked.clear()
    host.youtube.listed.clear()
    report = host.acquire(limit=2)
    assert host.youtube.asked == ["two-008", "two-009"]
    assert (len(host.youtube.listed), report["channels_not_embeddable"]) == (1, ["one"])


def test_a_channel_is_kept_when_fewer_videos_forbid_embedding(host):
    host.language("es", "one")
    forbid_embedding(host, host.youtube.channels["one"][: NOT_EMBEDDABLE_LIMIT - 1])
    report = host.acquire(limit=5)
    assert (len(report["videos"]), report["channels_not_embeddable"]) == (5, [])
    # Later ones do not outnumber the usable ones.
    forbid_embedding(host, ["one-009"])
    report = host.acquire(limit=2)
    assert (ids(report), report["channels_not_embeddable"]) == (["one-010", "one-011"], [])


def test_only_channels_that_forbid_embedding_is_an_end_and_not_a_failure(host):
    host.language("es", "one")
    forbid_embedding(host, host.youtube.channels["one"])
    assert host.acquire(limit=4)["stopped"] == "exhausted"
    report = host.acquire(limit=4)
    assert (report["stopped"], report["complete"]) == ("exhausted", True)


def test_one_failed_or_unclear_check_does_not_remove_a_video(host):
    host.acquire(limit=2)
    host.youtube.answers["one-000"] = "ERROR: Unable to download webpage: timed out"
    host.youtube.answers["two-000"] = "ERROR: [youtube] x: Video unavailable"
    host.grow_old()
    assert host.acquire(limit=0)["unavailable"] == 0
    assert host.searchable() == {"one-000", "two-000"}
    # The next update asks about the unclear one again, and the same answer decides.
    report = host.acquire(limit=0)
    assert (report["rechecked"], report["unavailable"]) == (1, 1)
    assert host.searchable() == {"one-000"}


def test_a_few_videos_are_checked_and_each_in_its_turn(host):
    host.acquire(limit=RECHECKS + 2)
    assert host.acquire(limit=0)["rechecked"] == 0  # all are new
    host.grow_old()
    host.youtube.asked.clear()
    assert host.acquire(limit=0)["rechecked"] == RECHECKS
    assert host.acquire(limit=0)["rechecked"] == 2
    assert len(set(host.youtube.asked)) == RECHECKS + 2


# ── several languages in one update ─────────────────────────────────────────


@pytest.fixture
def languages(host):
    host.youtube.channels |= {"drei": ["drei-000"], "four": [f"four-{n}" for n in range(9)]}
    captions: dict[str, list[dict]] = {f"{language}-orig": [{}] for language in ("de", "it")}
    for video in (*host.youtube.channels["drei"], *host.youtube.channels["four"]):
        host.youtube.answers[video] = {"automatic_captions": captions, "language": "de"}
    host.language("de", "drei")
    return host


def results(summary):
    return {
        item.source_language: (item.downloaded, item.videos, item.stopped, item.complete)
        for item in summary.languages
    }


def test_the_limit_is_shared_and_what_is_left_over_passes_on(languages):
    summary = languages.update(acquisition_limit=6, target_videos=50)
    assert results(summary) == {"de": (1, 1, "exhausted", True), "es": (5, 5, "limit", True)}
    assert (summary.successful, summary.downloaded) == (True, 6)
    assert summary.index["languages"]["es"]["channels"] == {"one": 3, "two": 2}


def test_the_emptiest_language_goes_first_and_a_full_one_gets_nothing(languages):
    languages.update(acquisition_limit=6, target_videos=4)
    summary = languages.update(acquisition_limit=6, target_videos=4)
    assert [item.source_language for item in summary.languages] == ["de", "es"]
    assert results(summary)["es"] == (0, 4, "target", True)
    assert summary.successful is True


def test_after_a_refusal_no_other_language_is_asked_and_the_index_is_built(languages):
    languages.update(acquisition_limit=3)
    languages.youtube.refuse = "video"
    languages.youtube.channels["drei"].append("drei-001")
    languages.youtube.requests = 0
    summary = languages.update(acquisition_limit=6)
    assert results(summary) == {"de": (0, 1, "refused", False), "es": (0, 2, "refused", False)}
    assert (summary.successful, summary.index is not None) == (False, True)
    assert languages.youtube.requests == 2  # one listing and the refused video


def test_status_names_enabled_channels_without_videos(host):
    host.language("es", "one")
    host.acquire(limit=2)
    host.language("es", "one", "two")
    build_index(data_dir=host.data, catalogue_dir=host.catalogues)
    status = Corpus(host.data, host.catalogues).status()
    assert status.languages[0].channels == {"one": 2, "two": 0}


# ── what the messages mean ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("message", "refusal", "answer"),
    [
        (TOO_MANY, True, None),
        ("Sign in to confirm you’re not a bot. Use --cookies", True, None),
        (
            "Video unavailable. This content isn't available, try again later. The current "
            "session has been rate-limited by YouTube",
            True,
            None,
        ),
        (PRIVATE, False, ("private", True)),
        (MEMBERS, False, ("members_only", True)),
        ("available to this channel's members on level: Gold", False, ("members_only", True)),
        ("Sign in to confirm your age. Use --cookies", False, ("age_restricted", True)),
        (
            "Video unavailable. This video has been removed by the uploader",
            False,
            ("removed", True),
        ),
        (
            "The uploader has not made this video available in your country",
            False,
            ("not_in_this_country", True),
        ),
        ("[youtube] x: This video is not available", False, ("removed", False)),
        ("Unable to download webpage: The read operation timed out", False, None),
        ("Premieres in 3 hours", False, None),
    ],
)
def test_messages_from_youtube(message, refusal, answer):
    assert is_refusal(message) is refusal
    if not refusal:
        assert unavailable_reason(message) == answer
