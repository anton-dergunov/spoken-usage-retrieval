"""Compressed JSON, for what is stored with every passage and read only for the few on show."""

from __future__ import annotations

import json
import zlib
from typing import Any


def pack(value: Any) -> bytes:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return zlib.compress(text.encode("utf-8"))


def unpack(stored: bytes) -> Any:
    return json.loads(zlib.decompress(stored))
