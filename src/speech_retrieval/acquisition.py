from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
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
from .text import LABEL_RE

# Between two videos whose captions are switched, so that a long list does not look like an attack.
SWITCH_DELAY = 1.5


class AcquisitionError(RuntimeError):
    pass


class NoUsableCaptions(AcquisitionError):
    """The video has no captions that clips may come from. `reason` is counted in the report."""

    MESSAGES = {
        "no_automatic_captions": "no captions recognized from the speech in {language}",
        "other_original_audio": "the original audio is not in {language}",
        "text_in_other_language": "the text of the captions is not in {language}",
    }

    def __init__(self, reason: str, language: str) -> None:
        super().__init__(self.MESSAGES[reason].format(language=language))
        self.reason = reason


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
    try:
        manifest = json.loads((video_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return manifest if isinstance(manifest, dict) else {}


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
            _write_json(video_dir / "manifest.json", manifest)
        cached = dict(manifest)
        cached["tracks"] = [{**track, "status": "cached"} for track in manifest.get("tracks", [])]
        return cached
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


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
    with_audio: bool = False,
    media_runner: Runner | None = None,
    ffprobe: str = "ffprobe",
    probe_runner: Any = None,
    audio_policy: AudioFormatPolicy | None = None,
    tool_version: str | None = None,
) -> dict[str, Any]:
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
        info = _json_output(["--skip-download", candidate["url"]], runner)
    except Exception as error:
        if legacy_cached is None:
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
        _write_json(video_dir / "manifest.json", legacy_manifest)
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
            _write_json(
                video_dir / "manifest.json", {**recorded, "refused_captions": refusal.reason}
            )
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
    for secondary in authored_tracks(info):
        secondary_id = track_id(stable_video_key, secondary.kind, secondary.language)
        if secondary_id == source_track_id:
            continue
        try:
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
    _write_json(video_dir / "manifest.json", manifest)
    audio = _no_audio()
    if with_audio:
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
        "audio": audio,
    }


def _switch_captions(
    catalogue: Catalogue, raw_root: Path, runner: Runner, *, data_dir: Path, report: dict[str, Any]
) -> None:
    """Give every cached video whose captions were chosen by older rules the right ones.

    A channel scan sees only the newest videos, so this goes through the cache. The creator track
    stays there as a secondary one. A video without usable captions is left out of the index and
    is not asked about again.
    """
    channels = {channel.id: channel for channel in catalogue.channels}
    waiting = False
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
            if waiting and runner is _run_ytdlp:
                time.sleep(SWITCH_DELAY)
            waiting = True
            _download_one(
                {"id": metadata["video_id"], "url": metadata["url"], "title": metadata["title"]},
                channel,
                catalogue,
                raw_root,
                runner,
                data_dir=data_dir,
            )
            report["captions_switched"] += manifest["source_selection"] == "authored_source"
        except NoUsableCaptions as refusal:
            report["captions_refused"][refusal.reason] += 1
        except Exception as error:
            report["failures"].append(
                {"video_id": manifest.get("video_id"), "stage": "captions", "error": str(error)}
            )
            if "429" in str(error):
                return  # YouTube asks to slow down. The next update goes on from here.


def acquire(
    *,
    config_path: Path,
    data_dir: Path,
    limit: int = 10,
    scan_limit: int = 25,
    runner: Runner = _run_ytdlp,
    with_audio: bool = False,
    media_runner: Runner | None = None,
    ffprobe: str = "ffprobe",
    #: Injected in tests so the audio path does not depend on a real ffprobe being installed.
    #: `runner` and `media_runner` exist for the same reason; this was the missing third, which is
    #: why one test had to reach the real binary and failed wherever ffmpeg is absent.
    probe_runner: Any = None,
    audio_policy: AudioFormatPolicy | None = None,
) -> dict[str, Any]:
    if limit < 1:
        raise ValueError("limit must be at least 1")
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
        "scan_limit_per_channel": scan_limit,
        "channels": [channel.id for channel in channels],
        "videos": [],
        "failures": [],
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
    tool_version = yt_dlp_version() if with_audio else None
    if with_audio:
        report["audio_tool_versions"] = {"yt_dlp": tool_version}
    queues: list[list[dict[str, Any]]] = []
    for channel in channels:
        try:
            queues.append(discover_channel(channel, scan_limit, runner))
        except Exception as error:
            queues.append([])
            report["failures"].append(
                {"channel": channel.id, "stage": "discovery", "error": str(error)}
            )

    positions = [0] * len(channels)
    raw_root = data_dir / "raw" / "corpora" / catalogue.language
    _switch_captions(catalogue, raw_root, runner, data_dir=data_dir, report=report)
    while len(report["videos"]) < limit:
        attempted = False
        for channel_index, channel in enumerate(channels):
            if len(report["videos"]) >= limit:
                break
            position = positions[channel_index]
            if position >= len(queues[channel_index]):
                continue
            attempted = True
            candidate = queues[channel_index][position]
            positions[channel_index] += 1
            if candidate.get("live_status") in {"is_live", "is_upcoming"}:
                report["failures"].append(
                    {"video_id": candidate["id"], "channel": channel.id, "error": "live video"}
                )
                continue
            if candidate.get("duration") is not None and float(candidate["duration"]) < 60:
                report["failures"].append(
                    {"video_id": candidate["id"], "channel": channel.id, "error": "short video"}
                )
                continue
            try:
                result = _download_one(
                    candidate,
                    channel,
                    catalogue,
                    raw_root,
                    runner,
                    data_dir=data_dir,
                    with_audio=with_audio,
                    media_runner=media_runner,
                    ffprobe=ffprobe,
                    probe_runner=probe_runner,
                    audio_policy=audio_policy,
                    tool_version=tool_version,
                )
                metadata = result["metadata"]
                manifest = result.get("manifest") or {}
                secondary_tracks = [
                    track for track in manifest.get("tracks", []) if not track.get("is_source")
                ]
                report["authored_secondary_downloaded"] += sum(
                    track.get("status") == "downloaded" for track in secondary_tracks
                )
                report["authored_secondary_cached"] += sum(
                    track.get("status") == "cached" for track in secondary_tracks
                )
                report["authored_secondary_failed"] += sum(
                    track.get("status") == "failed" for track in secondary_tracks
                )
                audio = result.get("audio") or _no_audio()
                if audio["status"] == "downloaded":
                    report["audio_downloaded"] += 1
                elif audio["status"] == "cached":
                    report["audio_cached"] += 1
                elif audio["status"] == "failed":
                    report["audio_failed"] += 1
                    report["audio_failures"].append(
                        {
                            "video_key": metadata["video_key"],
                            "video_id": result["video_id"],
                            "channel": channel.id,
                            "error": audio["error"],
                            "error_code": audio["error_code"],
                        }
                    )
                report["videos"].append(
                    {
                        "video_key": metadata["video_key"],
                        "video_id": result["video_id"],
                        "track_id": metadata["track_id"],
                        "channel": channel.id,
                        "status": result["status"],
                        "source_language": metadata["source_language"],
                        "caption_kind": metadata["caption_kind"],
                        "caption_language": metadata["caption_language"],
                        "title": metadata["title"],
                        "source_selection": (
                            "authored_source"
                            if metadata["caption_kind"] == "manual"
                            else "automatic_source"
                        ),
                        "authored_secondary_tracks": len(secondary_tracks),
                        "authored_secondary_failures": result.get("secondary_failures", []),
                        "audio": audio,
                    }
                )
            except Exception as error:
                if isinstance(error, NoUsableCaptions):
                    key = video_key("youtube", catalogue.language, candidate["id"])
                    if _read_manifest(raw_root / key).get("refused_captions"):
                        continue  # Counted among the cached videos already.
                    report["captions_refused"][error.reason] += 1
                report["failures"].append(
                    {"video_id": candidate["id"], "channel": channel.id, "error": str(error)}
                )
        if not attempted:
            break

    report["completed_at"] = datetime.now(UTC).isoformat()
    report["successful"] = len(report["videos"])
    report["complete"] = len(report["videos"]) == limit
    report["audio_complete"] = not with_audio or all(
        item["audio"]["status"] in {"downloaded", "cached"} for item in report["videos"]
    )
    _write_json(data_dir / "reports" / f"acquisition-{catalogue.language}.json", report)
    return report
