from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .audio import audio_availability
from .audio_acquisition import (
    AudioFormatPolicy,
    acquire_audio,
    record_audio_failure,
    yt_dlp_version,
)
from .blocking import is_blocked_channel
from .cached_videos import (
    NOT_EMBEDDABLE,
    CachedVideo,
    SkippedVideos,
    cached_videos,
    read_json,
    write_json,
)
from .captions import automatic_units, captions_are_used
from .catalogue import Catalogue, Channel, canonical_language, load_catalogue
from .identity import (
    ANALYZER_ID,
    CACHE_SCHEMA_VERSION,
    REPORT_SCHEMA_VERSION,
    track_id,
    video_key,
)
from .language_check import text_is_in
from .provider_answers import is_refusal, unavailable_reason
from .text import LABEL_RE

# Between two videos, so that a long list does not look like an attack.
VIDEO_DELAY = 1.5
# A channel is listed this much further back than what is already known of it.
LISTING_MARGIN = 30
# Videos looked at for each one wanted. Without a limit, a channel that has no captions would be
# read to its end in one night; Chinese needs three or four.
ATTEMPTS_PER_VIDEO = 4
# YouTube adds automatic captions some time after the upload, so a new video is asked about again.
CAPTIONS_MAY_COME = timedelta(days=7)
# Cached videos checked for deletion per language and update, and how long an answer is good for.
RECHECKS = 5
RECHECK_AFTER = timedelta(days=7)
# Forbidding embedded playback is usually a setting of the whole channel. After this many such
# videos, if they outnumber the usable ones, the channel is not asked about any more.
NOT_EMBEDDABLE_LIMIT = 5


class AcquisitionError(RuntimeError):
    pass


class Refused(AcquisitionError):
    """YouTube asks us to slow down. The whole update stops, and the next one goes on from here."""


class Unavailable(AcquisitionError):
    """The video cannot be played in an embedded player. `reason` is counted in the report."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"the video cannot be played: {reason.replace('_', ' ')}")
        self.reason = reason


class NoUsableCaptions(AcquisitionError):
    """The video has no captions that clips may come from. `reason` is counted in the report."""

    MESSAGES = {
        "no_automatic_captions": "no captions recognized from the speech in {language}",
        "other_original_audio": "the original audio is not in {language}",
        "text_in_other_language": "the text of the captions is not in {language}",
        "empty_captions": "the captions in {language} are empty",
    }

    def __init__(self, reason: str, language: str) -> None:
        super().__init__(self.MESSAGES[reason].format(language=language))
        self.reason = reason
        #: The video is so new that YouTube may still add captions.
        self.may_change = False


@dataclass(frozen=True)
class CaptionTrack:
    kind: str
    language: str
    display_name: str | None = None
    is_translatable: bool = False


Runner = Callable[[Sequence[str]], str]


def _run_ytdlp(arguments: Sequence[str]) -> str:
    command = [sys.executable, "-m", "yt_dlp", "--ignore-config", *arguments]
    result = subprocess.run(command, text=True, capture_output=True, check=False, timeout=180)
    if result.returncode:
        message = (
            result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "yt-dlp failed"
        )
        raise AcquisitionError(message)
    return result.stdout


def _stopping_at_refusals(runner: Runner) -> Runner:
    """The runner, raising `Refused` when YouTube asks us to stop, whatever was being fetched."""

    def run(arguments: Sequence[str]) -> str:
        try:
            return runner(arguments)
        except Exception as error:
            if is_refusal(str(error)):
                raise Refused(str(error)) from error
            raise

    return run


def _json_output(arguments: Sequence[str], runner: Runner) -> dict[str, Any]:
    output = runner([*arguments, "--dump-single-json", "--no-warnings"])
    try:
        return json.loads(output)
    except json.JSONDecodeError as error:
        raise AcquisitionError("yt-dlp returned invalid JSON") from error


def _provider_language(value: str) -> str | None:
    candidate = value.removesuffix("-orig")
    try:
        return canonical_language(candidate)
    except ValueError:
        return None


def _matching_track_keys(tracks: dict[str, Any], source_language: str) -> list[str]:
    source_primary = source_language.split("-", 1)[0]
    matches: list[tuple[tuple[int, int, str], str]] = []
    for key in tracks:
        language = _provider_language(key)
        if language is None or language.split("-", 1)[0] != source_primary:
            continue
        priority = (
            0 if language == source_language else 1,
            0 if key.endswith("-orig") else 1,
            key,
        )
        matches.append((priority, key))
    return [key for _, key in sorted(matches)]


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


def _track(kind: str, key: str, tracks: dict[str, Any]) -> CaptionTrack:
    entry = tracks.get(key) or [{}]
    metadata = entry[0] if isinstance(entry, list) and entry else {}
    if not isinstance(metadata, dict):
        metadata = {}
    return CaptionTrack(kind, key, metadata.get("name"), bool(metadata.get("is_translatable")))


def select_caption_track(info: dict[str, Any], source_language: str) -> CaptionTrack:
    """The captions clips are made from: automatic ones of the original speech.

    A machine translation and the captions of a dub are refused. Chinese prefers creator captions,
    because YouTube does not recognize Mandarin. Raises `NoUsableCaptions` with the reason.
    """
    source_language = canonical_language(source_language)
    primary = source_language.split("-", 1)[0]
    if captions_are_used("manual", source_language):
        creator = info.get("subtitles") or {}
        if keys := _matching_track_keys(creator, source_language):
            return _track("manual", keys[0], creator)
    original = original_audio_language(info)
    if original and original.split("-", 1)[0] != primary:
        raise NoUsableCaptions("other_original_audio", source_language)
    automatic = info.get("automatic_captions") or {}
    recognized = recognized_tracks(info)
    keys = [key for key in _matching_track_keys(automatic, source_language) if key in recognized]
    if not keys:
        raise NoUsableCaptions("no_automatic_captions", source_language)
    if original is None:
        # Without a marked original, captions in two languages mean a dub. The declared language
        # says which one is the original.
        heard = {(_provider_language(key) or key).split("-", 1)[0] for key in recognized}
        declared = _provider_language(str(info.get("language") or ""))
        if len(heard) > 1 and (declared or "").split("-", 1)[0] != primary:
            raise NoUsableCaptions("other_original_audio", source_language)
    return _track("automatic", keys[0], automatic)


def authored_tracks(info: dict[str, Any]) -> list[CaptionTrack]:
    result: list[CaptionTrack] = []
    for language, entries in sorted((info.get("subtitles") or {}).items()):
        normalized = _provider_language(language)
        if normalized is None:
            continue
        metadata = entries[0] if isinstance(entries, list) and entries else {}
        result.append(
            CaptionTrack(
                "manual",
                language,
                metadata.get("name") if isinstance(metadata, dict) else None,
                bool(metadata.get("is_translatable")) if isinstance(metadata, dict) else False,
            )
        )
    return result


def _valid_cache(track_dir: Path, *, source_language: str, expected_video_key: str) -> bool:
    try:
        metadata = json.loads((track_dir / "metadata.json").read_text(encoding="utf-8"))
        caption_bytes = (track_dir / "subtitles.raw.json3").read_bytes()
        captions = json.loads(caption_bytes)
        return bool(
            metadata.get("cache_schema_version") == CACHE_SCHEMA_VERSION
            and metadata.get("source_language") == source_language
            and metadata.get("video_key") == expected_video_key
            and metadata.get("track_id") == track_dir.name
            and metadata.get("content_sha256") == hashlib.sha256(caption_bytes).hexdigest()
            and captions.get("events")
        )
    except (OSError, json.JSONDecodeError, AttributeError):
        return False


def _cached_transcript(
    video_dir: Path, *, source_language: str, expected_video_key: str
) -> dict[str, Any] | None:
    if not video_dir.exists():
        return None
    for candidate in sorted(path for path in video_dir.iterdir() if path.is_dir()):
        if _valid_cache(
            candidate,
            source_language=source_language,
            expected_video_key=expected_video_key,
        ):
            metadata = json.loads((candidate / "metadata.json").read_text(encoding="utf-8"))
            if captions_are_used(metadata["caption_kind"], source_language):
                return metadata
    return None


def _read_manifest(video_dir: Path) -> dict[str, Any]:
    return read_json(video_dir / "manifest.json")


def _needs_check(manifest: dict[str, Any], language: str) -> bool:
    """Whether the captions of a cached video were chosen by the rules from before 0.7.0.

    Those took creator captions first, and any automatic track with the right name, even a machine
    translation. A track marked `-orig` is known to be recognized from the speech.
    """
    if manifest.get("source_selection") == "authored_source":
        return not captions_are_used("manual", language)
    if manifest.get("captions_checked"):
        return False
    keys = [
        track.get("provider_track_id")
        for track in manifest.get("tracks", [])
        if track.get("is_source")
    ]
    return any(isinstance(key, str) and not key.endswith("-orig") for key in keys)


def _cached_manifest(
    video_dir: Path, *, source_language: str, expected_video_key: str
) -> dict[str, Any] | None:
    try:
        manifest = json.loads((video_dir / "manifest.json").read_text(encoding="utf-8"))
        if (
            manifest.get("manifest_schema_version") != 1
            or manifest.get("source_language") != source_language
            or manifest.get("video_key") != expected_video_key
            or not manifest.get("canonical_source_track_id")
            or not manifest.get("complete")
        ):
            return None
        tracks = manifest.get("tracks", [])
        source_tracks = [track for track in tracks if track.get("is_source")]
        if (
            len(source_tracks) != 1
            or source_tracks[0].get("track_id") != manifest["canonical_source_track_id"]
        ):
            return None
        for track in tracks:
            if track.get("status") not in {"downloaded", "cached"}:
                return None
            if not _valid_cache(
                video_dir / str(track["track_id"]),
                source_language=source_language,
                expected_video_key=expected_video_key,
            ):
                return None
        source_kind = source_tracks[0].get("kind")
        changed = False
        if "source_selection" not in manifest:
            manifest["source_selection"] = (
                "authored_source" if source_kind == "authored" else "automatic_source"
            )
            changed = True
        if "provenance" not in manifest:
            manifest["provenance"] = {
                "provider": "youtube",
                "acquisition": "yt-dlp",
            }
            changed = True
        if changed:
            write_json(video_dir / "manifest.json", manifest)
        cached = dict(manifest)
        cached["tracks"] = [{**track, "status": "cached"} for track in manifest.get("tracks", [])]
        return cached
    except (OSError, ValueError, KeyError, TypeError):
        return None


def discover_channel(channel: Channel, scan_limit: int, runner: Runner) -> list[dict[str, Any]]:
    info = _json_output(["--flat-playlist", "--playlist-end", str(scan_limit), channel.url], runner)
    candidates: list[dict[str, Any]] = []
    for entry in info.get("entries") or []:
        if not entry or not entry.get("id"):
            continue
        candidates.append(
            {
                "id": entry["id"],
                "url": entry.get("url") or f"https://www.youtube.com/watch?v={entry['id']}",
                "title": entry.get("title") or entry["id"],
                "duration": entry.get("duration"),
                "live_status": entry.get("live_status"),
                "availability": entry.get("availability"),
            }
        )
    return candidates


def _download_track(
    *,
    track: CaptionTrack,
    is_source: bool,
    info: dict[str, Any],
    candidate: dict[str, Any],
    channel: Channel,
    catalogue: Catalogue,
    video_dir: Path,
    stable_video_key: str,
    raw_root: Path,
    runner: Runner,
) -> tuple[str, dict[str, Any]]:
    stable_track_id = track_id(stable_video_key, track.kind, track.language)
    target = video_dir / stable_track_id
    if _valid_cache(
        target,
        source_language=catalogue.language,
        expected_video_key=stable_video_key,
    ):
        metadata = json.loads((target / "metadata.json").read_text(encoding="utf-8"))
        return "cached", metadata
    raw_root.mkdir(parents=True, exist_ok=True)
    temporary_dir = Path(tempfile.mkdtemp(prefix=f".{stable_track_id}-", dir=raw_root))
    try:
        output_template = temporary_dir / "caption.%(ext)s"
        subtitle_flag = "--write-subs" if track.kind == "manual" else "--write-auto-subs"
        runner(
            [
                "--skip-download",
                subtitle_flag,
                "--sub-langs",
                track.language,
                "--sub-format",
                "json3",
                "--no-warnings",
                "-o",
                str(output_template),
                candidate["url"],
            ]
        )
        caption_files = sorted(temporary_dir.glob("caption.*.json3"))
        if not caption_files:
            caption_files = sorted(temporary_dir.glob("caption.json3"))
        if not caption_files:
            raise AcquisitionError("caption download produced no json3 file")
        caption_payload = json.loads(caption_files[0].read_text(encoding="utf-8"))
        if not caption_payload.get("events"):
            if is_source:
                raise NoUsableCaptions("empty_captions", catalogue.language)
            raise AcquisitionError("caption file contains no events")
        if is_source and track.kind == "automatic":
            text = " ".join(unit.text for unit in automatic_units(caption_payload))
            if not text_is_in(LABEL_RE.sub(" ", text), catalogue.language):
                raise NoUsableCaptions("text_in_other_language", catalogue.language)
        caption_bytes = json.dumps(
            caption_payload, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        (temporary_dir / "subtitles.raw.json3").write_bytes(caption_bytes)
        caption_files[0].unlink()
        metadata = {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "catalogue_schema_version": catalogue.schema_version,
            "catalogue_id": catalogue.language,
            "source_language": catalogue.language,
            "provider": "youtube",
            "video_key": stable_video_key,
            "video_id": candidate["id"],
            "track_id": stable_track_id,
            "provider_track_id": track.language,
            "display_name": track.display_name,
            "is_source": is_source,
            "is_translatable": track.is_translatable,
            "url": info.get("webpage_url") or candidate["url"],
            "title": info.get("title") or candidate["title"],
            "channel_id": info.get("channel_id"),
            "channel": info.get("channel") or channel.name,
            "channel_config_id": channel.id,
            "duration": info.get("duration"),
            # Whether this video may be played inside an embedded player, which is the uploader's
            # setting and nothing a consumer can configure around. A host that offers a clip from a
            # video with this off shows a dead frame and an apology — so it is recorded here, at the
            # only moment anybody asks YouTube about the video, and filtered on at search time.
            # `None` means unknown: yt-dlp did not say, or this row predates the field. Unknown is
            # treated as playable, because refusing everything harvested before today would empty
            # the corpus on the day this shipped.
            "playable_in_embed": info.get("playable_in_embed"),
            "upload_date": info.get("upload_date"),
            "thumbnail": info.get("thumbnail"),
            "varieties": list(channel.varieties or ()),
            "regions": list(channel.regions or ()),
            "speech_style": list(channel.speech_style or ()),
            "caption_kind": track.kind,
            "caption_language": track.language,
            "content_sha256": hashlib.sha256(caption_bytes).hexdigest(),
            "acquired_at": datetime.now(UTC).isoformat(),
        }
        (temporary_dir / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        temporary_dir.replace(target)
        return "downloaded", metadata
    except Exception:
        shutil.rmtree(temporary_dir, ignore_errors=True)
        raise


def _no_audio() -> dict[str, Any]:
    return {
        "status": "not_requested",
        "format_id": None,
        "size_bytes": None,
        "duration": None,
        "error": None,
        "error_code": None,
    }


def _acquire_video_audio(
    *,
    data_dir: Path,
    catalogue: Catalogue,
    metadata: dict[str, Any],
    info: dict[str, Any] | None,
    url: str,
    runner: Runner,
    media_runner: Runner,
    ffprobe: str,
    probe_runner: Any,
    policy: AudioFormatPolicy | None,
    tool_version: str | None,
) -> dict[str, Any]:
    """Acquire audio for one already-selected caption video, independently of captions."""
    language = catalogue.language
    stable_video_key = str(metadata["video_key"])
    provider_video_id = str(metadata["video_id"])
    cached = audio_availability(
        data_dir, language=language, video_key=stable_video_key, verify_checksum=True
    )
    if cached.ready:
        return {
            "status": "cached",
            "format_id": cached.provider_format_id,
            "size_bytes": cached.size_bytes,
            "duration": cached.duration,
            "error": None,
            "error_code": None,
        }
    if info is None:
        try:
            info = _json_output(["--skip-download", url], runner)
        except Refused:
            raise
        except Exception as error:
            failure = record_audio_failure(
                data_dir,
                language=language,
                video_key=stable_video_key,
                video_id=provider_video_id,
                stage="selection",
                message=str(error),
                code="provider_metadata_failed",
                retryable=True,
            )
            return {
                "status": "failed",
                "format_id": None,
                "size_bytes": None,
                "duration": None,
                "error": failure.error,
                "error_code": failure.error_code,
            }
    result = acquire_audio(
        data_dir=data_dir,
        language=language,
        video_key=stable_video_key,
        video_id=provider_video_id,
        url=url,
        info=info,
        runner=media_runner,
        policy=policy,
        ffprobe=ffprobe,
        probe_runner=probe_runner,
        yt_dlp_version=tool_version,
    )
    return {
        "status": result.status,
        "format_id": result.format_id,
        "size_bytes": result.size_bytes,
        "duration": result.duration,
        "error": result.error,
        "error_code": result.error_code,
    }


def _is_new(info: dict[str, Any]) -> bool:
    """Whether a video was uploaded in the last days. Unknown counts as old."""
    try:
        uploaded = datetime.strptime(str(info.get("upload_date")), "%Y%m%d").replace(tzinfo=UTC)
    except ValueError:
        return False
    return datetime.now(UTC) - uploaded < CAPTIONS_MAY_COME


def _refuse_blocked(video: dict[str, Any]) -> None:
    if is_blocked_channel(video.get("channel_id")):
        raise AcquisitionError("channel is blocked")


def _download_one(
    candidate: dict[str, Any],
    channel: Channel,
    catalogue: Catalogue,
    raw_root: Path,
    runner: Runner,
    *,
    data_dir: Path,
    info: dict[str, Any] | None = None,
    with_audio: bool = False,
    media_runner: Runner | None = None,
    ffprobe: str = "ffprobe",
    probe_runner: Any = None,
    audio_policy: AudioFormatPolicy | None = None,
    tool_version: str | None = None,
) -> dict[str, Any]:
    """Cache the captions of one video. `info` saves the request when it was just asked for."""
    provider = "youtube"
    provider_video_id = candidate["id"]
    stable_video_key = video_key(provider, catalogue.language, provider_video_id)
    video_dir = raw_root / stable_video_key
    manifest = _cached_manifest(
        video_dir, source_language=catalogue.language, expected_video_key=stable_video_key
    )
    recorded = _read_manifest(video_dir)
    if refused := recorded.get("refused_captions"):
        raise NoUsableCaptions(refused, catalogue.language)
    if manifest is not None and not _needs_check(manifest, catalogue.language):
        source = next(track for track in manifest["tracks"] if track.get("is_source"))
        metadata = json.loads(
            (video_dir / source["track_id"] / "metadata.json").read_text(encoding="utf-8")
        )
        _refuse_blocked(metadata)
        audio = _no_audio()
        if with_audio:
            audio = _acquire_video_audio(
                data_dir=data_dir,
                catalogue=catalogue,
                metadata=metadata,
                info=None,
                url=str(metadata.get("url") or candidate["url"]),
                runner=runner,
                media_runner=media_runner or runner,
                ffprobe=ffprobe,
                probe_runner=probe_runner,
                policy=audio_policy,
                tool_version=tool_version,
            )
        return {
            "video_id": provider_video_id,
            "status": "cached",
            "metadata": metadata,
            "manifest": manifest,
            "audio": audio,
        }
    legacy_cached = _cached_transcript(
        video_dir,
        source_language=catalogue.language,
        expected_video_key=stable_video_key,
    )
    try:
        if info is None:
            info = _json_output(["--skip-download", candidate["url"]], runner)
    except Refused:
        raise
    except Exception as error:
        if legacy_cached is None:
            if (answer := unavailable_reason(str(error))) and answer[1]:
                raise Unavailable(answer[0]) from error
            raise
        _refuse_blocked(legacy_cached)
        legacy_manifest = {
            "manifest_schema_version": 1,
            "provider": provider,
            "video_key": stable_video_key,
            "video_id": provider_video_id,
            "source_language": catalogue.language,
            "canonical_source_track_id": legacy_cached["track_id"],
            "source_selection": (
                "authored_source"
                if legacy_cached["caption_kind"] == "manual"
                else "automatic_source"
            ),
            "provenance": {"provider": "youtube", "acquisition": "yt-dlp"},
            "tracks": [
                {
                    "track_id": legacy_cached["track_id"],
                    "provider_track_id": legacy_cached["caption_language"],
                    "language": _provider_language(legacy_cached["caption_language"])
                    or legacy_cached["caption_language"],
                    "display_name": None,
                    "kind": "authored"
                    if legacy_cached["caption_kind"] == "manual"
                    else "automatic",
                    "is_source": True,
                    "is_translatable": False,
                    "status": "cached",
                    "content_sha256": legacy_cached["content_sha256"],
                }
            ],
            "complete": False,
            "enumeration_error": str(error),
            "enumerated_at": datetime.now(UTC).isoformat(),
        }
        write_json(video_dir / "manifest.json", legacy_manifest)
        audio = _no_audio()
        if with_audio:
            cached_audio = audio_availability(
                data_dir,
                language=catalogue.language,
                video_key=stable_video_key,
                verify_checksum=True,
            )
            if cached_audio.ready:
                audio = {
                    "status": "cached",
                    "format_id": cached_audio.provider_format_id,
                    "size_bytes": cached_audio.size_bytes,
                    "duration": cached_audio.duration,
                    "error": None,
                    "error_code": None,
                }
            else:
                failure = record_audio_failure(
                    data_dir,
                    language=catalogue.language,
                    video_key=stable_video_key,
                    video_id=provider_video_id,
                    stage="selection",
                    message=str(error),
                    code="provider_metadata_failed",
                    retryable=True,
                )
                audio = {
                    "status": "failed",
                    "format_id": None,
                    "size_bytes": None,
                    "duration": None,
                    "error": failure.error,
                    "error_code": failure.error_code,
                }
        return {
            "video_id": provider_video_id,
            "status": "cached",
            "metadata": legacy_cached,
            "manifest": legacy_manifest,
            "secondary_failures": [{"track_id": "enumeration", "error": str(error)}],
            "audio": audio,
        }
    _refuse_blocked(info)
    if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
        raise AcquisitionError("video is live or upcoming")
    duration = info.get("duration")
    if duration is not None and float(duration) < 60:
        raise AcquisitionError("video is shorter than 60 seconds")
    if info.get("playable_in_embed") is False:
        raise Unavailable(NOT_EMBEDDABLE)
    try:
        track = select_caption_track(info, catalogue.language)
        source_status, metadata = _download_track(
            track=track,
            is_source=True,
            info=info,
            candidate=candidate,
            channel=channel,
            catalogue=catalogue,
            video_dir=video_dir,
            stable_video_key=stable_video_key,
            raw_root=raw_root,
            runner=runner,
        )
    except NoUsableCaptions as refusal:
        if _needs_check(recorded, catalogue.language):
            # Remembered, so that later updates do not ask YouTube about this video again.
            write_json(
                video_dir / "manifest.json", {**recorded, "refused_captions": refusal.reason}
            )
        refusal.may_change = refusal.reason != "text_in_other_language" and _is_new(info)
        raise
    source_track_id = metadata["track_id"]
    records: list[dict[str, Any]] = [
        {
            "track_id": source_track_id,
            "provider_track_id": track.language,
            "language": _provider_language(track.language) or track.language,
            "display_name": track.display_name,
            "kind": "authored" if track.kind == "manual" else "automatic",
            "is_source": True,
            "is_translatable": track.is_translatable,
            "status": source_status,
            "content_sha256": metadata["content_sha256"],
        }
    ]
    failures: list[dict[str, str]] = []
    provider_refusal: str | None = None
    for secondary in authored_tracks(info):
        secondary_id = track_id(stable_video_key, secondary.kind, secondary.language)
        if secondary_id == source_track_id:
            continue
        try:
            if provider_refusal:
                raise AcquisitionError("not requested after YouTube refused")
            secondary_status, secondary_metadata = _download_track(
                track=secondary,
                is_source=False,
                info=info,
                candidate=candidate,
                channel=channel,
                catalogue=catalogue,
                video_dir=video_dir,
                stable_video_key=stable_video_key,
                raw_root=raw_root,
                runner=runner,
            )
            records.append(
                {
                    "track_id": secondary_id,
                    "provider_track_id": secondary.language,
                    "language": _provider_language(secondary.language) or secondary.language,
                    "display_name": secondary.display_name,
                    "kind": "authored",
                    "is_source": False,
                    "is_translatable": secondary.is_translatable,
                    "status": secondary_status,
                    "content_sha256": secondary_metadata["content_sha256"],
                }
            )
        except Exception as error:
            if isinstance(error, Refused):
                provider_refusal = str(error)  # The source captions are here, so the video is kept.
            records.append(
                {
                    "track_id": secondary_id,
                    "provider_track_id": secondary.language,
                    "language": _provider_language(secondary.language) or secondary.language,
                    "display_name": secondary.display_name,
                    "kind": "authored",
                    "is_source": False,
                    "is_translatable": secondary.is_translatable,
                    "status": "failed",
                    "error": str(error),
                }
            )
            failures.append({"track_id": secondary_id, "error": str(error)})
    manifest = {
        "manifest_schema_version": 1,
        "provider": provider,
        "video_key": stable_video_key,
        "video_id": provider_video_id,
        "source_language": catalogue.language,
        "canonical_source_track_id": source_track_id,
        "source_selection": "authored_source" if track.kind == "manual" else "automatic_source",
        "captions_checked": True,
        "provenance": {"provider": "youtube", "acquisition": "yt-dlp"},
        "tracks": records,
        "complete": not failures,
        "enumerated_at": datetime.now(UTC).isoformat(),
    }
    write_json(video_dir / "manifest.json", manifest)
    audio = _no_audio()
    if with_audio and not provider_refusal:
        audio = _acquire_video_audio(
            data_dir=data_dir,
            catalogue=catalogue,
            metadata=metadata,
            info=info,
            url=str(metadata.get("url") or candidate["url"]),
            runner=runner,
            media_runner=media_runner or runner,
            ffprobe=ffprobe,
            probe_runner=probe_runner,
            policy=audio_policy,
            tool_version=tool_version,
        )
    return {
        "video_id": provider_video_id,
        "status": source_status,
        "metadata": metadata,
        "manifest": manifest,
        "secondary_failures": failures,
        "refused": provider_refusal,
        "audio": audio,
    }


class _Pause:
    """Waits before every video but the first."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.started = False

    def __call__(self) -> None:
        if self.started and self.seconds:
            time.sleep(self.seconds)
        self.started = True


def _switch_captions(
    catalogue: Catalogue,
    raw_root: Path,
    runner: Runner,
    *,
    data_dir: Path,
    report: dict[str, Any],
    pause: _Pause,
) -> None:
    """Give every cached video whose captions were chosen by older rules the right ones.

    A channel scan passes over cached videos, so this goes through the cache. The creator track
    stays there as a secondary one. A video without usable captions is left out of the index and
    is not asked about again.
    """
    channels = {channel.id: channel for channel in catalogue.channels}
    for path in sorted(raw_root.glob("*/manifest.json")):
        manifest = _read_manifest(path.parent)
        if not _needs_check(manifest, catalogue.language):
            continue
        if refused := manifest.get("refused_captions"):
            report["captions_refused"][refused] += 1
            continue
        source = path.parent / str(manifest.get("canonical_source_track_id")) / "metadata.json"
        try:
            metadata = json.loads(source.read_text(encoding="utf-8"))
            channel = channels.get(metadata["channel_config_id"]) or Channel(
                # No longer listed, which keeps a channel's videos. Its labels stay as cached.
                id=metadata["channel_config_id"],
                name=metadata["channel"],
                url="",
                enabled=True,
                varieties=tuple(metadata.get("varieties") or ()),
                regions=tuple(metadata.get("regions") or ()),
                speech_style=tuple(metadata.get("speech_style") or ()),
            )
            if not channel.enabled or is_blocked_channel(metadata.get("channel_id")):
                continue
            pause()
            result = _download_one(
                {"id": metadata["video_id"], "url": metadata["url"], "title": metadata["title"]},
                channel,
                catalogue,
                raw_root,
                runner,
                data_dir=data_dir,
            )
            report["captions_switched"] += manifest["source_selection"] == "authored_source"
            if result.get("refused"):
                raise Refused(result["refused"])
        except Refused:
            raise
        except NoUsableCaptions as refusal:
            report["captions_refused"][refusal.reason] += 1
        except Exception as error:
            report["failures"].append(
                {"video_id": manifest.get("video_id"), "stage": "captions", "error": str(error)}
            )


def _recheck(
    catalogue: Catalogue,
    raw_root: Path,
    runner: Runner,
    *,
    data_dir: Path,
    report: dict[str, Any],
    pause: _Pause,
) -> None:
    """Ask again about the cached videos that were not asked about for the longest time.

    One that can no longer be played leaves the index, and its captions stay. It is asked about
    again in its turn, so a video that comes back returns. Only one whose uploader forbids embedding
    is not, because that setting rarely changes. A failed request proves nothing.
    """
    limit = (datetime.now(UTC) - RECHECK_AFTER).isoformat()
    waiting = [
        video
        for video in cached_videos(data_dir, catalogue)
        if video.manifest
        and video.exclusion in (None, "unavailable")
        and not video.forbids_embedding
        and video.checked_at < limit
        and not _needs_check(video.manifest, catalogue.language)
    ]
    for video in sorted(waiting, key=lambda item: (item.checked_at, item.video_id))[:RECHECKS]:
        pause()
        before = video.manifest.get("availability") or {}
        availability = {**before, "checked_at": datetime.now(UTC).isoformat()}
        availability.pop("error", None)
        info: dict[str, Any] | None = None
        reason: str | None = None
        certain = True
        try:
            url = str(video.metadata.get("url") or f"https://youtu.be/{video.video_id}")
            info = _json_output(["--skip-download", url], runner)
            reason = NOT_EMBEDDABLE if info.get("playable_in_embed") is False else None
        except Refused:
            raise
        except Exception as error:
            availability["error"] = str(error)
            answer = unavailable_reason(str(error))
            if answer is not None:
                reason, certain = answer
        report["rechecked"] += 1
        if reason and (certain or before.get("unconfirmed")):
            report["unavailable"] += before.get("status") != "unavailable"
            availability |= {"status": "unavailable", "reason": reason}
            availability.pop("unconfirmed", None)
        elif reason and before.get("status") != "unavailable":
            # Asked again by the next update, which decides.
            availability |= {"unconfirmed": True, "checked_at": ""}
        elif info is not None:
            availability = {"status": "available", "checked_at": availability["checked_at"]}
            if not video.manifest.get("complete"):
                _retry_secondary_tracks(video, info, catalogue, raw_root, runner, data_dir, report)
        manifest = _read_manifest(video.directory)
        write_json(video.directory / "manifest.json", {**manifest, "availability": availability})


def _retry_secondary_tracks(
    video: CachedVideo,
    info: dict[str, Any],
    catalogue: Catalogue,
    raw_root: Path,
    runner: Runner,
    data_dir: Path,
    report: dict[str, Any],
) -> None:
    """Fetch the creator tracks that failed when the video was downloaded."""
    channel = next((item for item in catalogue.channels if item.id == video.channel), None)
    if channel is None:
        return
    candidate = {
        "id": video.video_id,
        "url": video.metadata["url"],
        "title": video.metadata["title"],
    }
    try:
        result = _download_one(
            candidate, channel, catalogue, raw_root, runner, data_dir=data_dir, info=info
        )
    except AcquisitionError:
        return  # Its captions are still cached, and only the extra ones are missing.
    _count_secondary_tracks(result, report)
    if result.get("refused"):
        raise Refused(result["refused"])


def _count_secondary_tracks(result: dict[str, Any], report: dict[str, Any]) -> int:
    tracks = [
        track
        for track in (result.get("manifest") or {}).get("tracks", [])
        if not track.get("is_source")
    ]
    for status in ("downloaded", "cached", "failed"):
        report[f"authored_secondary_{status}"] += sum(
            track.get("status") == status for track in tracks
        )
    return len(tracks)


class _Uploads:
    """The videos of one channel that are new to us, newest first.

    The channel is listed only as far back as needed, and further when everything seen is known.
    """

    def __init__(
        self,
        channel: Channel,
        *,
        known: Callable[[str], bool],
        known_count: int,
        scan_limit: int,
        runner: Runner,
        report: dict[str, Any],
    ) -> None:
        self.channel = channel
        self.known = known
        self.scan_limit = scan_limit
        self.runner = runner
        self.report = report
        self.next_depth = min(scan_limit, known_count + LISTING_MARGIN)
        self.queue: deque[dict[str, Any]] = deque()
        self.seen: set[str] = set()
        self.ended = False
        self.listed = False

    def next(self) -> dict[str, Any] | None:
        while not self.queue and not self.ended:
            self._list()
        return self.queue.popleft() if self.queue else None

    def _list(self) -> None:
        depth = self.next_depth
        try:
            videos = discover_channel(self.channel, depth, self.runner)
        except Refused:
            raise
        except Exception as error:
            self.report["failures"].append(
                {"channel": self.channel.id, "stage": "discovery", "error": str(error)}
            )
            self.ended = True
            return
        self.listed = True
        self.ended = depth >= self.scan_limit or len(videos) < depth
        self.next_depth = min(self.scan_limit, depth * 2)
        for video in videos:
            if video["id"] in self.seen:
                continue
            self.seen.add(video["id"])
            if self.known(video["id"]):
                continue
            if reason := _not_worth_asking(video):
                self.report["skipped"][reason] += 1
            else:
                self.queue.append(video)


def _not_worth_asking(video: dict[str, Any]) -> str | None:
    """What the listing already says against a video. Not remembered, since all of it can change."""
    if video.get("live_status") in {"is_live", "is_upcoming"}:
        return "live"
    if video.get("duration") is not None and float(video["duration"]) < 60:
        return "short"
    if video.get("availability") in {"subscriber_only", "premium_only"}:
        return "members_only"
    return None


def _video_record(
    result: dict[str, Any], channel: str, report: dict[str, Any], *, secondary_tracks: int
) -> dict[str, Any]:
    """The report's entry for one video, with its audio counted."""
    metadata = result["metadata"]
    audio = result.get("audio") or _no_audio()
    if audio["status"] in {"downloaded", "cached", "failed"}:
        report[f"audio_{audio['status']}"] += 1
    if audio["status"] == "failed":
        report["audio_failures"].append(
            {
                "video_key": metadata["video_key"],
                "video_id": result["video_id"],
                "channel": channel,
                "error": audio["error"],
                "error_code": audio["error_code"],
            }
        )
    return {
        "video_key": metadata["video_key"],
        "video_id": result["video_id"],
        "track_id": metadata["track_id"],
        "channel": channel,
        "status": result["status"],
        "source_language": metadata["source_language"],
        "caption_kind": metadata["caption_kind"],
        "caption_language": metadata["caption_language"],
        "title": metadata["title"],
        "source_selection": (
            "authored_source" if metadata["caption_kind"] == "manual" else "automatic_source"
        ),
        "authored_secondary_tracks": secondary_tracks,
        "authored_secondary_failures": result.get("secondary_failures", []),
        "audio": audio,
    }


def acquire(
    *,
    config_path: Path,
    data_dir: Path,
    limit: int = 10,
    target: int | None = None,
    scan_limit: int = 500,
    runner: Runner = _run_ytdlp,
    with_audio: bool = False,
    #: Cached videos to add audio to; `limit` when not given.
    audio_limit: int | None = None,
    media_runner: Runner | None = None,
    ffprobe: str = "ffprobe",
    #: Injected in tests so the audio path does not depend on a real ffprobe being installed.
    #: `runner` and `media_runner` exist for the same reason; this was the missing third, which is
    #: why one test had to reach the real binary and failed wherever ffmpeg is absent.
    probe_runner: Any = None,
    audio_policy: AudioFormatPolicy | None = None,
) -> dict[str, Any]:
    """Download the captions of up to `limit` new videos of one language.

    None are downloaded once the language has `target` usable videos. Older cached videos are looked
    after first: their captions are switched to automatic ones, and a few are checked for deletion.

    `stopped` in the report says why it ended: at the `target`, at the `limit`, with the channels
    `exhausted` as far back as `scan_limit`, because every channel `failed` to be listed, or because
    YouTube `refused`. Only the last two leave `complete` false.
    """
    if limit < 0:
        raise ValueError("limit must not be negative")
    catalogue = load_catalogue(config_path)
    channels = catalogue.enabled_channels
    if not channels:
        raise ValueError("channel catalogue contains no enabled channels")

    report: dict[str, Any] = {
        "report_schema_version": REPORT_SCHEMA_VERSION,
        "cache_schema_version": CACHE_SCHEMA_VERSION,
        "catalogue_schema_version": catalogue.schema_version,
        "catalogue_id": catalogue.language,
        "source_language": catalogue.language,
        "analyzer_id": ANALYZER_ID,
        "started_at": datetime.now(UTC).isoformat(),
        "requested": limit,
        "target": target,
        "scan_limit_per_channel": scan_limit,
        "channels": [channel.id for channel in channels],
        "videos": [],
        "failures": [],
        "skipped": Counter(),
        "rechecked": 0,
        "unavailable": 0,
        "channels_not_embeddable": [],
        "captions_switched": 0,
        "captions_refused": Counter(),
        "authored_secondary_downloaded": 0,
        "authored_secondary_cached": 0,
        "authored_secondary_failed": 0,
        "audio_requested": bool(with_audio),
        "audio_downloaded": 0,
        "audio_cached": 0,
        "audio_failed": 0,
        "audio_failures": [],
    }
    audio: dict[str, Any] = {"with_audio": False}
    pause = _Pause(VIDEO_DELAY if runner is _run_ytdlp else 0)
    media_runner = _stopping_at_refusals(media_runner or runner)
    runner = _stopping_at_refusals(runner)
    if with_audio:
        tool_version = yt_dlp_version()
        report["audio_tool_versions"] = {"yt_dlp": tool_version}
        audio = {
            "with_audio": True,
            "media_runner": media_runner,
            "ffprobe": ffprobe,
            "probe_runner": probe_runner,
            "audio_policy": audio_policy,
            "tool_version": tool_version,
        }
    raw_root = data_dir / "raw" / "corpora" / catalogue.language
    usable: Counter[str] = Counter()
    upkeep: dict[str, Any] = {"data_dir": data_dir, "report": report, "pause": pause}

    def count_usable() -> set[str]:
        """Count the usable videos, and return every video that needs no download."""
        videos = list(cached_videos(data_dir, catalogue))
        usable.clear()
        usable.update(video.channel for video in videos if video.exclusion is None)
        # One without a manifest was interrupted, so the scan may finish it.
        return {video.video_id for video in videos if video.manifest}

    count_usable()
    report["cached"] = usable.total()
    try:
        _switch_captions(catalogue, raw_root, runner, **upkeep)
        _recheck(catalogue, raw_root, runner, **upkeep)
        known = count_usable()
        report["stopped"] = _download_new(
            catalogue, raw_root, runner, usable=usable, known=known, audio=audio, **upkeep
        )
        if with_audio:
            most = limit if audio_limit is None else audio_limit
            _add_missing_audio(catalogue, raw_root, runner, most=most, audio=audio, **upkeep)
    except Refused as error:
        report["stopped"] = "refused"
        report["failures"].append({"stage": "refused", "error": str(error)})
        count_usable()

    report["completed_at"] = datetime.now(UTC).isoformat()
    report["successful"] = sum(item["status"] == "downloaded" for item in report["videos"])
    report["usable"] = usable.total()
    report["usable_by_channel"] = {channel.id: usable[channel.id] for channel in channels}
    report["complete"] = report["stopped"] not in {"refused", "failed"}
    report["audio_complete"] = not with_audio or all(
        item["audio"]["status"] in {"downloaded", "cached"} for item in report["videos"]
    )
    write_json(data_dir / "reports" / f"acquisition-{catalogue.language}.json", report)
    return report


def _download_new(
    catalogue: Catalogue,
    raw_root: Path,
    runner: Runner,
    *,
    usable: Counter[str],
    known: set[str],
    audio: dict[str, Any],
    data_dir: Path,
    report: dict[str, Any],
    pause: _Pause,
) -> str:
    """Take new videos from the channels in turns. Returns why it stopped."""
    target, limit = report["target"], report["requested"]
    room = limit if target is None else max(0, target - usable.total())
    wanted = min(limit, room)
    at_end = "limit" if limit < room or target is None else "target"
    if not wanted:
        return at_end
    skipped = SkippedVideos(data_dir, catalogue.language)
    uploads = {
        channel.id: _Uploads(
            channel,
            known=lambda video_id: video_id in known or video_id in skipped,
            known_count=usable[channel.id] + skipped.of_channel(channel.id),
            scan_limit=report["scan_limit_per_channel"],
            runner=runner,
            report=report,
        )
        for channel in catalogue.enabled_channels
    }

    def forbids_embedding(channel: str) -> bool:
        videos = skipped.of_channel(channel, NOT_EMBEDDABLE)
        return videos >= NOT_EMBEDDABLE_LIMIT and videos > usable[channel]

    passed_over: list[str] = report["channels_not_embeddable"]
    added = attempts = 0
    while True:
        tried = False
        # The channel with the fewest videos goes first, so that none dominates the language.
        for channel in sorted(catalogue.enabled_channels, key=lambda item: usable[item.id]):
            if added >= wanted:
                return at_end
            if attempts >= wanted * ATTEMPTS_PER_VIDEO:
                return "limit"
            if forbids_embedding(channel.id):
                if channel.id not in passed_over:
                    passed_over.append(channel.id)
                continue
            candidate = uploads[channel.id].next()
            if candidate is None:
                continue
            tried = True
            attempts += 1
            pause()
            try:
                result = _download_one(
                    candidate, channel, catalogue, raw_root, runner, data_dir=data_dir, **audio
                )
            except Refused:
                raise
            except NoUsableCaptions as error:
                report["captions_refused"][error.reason] += 1
                if not error.may_change:
                    skipped.add(candidate["id"], channel=channel.id, reason=error.reason)
                continue
            except Unavailable as error:
                report["skipped"][error.reason] += 1
                skipped.add(candidate["id"], channel=channel.id, reason=error.reason)
                continue
            except Exception as error:
                report["failures"].append(
                    {"video_id": candidate["id"], "channel": channel.id, "error": str(error)}
                )
                continue
            known.add(candidate["id"])
            if result["status"] == "downloaded":
                added += 1
                usable[channel.id] += 1
            count = _count_secondary_tracks(result, report)
            record = _video_record(result, channel.id, report, secondary_tracks=count)
            report["videos"].append(record)
            if refusal := result.get("refused"):
                raise Refused(refusal)
            if is_refusal(record["audio"]["error"] or ""):
                raise Refused(record["audio"]["error"])
        if not tried:
            listed = any(item.listed for item in uploads.values())
            return "exhausted" if listed or len(passed_over) == len(uploads) else "failed"


def _add_missing_audio(
    catalogue: Catalogue,
    raw_root: Path,
    runner: Runner,
    *,
    most: int,
    audio: dict[str, Any],
    data_dir: Path,
    report: dict[str, Any],
    pause: _Pause,
) -> None:
    """Download audio for at most this many cached videos that have none."""
    done = {item["video_key"] for item in report["videos"]}
    channels = {channel.id: channel for channel in catalogue.channels}
    missing: list[tuple[bool, CachedVideo]] = []
    for video in cached_videos(data_dir, catalogue):
        key = str(video.metadata["video_key"])
        if video.exclusion or not video.manifest or key in done or video.channel not in channels:
            continue
        found = audio_availability(data_dir, language=catalogue.language, video_key=key)
        if found.ready:
            report["audio_cached"] += 1
        else:
            missing.append((found.status == "failed", video))
    # Those that failed before come last, so that they do not keep the others waiting.
    missing.sort(key=lambda item: item[0])
    for _, video in missing[:most]:
        pause()
        result = _download_one(
            {
                "id": video.video_id,
                "url": video.metadata["url"],
                "title": video.metadata["title"],
            },
            channels[video.channel],
            catalogue,
            raw_root,
            runner,
            data_dir=data_dir,
            **audio,
        )
        record = _video_record(result, video.channel, report, secondary_tracks=0)
        report["videos"].append(record)
        if is_refusal(record["audio"]["error"] or ""):
            raise Refused(record["audio"]["error"])
