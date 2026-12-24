"""Pure logic of the caption-source experiment (Plan 28), step 1: which captions a video has.

Nothing here touches the network or a model. A probe is reduced to a few facts, the facts decide the
group, and the text of a caption track can settle what the metadata leaves open.
"""

from __future__ import annotations

import hashlib
import math
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))

from check_channels import original_audio_language, recognized_tracks  # noqa: E402

from speech_retrieval.acquisition import _provider_language  # noqa: E402
from speech_retrieval.audio_scoring import CHARACTER_SCORED_LANGUAGES  # noqa: E402

BOTH = "both"
AUTOMATIC = "automatic_only"
CREATOR = "creator_only"
NEITHER = "neither"
UNCLEAR = "unclear"
OTHER_SPEECH = "other_speech"
UNAVAILABLE = "unavailable"
# The groups of videos whose speech is in the target language, as far as is known.
GROUPS = (BOTH, AUTOMATIC, CREATOR, NEITHER, UNCLEAR)

TOKEN_WARNING = "subtitles require a PO Token"
TERMINALS = re.compile(r"[.!?…。！？؟۔।]+")


def primary(language: str | None) -> str | None:
    return language.split("-", 1)[0].casefold() if language else None


def video_facts(info: dict[str, Any], log: str = "") -> dict[str, Any]:
    """What a yt-dlp record says about audio and captions. Signed URLs are not kept."""
    declared = info.get("language") if isinstance(info.get("language"), str) else None
    creator = [key for key in info.get("subtitles") or {} if _provider_language(key)]
    return {
        "upload_date": info.get("upload_date"),
        "duration": info.get("duration"),
        "channel": info.get("channel"),
        "declared_language": _provider_language(declared) if declared else None,
        "original_audio": original_audio_language(info),
        "audio_languages": sorted(
            {
                item["language"]
                for item in info.get("formats") or []
                if item.get("vcodec") == "none" and isinstance(item.get("language"), str)
            }
        ),
        "recognized": recognized_tracks(info),
        "creator": creator,
        "token_skipped": TOKEN_WARNING in log,
    }


def saved_probe_facts(probe: dict[str, Any], language: str) -> dict[str, Any] | None:
    """Facts from a probe of the channel research, or None when it must be read again.

    The old records keep only track names in the target language. They are enough when the video is
    declared to be in that language and a track recognized in it (`-orig`) is listed. Without such a
    track they cannot tell "none" from "a machine translation" or "a dub's captions".
    """
    target = primary(language)
    if "error" in probe or primary(probe.get("declared_language")) != target:
        return None
    recognized = [key for key in probe.get("automatic") or [] if key.endswith("-orig")]
    if not recognized:
        return None
    return {
        "upload_date": probe.get("upload_date"),
        "duration": probe.get("duration"),
        "declared_language": probe.get("declared_language"),
        "original_audio": None,
        "recognized": recognized,
        "creator": probe.get("manual") or [],
        "token_skipped": False,
        "reused": True,
    }


def classify(
    facts: dict[str, Any], language: str, text_languages: dict[str, str | None] | None = None
) -> tuple[str, str]:
    """Return the group of a video and the reason.

    `text_languages` maps a caption track to the language detected in its text. It rescues speech
    whose label is wrong, but never a track that belongs to a dub.
    """
    if facts.get("error"):
        return UNAVAILABLE, "the video could not be read"
    target = primary(language)
    text = {key: primary(value) for key, value in (text_languages or {}).items()}
    marked = primary(facts.get("original_audio"))
    spoken = marked or primary(facts.get("declared_language"))
    recognized = [key for key in facts.get("recognized") or []]
    creator = [
        key
        for key in facts.get("creator") or []
        if primary(_provider_language(key)) == target and text.get(key, target) == target
    ]
    in_target = [key for key in recognized if primary(_provider_language(key)) == target]

    if marked and marked != target:
        return OTHER_SPEECH, f"the original audio is {marked}"
    if marked is None:
        # One audio track: whatever was recognized was recognized from it, so its text is evidence.
        heard = {text[key] for key in recognized if text.get(key)}
        if heard == {target}:
            in_target, spoken = recognized, target
        elif heard and target not in heard:
            return OTHER_SPEECH, f"the recognized text is {'/'.join(sorted(map(str, heard)))}"
        elif spoken and spoken != target:
            if recognized or creator:
                return UNCLEAR, f"declared {spoken}, not confirmed by the text"
            return OTHER_SPEECH, f"declared {spoken}, and no captions to check"
        elif len({primary(_provider_language(key)) for key in recognized}) > 1 and not spoken:
            return UNCLEAR, "no declared language"
        elif recognized and not in_target:
            return UNCLEAR, "the declared language and the recognized captions disagree"
    if any(text.get(key) and text[key] != target for key in in_target):
        return UNCLEAR, "the text is not in the language of its label"
    if in_target:
        return (BOTH if creator else AUTOMATIC), "recognized from the original audio"
    if facts.get("token_skipped"):
        return UNCLEAR, "yt-dlp left out captions that need a token"
    # YouTube declares no language for a video it never recognized, so its speech is not confirmed.
    unknown = "" if spoken else "; YouTube reports no language"
    if creator:
        return CREATOR, "no captions recognized from the original audio" + unknown
    return NEITHER, "no captions of the original audio" + unknown


def needs_text(facts: dict[str, Any], language: str) -> list[str]:
    """Tracks whose text can settle a video's group: every unclear video, and all Chinese ones."""
    group, _ = classify(facts, language)
    target = primary(language)
    recognized = sorted(facts.get("recognized") or [], key=lambda key: not key.endswith("-orig"))
    if group == UNCLEAR:
        chosen: dict[str | None, str] = {}
        for key in recognized:
            chosen.setdefault(primary(_provider_language(key)), key)
        return list(chosen.values())[:2]
    if target == "zh" and group in {BOTH, AUTOMATIC, CREATOR}:
        tracks = [*recognized, *(facts.get("creator") or [])]
        return [key for key in tracks if primary(_provider_language(key)) == target][:1]
    return []


def spread_positions(count: int, wanted: int, newest: int = 2) -> list[int]:
    """The newest videos, then even steps to the oldest listed one."""
    if count <= wanted:
        return list(range(count))
    first = min(newest, wanted)
    rest = wanted - first
    last = first - 1
    steps = [last + math.ceil((count - 1 - last) * (i + 1) / rest) for i in range(rest)]
    return [*range(first), *steps]


def order_key(seed: int, value: str) -> str:
    return hashlib.sha256(f"{seed}\0{value}".encode()).hexdigest()


def punctuation(text: str, language: str) -> dict[str, Any]:
    """Sentence marks per 100 words; four characters count as a word where words have no spaces."""
    if primary(language) in CHARACTER_SCORED_LANGUAGES:
        words = sum(1 for character in text if character.isalpha()) / 4
    else:
        words = float(len(text.split()))
    marks = len(TERMINALS.findall(text))
    return {
        "words": round(words),
        "terminals_per_100_words": round(100 * marks / words, 2) if words else None,
    }


def is_recent(upload_date: str | None, reference: date, days: int) -> bool | None:
    try:
        uploaded = datetime.strptime(str(upload_date), "%Y%m%d").date()
    except ValueError:
        return None
    return (reference - uploaded).days <= days


def channel_shares(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Group shares with every channel weighing the same, and the plain counts beside them.

    The denominator is videos whose speech is, or may be, in the target language.
    """
    by_channel: dict[str, Counter[str]] = defaultdict(Counter)
    totals: Counter[str] = Counter()
    for row in rows:
        totals[row["group"]] += 1
        if row["group"] in GROUPS:
            by_channel[row["channel_id"]][row["group"]] += 1
    channels = len(by_channel)
    return {
        "channels": channels,
        "videos": sum(sum(counts.values()) for counts in by_channel.values()),
        "counts": {name: totals[name] for name in (*GROUPS, OTHER_SPEECH, UNAVAILABLE)},
        "share": {
            name: round(
                sum(counts[name] / sum(counts.values()) for counts in by_channel.values())
                / channels,
                3,
            )
            for name in GROUPS
        }
        if channels
        else {},
    }


def supply(
    rows: Sequence[dict[str, Any]], long_videos: dict[str, int], target: int, channels: int
) -> dict[str, Any]:
    """Whether automatic captions can fill the corpus target, estimated from the sampled share.

    No channel may give more than its even part, so reaching the target also proves the spread.
    """
    by_channel: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        if row["group"] != UNAVAILABLE:
            by_channel[row["channel_id"]].append(row["group"] in {BOTH, AUTOMATIC})
    estimates = {
        channel: sum(flags) / len(flags) * long_videos.get(channel, 0)
        for channel, flags in by_channel.items()
    }
    even = target / channels
    return {
        "estimated_videos": round(sum(estimates.values())),
        "channels_with_automatic": sum(value > 0 for value in estimates.values()),
        "enough": sum(min(value, even) for value in estimates.values()) >= target,
    }
