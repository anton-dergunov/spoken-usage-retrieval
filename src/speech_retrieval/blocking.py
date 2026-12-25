"""Channels that must never appear, whatever a catalogue or a cache says.

The list travels inside the package, so no host setting can leave it out. It holds SHA-256 digests of
YouTube channel IDs: an ID survives a renamed channel or handle, and a digest does not repeat what
is blocked. Add one with:

    uv run python -c "import sys; from speech_retrieval.blocking import digest; print(digest(sys.argv[1]))" UC...
"""

from __future__ import annotations

import hashlib
import json
from functools import cache
from pathlib import Path

BLOCKED_CHANNELS_PATH = Path(__file__).with_name("blocked_channels.json")


def digest(youtube_channel_id: str) -> str:
    return hashlib.sha256(youtube_channel_id.encode("utf-8")).hexdigest()


@cache
def _blocked(path: Path) -> frozenset[str]:
    return frozenset(json.loads(path.read_text(encoding="utf-8"))["youtube_channel_id_sha256"])


def is_blocked_channel(youtube_channel_id: object) -> bool:
    return isinstance(youtube_channel_id, str) and digest(youtube_channel_id) in _blocked(
        BLOCKED_CHANNELS_PATH
    )
