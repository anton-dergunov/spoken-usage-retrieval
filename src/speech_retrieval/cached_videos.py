"""What the caption cache holds: which videos clips may come from, and which not to ask for again.

An update counts usable videos towards its target and an index build leaves the others out. Both ask
`exclusion`, so they cannot disagree.
"""

from __future__ import annotations

import json
import shutil
import uuid
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .blocking import is_blocked_channel
from .captions import captions_are_used
from .catalogue import Catalogue, Channel

Exclusion = Literal["blocked", "captions", "unavailable", "disabled"]
#: Why a video is skipped or unavailable when its uploader forbids embedded playback.
NOT_EMBEDDABLE = "not_embeddable"


def exclusion(
    manifest: dict[str, Any], metadata: dict[str, Any], channel: Channel | None
) -> Exclusion | None:
    """Why no clips come from this cached video, or None when it is usable.

    `channel` is its entry in the catalogue. A channel no longer listed (None) keeps its videos.
    """
    if is_blocked_channel(metadata.get("channel_id")):
        return "blocked"
    if manifest.get("refused_captions") or not captions_are_used(
        metadata["caption_kind"], metadata["source_language"]
    ):
        return "captions"
    checked = (manifest.get("availability") or {}).get("status")
    if checked == "unavailable" or (
        checked != "available" and metadata.get("playable_in_embed") is False
    ):
        return "unavailable"
    if channel is not None and not channel.enabled:
        return "disabled"
    return None


def read_json(path: Path) -> dict[str, Any]:
    """An object from a file, or an empty one when it is missing or damaged."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


@dataclass(frozen=True)
class CachedVideo:
    directory: Path
    #: Empty for a video whose download was interrupted, or that a very old version cached.
    manifest: dict[str, Any]
    metadata: dict[str, Any]
    exclusion: Exclusion | None

    @property
    def video_id(self) -> str:
        return str(self.metadata["video_id"])

    @property
    def channel(self) -> str:
        return str(self.metadata["channel_config_id"])

    @property
    def checked_at(self) -> str:
        """When YouTube was last asked about this video."""
        checked = (self.manifest.get("availability") or {}).get("checked_at")
        if checked is None:
            checked = self.manifest.get("enumerated_at") or self.metadata.get("acquired_at")
        return str(checked or "")

    @property
    def forbids_embedding(self) -> bool:
        """The uploader does not allow embedded playback. This is taken as final."""
        availability = self.manifest.get("availability") or {}
        if availability.get("status"):
            return bool(
                availability["status"] == "unavailable"
                and availability.get("reason") == NOT_EMBEDDABLE
            )
        return self.metadata.get("playable_in_embed") is False


def cached_videos(data_dir: Path, catalogue: Catalogue) -> Iterator[CachedVideo]:
    """Every readable cached video of the catalogue's language."""
    channels = {channel.id: channel for channel in catalogue.channels}
    root = Path(data_dir) / "raw" / "corpora" / catalogue.language
    for directory in sorted(path for path in root.glob("*") if path.is_dir()):
        manifest = read_json(directory / "manifest.json")
        if manifest:
            paths = [directory / str(manifest.get("canonical_source_track_id")) / "metadata.json"]
        else:
            paths = sorted(directory.glob("*/metadata.json"))
        for path in paths:
            metadata = read_json(path)
            try:
                reason = exclusion(manifest, metadata, channels.get(metadata["channel_config_id"]))
                video = CachedVideo(directory, manifest, metadata, reason)
                _ = video.video_id
            except KeyError:
                continue
            yield video
            break


def delete_channel_videos(data_dir: Path, catalogue: Catalogue, channel_id: str) -> int:
    """Delete everything downloaded from a channel, and say how many videos that was.

    A video's folder is renamed out of the cache before it is deleted. An interruption then leaves
    whole videos or none in the cache, and never half of one, which would stop every index build.
    What an interruption did leave behind goes with the next removal.
    """
    data_dir = Path(data_dir)
    removed = data_dir / "raw" / "removed"
    audio_clips = data_dir / "derived" / "audio" / "clips" / catalogue.language
    count = 0
    for video in list(cached_videos(data_dir, catalogue)):
        if video.channel != channel_id:
            continue
        if (audio_clips / video.directory.name).is_dir():
            shutil.rmtree(audio_clips / video.directory.name)
        removed.mkdir(parents=True, exist_ok=True)
        video.directory.rename(removed / f"{video.directory.name}-{uuid.uuid4().hex}")
        count += 1
    if removed.is_dir():
        shutil.rmtree(removed)
    SkippedVideos(data_dir, catalogue.language).forget_channel(channel_id)
    return count


def usable_by_channel(data_dir: Path, catalogue: Catalogue) -> Counter[str]:
    """How many usable videos each channel has."""
    return Counter(
        video.channel for video in cached_videos(data_dir, catalogue) if video.exclusion is None
    )


class SkippedVideos:
    """Videos that gave nothing usable, so that they are not asked about every night.

    Kept in `raw/skipped/`, beside the captions, because asking again costs requests.
    """

    def __init__(self, data_dir: Path, language: str) -> None:
        self.path = Path(data_dir) / "raw" / "skipped" / f"{language}.json"
        videos = read_json(self.path).get("videos")
        self.videos: dict[str, dict[str, Any]] = videos if isinstance(videos, dict) else {}

    def __contains__(self, video_id: str) -> bool:
        return video_id in self.videos

    def of_channel(self, channel: str, reason: str | None = None) -> int:
        return sum(
            item.get("channel") == channel and reason in (None, item.get("reason"))
            for item in self.videos.values()
        )

    def add(self, video_id: str, *, channel: str, reason: str) -> None:
        self.videos[video_id] = {
            "channel": channel,
            "reason": reason,
            "skipped_at": datetime.now(UTC).isoformat(),
        }
        self._write()

    def forget_channel(self, channel: str) -> None:
        kept = {key: item for key, item in self.videos.items() if item.get("channel") != channel}
        if len(kept) != len(self.videos):
            self.videos = kept
            self._write()

    def _write(self) -> None:
        write_json(self.path, {"schema_version": 1, "videos": self.videos})
