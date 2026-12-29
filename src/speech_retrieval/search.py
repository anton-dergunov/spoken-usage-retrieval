from __future__ import annotations

import hashlib
import json
import math
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .analysis import (
    AnalyzedToken,
    IncompatibleAnalyzerError,
    UnsupportedAnalysisError,
    check_recorded_version,
    recorded_analyzer,
)
from .audio import audio_cache_status
from .catalogue import canonical_language, load_catalogue_directory, variety_region
from .contracts import (
    Clip,
    CorpusStatistics,
    CorpusStatus,
    SearchResponse,
    SentenceModelStatus,
    Suggestion,
)
from .identity import DATABASE_SCHEMA_VERSION
from .packing import unpack
from .ranking import faults, parts, score
from .sentence_model import MODEL, unavailable_reason
from .service import activity_is_alive, read_update_state
from .settings import Settings
from .stopwords import stopwords
from .surroundings import (
    LONGEST_CUT,
    Cut,
    context_of,
    find_clip,
    joined,
    parse_cut,
    passages_of_cut,
    piece_of,
    played,
)
from .text import (
    accent_key,
    has_accents,
    has_unspaced_script,
    normalize_token,
    normalized_query,
    word_count,
)
from .word_times import parts_on_show


class SearchError(ValueError):
    pass


class IncompatibleIndexError(RuntimeError):
    pass


def sentence_model_status(settings: Settings, **index: Any) -> SentenceModelStatus:
    """Whether the sentence model is there now, and what the index says about it, if there is one."""
    reason = unavailable_reason(settings.resolved_sentence_model_dir)
    return SentenceModelStatus(
        name=MODEL, installed=reason is None, unavailable_reason=reason, **index
    )


class Corpus:
    def __init__(
        self,
        settings: Settings | str | Path,
        catalogue_dir: str | Path = "config/channels",
        *,
        models_dir: str | Path | None = None,
    ):
        if isinstance(settings, Settings):
            self.settings = settings
        else:
            self.settings = Settings(
                data_dir=Path(settings),
                catalogue_dir=Path(catalogue_dir),
                models_dir=Path(models_dir) if models_dir is not None else None,
            )
        self.data_dir = self.settings.data_dir
        self.catalogue_dir = self.settings.catalogue_dir
        self.models_dir = self.settings.resolved_models_dir
        self.database = self.data_dir / "index" / "corpus.sqlite3"
        self.alignment_database = self.data_dir / "derived" / "alignments.sqlite3"
        self._closed = False

    def __enter__(self) -> Corpus:
        self._ensure_open()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def close(self) -> None:
        self._closed = True

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("Corpus is closed")

    def _connect(self) -> sqlite3.Connection:
        self._ensure_open()
        if not self.database.exists():
            raise FileNotFoundError(f"search index not found: {self.database}")
        connection = sqlite3.connect(f"file:{self.database}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            meta = dict(connection.execute("SELECT key, value FROM meta").fetchall())
        except sqlite3.Error as error:
            connection.close()
            raise IncompatibleIndexError(
                "search index predates the versioned corpus schema; rebuild it"
            ) from error
        if meta.get("schema_version") != str(DATABASE_SCHEMA_VERSION):
            connection.close()
            raise IncompatibleIndexError(
                "incompatible search index schema; rebuild the corpus index"
            )
        return connection

    def check_ready(self, *, load: bool = True) -> None:
        """Validate that the index and every recorded query analyzer are usable.

        With `load=False` only the installed versions are compared: loading the dictionaries of
        every language takes seconds and memory, which a status must not cost.
        """
        load_catalogue_directory(self.catalogue_dir)
        with closing(self._connect()) as connection:
            records = connection.execute(
                "SELECT provenance_json FROM analyzers ORDER BY source_language"
            ).fetchall()
        if not records:
            raise IncompatibleIndexError("search index contains no configured analyzers")
        for record in records:
            try:
                provenance = json.loads(record["provenance_json"])
                if load:
                    recorded_analyzer(provenance, self.models_dir)
                else:
                    check_recorded_version(provenance)
            except (UnsupportedAnalysisError, IncompatibleAnalyzerError) as error:
                raise IncompatibleIndexError(str(error)) from error

    @staticmethod
    def _source_language(value: str) -> str:
        try:
            return canonical_language(value)
        except ValueError as error:
            raise SearchError(str(error)) from error

    @staticmethod
    def _require_indexed(connection: sqlite3.Connection, source_language: str) -> None:
        indexed = connection.execute(
            "SELECT 1 FROM videos WHERE source_language = ? LIMIT 1", (source_language,)
        ).fetchone()
        if indexed is None:
            raise SearchError(f"Source language is not indexed: {source_language}")

    @staticmethod
    def _sequence_matches(
        connection: sqlite3.Connection,
        source_language: str,
        kind: str,
        candidate_sets: list[list[str]],
        max_ngram: int,
    ) -> list[sqlite3.Row]:
        if not candidate_sets or not all(candidate_sets) or len(candidate_sets) > max_ngram:
            return []
        candidates_json = json.dumps(candidate_sets)
        return connection.execute(
            """
            SELECT streams.segment_id, streams.name AS stream_name, first.position AS token_start,
                   first.char_start, last.char_end, streams.token_count,
                   (
                       SELECT group_concat(ordered.normalized, ' ')
                       FROM (
                           SELECT matched.normalized
                           FROM stream_tokens matched
                           WHERE matched.stream_id = first.stream_id
                             AND matched.position BETWEEN first.position
                                 AND first.position + ? - 1
                           ORDER BY matched.position
                       ) ordered
                   ) AS matched_normalized
            FROM stream_tokens first
            JOIN token_streams streams ON streams.stream_id = first.stream_id
            JOIN stream_tokens last
              ON last.stream_id = first.stream_id
             AND last.position = first.position + ? - 1
            WHERE first.source_language = ? AND first.kind = ?
              AND first.normalized IN (SELECT value FROM json_each(?))
              AND NOT EXISTS (
                  SELECT 1 FROM json_each(?) candidate_position
                  WHERE NOT EXISTS (
                      SELECT 1
                      FROM stream_tokens candidate_token
                      JOIN json_each(candidate_position.value) allowed
                        ON allowed.value = candidate_token.normalized
                      WHERE candidate_token.stream_id = first.stream_id
                        AND candidate_token.position = first.position
                            + CAST(candidate_position.key AS INTEGER)
                  )
              )
            ORDER BY streams.segment_id,
                     CASE WHEN streams.name = 'unicode' THEN 0 ELSE 1 END,
                     first.position, first.stream_id
            """,
            (
                len(candidate_sets),
                len(candidate_sets),
                source_language,
                kind,
                json.dumps(candidate_sets[0]),
                candidates_json,
            ),
        ).fetchall()

    @staticmethod
    def _mark_split_words(
        connection: sqlite3.Connection, matches: dict[str, dict[str, Any]]
    ) -> None:
        """Mark matches that begin or end inside a word, as the analyzer divided the passage.

        Consecutive characters can belong to two words, or to a longer one. Such a match may still
        be the word, since analyzers join what a learner looks up apart (墙上, "on the wall"), so it
        is ranked after the others and not left out.
        """
        starts: dict[str, set[int]] = {}
        ends: dict[str, set[int]] = {}
        segments = sorted({match["segment_id"] for match in matches.values()})
        for row in connection.execute(
            """SELECT streams.segment_id, tokens.char_start, tokens.char_end
            FROM token_streams streams
            JOIN stream_tokens tokens ON tokens.stream_id = streams.stream_id
            WHERE streams.name = 'analyzed-surface'
              AND streams.segment_id IN (SELECT value FROM json_each(?))""",
            (json.dumps(segments),),
        ):
            starts.setdefault(row["segment_id"], set()).add(row["char_start"])
            ends.setdefault(row["segment_id"], set()).add(row["char_end"])
        for match in matches.values():
            segment = match["segment_id"]
            match["splits_words"] = segment in starts and not (
                match["char_start"] in starts[segment] and match["char_end"] in ends[segment]
            )

    def search(
        self,
        query: str,
        *,
        source_language: str,
        match_mode: str = "auto",
        order: str = "ranked",
        limit: int = 20,
        seed: int | None = None,
        variety: str | None = None,
        variety_mode: str = "prefer",
        explain: bool = False,
    ) -> SearchResponse:
        """Search the corpus, optionally putting one regional variety's speakers first.

        `variety` is a tag naming a country, such as `es-MX`. Clips from channels whose regions
        include it rank before all others; `variety_mode="only"` leaves the others out.
        With `explain`, every result says what its score is made of.
        """
        source_language = self._source_language(source_language)
        if match_mode not in ("exact", "lemma", "auto"):
            raise SearchError("match_mode must be exact, lemma, or auto")
        if order not in ("ranked", "random"):
            raise SearchError("order must be ranked or random")
        if order == "ranked" and seed is not None:
            raise SearchError("seed is only valid with random order")
        if seed is not None and not -(2**63) <= seed < 2**63:
            raise SearchError("seed must be a signed 64-bit integer")
        if variety_mode not in ("prefer", "only"):
            raise SearchError("variety_mode must be prefer or only")
        region: str | None = None
        if variety is not None:
            try:
                variety, region = variety_region(variety, source_language)
            except ValueError as error:
                raise SearchError(str(error)) from error
        elif variety_mode == "only":
            raise SearchError("variety_mode only requires a variety")
        if len(query) > self.settings.max_query_length:
            raise SearchError(f"query must be at most {self.settings.max_query_length} characters")
        normalized, query_tokens = normalized_query(query, source_language)
        if not query_tokens:
            raise SearchError("Enter a word or phrase to search for.")
        unspaced = has_unspaced_script(query)
        if not unspaced and len(query_tokens) > 5:
            raise SearchError("This prototype searches phrases of up to five words.")
        if not 1 <= int(limit) <= self.settings.max_search_limit:
            raise SearchError(f"limit must be between 1 and {self.settings.max_search_limit}")
        limit = int(limit)
        query_accent_key = accent_key(query)
        with closing(self._connect()) as connection:
            self._require_indexed(connection, source_language)
            max_ngram = int(
                connection.execute("SELECT value FROM meta WHERE key = 'max_ngram'").fetchone()[0]
            )
            metadata = connection.execute(
                "SELECT * FROM analyzers WHERE source_language = ?", (source_language,)
            ).fetchone()
            provenance = json.loads(metadata["provenance_json"])
            reason = metadata["unavailable_reason"]
            try:
                analyzer = recorded_analyzer(provenance, self.models_dir)
            except UnsupportedAnalysisError as error:
                analyzer_name = provenance.get("name", "recorded analyzer")
                raise IncompatibleIndexError(
                    f"Index for {source_language} was built with {analyzer_name}, but that "
                    f"analyzer is unavailable: {error}. Restore the recorded analyzer or rebuild "
                    "with --analyzer unicode, simplemma, or stanza."
                ) from error
            except IncompatibleAnalyzerError as error:
                raise IncompatibleIndexError(str(error)) from error
            morphology_available = analyzer.morphology_available
            if match_mode == "lemma" and not morphology_available:
                raise UnsupportedAnalysisError(reason or analyzer.unavailable_reason)
            analysis = analyzer.analyze(query).validate(query)
            # Without spaces the tokens are characters, so the analyzer says how many words there are.
            if unspaced and min(len(analysis.tokens), word_count(query)) > 5:
                raise SearchError("This prototype searches phrases of up to five words.")
            if not unspaced and len(analysis.tokens) > 5 and match_mode != "exact":
                raise SearchError("This prototype searches phrases of up to five analyzed words.")
            query_analyses = []
            candidate_sets = []
            for position, token in enumerate(analysis.tokens):
                candidates_by_pair: dict[tuple[str, str | None], dict[str, Any]] = {}
                if token.lemma:
                    candidates_by_pair[token.lemma, token.upos] = {
                        "lemma": token.lemma,
                        "upos": token.upos,
                        "sources": ["query_analyzer"],
                        "frequency": 0,
                        "analyzer": provenance,
                    }
                if morphology_available:
                    observed = connection.execute(
                        """SELECT lemma, upos, frequency FROM form_lexicon
                        WHERE source_language = ? AND normalized = ? ORDER BY lemma, COALESCE(upos, '')""",
                        (source_language, token.normalized),
                    ).fetchall()
                    for item in observed:
                        pair = item["lemma"], item["upos"]
                        candidate = candidates_by_pair.setdefault(
                            pair,
                            {
                                "lemma": item["lemma"],
                                "upos": item["upos"],
                                "sources": [],
                                "frequency": 0,
                                "analyzer": provenance,
                            },
                        )
                        candidate["sources"].append("corpus")
                        candidate["frequency"] = item["frequency"]
                if morphology_available:
                    # A dictionary-form query may itself receive a different analysis
                    # (Portuguese "casa" -> "casar"). Retain corpus-attested lemmas too.
                    for item in connection.execute(
                        "SELECT DISTINCT upos FROM form_lexicon WHERE source_language = ? AND lemma = ?",
                        (source_language, token.normalized),
                    ):
                        candidate = candidates_by_pair.setdefault(
                            (token.normalized, item["upos"]),
                            {
                                "lemma": token.normalized,
                                "upos": item["upos"],
                                "sources": [],
                                "frequency": 0,
                                "analyzer": provenance,
                            },
                        )
                        candidate["sources"].append("indexed_lemma")
                candidates_for_token = sorted(
                    candidates_by_pair.values(), key=lambda c: (c["lemma"], c["upos"] or "")
                )
                query_analyses.append(
                    {
                        "position": position,
                        "token": asdict(token),
                        "candidates": candidates_for_token,
                        "ambiguous": len(candidates_for_token) > 1,
                    }
                )
                candidate_sets.append(sorted({c["lemma"] for c in candidates_for_token}))

            lemma_sequences = [candidate_sets]
            chunks = [normalize_token(chunk, source_language) for chunk in query.split()]
            if morphology_available and chunks != [token.normalized for token in analysis.tokens]:
                # An analyzer that divides words can misread a dictionary form standing alone:
                # Korean 배우다 (to learn) as 배우 (actor) and 이다. Take it as written too.
                attested = {
                    row["lemma"]
                    for row in connection.execute(
                        """SELECT DISTINCT lemma FROM form_lexicon
                        WHERE source_language = ? AND lemma IN (SELECT value FROM json_each(?))""",
                        (source_language, json.dumps(chunks)),
                    )
                }
                if attested.issuperset(chunks):
                    lemma_sequences.append([[chunk] for chunk in chunks])

            surface_keys = {(normalized, len(query_tokens))}
            surfaces: list[AnalyzedToken] = []
            for token in analysis.tokens:
                if not surfaces or (surfaces[-1].start, surfaces[-1].end) != (
                    token.start,
                    token.end,
                ):
                    surfaces.append(token)
            if surfaces and len(surfaces) <= 5:
                surface_keys.add((" ".join(token.normalized for token in surfaces), len(surfaces)))
            matches: dict[str, dict[str, Any]] = {}

            def add_matches(rows: list[sqlite3.Row], kind: str, size: int) -> None:
                for row in rows:
                    occurrence_id = f"{row['segment_id']}:{row['char_start']}:{row['char_end']}"
                    priority = 0 if row["stream_name"] == "unicode" else 1 if kind == "exact" else 2
                    match = matches.get(occurrence_id)
                    if match is None:
                        match = {
                            "exact": False,
                            "lemma": False,
                            "matched_lemma": None,
                            "segment_id": row["segment_id"],
                            "char_start": row["char_start"],
                            "char_end": row["char_end"],
                            "token_start": row["token_start"],
                            "n": size,
                            "token_count": row["token_count"],
                            "stream_priority": priority,
                        }
                        matches[occurrence_id] = match
                    elif priority < match["stream_priority"]:
                        match.update(
                            token_start=row["token_start"],
                            n=size,
                            token_count=row["token_count"],
                            stream_priority=priority,
                        )
                    match[kind] = True
                    if kind == "lemma" and match["matched_lemma"] is None:
                        match["matched_lemma"] = row["matched_normalized"]

            for key, size in sorted(surface_keys):
                rows = self._sequence_matches(
                    connection,
                    source_language,
                    "exact",
                    [[part] for part in key.split(" ")],
                    size if unspaced else max_ngram,
                )
                add_matches(rows, "exact", size)
            for sequence in lemma_sequences:
                if not morphology_available or not sequence or not all(sequence):
                    continue
                # Index the first position, then check remaining candidate sets in SQL.
                # JSON arrays avoid SQLite's variable limit and Cartesian expansion.
                lemma_rows = self._sequence_matches(
                    connection, source_language, "lemma", sequence, max_ngram
                )
                add_matches(lemma_rows, "lemma", len(sequence))
            segment_ids = sorted({match["segment_id"] for match in matches.values()})
            rows = connection.execute(
                """
                SELECT s.segment_id, s.text, s.clip_start, s.start, s.end, s.token_count,
                       s.boundary_reason, v.video_key, v.regions_json
                FROM segments s
                JOIN videos v ON v.video_key = s.video_key
                WHERE s.segment_id IN (SELECT value FROM json_each(?))
                  -- A video its uploader will not let anyone embed cannot be shown in a player, so
                  -- offering a passage from one wastes the result on a dead frame and an apology.
                  -- Filtered here, before ranking, so the ranked set is made only of clips that can
                  -- actually be watched. `IS NULL` is kept deliberately: unknown means harvested
                  -- before this was recorded, and refusing those would empty a corpus overnight.
                  AND (v.playable_in_embed IS NULL OR v.playable_in_embed = 1)
                """,
                (json.dumps(segment_ids),),
            ).fetchall()
            if unspaced:
                self._mark_split_words(connection, matches)

        segment_rows = {row["segment_id"]: row for row in rows}
        # Totals count only the clips that can be watched, like the results they describe.
        matches = {
            key: match for key, match in matches.items() if match["segment_id"] in segment_rows
        }
        if source_language.split("-")[0] == "vi" and has_accents(query):
            # Tones tell words apart: "tối" is evening, "tôi" is I. A query typed without them
            # still finds both.
            matches = {
                key: match
                for key, match in matches.items()
                if accent_key(
                    segment_rows[match["segment_id"]]["text"][
                        match["char_start"] : match["char_end"]
                    ]
                )
                == query_accent_key
            }
        totals = {
            "exact": sum(m["exact"] for m in matches.values()),
            "lemma": sum(m["lemma"] for m in matches.values()),
            "auto": len(matches),
        }
        selected_ids = [
            key for key, value in matches.items() if match_mode == "auto" or value[match_mode]
        ]
        candidates: list[dict[str, Any]] = []
        # Thousands of passages share a few forms and a few lists of regions.
        same_accents: dict[str, bool] = {}
        in_region: dict[str, bool] = {}
        for occurrence_id in selected_ids:
            match = matches[occurrence_id]
            row = segment_rows[match["segment_id"]]
            surface = row["text"][match["char_start"] : match["char_end"]]
            if surface not in same_accents:
                same_accents[surface] = accent_key(surface) == query_accent_key
            accent_exact = same_accents[surface]
            regions = row["regions_json"]
            if regions not in in_region:
                in_region[regions] = region is not None and region in json.loads(regions)
            against = faults(
                row["text"],
                found=surface,
                seconds=row["end"] - row["start"],
                word_count=row["token_count"],
                boundary_reason=row["boundary_reason"],
                language=source_language,
                other_accents=match["exact"] and not accent_exact,
            )
            candidates.append(
                {
                    "occurrence_id": occurrence_id,
                    "segment_id": row["segment_id"],
                    "match_type": "exact" if match["exact"] else "lemma",
                    "splits_words": match.get("splits_words", False),
                    "matched_lemma": match["matched_lemma"],
                    "char_start": match["char_start"],
                    "char_end": match["char_end"],
                    "accent_exact": accent_exact,
                    "clip_start": row["clip_start"],
                    "faults": against,
                    "quality_score": round(score(against), 4),
                    "video_key": row["video_key"],
                    "in_variety": in_region[regions],
                }
            )
        variety_occurrences = (
            None if region is None else sum(item["in_variety"] for item in candidates)
        )
        # Each passage once, with the form that was typed if it has it, then the best passages first.
        candidates.sort(
            key=lambda item: (
                item["splits_words"],
                item["match_type"] != "exact",
                -item["quality_score"],
                item["char_start"],
                item["occurrence_id"],
            )
        )
        of_passage: dict[str, dict[str, Any]] = {}
        for candidate in candidates:
            of_passage.setdefault(candidate["segment_id"], candidate)
        unique = sorted(
            of_passage.values(),
            key=lambda item: (
                item["splits_words"],
                -item["quality_score"],
                item["video_key"],
                item["clip_start"],
                item["occurrence_id"],
            ),
        )
        effective_seed = seed
        if order == "random":
            if effective_seed is None:
                effective_seed = secrets.randbits(63)
            unique.sort(
                key=lambda item: hashlib.sha256(
                    f"{effective_seed}:{item['occurrence_id']}".encode()
                ).digest()
            )
        # The variety is a constraint on the order, not a term in the score: every clip of the
        # requested variety comes before any other. Without one, all clips form a single group.
        groups = [[c for c in unique if not c["in_variety"]]]
        if region is not None:
            preferred = [c for c in unique if c["in_variety"]]
            groups = [preferred] if variety_mode == "only" else [preferred, *groups]
        selected: list[dict[str, Any]] = []
        for group in groups:
            if order == "random":
                selected += group[: limit - len(selected)]
                continue
            # Other forms of a word are as good examples as the form that was typed.
            for splits_words in (False, True):
                tier = [c for c in group if c["splits_words"] == splits_words]
                selected += self._diversify(tier, limit - len(selected))
        selected_segment_ids = [item["segment_id"] for item in selected]
        with closing(self._connect()) as connection:
            full_rows = connection.execute(
                """
                SELECT
                    s.segment_id, s.text, s.start, s.end, s.clip_start, s.clip_end,
                    s.segments_packed, s.analysis_packed, s.boundary_reason,
                    s.boundary_confidence, s.track_id, v.video_key, v.provider, v.video_id,
                    v.url, v.title, v.channel_id, v.channel, v.varieties_json,
                    v.regions_json, v.speech_style_json, v.duration, v.thumbnail,
                    t.caption_kind, t.caption_language
                FROM segments s
                JOIN transcripts t ON t.track_id = s.track_id
                JOIN videos v ON v.video_key = s.video_key
                WHERE s.segment_id IN (SELECT value FROM json_each(?))
                """,
                (json.dumps(selected_segment_ids),),
            ).fetchall()
            contexts = {
                row["segment_id"]: context_of(
                    connection,
                    source_language=source_language,
                    video_key=row["video_key"],
                    track_id=row["track_id"],
                    caption_kind=row["caption_kind"],
                    duration=row["duration"],
                    segments=unpack(row["segments_packed"]),
                )
                for row in full_rows
            }
        full_by_segment = {row["segment_id"]: row for row in full_rows}
        results: list[dict[str, Any]] = []
        for candidate in selected:
            row = full_by_segment[candidate["segment_id"]]
            stored_analysis = unpack(row["analysis_packed"])
            matched_tokens = [
                token
                for token in stored_analysis["tokens"]
                if token["start"] >= candidate["char_start"]
                and token["end"] <= candidate["char_end"]
            ]
            matched_lemma = candidate["matched_lemma"]
            if matched_lemma is None and matched_tokens and all(t["lemma"] for t in matched_tokens):
                matched_lemma = " ".join(t["lemma"] for t in matched_tokens)
            surface = row["text"][candidate["char_start"] : candidate["char_end"]]
            results.append(
                {
                    "occurrence_id": candidate["occurrence_id"],
                    "segment_id": row["segment_id"],
                    "source_language": source_language,
                    "sentence": row["text"],
                    "match_type": candidate["match_type"],
                    "matched_surface": surface,
                    "matched_lemma": matched_lemma,
                    "token_analysis": matched_tokens,
                    "analyzer": stored_analysis["analyzer"],
                    "match": {
                        "text": surface,
                        "char_start": candidate["char_start"],
                        "char_end": candidate["char_end"],
                        "accent_exact": candidate["accent_exact"],
                    },
                    "sentence_start": row["start"],
                    "sentence_end": row["end"],
                    "clip_start": row["clip_start"],
                    "clip_end": row["clip_end"],
                    "segments": parts_on_show(
                        unpack(row["segments_packed"]),
                        stored_analysis["tokens"],
                        row["caption_kind"],
                    ),
                    **contexts[row["segment_id"]],
                    "boundary": {
                        "reason": row["boundary_reason"],
                        "confidence": row["boundary_confidence"],
                    },
                    "quality_score": candidate["quality_score"],
                    "score_parts": {
                        name: round(-value, 4) for name, value in parts(candidate["faults"]).items()
                    }
                    if explain
                    else None,
                    "video": {
                        "video_key": row["video_key"],
                        "provider": row["provider"],
                        "id": row["video_id"],
                        "url": row["url"],
                        "title": row["title"],
                        "channel_id": row["channel_id"],
                        "channel": row["channel"],
                        "source_language": source_language,
                        "varieties": json.loads(row["varieties_json"]),
                        "regions": json.loads(row["regions_json"]),
                        "speech_style": json.loads(row["speech_style_json"]),
                        "duration": row["duration"],
                        "thumbnail": row["thumbnail"],
                        "track_id": row["track_id"],
                        "caption_kind": row["caption_kind"],
                        "caption_language": row["caption_language"],
                        "caption_track_kind": (
                            "authored" if row["caption_kind"] == "manual" else "automatic"
                        ),
                        "caption_provider_track_id": row["caption_language"],
                        "caption_is_source": True,
                    },
                }
            )
        for rank, result in enumerate(results, 1):
            result["rank"] = rank
            result["score"] = result["quality_score"]
        return SearchResponse.model_validate(
            {
                "query": query.strip(),
                "normalized_query": normalized,
                "source_language": source_language,
                "match_mode": match_mode,
                "order": order,
                "seed": effective_seed,
                "morphology_available": morphology_available,
                "morphology_unavailable_reason": reason or analyzer.unavailable_reason,
                "query_analyses": query_analyses,
                "query_analyzer": analysis.provenance.as_dict(),
                "variety": variety,
                "variety_mode": None if variety is None else variety_mode,
                "totals_by_mode": totals,
                "total_occurrences": totals[match_mode],
                "variety_occurrences": variety_occurrences,
                "returned": len(results),
                "results": results,
            }
        )

    @staticmethod
    def _diversify(candidates: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
        selected: list[dict[str, Any]] = []
        selected_ids: set[str] = set()
        for allowed_per_video in range(1, limit + 1):
            video_counts: dict[str, int] = {}
            for item in selected:
                key = item["video_key"]
                video_counts[key] = video_counts.get(key, 0) + 1
            for candidate in candidates:
                if candidate["occurrence_id"] in selected_ids:
                    continue
                key = candidate["video_key"]
                if video_counts.get(key, 0) >= allowed_per_video:
                    continue
                selected.append(candidate)
                selected_ids.add(candidate["occurrence_id"])
                video_counts[key] = video_counts.get(key, 0) + 1
                if len(selected) >= limit:
                    return selected
        return selected

    def suggestions(self, *, source_language: str, limit: int = 12) -> list[Suggestion]:
        source_language = self._source_language(source_language)
        if not 1 <= int(limit) <= self.settings.max_suggestion_limit:
            raise SearchError(f"limit must be between 1 and {self.settings.max_suggestion_limit}")
        limit = int(limit)
        with closing(self._connect()) as connection:
            self._require_indexed(connection, source_language)
            rows = connection.execute(
                """
                SELECT normalized, n, surface, total_count, video_count
                FROM ngram_stats
                WHERE source_language = ? AND n BETWEEN 1 AND 3
                ORDER BY video_count DESC, total_count DESC, n ASC, normalized ASC
                LIMIT 1000
                """,
                (source_language,),
            ).fetchall()
        words: list[dict[str, Any]] = []
        phrases: list[dict[str, Any]] = []
        for row in rows:
            terms = row["normalized"].split()
            if not terms or all(
                term in stopwords(source_language) or term.isnumeric() for term in terms
            ):
                continue
            item = {
                "source_language": source_language,
                "text": row["surface"].casefold(),
                "normalized": row["normalized"],
                "size": row["n"],
                "occurrences": row["total_count"],
                "videos": row["video_count"],
            }
            (words if row["n"] == 1 else phrases).append(item)
        target_words = math.ceil(limit / 2)
        selected = words[:target_words] + phrases[: limit - target_words]
        if len(selected) < limit:
            used = {(item["normalized"], item["size"]) for item in selected}
            for item in words[target_words:] + phrases[limit - target_words :]:
                key = (item["normalized"], item["size"])
                if key not in used:
                    selected.append(item)
                    used.add(key)
                if len(selected) == limit:
                    break
        return [Suggestion.model_validate(item) for item in selected]

    def status(self) -> CorpusStatus:
        catalogues = load_catalogue_directory(self.catalogue_dir)
        configured = {catalogue.language: catalogue for catalogue in catalogues}
        enabled_languages = sorted(
            catalogue.language for catalogue in catalogues if catalogue.enabled_channels
        )
        with closing(self._connect()) as connection:
            meta = dict(connection.execute("SELECT key, value FROM meta").fetchall())
            analyzer_rows = {
                row["source_language"]: row for row in connection.execute("SELECT * FROM analyzers")
            }
            # An index of version 0.9 has no totals, and answers until the first new build is done.
            totalled = "sentence_model" in meta
            # The passages themselves are counted only where no totals are kept: from a cold disk
            # that takes seconds, and longer with every video.
            segments = (
                """SELECT source_language, 'segments', SUM(segment_count)
                FROM videos JOIN video_totals USING (video_key) GROUP BY source_language"""
                if totalled
                else "SELECT source_language, 'segments', COUNT(*) FROM segments "
                "GROUP BY source_language"
            )
            count_rows = connection.execute(
                f"""
                SELECT source_language, 'videos' AS kind, COUNT(*) AS count FROM videos
                GROUP BY source_language
                UNION ALL
                {segments}
                UNION ALL
                SELECT source_language, 'occurrences', occurrence_count FROM language_stats
                """
            ).fetchall()
            caption_rows = connection.execute(
                """
                SELECT source_language, caption_kind, COUNT(*) AS count
                FROM transcripts GROUP BY source_language, caption_kind
                """
            ).fetchall()
            channel_rows = connection.execute(
                """
                SELECT source_language, channel_config_id, COUNT(*) AS count
                FROM videos GROUP BY source_language, channel_config_id
                """
            ).fetchall()
            cut_by: Counter[str] = Counter()
            if totalled:
                for row in connection.execute("SELECT cut_by_json FROM video_totals"):
                    cut_by.update(json.loads(row["cut_by_json"]))
        indexed_languages = sorted(
            {row["source_language"] for row in count_rows if row["kind"] == "videos"}
        )
        channels: dict[str, dict[str, int]] = {
            catalogue.language: {channel.id: 0 for channel in catalogue.enabled_channels}
            for catalogue in catalogues
        }
        for row in channel_rows:
            channels.setdefault(row["source_language"], {})[row["channel_config_id"]] = row["count"]
        counts: dict[str, dict[str, int]] = {}
        for row in count_rows:
            counts.setdefault(row["source_language"], {})[row["kind"]] = row["count"]
        captions: dict[str, dict[str, int]] = {}
        for row in caption_rows:
            captions.setdefault(row["source_language"], {})[row["caption_kind"]] = row["count"]
        languages = []
        for language in sorted(set(configured) | set(indexed_languages)):
            catalogue = configured.get(language)
            language_counts = counts.get(language, {})
            languages.append(
                {
                    "source_language": language,
                    "configured": catalogue is not None,
                    "enabled": bool(catalogue and catalogue.enabled_channels),
                    "indexed": language in indexed_languages,
                    "configured_channels": len(catalogue.channels) if catalogue else 0,
                    "enabled_channels": len(catalogue.enabled_channels) if catalogue else 0,
                    "videos": language_counts.get("videos", 0),
                    "channels": dict(sorted(channels.get(language, {}).items())),
                    "segments": language_counts.get("segments", 0),
                    "occurrences": language_counts.get("occurrences", 0),
                    "caption_kinds": captions.get(language, {}),
                    "analyzer_id": json.loads(analyzer_rows[language]["provenance_json"])[
                        "identity"
                    ]
                    if language in analyzer_rows
                    else None,
                    "analyzer": json.loads(analyzer_rows[language]["provenance_json"])
                    if language in analyzer_rows
                    else None,
                    "morphology_available": bool(analyzer_rows[language]["morphology_available"])
                    if language in analyzer_rows
                    else False,
                }
            )
        totals = {
            kind: sum(item.get(kind, 0) for item in counts.values())
            for kind in ("videos", "segments", "occurrences")
        }
        aggregate_captions: dict[str, int] = {}
        for items in captions.values():
            for kind, count in items.items():
                aggregate_captions[kind] = aggregate_captions.get(kind, 0) + count
        return CorpusStatus.model_validate(
            {
                "ready": True,
                "error": None,
                "package_version": meta.get("package_version"),
                "database_schema_version": int(meta["schema_version"]),
                "built_at": meta.get("built_at"),
                "max_ngram": int(meta.get("max_ngram", 0)),
                "analyzer_selection": meta.get("analyzer_selection"),
                "analyzer_id": meta.get("analyzer_id"),
                "configured_languages": sorted(configured),
                "enabled_languages": enabled_languages,
                "indexed_languages": indexed_languages,
                "languages": languages,
                "videos": totals["videos"],
                "segments": totals["segments"],
                "occurrences": totals["occurrences"],
                "caption_kinds": dict(sorted(aggregate_captions.items())),
                "channel_mutations_enabled": self.settings.enable_channel_mutations,
                "audio": audio_cache_status(
                    self.settings.data_dir, enabled=self.settings.with_audio
                ).model_dump(mode="json"),
                "sentence_model": sentence_model_status(
                    self.settings,
                    used_by_index=meta.get("sentence_model", "none") != "none",
                    cut_by=dict(sorted(cut_by.items())),
                ).model_dump(mode="json"),
            }
        )

    def clip(self, segment_id: str) -> Clip:
        """A passage by its ID, or the words `clip_at` found where no passage has exactly them."""
        if not segment_id or len(segment_id) > 200:
            raise SearchError("invalid segment ID")
        with closing(self._connect()) as connection:
            cut = parse_cut(segment_id)
            if cut is not None:
                return self._cut_clip(connection, cut)
            row = self._passage(connection, segment_id)
            if row is None:
                raise KeyError(segment_id)
            return self._clip(connection, row)

    def clip_at(self, *, video_url: str, start: float, end: float, text: str = "") -> Clip:
        """The clip somebody saved earlier, found by its place in the video and its text.

        For a clip whose passage is cut differently now, so that its ID leads nowhere. The ID of the
        clip returned works like any other, and keeps working when the cuts change again.
        """
        if not 0 <= start < end:
            raise SearchError("end must be after start")
        if end - start > LONGEST_CUT:
            raise SearchError(f"a clip is at most {LONGEST_CUT:.0f} seconds long")
        with closing(self._connect()) as connection:
            clip_id = find_clip(connection, video_url=video_url, start=start, end=end, text=text)
        if clip_id is None:
            raise KeyError(video_url)
        return self.clip(clip_id)

    @staticmethod
    def _passage(connection: sqlite3.Connection, segment_id: str) -> dict[str, Any] | None:
        row = connection.execute(
            """
            SELECT
                s.segment_id, s.source_language, s.text, s.start, s.end,
                s.clip_start, s.clip_end, s.segments_packed, s.analysis_packed,
                s.boundary_reason, s.boundary_confidence, s.quality_score, s.track_id,
                v.video_key, v.provider, v.video_id, v.url, v.title, v.channel_id,
                v.channel, v.varieties_json, v.regions_json, v.speech_style_json, v.duration,
                v.thumbnail, t.caption_kind, t.caption_language
            FROM segments s
            JOIN transcripts t ON t.track_id = s.track_id
            JOIN videos v ON v.video_key = s.video_key
            WHERE s.segment_id = ?
            """,
            (segment_id,),
        ).fetchone()
        if row is None:
            return None
        passage = dict(row)
        passage["segments"] = unpack(passage.pop("segments_packed"))
        passage["analysis"] = unpack(passage.pop("analysis_packed"))
        return passage

    def _cut_clip(self, connection: sqlite3.Connection, cut: Cut) -> Clip:
        """Words of one track as a clip, put together from the passages that hold them now."""
        passages = []
        pieces = []
        tokens: list[dict[str, Any]] = []
        for segment_id, part in passages_of_cut(connection, cut):
            passage = self._passage(connection, segment_id)
            assert passage is not None
            first, last = part.segments[0]["char_start"], part.segments[-1]["char_end"]
            piece = piece_of(passage["text"], part.segments)
            pieces.append(piece)
            offset = len(joined(pieces, passage["caption_kind"]).text) - len(piece.text) - first
            tokens += [
                {**token, "start": token["start"] + offset, "end": token["end"] + offset}
                for token in passage["analysis"]["tokens"]
                if token["start"] >= first and token["end"] <= last
            ]
            passages.append(passage)
        if not passages:
            raise KeyError(cut.id)
        whole = joined(pieces, passages[0]["caption_kind"])
        return self._clip(
            connection,
            {
                **passages[0],
                **played(whole, passages[0]["duration"]),
                "segment_id": cut.id,
                "text": whole.text,
                "segments": whole.segments,
                "analysis": {**passages[0]["analysis"], "tokens": tokens},
                "boundary_reason": "saved_clip",
                "boundary_confidence": min(item["boundary_confidence"] for item in passages),
                "quality_score": min(item["quality_score"] for item in passages),
            },
        )

    def _clip(self, connection: sqlite3.Connection, row: dict[str, Any]) -> Clip:
        analysis = row["analysis"]
        return Clip.model_validate(
            {
                "segment_id": row["segment_id"],
                "source_language": row["source_language"],
                "source_text": row["text"],
                "sentence_start": row["start"],
                "sentence_end": row["end"],
                "clip_start": row["clip_start"],
                "clip_end": row["clip_end"],
                "segments": parts_on_show(row["segments"], analysis["tokens"], row["caption_kind"]),
                **context_of(
                    connection,
                    source_language=row["source_language"],
                    video_key=row["video_key"],
                    track_id=row["track_id"],
                    caption_kind=row["caption_kind"],
                    duration=row["duration"],
                    segments=row["segments"],
                ),
                "boundary": {
                    "reason": row["boundary_reason"],
                    "confidence": row["boundary_confidence"],
                },
                "quality_score": row["quality_score"],
                "analyzer": analysis["analyzer"],
                "token_analysis": analysis["tokens"],
                "video": {
                    "video_key": row["video_key"],
                    "provider": row["provider"],
                    "id": row["video_id"],
                    "url": row["url"],
                    "title": row["title"],
                    "channel_id": row["channel_id"],
                    "channel": row["channel"],
                    "source_language": row["source_language"],
                    "varieties": json.loads(row["varieties_json"]),
                    "regions": json.loads(row["regions_json"]),
                    "speech_style": json.loads(row["speech_style_json"]),
                    "duration": row["duration"],
                    "thumbnail": row["thumbnail"],
                    "track_id": row["track_id"],
                    "caption_kind": row["caption_kind"],
                    "caption_language": row["caption_language"],
                    "caption_track_kind": (
                        "authored" if row["caption_kind"] == "manual" else "automatic"
                    ),
                    "caption_provider_track_id": row["caption_language"],
                    "caption_is_source": True,
                },
                **self._alignment_fields(
                    row["segment_id"],
                    row["source_language"],
                    row["text"],
                    row["clip_start"],
                    row["clip_end"],
                ),
            }
        )

    def _alignment_fields(
        self,
        segment_id: str,
        source_language: str,
        text: str,
        clip_start: float,
        clip_end: float,
    ) -> dict[str, Any]:
        """Cached progressive timing for this clip, or the honest unavailable state.

        Never computes an alignment: producing one needs the optional extra and takes real time,
        so a clip lookup only ever reads what is already cached. Cue-level timing stays in
        ``segments`` regardless, so a consumer always has something to render.
        """
        unavailable: dict[str, Any] = {"alignment_status": "unavailable"}
        if not self.alignment_database.is_file():
            return unavailable
        try:
            from .alignment import resolve_model
            from .alignment_store import AlignmentStore
        except ImportError:  # pragma: no cover - the core package always provides these
            return unavailable

        model = resolve_model(
            source_language,
            profile=self.settings.alignment_profile,
            allow_non_commercial=self.settings.alignment_allow_non_commercial,
        )
        if model is None:
            return unavailable
        try:
            store = AlignmentStore(self.alignment_database)
            record = store.find(
                segment_id=segment_id, source_language=source_language, model_id=model.model_id
            )
        except sqlite3.Error:
            return unavailable
        if record is None or not record.result.usable:
            return unavailable
        result = record.result
        return {
            "alignment_status": result.status,
            "alignment_coverage": result.coverage,
            "alignment_provenance": (result.provenance.as_dict() if result.provenance else None),
            "alignment_groups": result.timed_text(),
        }

    def statistics(self) -> CorpusStatistics:
        catalogues = load_catalogue_directory(self.catalogue_dir)
        configured = {
            (catalogue.language, channel.id): (channel.name, channel.enabled)
            for catalogue in catalogues
            for channel in catalogue.channels
        }
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT v.source_language, v.channel_config_id, MAX(v.channel) AS channel_name,
                       COUNT(DISTINCT v.video_key) AS videos,
                       COUNT(DISTINCT s.segment_id) AS segments
                FROM videos v LEFT JOIN segments s ON s.video_key = v.video_key
                GROUP BY v.source_language, v.channel_config_id
                """
            ).fetchall()
            caption_rows = connection.execute(
                """
                SELECT v.source_language, v.channel_config_id, t.caption_kind, COUNT(*) AS count
                FROM transcripts t JOIN videos v ON v.video_key = t.video_key
                GROUP BY v.source_language, v.channel_config_id, t.caption_kind
                """
            ).fetchall()
        indexed = {(row["source_language"], row["channel_config_id"]): row for row in rows}
        captions: dict[tuple[str, str], dict[str, int]] = {}
        for row in caption_rows:
            captions.setdefault((row["source_language"], row["channel_config_id"]), {})[
                row["caption_kind"]
            ] = row["count"]
        channel_items: list[dict[str, Any]] = []
        for key in sorted(set(configured) | set(indexed)):
            configured_item = configured.get(key)
            indexed_item = indexed.get(key)
            if configured_item is None:
                assert indexed_item is not None
                channel_name = str(indexed_item["channel_name"])
            else:
                channel_name = configured_item[0]
            channel_items.append(
                {
                    "source_language": key[0],
                    "channel_id": key[1],
                    "channel_name": channel_name,
                    "configured": configured_item is not None,
                    "enabled": configured_item[1] if configured_item else False,
                    "videos": indexed_item["videos"] if indexed_item else 0,
                    "segments": indexed_item["segments"] if indexed_item else 0,
                    "caption_kinds": captions.get(key, {}),
                }
            )
        language_items: list[dict[str, Any]] = []
        for language in sorted({item["source_language"] for item in channel_items}):
            selected = [item for item in channel_items if item["source_language"] == language]
            language_captions: dict[str, int] = {}
            for item in selected:
                for kind, count in item["caption_kinds"].items():
                    language_captions[kind] = language_captions.get(kind, 0) + count
            language_items.append(
                {
                    "source_language": language,
                    "videos": sum(item["videos"] for item in selected),
                    "segments": sum(item["segments"] for item in selected),
                    "caption_kinds": language_captions,
                }
            )
        aggregate_captions: dict[str, int] = {}
        for item in language_items:
            for kind, count in item["caption_kinds"].items():
                aggregate_captions[kind] = aggregate_captions.get(kind, 0) + count
        state = read_update_state(self.data_dir / "reports" / "update-state.json")
        current_activity = state.get("current_activity")
        if not activity_is_alive(current_activity):
            current_activity = None
        return CorpusStatistics.model_validate(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "videos": sum(item["videos"] for item in language_items),
                "segments": sum(item["segments"] for item in language_items),
                "caption_kinds": aggregate_captions,
                "languages": language_items,
                "channels": channel_items,
                "last_successful_update": state.get("last_successful_update"),
                "current_activity": current_activity,
                "recent_failures": state.get("recent_failures", []),
            }
        )
