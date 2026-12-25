#!/usr/bin/env python3
"""Light, metadata-only check of YouTube channels for a channel catalogue (Plan 20).

For each channel it reads one flat listing of recent uploads and probes two recent long videos with
`yt-dlp -J`. Nothing is downloaded and no caption text is fetched. The record says whether the
channel is reachable, active, mostly long-form, in the target language, and whether recent videos
carry source-language captions (creator-authored, or YouTube's original-language ASR).

Usage:
    uv run python scripts/check_channels.py config/channels/en.json --output data/channel-checks/en
    uv run python scripts/check_channels.py candidates.txt --language de --output data/channel-checks/de

A candidate file has one channel URL per line; text after `#` is a comment. Records are appended to
`<output>/records.jsonl` as they are made, so an interrupted run resumes where it stopped; the
complete set is written to `<output>/check.json` at the end.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from speech_retrieval.acquisition import (
    AcquisitionError,
    Runner,
    _json_output,
    _matching_track_keys,
    _provider_language,
    _run_ytdlp,
)
from speech_retrieval.audio_acquisition import yt_dlp_version
from speech_retrieval.blocking import is_blocked_channel
from speech_retrieval.catalogue import canonical_language, load_catalogue

CHECK_SCHEMA_VERSION = 1
LISTING_LIMIT = 60
TITLE_SAMPLE = 30
SHORT_SECONDS = 90
PROBE_MIN_SECONDS = 180
PROBES = 2
REQUEST_DELAY = 1.5
BACKOFF = (30.0, 60.0, 120.0)
INACTIVE_DAYS = 730
INACTIVE_MAX_VIDEOS = 50
SHORTS_SHARE = 0.6
TITLE_LANGUAGE_MIN = 0.4

FLAGS = (
    "blocked",
    "unreachable",
    "empty",
    "inactive",
    "shorts-or-music",
    "wrong-language",
    "no-source-captions",
    # Informational only: titles are not in the target language, but the audio is (for example an
    # English-titled learner channel whose speech is German).
    "titles-other-language",
)

# Script ranges for languages with their own writing system.
_SCRIPTS: dict[str, Callable[[str], bool]] = {
    "ru": lambda c: "\u0400" <= c <= "\u04ff",
    "uk": lambda c: "\u0400" <= c <= "\u04ff",
    "el": lambda c: "\u0370" <= c <= "\u03ff" or "\u1f00" <= c <= "\u1fff",
    "ar": lambda c: "\u0600" <= c <= "\u06ff" or "\u0750" <= c <= "\u077f",
    "hi": lambda c: "\u0900" <= c <= "\u097f",
    "th": lambda c: "\u0e00" <= c <= "\u0e7f",
    "ko": lambda c: (
        "\uac00" <= c <= "\ud7af" or "\u1100" <= c <= "\u11ff" or "\u3130" <= c <= "\u318f"
    ),
    "ja": lambda c: "\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff",
    "zh": lambda c: "\u4e00" <= c <= "\u9fff" or "\u3400" <= c <= "\u4dbf",
}

# Latin-script languages: a title matches when it contains a common function word or a letter
# that is distinctive for the language. A heuristic only; related languages overlap.
_LATIN: dict[str, tuple[frozenset[str], str]] = {
    "en": (
        frozenset(
            "the and of to in is you my with for what how why this we at on are your it's "
            "i i'm don't can was be from".split()
        ),
        "",
    ),
    "de": (
        frozenset(
            "der die das und ist ich nicht ein eine mit für auf wie was wir du es zu im den dem "
            "von sind wird mein meine warum wer in unser unsere aus bei nach so man sich".split()
        ),
        "äöüß",
    ),
    "fr": (
        frozenset(
            "le la les et est un une des du pour avec que qui dans je on pas ce c'est au sur "
            "mon ma mes nous vous il elle".split()
        ),
        "éèêàçùœâîô",
    ),
    "it": (
        frozenset(
            "il lo la gli le e è un una per con che di del della non come ho sono ci mi io "
            "questo perché".split()
        ),
        "àèéìòù",
    ),
    "pt": (
        frozenset(
            "o a os as e é um uma para com que de do da não como eu no na meu minha você "
            "isso por".split()
        ),
        "ãõçáéíóúâê",
    ),
    "es": (
        frozenset(
            "el la los las y es un una para con que de del no como yo en mi por qué lo".split()
        ),
        "ñáéíóú¿¡",
    ),
    "tr": (
        frozenset("ve bir bu ile için ne da de mi çok ben sen nasıl neden en var yok".split()),
        "ğışçöüİ",
    ),
    "vi": (
        frozenset("và của là có không người những một các tôi bạn này cho với".split()),
        "ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ",
    ),
    "id": (
        frozenset(
            "dan yang di ini itu dengan untuk tidak aku kamu apa ke dari ada saya kita "
            "bisa jadi".split()
        ),
        "",
    ),
    "pl": (
        frozenset("i w z na nie się to jest do że jak co ja czy po dla".split()),
        "ąćęłńóśźż",
    ),
    "nl": (
        frozenset(
            "de het een en van is ik niet op in je met dat wat voor zijn we hoe waarom mijn".split()
        ),
        "",
    ),
}

_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?", re.UNICODE)


def title_matches(title: str, language: str) -> bool | None:
    """Whether a title plausibly is in `language`; None when the title has too few letters."""
    primary = language.split("-", 1)[0]
    letters = [c for c in title if c.isalpha()]
    if len(letters) < 3:
        return None
    if primary in _SCRIPTS:
        in_script = _SCRIPTS[primary]
        share = sum(1 for c in letters if in_script(c)) / len(letters)
        if primary == "ja":
            # Han alone could be Chinese; Japanese titles nearly always carry kana somewhere.
            if not any("\u3040" <= c <= "\u30ff" for c in letters):
                return False
        return share >= 0.5
    if primary in _LATIN:
        words, distinctive = _LATIN[primary]
        latin = sum(1 for c in letters if unicodedata.name(c, "").startswith("LATIN"))
        if latin / len(letters) < 0.5:
            return False
        lowered = title.lower()
        if distinctive and any(c in distinctive for c in lowered):
            return True
        return any(token in words for token in _WORD.findall(lowered))
    return None


def title_language_share(titles: Sequence[str], language: str) -> float | None:
    verdicts = [title_matches(title, language) for title in titles]
    judged = [verdict for verdict in verdicts if verdict is not None]
    if not judged:
        return None
    return round(sum(judged) / len(judged), 3)


def normalize_channel_url(url: str) -> str:
    """Point a bare channel URL at its uploads tab; leave tabs and playlists alone."""
    url = url.strip().rstrip("/")
    if "youtube.com" not in url:
        return url
    match = re.match(
        r"^(https?://(?:www\.|m\.)?youtube\.com/(?:@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+|"
        r"[^/?#@]+))(/[^?#]*)?$",
        url,
    )
    if not match:
        return url
    base, tail = match.group(1), match.group(2)
    if "/playlist" in base or "/watch" in base:
        return url
    if not tail:
        return base.replace("://m.", "://www.") + "/videos"
    return url


def _is_rate_limited(error: Exception) -> bool:
    text = str(error)
    return "429" in text or "Too Many Requests" in text


class PacedRunner:
    """Wrap a yt-dlp runner with a delay between calls and back-off on HTTP 429."""

    def __init__(
        self,
        runner: Runner = _run_ytdlp,
        *,
        delay: float = REQUEST_DELAY,
        backoff: Sequence[float] = BACKOFF,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.runner = runner
        self.delay = delay
        self.backoff = tuple(backoff)
        self.sleep = sleep
        self.calls = 0
        self.rate_limited = 0

    def __call__(self, arguments: Sequence[str]) -> str:
        attempt = 0
        while True:
            if self.calls:
                self.sleep(self.delay)
            self.calls += 1
            try:
                return self.runner(arguments)
            except AcquisitionError as error:
                if not _is_rate_limited(error) or attempt >= len(self.backoff):
                    raise
                self.rate_limited += 1
                self.sleep(self.backoff[attempt])
                attempt += 1


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) != 8 or not value.isdigit():
        return None
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        return None


def recognized_tracks(info: dict[str, Any]) -> list[str]:
    """Keys of the automatic captions that YouTube made by speech recognition.

    The other automatic tracks are machine translations of one of these; their URL carries `tlang`.
    yt-dlp marks a recognized track with `-orig` and usually repeats it under the plain key.
    """
    keys: list[str] = []
    for key, entries in (info.get("automatic_captions") or {}).items():
        urls = [item["url"] for item in entries or [] if isinstance(item, dict) and item.get("url")]
        query = parse_qs(urlparse(urls[0]).query) if urls else {}
        if "tlang" in query:
            continue
        if key.endswith("-orig") or query.get("kind") == ["asr"]:
            keys.append(key)
    return keys


def original_audio_language(info: dict[str, Any]) -> str | None:
    """The language of the audio track marked as the original; None when nothing is marked.

    Only videos with several audio tracks carry the mark (a positive `language_preference`).
    """
    for item in info.get("formats") or []:
        preference = item.get("language_preference")
        if (
            isinstance(preference, int)
            and preference > 0
            and item.get("acodec") != "none"
            and isinstance(item.get("language"), str)
        ):
            return _provider_language(item["language"])
    return None


def _audio_language(info: dict[str, Any]) -> str | None:
    """The spoken language of a video: the marked original audio, else the declared language.

    A single `-orig` caption track is only the last resort. On a video with an AI dub it can belong
    to the dub: a Chinese video dubbed into English lists `en-orig` and nothing else.
    """
    if marked := original_audio_language(info):
        return marked
    origs = [
        language
        for key in info.get("automatic_captions") or {}
        if key.endswith("-orig") and (language := _provider_language(key))
    ]
    raw = info.get("language")
    declared = _provider_language(raw) if isinstance(raw, str) else None
    if declared:
        primary = declared.split("-", 1)[0]
        return next((value for value in origs if value.split("-", 1)[0] == primary), declared)
    return origs[0] if len(origs) == 1 else None


def probe_video(entry: dict[str, Any], language: str, runner: Runner) -> dict[str, Any]:
    url = entry.get("url") or f"https://www.youtube.com/watch?v={entry['id']}"
    record: dict[str, Any] = {
        "video_id": entry["id"],
        "title": entry.get("title"),
        "duration": entry.get("duration"),
    }
    try:
        info = _json_output(["--skip-download", url], runner)
    except AcquisitionError as error:
        record["error"] = str(error)
        return record
    primary = language.split("-", 1)[0]
    manual = _matching_track_keys(info.get("subtitles") or {}, language)
    automatic = _matching_track_keys(info.get("automatic_captions") or {}, language)
    audio = _audio_language(info)
    audio_matches = audio is not None and audio.split("-", 1)[0] == primary
    record.update(
        {
            "upload_date": info.get("upload_date"),
            "declared_language": info.get("language"),
            "audio_language": audio,
            "manual": manual,
            "automatic": automatic,
            # Automatic captions in the target are the source ASR only when YouTube recognized them
            # and the audio is in the target. A machine translation or a dub's captions do not count.
            "automatic_is_source": bool(set(automatic) & set(recognized_tracks(info)))
            and audio_matches,
        }
    )
    return record


def _target_language_titles(
    url: str, language: str, entries: list[dict[str, Any]], runner: Runner
) -> list[str]:
    """Titles of the newest uploads as YouTube shows them in the target language's locale.

    The default listing carries the English titles that creators, or YouTube's own machine
    translation, provide, which hides the original-language titles the heuristic reads. The
    target-language listing is fetched separately because it cannot replace the default one: some
    locales write lengths in a form yt-dlp misreads (Indonesian `53.48` for 53 min 48 s becomes
    53.48 seconds), so durations always come from the default listing.
    """
    sample = entries[:TITLE_SAMPLE]
    fallback = [str(entry.get("title") or "") for entry in sample]
    if not sample:
        return fallback
    try:
        localized = _json_output(
            [
                "--flat-playlist",
                "--playlist-end",
                str(TITLE_SAMPLE),
                f"--extractor-args=youtube:lang={language.split('-', 1)[0]}",
                url,
            ],
            runner,
        )
    except AcquisitionError:
        return fallback
    by_id = {
        entry.get("id"): entry.get("title")
        for entry in localized.get("entries") or []
        if isinstance(entry, dict)
    }
    return [str(by_id.get(entry["id"]) or title) for entry, title in zip(sample, fallback)]


def check_channel(
    url: str,
    language: str,
    runner: Runner,
    *,
    today: date | None = None,
    channel_id: str | None = None,
) -> dict[str, Any]:
    language = canonical_language(language)
    today = today or datetime.now(UTC).date()
    record: dict[str, Any] = {"input_url": url, "url": normalize_channel_url(url)}
    if channel_id:
        record["channel_id"] = channel_id
    record["language"] = language
    try:
        listing = _json_output(
            ["--flat-playlist", "--playlist-end", str(LISTING_LIMIT), record["url"]], runner
        )
    except AcquisitionError as error:
        record.update({"error": str(error), "flags": ["unreachable"]})
        return record

    if is_blocked_channel(listing.get("channel_id")):
        # These records are committed, so nothing is kept beyond the address that was asked for.
        record["flags"] = ["blocked"]
        return record

    entries = [
        entry
        for entry in listing.get("entries") or []
        if isinstance(entry, dict) and entry.get("id") and entry.get("_type", "url") == "url"
    ]
    durations = [entry.get("duration") for entry in entries]
    known = [value for value in durations if isinstance(value, (int, float))]
    long_entries = [
        entry
        for entry in entries
        if isinstance(entry.get("duration"), (int, float))
        and entry["duration"] > PROBE_MIN_SECONDS
        and entry.get("live_status") not in {"is_live", "is_upcoming"}
    ]
    titles = _target_language_titles(record["url"], language, entries, runner)
    record.update(
        {
            "channel_title": listing.get("channel")
            or listing.get("uploader")
            or listing.get("title"),
            "handle": listing.get("uploader_id"),
            "youtube_channel_id": listing.get("channel_id"),
            "channel_url": listing.get("channel_url"),
            "follower_count": listing.get("channel_follower_count"),
            "listed_videos": len(entries),
            "listing_capped": len(entries) >= LISTING_LIMIT,
            "long_videos_listed": len(long_entries),
            "short_share": round(sum(1 for value in known if value < SHORT_SECONDS) / len(known), 3)
            if known
            else None,
            "title_language_share": title_language_share(titles, language),
            "title_sample": titles,
        }
    )
    flags: list[str] = []
    if not entries:
        record["probes"] = []
        record["flags"] = ["empty"]
        return record

    # No durations in the listing (rare): probe the newest entries instead of nothing.
    targets = (long_entries or ([] if known else entries))[:PROBES]
    probes = [probe_video(entry, language, runner) for entry in targets]
    record["probes"] = probes

    dates = [parsed for probe in probes if (parsed := _parse_date(probe.get("upload_date")))]
    record["latest_probed_upload"] = max(dates).isoformat() if dates else None
    if (
        dates
        and today - max(dates) > timedelta(days=INACTIVE_DAYS)
        and len(entries) < INACTIVE_MAX_VIDEOS
    ):
        flags.append("inactive")

    short_share = record["short_share"]
    if (short_share is not None and short_share >= SHORTS_SHARE) or (known and not long_entries):
        flags.append("shorts-or-music")

    primary = language.split("-", 1)[0]
    audio = [probe["audio_language"] for probe in probes if probe.get("audio_language")]
    record["audio_languages"] = audio
    share = record["title_language_share"]
    titles_off = share is not None and share < TITLE_LANGUAGE_MIN
    if audio:
        if not any(value.split("-", 1)[0] == primary for value in audio):
            flags.append("wrong-language")
        elif titles_off:
            flags.append("titles-other-language")
    elif titles_off:
        flags.append("wrong-language")

    answered = [probe for probe in probes if "error" not in probe]
    if answered and not any(
        probe.get("manual") or probe.get("automatic_is_source") for probe in answered
    ):
        flags.append("no-source-captions")
    if probes and not answered:
        record["probe_errors"] = True
    record["flags"] = flags
    return record


def read_candidates(path: Path, language: str | None) -> tuple[str, list[tuple[str, str | None]]]:
    """Return the language and (url, channel id) pairs from a catalogue or a URL list."""
    if path.suffix == ".json":
        catalogue = load_catalogue(path)
        return catalogue.language, [(channel.url, channel.id) for channel in catalogue.channels]
    if not language:
        raise SystemExit("--language is required for a URL list")
    urls: list[tuple[str, str | None]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.split("#", 1)[0].strip()
        if value:
            urls.append((value, None))
    return canonical_language(language), urls


def _summary_line(record: dict[str, Any]) -> str:
    probes = record.get("probes") or []
    captions = ",".join(
        "M" if probe.get("manual") else ("A" if probe.get("automatic_is_source") else "-")
        for probe in probes
    )
    return (
        f"{(record.get('handle') or record['url'])[:34]:34} "
        f"n={record.get('listed_videos', '-')!s:>3} "
        f"short={record.get('short_share')!s:>5} "
        f"titles={record.get('title_language_share')!s:>5} "
        f"audio={','.join(record.get('audio_languages') or []) or '-':8} "
        f"cap={captions or '-':4} "
        f"last={record.get('latest_probed_upload') or '-':10} "
        f"{' '.join(record.get('flags') or []) or 'ok'}"
    )


def run(
    candidates: Sequence[tuple[str, str | None]],
    language: str,
    output: Path,
    runner: Runner,
    *,
    refresh: bool = False,
    today: date | None = None,
    echo: Callable[[str], None] = print,
) -> list[dict[str, Any]]:
    output.mkdir(parents=True, exist_ok=True)
    journal = output / "records.jsonl"
    done: dict[str, dict[str, Any]] = {}
    if journal.exists() and not refresh:
        for line in journal.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                done[item["input_url"]] = item
    elif journal.exists():
        journal.unlink()
    for url, channel_id in candidates:
        if url in done:
            continue
        record = check_channel(url, language, runner, today=today, channel_id=channel_id)
        record["checked_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        done[url] = record
        with journal.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        echo(_summary_line(record))
    records = [done[url] for url, _ in candidates if url in done]
    counts = {flag: sum(1 for record in records if flag in record["flags"]) for flag in FLAGS}
    payload = {
        "check_schema_version": CHECK_SCHEMA_VERSION,
        "language": language,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "yt_dlp_version": yt_dlp_version(),
        "parameters": {
            "listing_limit": LISTING_LIMIT,
            "title_sample": TITLE_SAMPLE,
            "short_seconds": SHORT_SECONDS,
            "probe_min_seconds": PROBE_MIN_SECONDS,
            "probes": PROBES,
            "inactive_days": INACTIVE_DAYS,
            "inactive_max_videos": INACTIVE_MAX_VIDEOS,
            "shorts_share": SHORTS_SHARE,
            "title_language_min": TITLE_LANGUAGE_MIN,
        },
        "counts": {
            "channels": len(records),
            "clean": sum(not r["flags"] for r in records),
            **counts,
        },
        "records": records,
    }
    (output / "check.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return records


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("source", type=Path, help="a catalogue JSON or a file of channel URLs")
    parser.add_argument("--language", help="target language (required for a URL list)")
    parser.add_argument("--output", type=Path, required=True, help="directory for the records")
    parser.add_argument("--refresh", action="store_true", help="ignore records already made")
    parser.add_argument("--delay", type=float, default=REQUEST_DELAY)
    args = parser.parse_args(argv)
    language, candidates = read_candidates(args.source, args.language)
    runner = PacedRunner(delay=args.delay)
    records = run(candidates, language, args.output, runner, refresh=args.refresh)
    print(
        f"{len(records)} channels, {runner.calls} yt-dlp calls, "
        f"{runner.rate_limited} rate-limit back-offs; wrote {args.output / 'check.json'}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
