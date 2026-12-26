#!/usr/bin/env python3
"""How many videos of a channel have captions this package can use, also further back?

    uv run python experiments/corpus-growth/channel_captions.py zh --videos 8 --depth 500 @chefwang

It samples videos evenly over the newest long uploads and applies the package's caption rule.
Nothing is downloaded. It stops asking when YouTube refuses. One JSON line per channel is printed.
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from speech_retrieval.acquisition import (
    AcquisitionError,
    NoUsableCaptions,
    _run_ytdlp,
    select_caption_track,
)
from speech_retrieval.blocking import is_blocked_channel
from speech_retrieval.provider_answers import is_refusal

MIN_SECONDS = 120


def look(handle: str, language: str, videos: int, depth: int) -> dict[str, Any]:
    url = f"https://www.youtube.com/{handle}/videos"
    listing = json.loads(
        _run_ytdlp(["--flat-playlist", "--playlist-end", str(depth), "--dump-single-json", url])
    )
    if is_blocked_channel(listing.get("channel_id")):
        return {"channel": handle, "error": "blocked"}
    entries = listing["entries"]
    long = [
        entry
        for entry in entries
        if (entry.get("duration") or 0) >= MIN_SECONDS
        and entry.get("availability") != "subscriber_only"
    ]
    count = min(videos, len(long))
    probes = []
    for entry in (long[int((i + 0.5) * len(long) / count)] for i in range(count)):
        time.sleep(1.5)
        probe = {"video_id": entry["id"]}
        try:
            info = json.loads(_run_ytdlp(["--no-playlist", "--dump-single-json", entry["url"]]))
            probe |= {"uploaded": info.get("upload_date"), "seconds": info.get("duration")}
            track = select_caption_track(info, language)
            probe["result"] = f"{track.kind}:{track.language}"
        except NoUsableCaptions as error:
            probe["result"] = error.reason
        except AcquisitionError as error:
            if is_refusal(str(error)):
                raise
            probe["result"] = "error"
        probes.append(probe)
    return {
        "channel": handle,
        "long_videos_listed": len(long),
        "videos_listed": len(entries),
        "probes": probes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language")
    parser.add_argument("channels", nargs="+", metavar="@handle")
    parser.add_argument("--videos", type=int, default=3)
    parser.add_argument("--depth", type=int, default=120)
    args = parser.parse_args()
    for handle in args.channels:
        try:
            row = look(handle, args.language, args.videos, args.depth)
        except AcquisitionError as error:
            if is_refusal(str(error)):
                print("YouTube refuses requests; stopped.")
                return 1
            row = {"channel": handle, "error": "not found"}
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
