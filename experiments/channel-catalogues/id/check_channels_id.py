#!/usr/bin/env python3
"""Run `scripts/check_channels.py` for Indonesian with a work-around for listing durations.

The checker asks YouTube for the channel listing in the target language
(`--extractor-args=youtube:lang=id`) so that titles come back in Indonesian. With the Indonesian
locale YouTube writes video lengths with dots (`53.48` for 53 min 48 s, `1.02.03` for an hour), and
yt-dlp 2026.8.19 reads `53.48` as 53.48 seconds and gives up on `1.02.03`. Every channel then looks
Shorts-only and no video is probed.

This wrapper makes each listing call twice: once as the checker asks (titles in Indonesian) and
once without the language argument (lengths in the default locale), and copies the durations and
live status from the second listing onto the first by video ID. Everything else is the unchanged
checker. Usage is the same as the checker's:

    uv run python experiments/channel-catalogues/id/check_channels_id.py \
      data/channel-checks/id/candidates.txt --language id --output data/channel-checks/id
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import check_channels  # noqa: E402

_original_json_output = check_channels._json_output


def _json_output_with_durations(arguments, runner) -> dict[str, Any]:
    result = _original_json_output(arguments, runner)
    lang_args = [a for a in arguments if a.startswith("--extractor-args=youtube:lang=")]
    if "--flat-playlist" not in arguments or not lang_args:
        return result
    plain = _original_json_output([a for a in arguments if a not in lang_args], runner)
    by_id = {e.get("id"): e for e in plain.get("entries") or [] if isinstance(e, dict)}
    for entry in result.get("entries") or []:
        if isinstance(entry, dict) and entry.get("id") in by_id:
            source = by_id[entry["id"]]
            entry["duration"] = source.get("duration")
            entry["live_status"] = source.get("live_status")
    return result


check_channels._json_output = _json_output_with_durations

if __name__ == "__main__":
    raise SystemExit(check_channels.main())
