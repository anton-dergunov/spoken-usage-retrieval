from __future__ import annotations

import os
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from .alignment import ALIGNMENT_PROFILES
from .sentence_model import default_folder


def _boolean(value: str) -> bool:
    normalized = value.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"expected a boolean, got {value!r}")


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime configuration shared by the library, CLI, and HTTP service."""

    data_dir: Path = Path("data")
    catalogue_dir: Path = Path("config/channels")
    models_dir: Path | None = None
    web_dist: Path | None = None
    host: str = "127.0.0.1"
    port: int = 8000
    enable_channel_mutations: bool = False
    operator_token: str | None = field(default=None, repr=False)
    #: Usable videos per enabled language. An update stops adding to a language that has them.
    target_videos: int = 500
    #: New videos per update, shared between the languages that are below the target.
    acquisition_limit: int = 100
    #: How far back in a channel an update may go, in videos.
    scan_limit: int = 500
    with_audio: bool = False
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    max_ngram: int = 5
    analyzer: str = "auto"
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    max_search_limit: int = 50
    max_suggestion_limit: int = 30
    max_query_length: int = 200
    max_json_body_bytes: int = 65_536
    recent_failure_limit: int = 20
    gemini_api_key: str | None = field(default=None, repr=False)
    translation_model: str = "gemini-3.1-flash-lite"
    translation_timeout_seconds: float = 30.0
    translation_concurrency: int = 4
    translation_target_languages: tuple[str, ...] = ("en", "ru")
    default_target_language: str = "en"
    #: Which family of alignment checkpoints to use. "mms" is one non-commercial model that
    #: covers every language; "permissive" is a per-language Apache-2.0 checkpoint and is
    #: unavailable for languages with no mapping.
    alignment_profile: str = "mms"
    #: Refusing non-commercial models makes the permissive profile the only usable one. A host
    #: that must stay commercially clean sets this to false and gets an explicit unavailable
    #: state for uncovered languages rather than a silent fallback.
    alignment_allow_non_commercial: bool = True
    #: "" selects MPS, CUDA, or CPU automatically.
    alignment_device: str = ""
    #: Cap the thread count when aligning, so background work leaves the machine usable.
    alignment_threads: int = 0
    #: The model that cuts captions without punctuation. By default `models/sentences` under
    #: `data_dir`; an image that carries the model needs a folder outside its data volume.
    sentence_model_dir: Path | None = None
    #: More threads make a build faster and search during it slower.
    sentence_model_threads: int = 2

    def __post_init__(self) -> None:
        for name in ("data_dir", "catalogue_dir"):
            object.__setattr__(self, name, Path(getattr(self, name)))
        if self.models_dir is not None:
            object.__setattr__(self, "models_dir", Path(self.models_dir))
        if self.sentence_model_dir is not None:
            object.__setattr__(self, "sentence_model_dir", Path(self.sentence_model_dir))
        if self.sentence_model_threads < 1:
            raise ValueError("sentence_model_threads must be at least 1")
        if self.web_dist is not None:
            object.__setattr__(self, "web_dist", Path(self.web_dist))
        if not 1 <= self.port <= 65_535:
            raise ValueError("port must be between 1 and 65535")
        if self.target_videos < 1 or self.acquisition_limit < 1 or self.scan_limit < 1:
            raise ValueError("target, acquisition and scan limits must be at least 1")
        if not 1 <= self.max_ngram <= 8:
            raise ValueError("max_ngram must be between 1 and 8")
        if self.analyzer not in {"auto", "unicode", "simplemma", "stanza"}:
            raise ValueError("analyzer must be auto, unicode, simplemma, or stanza")
        if not 1 <= self.max_search_limit <= 50:
            raise ValueError("max_search_limit must be between 1 and 50")
        if not 1 <= self.max_suggestion_limit <= 30:
            raise ValueError("max_suggestion_limit must be between 1 and 30")
        if self.max_query_length < 1 or self.max_json_body_bytes < 1:
            raise ValueError("request limits must be positive")
        if self.recent_failure_limit < 1:
            raise ValueError("recent_failure_limit must be positive")
        if not self.ffmpeg_path.strip() or not self.ffprobe_path.strip():
            raise ValueError("ffmpeg_path and ffprobe_path must not be empty")
        if not self.translation_model.strip():
            raise ValueError("translation_model must not be empty")
        if self.translation_timeout_seconds <= 0:
            raise ValueError("translation_timeout_seconds must be positive")
        if not 1 <= self.translation_concurrency <= 32:
            raise ValueError("translation_concurrency must be between 1 and 32")
        from .catalogue import canonical_language

        languages = tuple(canonical_language(item) for item in self.translation_target_languages)
        if not languages or len(set(languages)) != len(languages):
            raise ValueError("translation_target_languages must contain unique language tags")
        object.__setattr__(self, "translation_target_languages", languages)
        if self.alignment_profile not in ALIGNMENT_PROFILES:
            raise ValueError(f"alignment_profile must be one of {', '.join(ALIGNMENT_PROFILES)}")
        default_language = canonical_language(self.default_target_language)
        if default_language not in languages:
            raise ValueError("default_target_language must be advertised")
        object.__setattr__(self, "default_target_language", default_language)

    @property
    def resolved_models_dir(self) -> Path:
        return Path(self.models_dir or self.data_dir / "models" / "stanza").resolve()

    @property
    def resolved_sentence_model_dir(self) -> Path:
        return Path(self.sentence_model_dir or default_folder(self.data_dir)).resolve()

    @classmethod
    def from_env(cls, prefix: str = "SPEECH_RETRIEVAL_") -> Settings:
        converters: dict[str, Any] = {
            "data_dir": Path,
            "catalogue_dir": Path,
            "models_dir": Path,
            "web_dist": Path,
            "host": str,
            "port": int,
            "enable_channel_mutations": _boolean,
            "operator_token": str,
            "target_videos": int,
            "acquisition_limit": int,
            "scan_limit": int,
            "with_audio": _boolean,
            "ffmpeg_path": str,
            "ffprobe_path": str,
            "max_ngram": int,
            "analyzer": str,
            "cors_origins": lambda value: tuple(
                item.strip() for item in value.split(",") if item.strip()
            ),
            "max_search_limit": int,
            "max_suggestion_limit": int,
            "max_query_length": int,
            "max_json_body_bytes": int,
            "recent_failure_limit": int,
            "gemini_api_key": str,
            "translation_model": str,
            "translation_timeout_seconds": float,
            "translation_concurrency": int,
            "translation_target_languages": lambda value: tuple(
                item.strip() for item in value.split(",") if item.strip()
            ),
            "default_target_language": str,
            "alignment_profile": str,
            "alignment_allow_non_commercial": _boolean,
            "alignment_device": str,
            "alignment_threads": int,
            "sentence_model_dir": Path,
            "sentence_model_threads": int,
        }
        values: dict[str, Any] = {}
        for item in fields(cls):
            variable = prefix + item.name.upper()
            if variable not in os.environ:
                continue
            raw = os.environ[variable]
            if item.name in {"models_dir", "sentence_model_dir", "web_dist"} and not raw.strip():
                values[item.name] = None
            else:
                try:
                    values[item.name] = converters[item.name](raw)
                except (TypeError, ValueError) as error:
                    raise ValueError(f"invalid {variable}: {error}") from error
        if "gemini_api_key" not in values and os.environ.get("GEMINI_API_KEY"):
            values["gemini_api_key"] = os.environ["GEMINI_API_KEY"]
        if "translation_model" not in values and os.environ.get("GEMINI_MODEL"):
            values["translation_model"] = os.environ["GEMINI_MODEL"]
        return cls(**values)

    def with_overrides(self, **values: Any) -> Settings:
        return replace(self, **values)
