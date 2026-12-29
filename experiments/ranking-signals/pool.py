"""Everything a search can choose from, taken from the real search, and orders made from it."""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CLIPS = ROOT / "evaluation/clips-v1"
sys.path.insert(0, str(CLIPS))

import run_clips as R  # noqa: E402

from speech_retrieval.search import Corpus  # noqa: E402
from speech_retrieval.settings import Settings  # noqa: E402

DATABASE = R.OUTPUT / "data/index/corpus.sqlite3"
TIERS = ((False, "exact"), (False, "lemma"), (True, "exact"))
Row = dict[str, Any]


class PoolCorpus(Corpus):
    """A corpus that keeps what the search had to choose from, before the limit."""

    seen: list[Row]

    def _diversify(self, candidates: Any, limit: int) -> Any:  # type: ignore[override]
        # Called once for every group of speakers and every tier, with all of its passages.
        self.seen += candidates
        return Corpus._diversify(candidates, limit)

    def pool(self, word: str, *, language: str, variety: str | None) -> list[Row]:
        self.seen = []
        self.search(word, source_language=language, variety=variety, limit=1)
        return [dict(row) for row in self.seen]


def open_pool() -> PoolCorpus:
    return PoolCorpus(Settings(data_dir=R.OUTPUT / "data"))


def fill(rows: Sequence[Row]) -> None:
    """Adds to every candidate what the index holds about its passage."""
    with closing(sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        found = {
            row["segment_id"]: dict(row)
            for row in connection.execute(
                """SELECT s.segment_id, s.text, s.start, s.end, s.token_count, s.boundary_reason,
                          s.has_sound_label, s.quality_score AS passage_score, v.channel
                   FROM segments s JOIN videos v USING (video_key)
                   WHERE s.segment_id IN (SELECT value FROM json_each(?))""",
                (json.dumps([row["segment_id"] for row in rows]),),
            )
        }
    for row in rows:
        row.update(found[row["segment_id"]])


def one_per_video(rows: Sequence[Row], limit: int, per_channel: int | None = None) -> list[Row]:
    """Today's rule: a second clip of a video only after one of every other. The limit on
    channels is soft in the same way: what it holds back fills the places left over."""
    chosen: list[Row] = []
    taken: set[str] = set()
    caps = (per_channel, None) if per_channel else (None,)
    for cap in caps:
        for each in range(1, limit + 1):
            videos = Counter(row["video_key"] for row in chosen)
            channels = Counter(row.get("channel") for row in chosen)
            for row in rows:
                if len(chosen) >= limit:
                    return chosen
                if row["segment_id"] in taken or videos[row["video_key"]] >= each:
                    continue
                if cap and channels[row.get("channel")] >= cap:
                    continue
                chosen.append(row)
                taken.add(row["segment_id"])
                videos[row["video_key"]] += 1
                channels[row.get("channel")] += 1
    return chosen


def ordered(
    pool: Sequence[Row],
    score: Callable[[Row], float],
    *,
    exact_first: bool = True,
    per_channel: int | None = None,
    limit: int = 20,
) -> list[Row]:
    """The first places, by the rules of `Corpus.search` with another score."""
    ranked = sorted(
        pool,
        key=lambda row: (-score(row), row["video_key"], row["clip_start"], row["char_start"]),
    )
    chosen: list[Row] = []
    for preferred in (True, False):
        group = [row for row in ranked if row["in_variety"] == preferred]
        tiers = (
            [[r for r in group if (r["splits_words"], r["match_type"]) == tier] for tier in TIERS]
            if exact_first
            else [
                [r for r in group if not r["splits_words"]],
                [r for r in group if r["splits_words"]],
            ]
        )
        for tier in tiers:
            chosen += one_per_video(tier, limit - len(chosen), per_channel)
    return chosen


def clip_id(word: str, row: Mapping[str, Any]) -> str:
    return str(R.digest(word, row["segment_id"])[:14])
