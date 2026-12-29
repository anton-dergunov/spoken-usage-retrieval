from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ContractModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, dict):
            return self.model_dump(mode="python") == other
        return super().__eq__(other)


class AnalyzerInfo(ContractModel):
    name: str
    language: str
    package_version: str
    model_version: str | None
    settings: dict[str, Any]
    identity: str


class TokenInfo(ContractModel):
    surface: str
    normalized: str
    start: int
    end: int
    lemma: str | None = None
    upos: str | None = None
    features: dict[str, str] | None = None
    word: str | None = None
    shared_span: bool = False


class LemmaCandidate(ContractModel):
    lemma: str
    upos: str | None
    sources: list[str]
    frequency: int
    analyzer: AnalyzerInfo


class QueryAnalysis(ContractModel):
    position: int
    token: TokenInfo
    candidates: list[LemmaCandidate]
    ambiguous: bool


class MatchSpan(ContractModel):
    text: str
    char_start: int
    char_end: int
    accent_exact: bool


class TimedText(ContractModel):
    text: str
    start: float
    end: float
    char_start: int
    char_end: int


SEGMENTS = (
    "The timed parts of the text, in order. Automatic captions time every word. Creator captions "
    "(video.caption_kind 'manual', used for Chinese) time only every caption line. A part is then a "
    "word whose time is an estimate, or a whole line where the line is spoken too slowly to "
    "estimate. An estimate is good enough to light up a word, not to cut the audio there."
)


class BoundaryInfo(ContractModel):
    reason: str
    confidence: float


class VideoInfo(ContractModel):
    video_key: str
    provider: str
    id: str
    url: str
    title: str
    channel_id: str | None
    channel: str
    source_language: str
    varieties: list[str]
    regions: list[str] = Field(
        default_factory=list,
        description="ISO 3166 codes of the countries the channel's speakers mainly come from.",
    )
    speech_style: list[str]
    duration: float | None
    thumbnail: str | None
    track_id: str
    caption_kind: str
    caption_language: str
    caption_track_kind: Literal["authored", "automatic"] | None = None
    caption_provider_track_id: str | None = None
    caption_is_source: bool = True


class ClipContext(ContractModel):
    """What is said just before or just after a clip. It is not part of the clip."""

    text: str
    start: float = Field(description="When its first word is said.")
    end: float = Field(description="When its last word ends.")
    clip_start: float = Field(description="Where to start playing to hear it from its first word.")
    clip_end: float = Field(description="Where to stop playing to hear its last word.")
    segments: list[TimedText] = Field(description="The timed parts of this text, as a clip's.")


CONTEXT_BEFORE = (
    "The neighbouring passages before the clip, about 25 words, to understand it by. Null at the "
    "start of the video or after a long silence. A match in it is not counted or marked."
)
CONTEXT_AFTER = "The same after the clip."


class SearchResult(ContractModel):
    occurrence_id: str
    segment_id: str
    source_language: str
    sentence: str
    match_type: Literal["exact", "lemma"]
    matched_surface: str
    matched_lemma: str | None
    token_analysis: list[TokenInfo]
    analyzer: AnalyzerInfo
    match: MatchSpan
    sentence_start: float
    sentence_end: float
    clip_start: float
    clip_end: float
    segments: list[TimedText] = Field(description=SEGMENTS)
    context_before: ClipContext | None = Field(default=None, description=CONTEXT_BEFORE)
    context_after: ClipContext | None = Field(default=None, description=CONTEXT_AFTER)
    boundary: BoundaryInfo
    quality_score: float
    score: float
    score_parts: dict[str, float] | None = Field(
        default=None,
        description="With `explain`: what each fault takes away from a score of 1. Otherwise null.",
    )
    rank: int
    video: VideoInfo


class SearchResponse(ContractModel):
    query: str
    normalized_query: str
    source_language: str
    match_mode: Literal["auto", "exact", "lemma"]
    order: Literal["ranked", "random"]
    seed: int | None = Field(description="Effective random seed, or null for ranked ordering.")
    morphology_available: bool
    morphology_unavailable_reason: str | None
    query_analyses: list[QueryAnalysis]
    query_analyzer: AnalyzerInfo
    variety: str | None = Field(
        default=None, description="Preferred regional variety, or null when none was requested."
    )
    variety_mode: Literal["prefer", "only"] | None = Field(
        default=None, description="How the variety was applied, or null when none was requested."
    )
    totals_by_mode: dict[str, int]
    total_occurrences: int = Field(
        description="Occurrences for the match mode, counted across every variety."
    )
    variety_occurrences: int | None = Field(
        default=None,
        description="How many of total_occurrences are in the requested variety, or null.",
    )
    returned: int
    results: list[SearchResult]


class Suggestion(ContractModel):
    source_language: str
    text: str
    normalized: str
    size: int
    occurrences: int
    videos: int


class SuggestionsResponse(ContractModel):
    source_language: str
    suggestions: list[Suggestion]


class Clip(ContractModel):
    segment_id: str
    source_language: str
    source_text: str
    sentence_start: float
    sentence_end: float
    clip_start: float
    clip_end: float
    segments: list[TimedText] = Field(description=SEGMENTS)
    context_before: ClipContext | None = Field(default=None, description=CONTEXT_BEFORE)
    context_after: ClipContext | None = Field(default=None, description=CONTEXT_AFTER)
    boundary: BoundaryInfo
    quality_score: float
    analyzer: AnalyzerInfo
    token_analysis: list[TokenInfo] = Field(default_factory=list)
    video: VideoInfo
    target_language: str | None = Field(
        default=None, description="Reserved for the optional translation capability."
    )
    target_text: str | None = Field(
        default=None, description="Reserved for the optional translation capability."
    )
    translation_provenance: dict[str, Any] | None = Field(
        default=None, description="Reserved for the optional translation capability."
    )
    alignment_status: Literal["complete", "partial", "unavailable", "failed"] = Field(
        default="unavailable",
        description=(
            "Whether progressive source timing is available for this clip. 'unavailable' "
            "means the capability is not installed or the language has no model; 'failed' "
            "means a model ran but its output did not meet the documented checks. Consumers "
            "fall back to the cue timing in 'segments' for anything but 'complete' or "
            "'partial'."
        ),
    )
    alignment_coverage: float | None = Field(
        default=None,
        description=(
            "Share of matchable source characters that received a time, ignoring punctuation."
        ),
    )
    alignment_provenance: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Aligner, model, model license, device, and settings that produced the timing. "
            "The license is recorded so a host can tell whether stored timing came from a "
            "non-commercial model."
        ),
    )
    alignment_groups: list[TimedText] | None = Field(
        default=None,
        description=(
            "Timed source character groups, finer than 'segments'. Ordered and in bounds, but "
            "not necessarily contiguous: unmatched text is omitted rather than given a "
            "fabricated time. Renders through the player's sourceTiming prop."
        ),
    )


TranslationState = Literal[
    "not_requested",
    "queued",
    "running",
    "complete",
    "failed",
    "cancelled",
    "interrupted",
    "unavailable",
]


class CharacterRange(ContractModel):
    start: int = Field(ge=0)
    end: int = Field(ge=0)


class SemanticAlignmentGroup(ContractModel):
    group_id: int = Field(ge=1)
    source_ranges: list[CharacterRange]
    target_ranges: list[CharacterRange]


class AlignmentToken(ContractModel):
    id: str
    text: str
    range: CharacterRange


class WordAlignmentEdge(ContractModel):
    source_token_id: str
    target_token_id: str


class WordAlignmentGraph(ContractModel):
    source_tokens: list[AlignmentToken]
    target_tokens: list[AlignmentToken]
    edges: list[WordAlignmentEdge]
    unaligned_source_token_ids: list[str] = Field(default_factory=list)
    unaligned_target_token_ids: list[str] = Field(default_factory=list)


class AlignmentQuality(ContractModel):
    source_character_coverage: float = Field(default=0, ge=0, le=1)
    target_character_coverage: float = Field(default=0, ge=0, le=1)
    edge_count: int = Field(default=0, ge=0)
    source_token_coverage: float = Field(default=0, ge=0, le=1)
    target_token_coverage: float = Field(default=0, ge=0, le=1)


class TranslationResult(ContractModel):
    source_language: str
    target_language: str
    source_text_hash: str
    target_text: str
    alignment_groups: list[SemanticAlignmentGroup]
    alignment_graph: WordAlignmentGraph | None = None
    alignment_status: Literal["complete", "failed", "unavailable"] = "unavailable"
    alignment_error_code: str | None = None
    alignment_quality: AlignmentQuality | None = None
    provenance: Literal["llm", "authored_track"]
    provider: str
    model: str | None
    prompt_version: str
    schema_version: int
    alignment_prompt_version: str | None = None
    alignment_schema_version: int | None = None
    alignment_provider: str | None = None
    alignment_model: str | None = None
    source_tokenizer: dict[str, Any] | None = None
    target_tokenizer: dict[str, Any] | None = None
    authored_track_language: str | None = None
    authored_track_id: str | None = None
    warnings: list[str] = Field(default_factory=list)
    latency_ms: float | None = None
    usage: dict[str, int] | None = None
    provider_metadata: dict[str, str] | None = None


class TranslationErrorInfo(ContractModel):
    code: str
    message: str
    retryable: bool = False


class TranslationRequest(ContractModel):
    target_language: str
    retry_failed: bool = False
    target_text: str | None = Field(
        default=None,
        description=(
            "A translation the caller already holds. Supply it to skip translation entirely and "
            "receive only the word alignment of this text. A host that already shows its own "
            "translation of a passage wants that sentence aligned, not replaced by a second one."
        ),
    )


class TranslationJob(ContractModel):
    job_id: str
    segment_id: str
    target_language: str
    status: TranslationState
    cache_hit: bool = False
    result: TranslationResult | None = None
    error: TranslationErrorInfo | None = None
    created_at: str
    updated_at: str


class TranslationBatchRequest(ContractModel):
    segment_ids: list[str] = Field(min_length=1, max_length=50)
    target_language: str
    retry_failed: bool = False


class TranslationBatchItem(ContractModel):
    segment_id: str
    job_id: str
    status: TranslationState
    cache_hit: bool


class TranslationBatchCounts(ContractModel):
    total: int = 0
    cached: int = 0
    queued: int = 0
    running: int = 0
    complete: int = 0
    failed: int = 0
    cancelled: int = 0
    interrupted: int = 0
    unavailable: int = 0


class TranslationBatch(ContractModel):
    batch_id: str
    target_language: str
    total: int
    counts: TranslationBatchCounts
    jobs: list[TranslationBatchItem]
    created_at: str
    updated_at: str


class TranslationCacheStatistics(ContractModel):
    completed_entries: int = 0
    failed_entries: int = 0
    invalid_entries: int = 0
    hits: int = 0
    misses: int = 0
    active_jobs: int = 0
    database_bytes: int = 0
    concurrency: int = 0
    translation_entries: int = 0
    alignment_entries: int = 0
    translation_failures: int = 0
    alignment_failures: int = 0
    translation_hits: int = 0
    translation_misses: int = 0
    alignment_hits: int = 0
    alignment_misses: int = 0
    provider_attempts: int = 0


class TranslationServiceStatus(ContractModel):
    provider_available: bool = False
    provider: str | None = None
    model: str | None = None
    target_languages: list[str] = Field(default_factory=list)
    default_target_language: str | None = None
    cache: TranslationCacheStatistics = Field(default_factory=TranslationCacheStatistics)


class AudioChannelStatus(ContractModel):
    channel: str | None = None
    videos: int = 0
    ready: int = 0
    missing: int = 0
    failed: int = 0
    raw_bytes: int = 0
    derived_bytes: int = 0
    derived_clips: int = 0


class AudioLanguageStatus(ContractModel):
    source_language: str
    videos: int = 0
    ready: int = 0
    missing: int = 0
    failed: int = 0
    raw_bytes: int = 0
    derived_bytes: int = 0
    derived_clips: int = 0
    channels: list[AudioChannelStatus] = Field(default_factory=list)


class AudioCacheStatus(ContractModel):
    """Optional audio-cache state. Missing audio never makes the corpus unready."""

    enabled: bool = False
    videos: int = Field(
        default=0,
        description="Videos present in the caption cache; the audio readiness denominator.",
    )
    ready: int = 0
    missing: int = 0
    failed: int = 0
    raw_bytes: int = 0
    derived_bytes: int = 0
    derived_clips: int = 0
    issues: int = Field(
        default=0, description="Unrecognized, orphaned, or unreadable audio artifacts."
    )
    languages: list[AudioLanguageStatus] = Field(default_factory=list)


class LanguageStatus(ContractModel):
    source_language: str
    configured: bool
    enabled: bool
    indexed: bool
    configured_channels: int
    enabled_channels: int
    videos: int
    channels: dict[str, int] = Field(
        default_factory=dict,
        description="Indexed videos by channel ID, with 0 for an enabled channel that has none.",
    )
    segments: int
    occurrences: int
    caption_kinds: dict[str, int]
    analyzer_id: str | None
    analyzer: AnalyzerInfo | None
    morphology_available: bool


class SentenceModelStatus(ContractModel):
    """The optional model that finds sentence ends in captions without punctuation."""

    name: str = ""
    installed: bool = False
    unavailable_reason: str | None = None
    used_by_index: bool = Field(
        default=False, description="Whether the current index was built with it."
    )
    cut_by: dict[str, int] = Field(
        default_factory=dict,
        description=(
            "Indexed caption tracks by what decided where they are cut: their `punctuation`, the "
            "`model`, or simpler rules because the model was missing (`model_missing`). Empty for "
            "an index built before version 0.10."
        ),
    )


class CorpusStatus(ContractModel):
    ready: bool
    error: str | None = None
    package_version: str
    database_schema_version: int | None
    built_at: str | None
    max_ngram: int | None
    analyzer_selection: str | None
    analyzer_id: str | None
    configured_languages: list[str]
    enabled_languages: list[str]
    indexed_languages: list[str]
    languages: list[LanguageStatus]
    videos: int
    segments: int
    occurrences: int
    caption_kinds: dict[str, int]
    channel_mutations_enabled: bool = False
    translation: TranslationServiceStatus = Field(default_factory=TranslationServiceStatus)
    audio: AudioCacheStatus = Field(default_factory=AudioCacheStatus)
    sentence_model: SentenceModelStatus = Field(default_factory=SentenceModelStatus)


class ChannelRecord(ContractModel):
    source_language: str
    section_id: str
    section_name: str
    id: str
    name: str
    url: str
    enabled: bool
    varieties: list[str] | None = None
    regions: list[str] | None = None
    speech_style: list[str] | None = None
    description: str | None = None


class ChannelRemoval(ContractModel):
    channel: ChannelRecord
    videos_deleted: int = Field(description="Cached videos deleted from disk with the channel.")


class ChannelCreate(ContractModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "source_language": "es",
                "section_id": "learning_and_language",
                "id": "example-channel",
                "name": "Example Channel",
                "url": "https://www.youtube.com/@example/videos",
                "enabled": False,
            }
        },
    )

    source_language: str
    section_id: str
    id: str
    name: str
    url: str
    enabled: bool = False
    varieties: list[str] | None = None
    regions: list[str] | None = None
    speech_style: list[str] | None = None
    description: str | None = None


class ChannelUpdate(ContractModel):
    name: str | None = None
    url: str | None = None
    varieties: list[str] | None = None
    regions: list[str] | None = None
    speech_style: list[str] | None = None
    description: str | None = None


class FailureRecord(ContractModel):
    occurred_at: str
    operation: str
    source_language: str | None = None
    channel: str | None = None
    item: str | None = None
    message: str


class Activity(ContractModel):
    operation: str
    started_at: str
    pid: int


class ChannelStatistics(ContractModel):
    source_language: str
    channel_id: str
    channel_name: str
    configured: bool
    enabled: bool
    videos: int
    segments: int
    caption_kinds: dict[str, int]


class LanguageStatistics(ContractModel):
    source_language: str
    videos: int
    segments: int
    caption_kinds: dict[str, int]


class CorpusStatistics(ContractModel):
    generated_at: str
    videos: int
    segments: int
    caption_kinds: dict[str, int]
    languages: list[LanguageStatistics]
    channels: list[ChannelStatistics]
    last_successful_update: str | None
    current_activity: Activity | None
    recent_failures: list[FailureRecord]
    translation_cache: TranslationCacheStatistics = Field(
        default_factory=TranslationCacheStatistics
    )


UpdateStop = Literal["target", "limit", "exhausted", "failed", "refused"]


class LanguageUpdate(ContractModel):
    source_language: str
    downloaded: int
    cached: int = Field(description="Usable videos the language had before this update.")
    failures: int
    complete: bool = Field(
        description=(
            "False when YouTube refused requests before the language was done, or when none of its "
            "channels could be listed. A language still below its target is complete."
        )
    )
    videos: int = Field(default=0, description="Usable videos after this update.")
    target: int | None = Field(default=None, description="Usable videos wanted.")
    stopped: UpdateStop | None = Field(
        default=None,
        description=(
            "Why no more videos were added: the target or this update's limit was reached, the "
            "channels have no more, the language failed, for example because none of its channels "
            "could be listed, or YouTube refused requests."
        ),
    )
    skipped: dict[str, int] = Field(
        default_factory=dict,
        description="New videos passed over although they may have captions, by reason.",
    )
    rechecked: int = Field(default=0, description="Cached videos checked for deletion.")
    unavailable: int = Field(
        default=0, description="Cached videos found to be gone or no longer embeddable."
    )
    audio_requested: int = 0
    audio_downloaded: int = 0
    audio_cached: int = 0
    audio_failed: int = 0
    audio_complete: bool = True
    captions_switched: int = Field(
        default=0,
        description="Cached videos whose creator captions were replaced by automatic ones.",
    )
    captions_refused: dict[str, int] = Field(
        default_factory=dict,
        description="Videos left out because none of their captions can be used, by reason.",
    )


class UpdateSummary(ContractModel):
    started_at: str
    completed_at: str
    successful: bool
    downloaded: int
    cached: int
    failures: int
    languages: list[LanguageUpdate]
    index: dict[str, Any] | None
    with_audio: bool = False
    audio_requested: int = 0
    audio_downloaded: int = 0
    audio_cached: int = 0
    audio_failed: int = 0
    audio_complete: bool = True
    captions_switched: int = Field(
        default=0,
        description="Cached videos whose creator captions were replaced by automatic ones.",
    )
    captions_refused: dict[str, int] = Field(
        default_factory=dict,
        description="Videos left out because none of their captions can be used, by reason.",
    )


CorpusOperationKind = Literal["update", "reindex"]
CorpusOperationState = Literal["queued", "running", "completed", "failed", "interrupted"]


class CorpusOperationRequest(ContractModel):
    operation: CorpusOperationKind = "update"
    target_videos: int | None = Field(
        default=None,
        ge=1,
        description="Usable videos wanted per language, for this update only. "
        "Without it, the service's own setting.",
    )
    acquisition_limit: int | None = Field(
        default=None,
        ge=1,
        description="New videos this update may add, shared between the languages below the "
        "target. Without it, the service's own setting.",
    )

    @model_validator(mode="after")
    def _numbers_are_for_updates(self) -> CorpusOperationRequest:
        if self.operation != "update" and (
            self.target_videos is not None or self.acquisition_limit is not None
        ):
            raise ValueError("target_videos and acquisition_limit are for an update")
        return self


class CorpusOperation(ContractModel):
    """One acquisition-and-index run, or one rebuild of the index, started over HTTP.

    `completed` means the operation ran to its end; whether everything in it succeeded is
    `successful`, because an update that fetched four channels and failed on a fifth has still
    rebuilt the index. `interrupted` is an operation the serving process stopped before it ended.
    """

    operation_id: str
    operation: CorpusOperationKind
    status: CorpusOperationState
    successful: bool | None = None
    target_videos: int | None = Field(
        default=None, description="Usable videos per language this update aims at."
    )
    acquisition_limit: int | None = Field(
        default=None, description="New videos this update may add."
    )
    summary: UpdateSummary | None = None
    index: dict[str, Any] | None = None
    error: str | None = None
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None


class CorpusUpdateLanguage(ContractModel):
    source_language: str
    downloaded: int = Field(description="New videos this update added.")
    videos: int | None = Field(
        default=None, description="Usable videos after it. Null for updates before version 0.10."
    )
    stopped: UpdateStop | None = Field(
        default=None, description="Why no more were added. Null when that was not recorded."
    )


class CorpusUpdate(ContractModel):
    """What one update brought, in the few facts worth keeping for a year."""

    operation_id: str
    status: Literal["completed", "failed", "interrupted"]
    started_at: str
    completed_at: str
    seconds: float
    downloaded: int
    videos: int | None = Field(
        default=None, description="Usable videos in all languages after it. Null when unknown."
    )
    refused: bool = Field(description="YouTube refused requests, so the update stopped early.")
    languages: list[CorpusUpdateLanguage]
    target_videos: int | None = Field(default=None, description="What the update aimed at.")
    acquisition_limit: int | None = Field(
        default=None, description="How many new videos it could add. Null when not recorded."
    )
    error: str | None = Field(default=None, description="Why it failed, if it did.")


class CorpusUpdates(ContractModel):
    target_videos: int = Field(description="What counts for an update started without a number.")
    acquisition_limit: int = Field(
        description="What counts for an update started without a number."
    )
    updates: list[CorpusUpdate] = Field(description="The last year's, newest first.")


class DoctorCheck(ContractModel):
    name: str
    status: Literal["ok", "warning", "error"]
    message: str


class DoctorReport(ContractModel):
    healthy: bool
    checks: list[DoctorCheck]


class ModelRecord(ContractModel):
    language: str
    installed: bool
    processors: list[str]


class ErrorDetail(ContractModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(ContractModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "error": {"code": "invalid_request", "message": "Invalid source language"},
                "request_id": "9c93f7ad-caca-42b8-bb2f-0fa4ced8e06e",
            }
        },
    )

    error: ErrorDetail
    request_id: str
