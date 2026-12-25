#!/usr/bin/env python3
"""Run real updates on two languages and record what each one added, passed over and asked for.

    uv run python experiments/corpus-growth/run_updates.py --updates 2 --limit 20 --languages de zh

It downloads captions into `data/` like `speech-retrieval update --once`, but only for the chosen
languages, and it does not build the index. Results are appended to `results.jsonl` beside this file.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from speech_retrieval import Settings
from speech_retrieval import acquisition as acquisition_module
from speech_retrieval import service as service_module
from speech_retrieval.audio_acquisition import yt_dlp_version
from speech_retrieval.service import Indexer

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def kind_of_request(arguments: Sequence[str]) -> str:
    if "--flat-playlist" in arguments:
        return "listing"
    return "video" if "--dump-single-json" in arguments else "captions"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", nargs="+", default=["de", "zh"])
    parser.add_argument("--updates", type=int, default=2)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()

    calls: Counter[str] = Counter()
    real_runner = acquisition_module._run_ytdlp

    def counted(arguments: Sequence[str]) -> str:
        calls[kind_of_request(arguments)] += 1
        return real_runner(arguments)

    # Replaced under its own name, so that the pauses between videos stay.
    acquisition_module._run_ytdlp = counted
    acquire = acquisition_module.acquire
    service_module.acquire = lambda **options: acquire(**{"runner": counted, **options})
    service_module.build_index = lambda **_: {"skipped": "not built by this experiment"}

    with tempfile.TemporaryDirectory() as directory:
        for language in args.languages:
            shutil.copy(ROOT / "config" / "channels" / f"{language}.json", directory)
        settings = Settings(
            data_dir=args.data_dir, catalogue_dir=Path(directory), acquisition_limit=args.limit
        )
        for number in range(1, args.updates + 1):
            calls.clear()
            started = time.monotonic()
            summary = Indexer(settings).update_once()
            row: dict[str, Any] = {
                "update": number,
                "started_at": summary.started_at,
                "recorded_at": datetime.now(UTC).isoformat(),
                "yt_dlp": yt_dlp_version(),
                "limit": args.limit,
                "seconds": round(time.monotonic() - started),
                "yt_dlp_calls": dict(calls),
                "successful": summary.successful,
                "languages": [],
            }
            for item in summary.languages:
                report = json.loads(
                    (
                        args.data_dir / "reports" / f"acquisition-{item.source_language}.json"
                    ).read_text(encoding="utf-8")
                )
                row["languages"].append(
                    {
                        **{
                            name: value
                            for name, value in item.model_dump(mode="json").items()
                            if not name.startswith("audio")
                        },
                        "added_by_channel": dict(
                            Counter(
                                video["channel"]
                                for video in report["videos"]
                                if video["status"] == "downloaded"
                            )
                        ),
                        "errors": [failure["error"] for failure in report["failures"]],
                    }
                )
            with (HERE / "results.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(json.dumps(row, ensure_ascii=False, indent=1), flush=True)
            if not summary.successful:
                return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
