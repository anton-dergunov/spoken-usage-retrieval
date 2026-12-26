"""Ask YouTube's oEmbed service whether the videos of catalogue channels may be embedded.

It answers 200 for a video that may be embedded and 401 for one that may not. It does not notice an
age restriction, and does not know about pages opened by IP address.

    uv run python experiments/embedded-playback/check_catalogue.py --videos 1 --output first.json
    uv run python experiments/embedded-playback/check_catalogue.py --videos 10 --output more.json \
        tr/az-once-konustum fr/france-culture

The videos are spread over the newest 60 of each channel. It stops at the first HTTP 429.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote

from speech_retrieval.acquisition import _json_output, _run_ytdlp
from speech_retrieval.catalogue import load_catalogue

CATALOGUES = Path(__file__).parents[2] / "config" / "channels"


class Refused(RuntimeError):
    pass


def oembed(video_id: str) -> int:
    video = quote(f"https://www.youtube.com/watch?v={video_id}", safe="")
    try:
        with urllib.request.urlopen(
            f"https://www.youtube.com/oembed?url={video}&format=json", timeout=20
        ) as response:
            return int(response.status)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise Refused from error
        return error.code


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("channels", nargs="*", help="<language>/<channel id>; all when not given")
    parser.add_argument("--videos", type=int, default=1, help="videos asked about per channel")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    refused = False

    def check(item: tuple[str, Any]) -> dict[str, Any]:
        nonlocal refused
        language, channel = item
        row = {"language": language, "channel": channel.id, "enabled": channel.enabled}
        if refused:
            return row | {"error": "not asked after YouTube refused"}
        try:
            listing = _json_output(
                ["--flat-playlist", "--playlist-end", "60", channel.url], _run_ytdlp
            )
            videos = [entry["id"] for entry in listing.get("entries") or []]
            answers = {}
            for video in videos[:: max(1, len(videos) // args.videos)][: args.videos]:
                answers[video] = oembed(video)
                time.sleep(0.3)
            return row | {"oembed": answers}
        except Refused:
            refused = True
            return row | {"error": "HTTP 429"}
        except Exception as error:
            return row | {"error": str(error)[-200:]}

    wanted = [
        (catalogue.language, channel)
        for catalogue in map(load_catalogue, sorted(CATALOGUES.glob("*.json")))
        for channel in catalogue.channels
        if not args.channels or f"{catalogue.language}/{channel.id}" in args.channels
    ]
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(check, wanted))
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(Counter(str(code) for row in rows for code in row.get("oembed", {}).values()))
    for row in rows:
        if "error" in row or set(row["oembed"].values()) != {200}:
            print(row)


if __name__ == "__main__":
    main()
