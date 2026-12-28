"""Building the search index from the caption cache, in full or only where something changed.

Both ways run the same code. A full build starts from an empty database. An incremental one starts
from a copy of the current index, removes the videos that changed or left, and adds the new ones.
Either way the finished file replaces the old one in a single step, so search never sees half of it
and a failed build changes nothing.

An index can be continued only by the code that built it, so it records a hash of that code.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ._version import __version__
from .analysis import Analysis, AnalyzedToken, TextAnalyzer, get_analyzer
from .cached_videos import exclusion
from .captions import segments_from_files
from .catalogue import Channel, load_catalogue_directory
from .identity import (
    CACHE_SCHEMA_VERSION,
    DATABASE_SCHEMA_VERSION,
    REPORT_SCHEMA_VERSION,
)
from .packing import pack, unpack
from .sentence_cuts import Cutter
from .sentence_model import SentenceScores
from .text import has_unspaced_script, label_spans, tokens_with_spans, without_gaps

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE videos (
    video_key TEXT PRIMARY KEY,
    source_language TEXT NOT NULL,
    provider TEXT NOT NULL,
    video_id TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    channel_id TEXT,
    channel TEXT NOT NULL,
    channel_config_id TEXT NOT NULL,
    duration REAL,
    -- The uploader's embedding setting, as yt-dlp reported it at harvest. NULL means unknown:
    -- either yt-dlp did not say or this row was harvested before the field existed. Unknown counts
    -- as playable, so shipping this does not empty a corpus gathered before it.
    playable_in_embed INTEGER,
    upload_date TEXT,
    thumbnail TEXT,
    varieties_json TEXT NOT NULL,
    regions_json TEXT NOT NULL,
    speech_style_json TEXT NOT NULL,
    UNIQUE(source_language, provider, video_id)
);
CREATE INDEX videos_language ON videos(source_language, channel_config_id, video_key);
CREATE TABLE transcripts (
    track_id TEXT PRIMARY KEY,
    source_language TEXT NOT NULL,
    video_key TEXT NOT NULL REFERENCES videos(video_key),
    caption_kind TEXT NOT NULL,
    caption_language TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    cache_schema_version INTEGER NOT NULL,
    catalogue_schema_version INTEGER NOT NULL
);
CREATE INDEX transcripts_language ON transcripts(source_language, video_key, track_id);
CREATE TABLE segments (
    segment_id TEXT PRIMARY KEY,
    source_language TEXT NOT NULL,
    track_id TEXT NOT NULL REFERENCES transcripts(track_id),
    video_key TEXT NOT NULL REFERENCES videos(video_key),
    text TEXT NOT NULL,
    start REAL NOT NULL,
    end REAL NOT NULL,
    clip_start REAL NOT NULL,
    clip_end REAL NOT NULL,
    boundary_reason TEXT NOT NULL,
    boundary_confidence REAL NOT NULL,
    quality_score REAL NOT NULL,
    token_count INTEGER NOT NULL,
    -- The text names a sound or marks music. For ranking; not part of the API.
    has_sound_label INTEGER NOT NULL,
    -- Compressed JSON (packing.py). Uncompressed, these two were a third of the index.
    segments_packed BLOB NOT NULL,
    analysis_packed BLOB NOT NULL,
    analyzed_token_count INTEGER NOT NULL
);
CREATE INDEX segments_language ON segments(source_language, video_key, segment_id);
CREATE TABLE token_streams (
    -- A number, because every word of the stream repeats it twice.
    stream_id INTEGER PRIMARY KEY,
    segment_id TEXT NOT NULL REFERENCES segments(segment_id),
    name TEXT NOT NULL CHECK(name IN ('unicode', 'analyzed-surface', 'lemma')),
    token_count INTEGER NOT NULL
);
CREATE INDEX token_streams_segment ON token_streams(segment_id, name);
CREATE TABLE stream_tokens (
    stream_id INTEGER NOT NULL REFERENCES token_streams(stream_id),
    source_language TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('exact', 'lemma')),
    position INTEGER NOT NULL,
    normalized TEXT NOT NULL,
    char_start INTEGER NOT NULL,
    char_end INTEGER NOT NULL,
    PRIMARY KEY(stream_id, position)
) WITHOUT ROWID;
CREATE INDEX stream_token_seed
    ON stream_tokens(source_language, kind, normalized, stream_id, position);
CREATE TABLE analyzers (
    source_language TEXT PRIMARY KEY,
    provenance_json TEXT NOT NULL,
    morphology_available INTEGER NOT NULL,
    unavailable_reason TEXT
);
CREATE TABLE form_lexicon (
    source_language TEXT NOT NULL,
    normalized TEXT NOT NULL,
    lemma TEXT NOT NULL,
    upos TEXT,
    frequency INTEGER NOT NULL
);
CREATE INDEX forms_lemma ON form_lexicon(source_language, lemma);
CREATE UNIQUE INDEX forms_unique
    ON form_lexicon(source_language, normalized, lemma, COALESCE(upos, ''));
CREATE TABLE ngram_stats (
    source_language TEXT NOT NULL,
    normalized TEXT NOT NULL,
    n INTEGER NOT NULL,
    surface TEXT NOT NULL,
    total_count INTEGER NOT NULL,
    video_count INTEGER NOT NULL,
    PRIMARY KEY(source_language, normalized, n)
);
CREATE INDEX ngram_stats_popular
    ON ngram_stats(source_language, n, video_count DESC, total_count DESC);
CREATE TABLE language_stats (
    source_language TEXT PRIMARY KEY,
    occurrence_count INTEGER NOT NULL
);
-- What each video adds to the counts of the index. Only builds read it.
CREATE TABLE video_totals (
    video_key TEXT PRIMARY KEY REFERENCES videos(video_key),
    segment_count INTEGER NOT NULL,
    occurrence_count INTEGER NOT NULL,
    boundaries_json TEXT NOT NULL,
    -- Its caption tracks by what decided where they are cut (`Cutter.cut_by`).
    cut_by_json TEXT NOT NULL
);
"""

# The modules that decide what the index holds for given captions.
INDEXING_MODULES = (
    "analysis",
    "captions",
    "identity",
    "indexing",
    "models",
    "packing",
    "sentence_cuts",
    "sentence_model",
    "text",
)


def indexing_code() -> str:
    """A hash of the code that turns captions into index rows.

    A version number would have to be raised by hand, and forgetting it would mix passages cut by
    old and new rules in one index. A changed comment costs one full build, which is harmless.
    """
    digest = hashlib.sha256()
    for name in INDEXING_MODULES:
        digest.update(Path(__file__).with_name(f"{name}.py").read_bytes())
    return digest.hexdigest()[:20]


def _metadata_rows(
    raw_root: Path, channels: dict[tuple[str, str], Channel]
) -> list[tuple[Path, Path, dict[str, Any], str | None]]:
    """Every cached transcript, with the reason to leave it out, if there is one."""
    rows: list[tuple[Path, Path, dict[str, Any], str | None]] = []
    if not raw_root.exists():
        return rows
    metadata_paths: list[tuple[Path, dict[str, Any]]] = []
    for video_dir in sorted(path for path in raw_root.glob("*/*") if path.is_dir()):
        manifest_path = video_dir / "manifest.json"
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                canonical = manifest["canonical_source_track_id"]
            except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
                raise ValueError(f"invalid caption manifest: {manifest_path}") from error
            metadata_paths.append((video_dir / str(canonical) / "metadata.json", manifest))
        else:
            metadata_paths.extend((path, {}) for path in sorted(video_dir.glob("*/metadata.json")))
    for metadata_path, manifest in metadata_paths:
        captions_path = metadata_path.with_name("subtitles.raw.json3")
        if not captions_path.exists():
            raise ValueError(f"cached transcript has no captions: {metadata_path.parent}")
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"invalid cached transcript metadata: {metadata_path}") from error
        expected_language = metadata_path.parents[2].name
        expected_video_key = metadata_path.parents[1].name
        expected_track_id = metadata_path.parent.name
        checks = {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "source_language": expected_language,
            "video_key": expected_video_key,
            "track_id": expected_track_id,
        }
        for name, expected in checks.items():
            if metadata.get(name) != expected:
                raise ValueError(
                    f"{metadata_path}: {name} must be {expected!r}, got {metadata.get(name)!r}"
                )
        channel = channels.get((metadata["source_language"], metadata["channel_config_id"]))
        reason = exclusion(manifest, metadata, channel)
        if (manifest.get("availability") or {}).get("status") == "available":
            metadata["playable_in_embed"] = True  # asked again since the download
        rows.append((metadata_path, captions_path, metadata, reason))
    return rows


def _embeddable(reported: Any) -> int | None:
    """yt-dlp's `playable_in_embed`, as a column. `None` stays `None` — unknown is not false."""
    return None if reported is None else int(bool(reported))


def _video_row(metadata: dict[str, Any], channel: Channel | None) -> tuple[Any, ...]:
    # The catalogue wins over what was cached at download, so correcting a label takes effect at
    # the next build. A channel no catalogue lists any more keeps its cached labels.
    if channel is None:
        varieties = metadata.get("varieties", [])
        regions = metadata.get("regions", [])
        speech_style = metadata.get("speech_style", [])
    else:
        varieties = list(channel.varieties or ())
        regions = list(channel.regions or ())
        speech_style = list(channel.speech_style or ())
    return (
        metadata["video_key"],
        metadata["source_language"],
        metadata["provider"],
        metadata["video_id"],
        metadata["url"],
        metadata["title"],
        metadata.get("channel_id"),
        metadata.get("channel") or metadata["channel_config_id"],
        metadata["channel_config_id"],
        metadata.get("duration"),
        _embeddable(metadata.get("playable_in_embed")),
        metadata.get("upload_date"),
        metadata.get("thumbnail"),
        json.dumps(varieties, ensure_ascii=False),
        json.dumps(regions, ensure_ascii=False),
        json.dumps(speech_style, ensure_ascii=False),
    )


def _track_row(metadata: dict[str, Any]) -> tuple[Any, ...]:
    return (
        metadata["track_id"],
        metadata["source_language"],
        metadata["video_key"],
        metadata["caption_kind"],
        metadata["caption_language"],
        metadata["content_sha256"],
        metadata["cache_schema_version"],
        metadata["catalogue_schema_version"],
    )


@dataclass
class _Video:
    """A video as the index holds it, or should hold it: its row and those of its tracks."""

    row: tuple[Any, ...]
    tracks: list[tuple[Any, ...]] = field(default_factory=list)
    files: list[tuple[Path, Path]] = field(default_factory=list)

    @property
    def language(self) -> str:
        return self.row[1]

    def same_passages(self, other: _Video) -> bool:
        """Whether both give the same passages. A clip ends where its video does (column 9)."""
        return self.row[9] == other.row[9] and sorted(self.tracks) == sorted(other.tracks)


@dataclass
class _Index:
    """What the current index holds."""

    built_at: str
    videos: dict[str, _Video]
    analyzer_ids: dict[str, str]


@dataclass
class _Changes:
    add: list[str]
    replace: list[str]
    relabel: list[str]
    remove: list[str]

    def __bool__(self) -> bool:
        return bool(self.add or self.replace or self.relabel or self.remove)


def _read_index(database: Path, expected: dict[str, str]) -> tuple[_Index | None, str | None]:
    """The current index if this build can continue it, or why it cannot."""
    if not database.exists():
        return None, "there was no index"
    try:
        with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as connection:
            meta = dict(connection.execute("SELECT key, value FROM meta"))
            for key, value in expected.items():
                if meta.get(key) != value:
                    return None, f"{key} changed"
            videos = {row[0]: _Video(row) for row in connection.execute("SELECT * FROM videos")}
            for row in connection.execute("SELECT * FROM transcripts"):
                videos[row[2]].tracks.append(row)
            analyzer_ids = {
                language: json.loads(provenance)["identity"]
                for language, provenance in connection.execute(
                    "SELECT source_language, provenance_json FROM analyzers"
                )
            }
            return _Index(meta["built_at"], videos, analyzer_ids), None
    except (sqlite3.Error, KeyError, ValueError):
        return None, "the index could not be read"


def _changes(
    wanted: dict[str, _Video], index: _Index | None, analyzer_ids: dict[str, str]
) -> _Changes:
    current = index.videos if index else {}
    changes = _Changes([], [], [], [key for key in current if key not in wanted])
    for key, video in wanted.items():
        indexed = current.get(key)
        if index is None or indexed is None:
            changes.add.append(key)
        elif (
            not video.same_passages(indexed)
            or index.analyzer_ids.get(video.language) != analyzer_ids[video.language]
        ):
            changes.replace.append(key)
        elif video.row != indexed.row:
            changes.relabel.append(key)
    return changes


def _said(text: str) -> Callable[[int, int], bool]:
    """Whether a span is spoken. What stands in square brackets is not, so it is never found."""
    labels = label_spans(text)
    return lambda start, end: not any(first < end and start < last for first, last in labels)


def _surfaces(tokens: Iterable[AnalyzedToken]) -> list[AnalyzedToken]:
    """Surface words by source-token boundaries, not synthetic MWT word strings."""
    surfaces: list[AnalyzedToken] = []
    for token in tokens:
        if not surfaces or (surfaces[-1].start, surfaces[-1].end) != (token.start, token.end):
            surfaces.append(token)
    return surfaces


def _observe_words(
    connection: sqlite3.Connection,
    video_key: str,
    language: str,
    text: str,
    tokens: tuple[AnalyzedToken, ...],
    max_ngram: int,
    change: int,
) -> None:
    """Note the words and short phrases of a passage that is added (1) or removed (-1).

    `_apply_observations` turns the notes into counts, all at once.
    """
    said = _said(text)
    connection.executemany(
        "INSERT INTO lexicon_observations VALUES (?, ?, ?, ?, ?)",
        [
            (language, token.normalized, token.lemma, token.upos, change)
            for token in tokens
            if token.lemma and said(token.start, token.end)
        ],
    )
    surfaces = _surfaces(tokens)
    phrases = []
    for start in range(len(surfaces)):
        for size in range(1, min(3, max_ngram, len(surfaces) - start) + 1):
            selected = surfaces[start : start + size]
            bounds = (selected[0].start, selected[-1].end)
            if not said(*bounds):
                break
            phrases.append(
                (
                    language,
                    " ".join(token.normalized for token in selected),
                    size,
                    without_gaps(text[bounds[0] : bounds[1]]),
                    video_key,
                    change,
                )
            )
    connection.executemany("INSERT INTO suggestion_observations VALUES (?, ?, ?, ?, ?, ?)", phrases)


def _apply_observations(connection: sqlite3.Connection) -> None:
    # After a removal a phrase may keep a spelling that only the removed video had. Finding the
    # next one would mean reading every passage with the phrase, for an accent in a suggestion.
    connection.execute(
        """
        INSERT INTO ngram_stats(
            source_language, normalized, n, surface, total_count, video_count
        )
        SELECT source_language, normalized, n, MIN(surface), SUM(change),
               COUNT(DISTINCT CASE WHEN change > 0 THEN video_key END)
               - COUNT(DISTINCT CASE WHEN change < 0 THEN video_key END)
        FROM suggestion_observations
        WHERE TRUE
        GROUP BY source_language, normalized, n
        ON CONFLICT DO UPDATE SET
            surface = MIN(surface, excluded.surface),
            total_count = total_count + excluded.total_count,
            video_count = video_count + excluded.video_count
        """
    )
    connection.execute(
        """
        INSERT INTO form_lexicon(source_language, normalized, lemma, upos, frequency)
        SELECT source_language, normalized, lemma, upos, SUM(change)
        FROM lexicon_observations
        WHERE TRUE
        GROUP BY source_language, normalized, lemma, upos
        ON CONFLICT DO UPDATE SET frequency = frequency + excluded.frequency
        """
    )
    connection.execute(
        """
        DELETE FROM ngram_stats
        WHERE total_count = 0 AND (source_language, normalized, n) IN (
            SELECT source_language, normalized, n FROM suggestion_observations WHERE change < 0
        )
        """
    )
    connection.execute("DELETE FROM form_lexicon WHERE frequency = 0")


def _insert_token_streams(
    connection: sqlite3.Connection,
    segment_id: str,
    language: str,
    text: str,
    analysis: Analysis,
    max_ngram: int,
) -> int:
    spans: set[tuple[int, int]] = set()
    # Words around a label keep their positions, so no phrase is found across one.
    said = _said(text)

    def insert_stream(
        name: str,
        kind: str,
        rows: list[tuple[int, str, int, int]],
        token_count: int,
        *,
        counted: bool = True,
    ) -> None:
        if not rows:
            return
        stream_id = connection.execute(
            "INSERT INTO token_streams(segment_id, name, token_count) VALUES (?, ?, ?)",
            (segment_id, name, token_count),
        ).lastrowid
        connection.executemany(
            "INSERT INTO stream_tokens VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (stream_id, language, kind, position, normalized, start, end)
                for position, normalized, start, end in rows
            ],
        )
        if not counted:
            return
        for first_index, first in enumerate(rows):
            for last_index in range(first_index, min(len(rows), first_index + max_ngram)):
                last = rows[last_index]
                if last[0] != first[0] + last_index - first_index:
                    break
                spans.add((first[2], last[3]))

    # Retain the entire original regex inventory, independently of toolkit tokenization. For a
    # script without spaces it is the characters, which find a word wherever an analyzer put its
    # boundaries; phrases are still counted in words.
    legacy = tokens_with_spans(text, language)
    unicode_rows = [
        (position, token.normalized, token.start, token.end)
        for position, token in enumerate(legacy)
        if said(token.start, token.end)
    ]
    insert_stream(
        "unicode", "exact", unicode_rows, len(legacy), counted=not has_unspaced_script(text)
    )

    surfaces = _surfaces(analysis.tokens)
    surface_rows = [
        (position, token.normalized, token.start, token.end)
        for position, token in enumerate(surfaces)
        if said(token.start, token.end)
    ]
    if surface_rows != unicode_rows:
        insert_stream("analyzed-surface", "exact", surface_rows, len(surfaces))
    else:
        for first_index, first in enumerate(surface_rows):
            for last_index in range(first_index, min(len(surface_rows), first_index + max_ngram)):
                last = surface_rows[last_index]
                if last[0] != first[0] + last_index - first_index:
                    break
                spans.add((first[2], last[3]))

    lemma_rows = [
        (position, str(token.lemma), token.start, token.end)
        for position, token in enumerate(analysis.tokens)
        if token.lemma and said(token.start, token.end)
    ]
    insert_stream("lemma", "lemma", lemma_rows, len(analysis.tokens))
    return len(spans)


def _check_captions(video: _Video) -> None:
    for (_, captions_path), track in zip(video.files, video.tracks, strict=True):
        if hashlib.sha256(captions_path.read_bytes()).hexdigest() != track[5]:
            raise ValueError(f"{captions_path}: content checksum does not match metadata")


def _insert_video(
    connection: sqlite3.Connection,
    video: _Video,
    analyzer: TextAnalyzer,
    sentences: SentenceScores,
    max_ngram: int,
) -> None:
    language, video_key = video.language, video.row[0]
    connection.execute(
        "INSERT INTO videos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", video.row
    )
    boundaries: Counter[str] = Counter()
    cut_by: Counter[str] = Counter()
    occurrences = 0
    for track, files in zip(video.tracks, video.files, strict=True):
        connection.execute("INSERT INTO transcripts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", track)
        cutter = Cutter(sentences.scorer(track[0]))
        segments = segments_from_files(*files, cutter)
        if cutter.cut_by:
            cut_by[cutter.cut_by] += 1
        for segment in segments:
            analysis = analyzer.analyze(segment.text).validate(segment.text)
            connection.execute(
                """
                INSERT INTO segments(
                    segment_id, source_language, track_id, video_key, text, start, end,
                    clip_start, clip_end, boundary_reason, boundary_confidence, quality_score,
                    token_count, has_sound_label, segments_packed, analysis_packed,
                    analyzed_token_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    segment.id,
                    segment.source_language,
                    segment.track_id,
                    segment.video_key,
                    segment.text,
                    segment.start,
                    segment.end,
                    segment.clip_start,
                    segment.clip_end,
                    segment.boundary_reason,
                    segment.boundary_confidence,
                    segment.quality_score,
                    segment.token_count,
                    segment.has_sound_label,
                    pack([asdict(item) for item in segment.segments]),
                    pack(analysis.as_dict()),
                    len(analysis.tokens),
                ),
            )
            boundaries[segment.boundary_reason] += 1
            occurrences += _insert_token_streams(
                connection, segment.id, language, segment.text, analysis, max_ngram
            )
            _observe_words(
                connection, video_key, language, segment.text, analysis.tokens, max_ngram, 1
            )
    connection.execute(
        "INSERT INTO video_totals VALUES (?, ?, ?, ?, ?)",
        (
            video_key,
            boundaries.total(),
            occurrences,
            json.dumps(boundaries, sort_keys=True),
            json.dumps(cut_by, sort_keys=True),
        ),
    )


def _delete_video(
    connection: sqlite3.Connection, language: str, video_key: str, max_ngram: int
) -> None:
    video = (language, video_key)  # The language comes first in the indexes used here.
    for text, analysis in connection.execute(
        "SELECT text, analysis_packed FROM segments WHERE source_language = ? AND video_key = ?",
        video,
    ).fetchall():
        tokens = tuple(AnalyzedToken(**token) for token in unpack(analysis)["tokens"])
        _observe_words(connection, video_key, language, text, tokens, max_ngram, -1)
    segments = "SELECT segment_id FROM segments WHERE source_language = ? AND video_key = ?"
    connection.execute(
        f"""DELETE FROM stream_tokens WHERE stream_id IN (
            SELECT stream_id FROM token_streams WHERE segment_id IN ({segments})
        )""",
        video,
    )
    connection.execute(f"DELETE FROM token_streams WHERE segment_id IN ({segments})", video)
    for table in ("segments", "transcripts"):
        connection.execute(
            f"DELETE FROM {table} WHERE source_language = ? AND video_key = ?", video
        )
    for table in ("video_totals", "videos"):
        connection.execute(f"DELETE FROM {table} WHERE video_key = ?", (video_key,))


def _catalogue_channels(catalogue_dir: Path | None) -> dict[tuple[str, str], Channel]:
    """Every channel the catalogues list, by (language, channel id)."""
    if catalogue_dir is None or not catalogue_dir.exists():
        return {}
    return {
        (catalogue.language, channel.id): channel
        for catalogue in load_catalogue_directory(catalogue_dir)
        for channel in catalogue.channels
    }


def _write_index(
    connection: sqlite3.Connection,
    *,
    index: _Index | None,
    wanted: dict[str, _Video],
    changes: _Changes,
    analyzers: dict[str, TextAnalyzer],
    sentences: SentenceScores,
    meta: dict[str, str],
    max_ngram: int,
) -> None:
    """Bring a new database, or a copy of the current index, to what is wanted."""
    # The file is thrown away when anything fails, so nothing needs to be rolled back.
    connection.execute("PRAGMA journal_mode = OFF")
    if index is None:
        connection.executescript(SCHEMA)
    connection.executescript(
        """
        CREATE TEMP TABLE suggestion_observations (
            source_language TEXT NOT NULL,
            normalized TEXT NOT NULL,
            n INTEGER NOT NULL,
            surface TEXT NOT NULL,
            video_key TEXT NOT NULL,
            change INTEGER NOT NULL
        );
        CREATE TEMP TABLE lexicon_observations (
            source_language TEXT NOT NULL,
            normalized TEXT NOT NULL,
            lemma TEXT NOT NULL,
            upos TEXT,
            change INTEGER NOT NULL
        );
        DELETE FROM meta;
        DELETE FROM analyzers;
        DELETE FROM language_stats;
        """
    )
    connection.executemany("INSERT INTO meta(key, value) VALUES (?, ?)", meta.items())
    connection.executemany(
        "INSERT INTO analyzers VALUES (?, ?, ?, ?)",
        [
            (
                language,
                json.dumps(item.provenance.as_dict(), ensure_ascii=False, sort_keys=True),
                item.morphology_available,
                item.unavailable_reason,
            )
            for language, item in analyzers.items()
        ],
    )
    if index is not None:
        for key in (*changes.remove, *changes.replace):
            _delete_video(connection, index.videos[key].language, key, max_ngram)
    for key in changes.relabel:
        row = wanted[key].row
        columns = [item[1] for item in connection.execute("PRAGMA table_info(videos)")]
        connection.execute(
            f"UPDATE videos SET {', '.join(f'{name} = ?' for name in columns)} WHERE video_key = ?",
            (*row, key),
        )
    for key in (*changes.replace, *changes.add):
        video = wanted[key]
        _insert_video(connection, video, analyzers[video.language], sentences, max_ngram)
    _apply_observations(connection)
    connection.execute(
        """
        INSERT INTO language_stats
        SELECT source_language, SUM(occurrence_count)
        FROM videos JOIN video_totals USING (video_key)
        GROUP BY source_language
        """
    )
    connection.commit()
    connection.execute("PRAGMA optimize")


def _totals(database: Path) -> dict[str, Counter[str]]:
    """Per language, how many passages, occurrences, boundary reasons and ways to cut there are."""
    totals: dict[str, Counter[str]] = {}
    with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as connection:
        for language, segments, occurrences, boundaries, cut_by in connection.execute(
            """SELECT source_language, segment_count, occurrence_count, boundaries_json, cut_by_json
            FROM videos JOIN video_totals USING (video_key)"""
        ):
            counts = totals.setdefault(language, Counter())
            counts.update(segments=segments, occurrences=occurrences)
            for reason, count in json.loads(boundaries).items():
                counts[f"boundary:{reason}"] += count
            for way, count in json.loads(cut_by).items():
                counts[f"cut_by:{way}"] += count
    return totals


def _named(counts: Counter[str], kind: str) -> dict[str, int]:
    return {
        key.removeprefix(f"{kind}:"): count
        for key, count in sorted(counts.items())
        if key.startswith(f"{kind}:")
    }


def _delete_old_dumps(data_dir: Path) -> None:
    """Before 0.9.0 a build also wrote its passages to files. The index holds all of it."""
    for path in (data_dir / "derived" / "corpora").glob("*/segments.jsonl*"):
        path.unlink(missing_ok=True)


def build_index(
    *,
    data_dir: Path,
    max_ngram: int = 5,
    analyzer: str = "auto",
    models_dir: Path | None = None,
    catalogue_dir: Path | None = None,
    incremental: bool = False,
    sentence_model_dir: Path | None = None,
    sentence_model_threads: int = 2,
) -> dict[str, Any]:
    """Build the index from the caption cache.

    With `incremental`, only videos that are new, changed or no longer wanted are touched, and an
    index with nothing to change is left alone. The report says how many there were. Where the
    current index cannot be continued, because there is none or because other code or settings built
    it, the build is a full one, and `rebuild_reason` says why. Without `incremental` it always is.

    With `catalogue_dir`, a video from a channel its catalogue has disabled is left out: disabling a
    channel stops new downloads *and* takes its clips out of search at the next build. The cached
    captions stay on disk, so enabling it again brings them back without a download. Only an
    explicit `enabled: false` excludes: a channel a catalogue no longer lists at all keeps its
    cached videos, because removing a line from a file is not a decision about what was already
    fetched. A listed channel's varieties, regions and speech style are also read from its catalogue.

    Captions without punctuation, and Chinese ones, are cut with the sentence model where it is
    installed (`sentence_model.py`), by default under `models/sentences`. Without it the rules cut
    them, and the report says so. Installing or removing it causes a full build.

    A blocked channel (`blocking.py`) is always left out, listed or not. So is a video that still
    has creator captions in a language whose clips come from automatic ones, which an update switches,
    a video whose captions an update refused, and one that can no longer be played.
    """
    if not 1 <= max_ngram <= 8:
        raise ValueError("max_ngram must be between 1 and 8")
    started = time.monotonic()
    channels = _catalogue_channels(catalogue_dir)
    all_rows = _metadata_rows(data_dir / "raw" / "corpora", channels)
    if not all_rows:
        location = data_dir / "raw" / "corpora"
        raise ValueError(f"no versioned cached transcripts found under {location}")
    raw_rows = [row[:3] for row in all_rows if row[3] is None]
    excluded = Counter(row[3] for row in all_rows)

    def left_out(reason: str) -> dict[str, int]:
        counts = Counter(row[2]["source_language"] for row in all_rows if row[3] == reason)
        return dict(sorted(counts.items()))

    disabled = Counter(
        f"{row[2]['source_language']}/{row[2]['channel_config_id']}"
        for row in all_rows
        if row[3] == "disabled"
    )
    if not raw_rows:
        if excluded["disabled"]:
            raise ValueError("every cached transcript belongs to a disabled channel")
        if excluded["unavailable"]:
            raise ValueError("no cached video can be played any more")
        if excluded["captions"]:
            raise ValueError("no cached video has usable captions; run an update to download them")
        raise ValueError("every cached transcript belongs to a blocked channel")

    models_dir = (models_dir or data_dir / "models" / "stanza").resolve()
    analyzers = {
        language: get_analyzer(language, analyzer, str(models_dir))
        for language in sorted({row[2]["source_language"] for row in raw_rows})
    }
    analyzer_ids = {language: item.provenance.identity for language, item in analyzers.items()}
    analyzer_id = next(iter(analyzer_ids.values())) if len(analyzer_ids) == 1 else "mixed"

    wanted: dict[str, _Video] = {}
    for metadata_path, captions_path, metadata in raw_rows:
        channel = channels.get((metadata["source_language"], metadata["channel_config_id"]))
        # A video cached by a very old version can have several tracks. The first one describes it.
        video = wanted.setdefault(metadata["video_key"], _Video(_video_row(metadata, channel)))
        video.tracks.append(_track_row(metadata))
        video.files.append((metadata_path, captions_path))

    database = data_dir / "index" / "corpus.sqlite3"
    sentences = SentenceScores(data_dir, sentence_model_dir, threads=sentence_model_threads)
    recorded = {
        "schema_version": str(DATABASE_SCHEMA_VERSION),
        "max_ngram": str(max_ngram),
        "analyzer_selection": analyzer,
        "indexing_code": indexing_code(),
        "sentence_model": sentences.identity or "none",
    }
    index, rebuild_reason = (
        _read_index(database, recorded) if incremental else (None, "it was asked for")
    )
    changes = _changes(wanted, index, analyzer_ids)
    built_at = index.built_at if index and not changes else datetime.now(UTC).isoformat()

    if changes:
        for key in (*changes.replace, *changes.add):
            _check_captions(wanted[key])
        database.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_name = tempfile.mkstemp(
            prefix="corpus-", suffix=".sqlite3", dir=database.parent
        )
        os.close(file_descriptor)
        temporary_db = Path(temporary_name)
        try:
            if index is not None:
                shutil.copyfile(database, temporary_db)
            with sentences, closing(sqlite3.connect(temporary_db)) as connection:
                _write_index(
                    connection,
                    index=index,
                    wanted=wanted,
                    changes=changes,
                    analyzers=analyzers,
                    sentences=sentences,
                    meta={
                        **recorded,
                        "package_version": __version__,
                        "built_at": built_at,
                        "analyzer_id": analyzer_id,
                    },
                    max_ngram=max_ngram,
                )
            temporary_db.replace(database)
        except BaseException:
            temporary_db.unlink(missing_ok=True)
            raise
    _delete_old_dumps(data_dir)
    with sentences:
        sentences.keep_only({row[2]["track_id"] for row in all_rows})

    totals = _totals(database)
    languages: dict[str, Any] = {}
    for language, item in analyzers.items():
        metadata_of_language = [row[2] for row in raw_rows if row[2]["source_language"] == language]
        languages[language] = {
            "videos": len(metadata_of_language),
            "channels": dict(
                sorted(Counter(row["channel_config_id"] for row in metadata_of_language).items())
            ),
            "segments": totals[language]["segments"],
            "occurrences": totals[language]["occurrences"],
            "caption_kinds": dict(
                sorted(Counter(row["caption_kind"] for row in metadata_of_language).items())
            ),
            "analyzer_id": analyzer_ids[language],
            "analyzer": item.provenance.as_dict(),
            "morphology_available": item.morphology_available,
            "cut_by": _named(totals[language], "cut_by"),
        }
    combined = sum(totals.values(), Counter[str]())
    report = {
        "report_schema_version": REPORT_SCHEMA_VERSION,
        "database_schema_version": DATABASE_SCHEMA_VERSION,
        "built_at": built_at,
        "package_version": __version__,
        "mode": "full" if index is None else "incremental",
        "rebuild_reason": rebuild_reason,
        "videos_added": len(changes.add),
        "videos_updated": len(changes.replace) + len(changes.relabel),
        "videos_removed": len(changes.remove),
        "videos_unchanged": len(wanted)
        - len(changes.add)
        - len(changes.replace)
        - len(changes.relabel),
        "seconds": round(time.monotonic() - started, 1),
        "analyzer_selection": analyzer,
        "analyzer_id": analyzer_id,
        "analyzers": {language: item.provenance.as_dict() for language, item in analyzers.items()},
        "max_ngram": max_ngram,
        "video_count": len(raw_rows),
        "segment_count": combined["segments"],
        "occurrence_count": combined["occurrences"],
        "caption_kinds": dict(sorted(Counter(row[2]["caption_kind"] for row in raw_rows).items())),
        "excluded_disabled_channels": dict(sorted(disabled.items())),
        "excluded_blocked_videos": excluded["blocked"],
        "excluded_unusable_captions": left_out("captions"),
        "excluded_unavailable_videos": left_out("unavailable"),
        "boundaries": _named(combined, "boundary"),
        "sentence_model": sentences.identity,
        "sentence_model_unavailable_reason": sentences.unavailable_reason,
        "cut_by": _named(combined, "cut_by"),
        "languages": languages,
        "database": str(database),
    }
    report_path = data_dir / "reports" / "index-build.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = report_path.with_suffix(".json.tmp")
    temporary_report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary_report.replace(report_path)
    return report


def indexed_passages(data_dir: Path, language: str) -> Iterator[dict[str, Any]]:
    """Every indexed passage of a language with its timing and analysis, video by video.

    For experiments that read the whole corpus. Without an index there are none.
    """
    database = Path(data_dir) / "index" / "corpus.sqlite3"
    if not database.exists():
        return
    with closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        for row in connection.execute(
            """
            SELECT s.segment_id AS id, s.video_key, v.video_id, s.source_language, s.track_id,
                   s.text, s.start, s.end, s.clip_start, s.clip_end, s.boundary_reason,
                   s.boundary_confidence, s.quality_score, s.token_count, s.has_sound_label,
                   s.segments_packed, s.analysis_packed
            FROM segments s JOIN videos v ON v.video_key = s.video_key
            WHERE s.source_language = ?
            ORDER BY s.video_key, s.track_id, s.start, s.end, s.segment_id
            """,
            (language,),
        ):
            passage = dict(row)
            passage["has_sound_label"] = bool(passage["has_sound_label"])
            passage["segments"] = unpack(passage.pop("segments_packed"))
            passage["analysis"] = unpack(passage.pop("analysis_packed"))
            yield passage
