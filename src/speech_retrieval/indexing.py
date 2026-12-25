from __future__ import annotations

import gzip
import hashlib
import json
import os
import sqlite3
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO

from ._version import __version__
from .analysis import Analysis, AnalyzedToken, get_analyzer
from .cached_videos import exclusion
from .captions import segments_from_files
from .catalogue import Channel, load_catalogue_directory
from .identity import (
    CACHE_SCHEMA_VERSION,
    DATABASE_SCHEMA_VERSION,
    REPORT_SCHEMA_VERSION,
)
from .packing import pack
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
"""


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
        for field, expected in checks.items():
            if metadata.get(field) != expected:
                raise ValueError(
                    f"{metadata_path}: {field} must be {expected!r}, got {metadata.get(field)!r}"
                )
        caption_checksum = hashlib.sha256(captions_path.read_bytes()).hexdigest()
        if metadata.get("content_sha256") != caption_checksum:
            raise ValueError(f"{captions_path}: content checksum does not match metadata")
        channel = channels.get((metadata["source_language"], metadata["channel_config_id"]))
        reason = exclusion(manifest, metadata, channel)
        if (manifest.get("availability") or {}).get("status") == "available":
            metadata["playable_in_embed"] = True  # asked again since the download
        rows.append((metadata_path, captions_path, metadata, reason))
    return rows


def _embeddable(reported: Any) -> int | None:
    """yt-dlp's `playable_in_embed`, as a column. `None` stays `None` — unknown is not false."""
    return None if reported is None else int(bool(reported))


def _insert_video(
    connection: sqlite3.Connection, metadata: dict[str, Any], channel: Channel | None
) -> None:
    # The catalogue wins over what was cached at download, so correcting a label takes effect at
    # the next build. A channel no catalogue lists any more keeps its cached labels.
    if channel is None:
        varieties = metadata.get("varieties", [])
        regions = metadata.get("regions", [])
    else:
        varieties = list(channel.varieties or ())
        regions = list(channel.regions or ())
    connection.execute(
        """
        INSERT OR IGNORE INTO videos(
            video_key, source_language, provider, video_id, url, title, channel_id, channel,
            channel_config_id, duration, playable_in_embed, upload_date, thumbnail,
            varieties_json, regions_json, speech_style_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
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
            json.dumps(metadata.get("speech_style", []), ensure_ascii=False),
        ),
    )
    connection.execute(
        """
        INSERT INTO transcripts(
            track_id, source_language, video_key, caption_kind, caption_language, content_sha256,
            cache_schema_version, catalogue_schema_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            metadata["track_id"],
            metadata["source_language"],
            metadata["video_key"],
            metadata["caption_kind"],
            metadata["caption_language"],
            metadata["content_sha256"],
            metadata["cache_schema_version"],
            metadata["catalogue_schema_version"],
        ),
    )


def _insert_token_streams(
    connection: sqlite3.Connection,
    segment_id: str,
    video_key: str,
    language: str,
    text: str,
    analysis: Analysis,
    max_ngram: int,
) -> int:
    spans: set[tuple[int, int]] = set()
    # What stands in square brackets is not said, so it is never found. The other words keep their
    # positions, so no phrase is found across a label either.
    labels = label_spans(text)

    def said(start: int, end: int) -> bool:
        return not any(first < end and start < last for first, last in labels)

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

    # Surface words use source-token boundaries, not synthetic MWT word strings.
    surfaces: list[AnalyzedToken] = []
    for token in analysis.tokens:
        if not surfaces or (surfaces[-1].start, surfaces[-1].end) != (token.start, token.end):
            surfaces.append(token)
        if token.lemma and said(token.start, token.end):
            connection.execute(
                """INSERT INTO form_lexicon VALUES (?, ?, ?, ?, 1)
                ON CONFLICT DO UPDATE SET frequency = frequency + 1""",
                (language, token.normalized, token.lemma, token.upos),
            )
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

    for start in range(len(surfaces)):
        for size in range(1, min(3, max_ngram, len(surfaces) - start) + 1):
            selected = surfaces[start : start + size]
            bounds = (selected[0].start, selected[-1].end)
            if not said(*bounds):
                break
            connection.execute(
                "INSERT INTO suggestion_observations VALUES (?, ?, ?, ?, ?)",
                (
                    language,
                    " ".join(token.normalized for token in selected),
                    size,
                    without_gaps(text[bounds[0] : bounds[1]]),
                    video_key,
                ),
            )

    lemma_rows = [
        (position, str(token.lemma), token.start, token.end)
        for position, token in enumerate(analysis.tokens)
        if token.lemma and said(token.start, token.end)
    ]
    insert_stream("lemma", "lemma", lemma_rows, len(analysis.tokens))
    return len(spans)


def _catalogue_channels(catalogue_dir: Path | None) -> dict[tuple[str, str], Channel]:
    """Every channel the catalogues list, by (language, channel id)."""
    if catalogue_dir is None or not catalogue_dir.exists():
        return {}
    return {
        (catalogue.language, channel.id): channel
        for catalogue in load_catalogue_directory(catalogue_dir)
        for channel in catalogue.channels
    }


def build_index(
    *,
    data_dir: Path,
    max_ngram: int = 5,
    analyzer: str = "auto",
    models_dir: Path | None = None,
    catalogue_dir: Path | None = None,
) -> dict[str, Any]:
    """Rebuild the index from the caption cache.

    With `catalogue_dir`, a video from a channel its catalogue has disabled is left out: disabling a
    channel stops new downloads *and* takes its clips out of search at the next build. The cached
    captions stay on disk, so enabling it again brings them back without a download. Only an
    explicit `enabled: false` excludes: a channel a catalogue no longer lists at all keeps its
    cached videos, because removing a line from a file is not a decision about what was already
    fetched. A listed channel's varieties and regions are also read from its catalogue.

    A blocked channel (`blocking.py`) is always left out, listed or not. So is a video that still
    has creator captions in a language whose clips come from automatic ones, which an update switches,
    a video whose captions an update refused, and one that can no longer be played.
    """
    if not 1 <= max_ngram <= 8:
        raise ValueError("max_ngram must be between 1 and 8")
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
    index_dir = data_dir / "index"
    derived_root = data_dir / "derived" / "corpora"
    reports_dir = data_dir / "reports"
    index_dir.mkdir(parents=True, exist_ok=True)
    derived_root.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    built_at = datetime.now(UTC).isoformat()

    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix="corpus-", suffix=".sqlite3", dir=index_dir
    )
    os.close(file_descriptor)
    temporary_db = Path(temporary_name)
    temporary_segments: dict[str, Path] = {}
    segment_files: dict[str, BinaryIO] = {}
    segment_outputs: dict[str, gzip.GzipFile] = {}
    language_counts: dict[str, Counter[str]] = defaultdict(Counter)
    caption_counts: Counter[str] = Counter()
    boundary_counts: Counter[str] = Counter()
    segment_count = 0
    occurrence_count = 0
    connection: sqlite3.Connection | None = None

    def open_files() -> list[gzip.GzipFile | BinaryIO]:
        # The compressor first: closing it writes its last bytes into the file.
        return [*segment_outputs.values(), *segment_files.values()]

    try:
        connection = sqlite3.connect(temporary_db)
        connection.executescript(SCHEMA)
        connection.execute(
            """CREATE TEMP TABLE suggestion_observations (
                source_language TEXT NOT NULL,
                normalized TEXT NOT NULL,
                n INTEGER NOT NULL,
                surface TEXT NOT NULL,
                video_key TEXT NOT NULL
            )"""
        )
        connection.executemany(
            "INSERT INTO meta(key, value) VALUES (?, ?)",
            [
                ("schema_version", str(DATABASE_SCHEMA_VERSION)),
                ("package_version", __version__),
                ("built_at", built_at),
                ("max_ngram", str(max_ngram)),
                ("analyzer_selection", analyzer),
                (
                    "analyzer_id",
                    next(iter(analyzer_ids.values())) if len(analyzer_ids) == 1 else "mixed",
                ),
            ],
        )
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
        for metadata_path, captions_path, metadata in raw_rows:
            language = metadata["source_language"]
            if language not in segment_outputs:
                language_dir = derived_root / language
                language_dir.mkdir(parents=True, exist_ok=True)
                descriptor, name = tempfile.mkstemp(
                    prefix="segments-", suffix=".jsonl.gz.tmp", dir=language_dir
                )
                segment_files[language] = os.fdopen(descriptor, "wb")
                # Without a name and a time inside, the same captions always give the same file.
                segment_outputs[language] = gzip.GzipFile(
                    filename="",
                    mode="wb",
                    compresslevel=6,
                    fileobj=segment_files[language],
                    mtime=0,
                )
                temporary_segments[language] = Path(name)
            _insert_video(
                connection, metadata, channels.get((language, metadata["channel_config_id"]))
            )
            caption_counts[metadata["caption_kind"]] += 1
            language_counts[language]["videos"] += 1
            language_counts[language][f"channel:{metadata['channel_config_id']}"] += 1
            language_counts[language][f"caption:{metadata['caption_kind']}"] += 1
            segments = segments_from_files(metadata_path, captions_path)
            for segment in segments:
                analysis = analyzers[language].analyze(segment.text).validate(segment.text)
                line = json.dumps(
                    {
                        **segment.as_dict(),
                        "analysis": analysis.as_dict(),
                        "analysis_schema_version": 1,
                    },
                    ensure_ascii=False,
                )
                segment_outputs[language].write(f"{line}\n".encode())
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
                boundary_counts[segment.boundary_reason] += 1
                language_counts[language]["segments"] += 1
                segment_count += 1
                count = _insert_token_streams(
                    connection,
                    segment.id,
                    segment.video_key,
                    language,
                    segment.text,
                    analysis,
                    max_ngram,
                )
                occurrence_count += count
                language_counts[language]["occurrences"] += count
        connection.execute(
            """
            INSERT INTO ngram_stats(
                source_language, normalized, n, surface, total_count, video_count
            )
            SELECT source_language, normalized, n, MIN(surface), COUNT(*),
                   COUNT(DISTINCT video_key)
            FROM suggestion_observations
            GROUP BY source_language, normalized, n
            """
        )
        connection.executemany(
            "INSERT INTO language_stats VALUES (?, ?)",
            [
                (language, counts["occurrences"])
                for language, counts in sorted(language_counts.items())
            ],
        )
        connection.commit()
        connection.execute("PRAGMA optimize")
        connection.close()
        connection = None
        for output in open_files():
            output.close()
        temporary_db.replace(index_dir / "corpus.sqlite3")
        for language, temporary_path in temporary_segments.items():
            temporary_path.replace(derived_root / language / "segments.jsonl.gz")
            # Written uncompressed before 0.7.0.
            (derived_root / language / "segments.jsonl").unlink(missing_ok=True)
    except Exception:
        if connection is not None:
            connection.close()
        for output in open_files():
            if not output.closed:
                output.close()
        temporary_db.unlink(missing_ok=True)
        for temporary_path in temporary_segments.values():
            temporary_path.unlink(missing_ok=True)
        raise

    languages: dict[str, Any] = {}
    for language, counts in sorted(language_counts.items()):
        languages[language] = {
            "videos": counts["videos"],
            "channels": {
                key.removeprefix("channel:"): value
                for key, value in sorted(counts.items())
                if key.startswith("channel:")
            },
            "segments": counts["segments"],
            "occurrences": counts["occurrences"],
            "caption_kinds": {
                key.removeprefix("caption:"): value
                for key, value in sorted(counts.items())
                if key.startswith("caption:")
            },
            "analyzer_id": analyzer_ids[language],
            "analyzer": analyzers[language].provenance.as_dict(),
            "morphology_available": analyzers[language].morphology_available,
        }
    report = {
        "report_schema_version": REPORT_SCHEMA_VERSION,
        "database_schema_version": DATABASE_SCHEMA_VERSION,
        "built_at": built_at,
        "package_version": __version__,
        "analyzer_selection": analyzer,
        "analyzer_id": next(iter(analyzer_ids.values())) if len(analyzer_ids) == 1 else "mixed",
        "analyzers": {language: item.provenance.as_dict() for language, item in analyzers.items()},
        "max_ngram": max_ngram,
        "video_count": len(raw_rows),
        "segment_count": segment_count,
        "occurrence_count": occurrence_count,
        "caption_kinds": dict(sorted(caption_counts.items())),
        "excluded_disabled_channels": dict(sorted(disabled.items())),
        "excluded_blocked_videos": excluded["blocked"],
        "excluded_unusable_captions": left_out("captions"),
        "excluded_unavailable_videos": left_out("unavailable"),
        "boundaries": dict(sorted(boundary_counts.items())),
        "languages": languages,
        "database": str(index_dir / "corpus.sqlite3"),
    }
    report_path = reports_dir / "index-build.json"
    temporary_report = report_path.with_suffix(".json.tmp")
    temporary_report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary_report.replace(report_path)
    return report
