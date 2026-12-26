#!/usr/bin/env python3
"""What do the Chinese caption lines of these channels look like?

    uv run python experiments/corpus-growth/caption_lines.py --videos 5 channels.txt > learner-channels.jsonl

It samples videos evenly over all public long uploads, applies the package's caption rule, and measures
the lines of the chosen track. The captions are read in memory and not kept. It asks slowly, one video at a
time, and stops when YouTube refuses: a first version with three at a time was refused after about 30
caption files. One JSON line per channel is printed.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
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
MEMBERS = {"subscriber_only", "premium_only"}
PAUSE = 3.0


class Refused(Exception):
    """YouTube asks us to stop."""


def has_han(text: str) -> bool:
    return any("\u3400" <= char <= "\u9fff" for char in text)


def measure(payload: dict[str, Any], seconds: float) -> dict[str, Any]:
    lines = [
        (event["tStartMs"] / 1000, event.get("dDurationMs", 0) / 1000, text)
        for event in payload["events"]
        if event.get("segs")
        and (text := "".join(seg.get("utf8", "") for seg in event["segs"]).strip())
    ]
    letters = [char for _, _, text in lines for char in text if char.isalpha()]
    rows = [text.splitlines() for _, _, text in lines]
    doubled = sum(any(map(has_han, row)) and not all(map(has_han, row)) for row in rows)
    span = lines[-1][0] + lines[-1][1] - lines[0][0]
    return {
        "lines": len(lines),
        # Letters that are Chinese characters, and lines with a second row that has none (pinyin).
        "han_share": round(sum(map(has_han, letters)) / max(1, len(letters)), 2),
        "lines_with_latin_row": round(doubled / len(lines), 2),
        "line_seconds_median": round(statistics.median(line[1] for line in lines), 1),
        "han_per_line": round(sum(map(has_han, letters)) / len(lines), 1),
        "han_per_minute": round(60 * sum(map(has_han, letters)) / seconds),
        # Below 1 there are pauses between lines; above 1 lines overlap.
        "time_covered": round(sum(line[1] for line in lines) / span, 2),
        "punctuation_per_line": round(
            sum(char in "，。？！" for _, _, text in lines for char in text) / len(lines), 1
        ),
    }


def probe(entry: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {"video_id": entry["id"], "seconds": entry["duration"]}
    try:
        info = json.loads(_run_ytdlp(["--no-playlist", "--dump-single-json", entry["url"]]))
        row |= {"uploaded": info.get("upload_date"), "embeddable": info.get("playable_in_embed")}
        track = select_caption_track(info, "zh")
        row["result"] = f"{track.kind}:{track.language}"
        source = "subtitles" if track.kind == "manual" else "automatic_captions"
        url = next(item["url"] for item in info[source][track.language] if item["ext"] == "json3")
        with urllib.request.urlopen(url, timeout=20) as answer:
            row |= measure(json.loads(answer.read()), entry["duration"])
    except NoUsableCaptions as error:
        row["result"] = error.reason
    except AcquisitionError as error:
        if is_refusal(str(error)):
            raise Refused from error
        row["result"] = "error"
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise Refused from error
        row["result"] += f", download failed with {error.code}"
    return row


def look(url: str, videos: int) -> dict[str, Any]:
    handle = url.split("youtube.com/")[1].split("/")[0]
    listing = json.loads(_run_ytdlp(["--flat-playlist", "--dump-single-json", url]))
    if is_blocked_channel(listing.get("channel_id")):
        return {"channel": handle, "error": "blocked"}
    print(f"{handle}: {listing.get('description')!r}", file=sys.stderr)
    long = [entry for entry in listing["entries"] if (entry.get("duration") or 0) >= MIN_SECONDS]
    public = [entry for entry in long if entry.get("availability") not in MEMBERS]
    probes = []
    for index in range(min(videos, len(public))):
        time.sleep(PAUSE)
        probes.append(probe(public[int((index + 0.5) * len(public) / min(videos, len(public)))]))
    return {
        "channel": handle,
        "long_videos": len(long),
        "public": len(public),
        "public_hours": round(sum(entry["duration"] for entry in public) / 3600, 1),
        "probes": probes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channels", type=Path, help="a file with one .../videos address per line")
    parser.add_argument("--videos", type=int, default=5)
    args = parser.parse_args()
    urls = [line.strip() for line in args.channels.read_text().splitlines() if line.strip()]
    for url in urls:
        try:
            print(json.dumps(look(url, args.videos), ensure_ascii=False), flush=True)
        except Refused:
            print(f"YouTube refuses requests; stopped at {url}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
