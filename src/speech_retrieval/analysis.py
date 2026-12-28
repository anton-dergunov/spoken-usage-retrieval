"""Versioned text analysis. Importing this module never loads models or uses the network."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import warnings
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Protocol

from .catalogue import canonical_language
from .text import TOKENIZER_ID, normalize_token, to_simplified, tokens_with_spans


class UnsupportedAnalysisError(ValueError):
    """The requested language has no usable local morphological analyzer."""


class IncompatibleAnalyzerError(RuntimeError):
    """Query analysis would differ from the analysis stored in the index."""


class InvalidAnalysisError(ValueError):
    """An analyzer returned annotations that cannot be mapped to source text."""


@dataclass(frozen=True)
class AnalyzerProvenance:
    name: str
    language: str
    package_version: str
    model_version: str | None
    settings: dict[str, Any]

    @property
    def identity(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return f"{self.name}:{hashlib.sha256(payload.encode()).hexdigest()[:20]}"

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "identity": self.identity}


@dataclass(frozen=True)
class AnalyzedToken:
    surface: str
    normalized: str
    start: int
    end: int
    lemma: str | None = None
    upos: str | None = None
    features: dict[str, str] | None = None
    # Expanded words can share the span of an indivisible source token (e.g. "al").
    word: str | None = None
    shared_span: bool = False


@dataclass(frozen=True)
class Analysis:
    tokens: tuple[AnalyzedToken, ...]
    provenance: AnalyzerProvenance

    def validate(self, text: str) -> Analysis:
        previous: AnalyzedToken | None = None
        for token in self.tokens:
            if not (0 <= token.start < token.end <= len(text)):
                raise InvalidAnalysisError(f"Invalid token span {token.start}:{token.end}")
            if token.normalized != normalize_token(token.surface, self.provenance.language):
                raise InvalidAnalysisError(f"Invalid normalized surface at {token.start}")
            if text[token.start : token.end] != token.surface:
                raise InvalidAnalysisError(f"Token surface differs from source at {token.start}")
            if previous and token.start < previous.end:
                if not (
                    token.shared_span
                    and previous.shared_span
                    and (token.start, token.end) == (previous.start, previous.end)
                ):
                    raise InvalidAnalysisError(f"Overlapping or unordered span at {token.start}")
            previous = token
        return self

    def as_dict(self) -> dict[str, Any]:
        return {
            "tokens": [asdict(token) for token in self.tokens],
            "analyzer": self.provenance.as_dict(),
        }


class TextAnalyzer(Protocol):
    provenance: AnalyzerProvenance
    morphology_available: bool
    unavailable_reason: str | None

    def analyze(self, text: str) -> Analysis: ...


def usable_lemma(value: str | None, language: str = "") -> str | None:
    if not value or value == "_" or not value.strip():
        return None
    return normalize_token(value, language)


class UnicodeAnalyzer:
    morphology_available = False

    def __init__(self, language: str, reason: str | None = None):
        self.provenance = AnalyzerProvenance(
            "unicode", language, "1", None, {"tokenizer": TOKENIZER_ID}
        )
        self.unavailable_reason: str | None = (
            reason or "This index uses surface-only Unicode analysis."
        )

    def analyze(self, text: str) -> Analysis:
        return Analysis(
            tuple(
                AnalyzedToken(token.text, token.normalized, token.start, token.end)
                for token in tokens_with_spans(text, self.provenance.language)
            ),
            self.provenance,
        ).validate(text)


class SimplemmaAnalyzer:
    morphology_available = True
    unavailable_reason: str | None = None

    def __init__(self, language: str):
        import simplemma

        self.language = language.split("-")[0]
        self._lemmatize = simplemma.lemmatize
        self.provenance = AnalyzerProvenance(
            "simplemma",
            language,
            version("simplemma"),
            None,
            {"tokenizer": TOKENIZER_ID, "greedy": False, "adapter_version": 1},
        )

    def _lower(self, word: str) -> str:
        if self.language == "tr":
            word = word.replace("I", "ı").replace("İ", "i")
        return word.casefold()

    def analyze(self, text: str) -> Analysis:
        return Analysis(
            tuple(
                AnalyzedToken(
                    token.text,
                    token.normalized,
                    token.start,
                    token.end,
                    usable_lemma(
                        self._lemmatize(self._lower(token.text), lang=self.language, greedy=False)
                    ),
                )
                for token in tokens_with_spans(text)
            ),
            self.provenance,
        ).validate(text)


def _stanza_language(language: str) -> str:
    if language == "zh-Hant" or language.startswith("zh-Hant-"):
        return "zh-hant"
    return {"zh": "zh-hans"}.get(language.split("-")[0], language.split("-")[0])


def _stanza_resources(models_dir: Path, language: str) -> tuple[str, dict, dict]:
    try:
        resources = json.loads((models_dir / "resources.json").read_text())
        key = _stanza_language(language)
        entry = resources.get(key, {})
        while "alias" in entry:
            key = entry["alias"]
            entry = resources.get(key, {})
        # Use explicit processor packages: no parser, NER or transformer pipelines.
        available_packages = entry.get("packages", {})
        packages = available_packages.get("default_fast", available_packages.get("default", {}))
        processors = {
            name: packages[name] for name in ("tokenize", "mwt", "pos", "lemma") if name in packages
        }
        if not all(name in processors for name in ("tokenize", "pos", "lemma")):
            raise ValueError("No compatible tokenize/POS/lemma package")
        return key, entry, processors
    except (OSError, ValueError, KeyError) as error:
        raise UnsupportedAnalysisError(
            f"No local Stanza resources for {language}. Run: speech-retrieval models download {language}"
        ) from error


class StanzaAnalyzer:
    morphology_available = True
    unavailable_reason: str | None = None

    def __init__(self, language: str, models_dir: Path):
        try:
            import stanza
            from stanza.resources.common import DEFAULT_RESOURCES_VERSION
        except ImportError as error:
            raise UnsupportedAnalysisError(
                "Install the nlp extra to use Stanza: uv sync --extra nlp"
            ) from error
        key, resources, processors = _stanza_resources(models_dir, language)
        try:
            self.pipeline = stanza.Pipeline(
                lang=key,
                dir=str(models_dir),
                processors=processors,
                package=None,
                download_method=None,
                use_gpu=False,
                verbose=False,
                tokenize_batch_size=32,
                pos_batch_size=256,
                lemma_batch_size=256,
            )
        except (FileNotFoundError, OSError, ValueError) as error:
            raise UnsupportedAnalysisError(
                f"Stanza models for {language} are missing or unusable. "
                f"Run: speech-retrieval models download {language} --models-dir {models_dir}"
            ) from error
        self._lock = threading.Lock()
        # Record upstream resource metadata, including model checksums, without a new registry.
        model_resources = {
            name: resources.get(name, {}).get(package) for name, package in processors.items()
        }
        self.provenance = AnalyzerProvenance(
            "stanza",
            language,
            version("stanza"),
            DEFAULT_RESOURCES_VERSION,
            {
                "processors": processors,
                "resources": model_resources,
                "adapter_version": 1,
                "use_gpu": False,
                "tokenize_batch_size": 32,
                "pos_batch_size": 256,
                "lemma_batch_size": 256,
            },
        )

    def analyze(self, text: str) -> Analysis:
        with self._lock:
            document = self.pipeline(text)
        tokens = []
        for sentence in document.sentences:
            for parent in sentence.tokens:
                words = [word for word in parent.words if word.upos not in ("PUNCT", "SYM")]
                for word in words:
                    start, end = getattr(word, "start_char", None), getattr(word, "end_char", None)
                    shared = len(parent.words) > 1
                    if shared or start is None or end is None:
                        start, end = (
                            getattr(parent, "start_char", None),
                            getattr(parent, "end_char", None),
                        )
                    if not isinstance(start, int) or not isinstance(end, int):
                        raise InvalidAnalysisError("Stanza returned a token without source offsets")
                    if not shared and text[start:end] != word.text:
                        raise InvalidAnalysisError(
                            f"Stanza word differs from source span {start}:{end}"
                        )
                    features = (
                        dict(part.split("=", 1) for part in word.feats.split("|"))
                        if word.feats and word.feats != "_"
                        else None
                    )
                    tokens.append(
                        AnalyzedToken(
                            text[start:end],
                            normalize_token(text[start:end], self.provenance.language),
                            start,
                            end,
                            usable_lemma(word.lemma, self.provenance.language),
                            word.upos,
                            features,
                            word.text,
                            shared,
                        )
                    )
        return Analysis(tuple(tokens), self.provenance).validate(text)


class WordAnalyzer:
    """An analyzer over a library that splits one language into words.

    `package` is the distribution whose version decides whether an index can still be searched.
    """

    package: str
    data_package: str | None = None
    morphology_available = False
    unavailable_reason: str | None = None

    def __init__(self, language: str):
        self.language = language
        self._lock = threading.Lock()
        try:
            self._load()
            package_version = version(self.package)
            data_version = version(self.data_package) if self.data_package else None
        except (ImportError, PackageNotFoundError) as error:
            raise UnsupportedAnalysisError(
                f"Install the languages extra to split {language} into words: "
                "pip install 'spoken-usage-retrieval[languages]'"
            ) from error
        self.provenance = AnalyzerProvenance(
            self.package,
            language,
            package_version,
            data_version,
            {"tokenizer": TOKENIZER_ID, "adapter_version": 1},
        )

    def _load(self) -> None:
        raise NotImplementedError

    def _words(self, text: str) -> Iterable[tuple[int, int, str | None, str | None]]:
        """Each word's start, end, dictionary form and part of speech."""
        raise NotImplementedError

    def analyze(self, text: str) -> Analysis:
        # The libraries do not promise that one instance may be used from several threads.
        with self._lock:
            words = list(self._words(text))
        return Analysis(
            tuple(
                AnalyzedToken(
                    text[start:end],
                    normalize_token(text[start:end], self.language),
                    start,
                    end,
                    usable_lemma(lemma, self.language),
                    upos,
                )
                for start, end, lemma, upos in words
                if any(char.isalnum() for char in text[start:end])
            ),
            self.provenance,
        ).validate(text)


class JiebaAnalyzer(WordAnalyzer):
    package = "jieba"
    unavailable_reason = "Chinese words do not change form, so there are no lemmas to match."

    def _load(self) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # Its regular expressions predate raw strings.
            import jieba

        jieba.setLogLevel("ERROR")
        self._tokenizer = jieba.Tokenizer()
        self._tokenizer.initialize()

    def _words(self, text: str) -> Iterable[tuple[int, int, None, None]]:
        # Its dictionary is mostly Simplified.
        for _, start, end in self._tokenizer.tokenize(to_simplified(text)):
            yield start, end, None, None


class ThaiAnalyzer(WordAnalyzer):
    package = "pythainlp"
    unavailable_reason = "Thai words do not change form, so there are no lemmas to match."

    def _load(self) -> None:
        from pythainlp.tokenize import word_tokenize

        self._tokenize = word_tokenize

    def _words(self, text: str) -> Iterable[tuple[int, int, None, None]]:
        end = 0
        for word in self._tokenize(
            text, engine="newmm", keep_whitespace=True, join_broken_num=False
        ):
            start = text.find(word, end)
            if start < 0:
                raise InvalidAnalysisError("A Thai word differs from its source text")
            end = start + len(word)
            yield start, end, None, None


class SudachiAnalyzer(WordAnalyzer):
    """Japanese words, a verb or adjective together with its endings: 食べました is one, 食べる."""

    package = "SudachiPy"
    data_package = "SudachiDict-core"
    morphology_available = True

    _INFLECTED = {"動詞", "形容詞", "助動詞"}
    _ENDINGS = {"て", "で", "ば", "ちゃ", "じゃ", "たり", "だり", "ながら"}

    def _load(self) -> None:
        from sudachipy import Dictionary, SplitMode

        self._tokenizer = Dictionary(dict="core").tokenizer(mode=SplitMode.C)

    def _words(self, text: str) -> Iterable[tuple[int, int, str | None, str | None]]:
        words: list[tuple[int, int, str | None, str | None]] = []
        for item in self._tokenizer.tokenize(text):
            start, end = item.begin(), item.end()
            pos = item.part_of_speech()
            ending = pos[0] == "助動詞" or (
                pos[1] == "接続助詞" and item.surface() in self._ENDINGS
            )
            if words and ending and words[-1][1] == start and words[-1][3] in self._INFLECTED:
                words[-1] = (words[-1][0], end, *words[-1][2:])
            elif end > start:
                words.append((start, end, item.dictionary_form(), pos[0]))
        return words


class KiwiAnalyzer(WordAnalyzer):
    """Korean words without their particles, a verb together with its endings: 걸었어요 is 걷다."""

    package = "kiwipiepy"
    data_package = "kiwipiepy-model"
    morphology_available = True

    def _load(self) -> None:
        from kiwipiepy import Kiwi

        self._tokenizer = Kiwi(num_workers=1)

    def _words(self, text: str) -> Iterable[tuple[int, int, str | None, str | None]]:
        words: list[tuple[int, int, str | None, str | None]] = []
        for item in self._tokenizer.tokenize(text):
            tag, start, end = str(item.tag), item.start, item.start + item.len
            if tag.startswith("E"):
                # An ending can share its syllable with the stem: 깼 is 깨 and 었.
                if words and words[-1][1] >= start and (words[-1][3] or "").startswith(("V", "XS")):
                    words[-1] = (words[-1][0], max(end, words[-1][1]), *words[-1][2:])
                continue
            if tag.startswith("J"):
                continue
            start = max(start, words[-1][1] if words else 0)
            if end > start:
                words.append((start, end, item.lemma, tag))
        return words


class ArabicAnalyzer:
    """Arabic words reduced to a base by removing attached words and endings.

    Written Arabic joins "and", "in", "the" and "my" to the word they belong to. Rules undo that for
    most nouns. Irregular plurals and most verb forms need a dictionary, which this does not have.
    """

    name = "arabic-affixes"
    morphology_available = True
    unavailable_reason: str | None = None

    # An ending goes only when three letters remain, which most roots have: with two, مع (with) and
    # معين (specific) came out the same.
    _PREFIX_RE = re.compile("^(?:[وف]?(?:[بك]?ال|لل)(?=.{2})|و(?=.{3})|ف(?=.{4}))")
    _SUFFIX_RE = re.compile(
        "(?<=.{3})(?:هما|كما|تها|تهم|ها|هم|هن|كم|نا|ات|ون|ين|ان|تي|تك|ته|ه|ي|ا)$"
    )

    def __init__(self, language: str):
        self.provenance = AnalyzerProvenance(
            self.name, language, "1", None, {"tokenizer": TOKENIZER_ID}
        )

    def _base(self, normalized: str) -> str:
        return self._SUFFIX_RE.sub("", self._PREFIX_RE.sub("", normalized))

    def analyze(self, text: str) -> Analysis:
        return Analysis(
            tuple(
                AnalyzedToken(
                    token.text,
                    token.normalized,
                    token.start,
                    token.end,
                    self._base(token.normalized),
                )
                for token in tokens_with_spans(text)
            ),
            self.provenance,
        ).validate(text)


# What `auto` uses for a language when no Stanza model is installed, by the name an index records.
_LANGUAGE_ANALYZERS: dict[str, tuple[str, type[WordAnalyzer] | type[ArabicAnalyzer]]] = {
    "zh": ("jieba", JiebaAnalyzer),
    "ja": ("SudachiPy", SudachiAnalyzer),
    "th": ("pythainlp", ThaiAnalyzer),
    "ko": ("kiwipiepy", KiwiAnalyzer),
    "ar": (ArabicAnalyzer.name, ArabicAnalyzer),
}


_initialization_lock = threading.RLock()


def get_analyzer(
    language: str, selection: str = "auto", models_dir: str = "data/models/stanza"
) -> TextAnalyzer:
    with _initialization_lock:
        result = _cached_analyzer(
            canonical_language(language), selection, str(Path(models_dir).resolve())
        )
    if isinstance(result, UnsupportedAnalysisError):
        raise UnsupportedAnalysisError(str(result))
    return result


def clear_analyzer_cache() -> None:
    with _initialization_lock:
        _cached_analyzer.cache_clear()


@lru_cache(maxsize=32)
def _cached_analyzer(
    language: str, selection: str = "auto", models_dir: str = "data/models/stanza"
) -> TextAnalyzer | UnsupportedAnalysisError:
    language_name, language_analyzer = _LANGUAGE_ANALYZERS.get(language.split("-")[0], ("", None))
    if language_analyzer is not None and selection == language_name:
        try:
            return language_analyzer(language)
        except UnsupportedAnalysisError as error:
            return error
    if selection not in ("auto", "unicode", "simplemma", "stanza"):
        raise ValueError(f"Unknown analyzer: {selection}")
    if selection == "unicode":
        return UnicodeAnalyzer(language)
    if selection == "auto":
        try:
            return get_analyzer(language, "stanza", models_dir)
        except UnsupportedAnalysisError as stanza_error:
            from simplemma.strategies.dictionaries.dictionary_factory import SUPPORTED_LANGUAGES

            if language.split("-")[0] in SUPPORTED_LANGUAGES:
                return get_analyzer(language, "simplemma", models_dir)
            if language_analyzer is None:
                return UnicodeAnalyzer(language, str(stanza_error))
            try:
                return get_analyzer(language, language_name, models_dir)
            except UnsupportedAnalysisError as language_error:
                return UnicodeAnalyzer(language, str(language_error))
    if selection == "simplemma":
        from simplemma.strategies.dictionaries.dictionary_factory import SUPPORTED_LANGUAGES

        if language.split("-")[0] in SUPPORTED_LANGUAGES:
            return SimplemmaAnalyzer(language)
        return UnsupportedAnalysisError(f"simplemma does not support {language}")
    try:
        return StanzaAnalyzer(language, Path(models_dir))
    except UnsupportedAnalysisError as error:
        return error


def check_recorded_version(record: dict[str, Any]) -> None:
    """Whether the package that built an index is the one installed now. Loads nothing."""
    if record["name"] not in ("unicode", ArabicAnalyzer.name):
        try:
            installed_version = version(record["name"])
        except PackageNotFoundError as error:
            raise UnsupportedAnalysisError(
                f"Install {record['name']} to use this index's morphology"
            ) from error
        if installed_version != record["package_version"]:
            raise IncompatibleAnalyzerError(
                "Analyzer package version changed; rebuild the corpus index"
            )


def recorded_analyzer(record: dict[str, Any], models_dir: Path) -> TextAnalyzer:
    check_recorded_version(record)
    analyzer = get_analyzer(record["language"], record["name"], str(models_dir))
    if analyzer.provenance.identity != record["identity"]:
        raise IncompatibleAnalyzerError(
            "Analyzer version or settings changed; rebuild the corpus index"
        )
    return analyzer


def download_models(language: str, models_dir: Path) -> dict[str, Any]:
    language = canonical_language(language)
    try:
        import stanza
        from stanza.resources.common import download_resources_json
    except ImportError as error:
        raise UnsupportedAnalysisError(
            "Install the nlp extra first: uv sync --extra nlp"
        ) from error
    models_dir.mkdir(parents=True, exist_ok=True)
    download_resources_json(str(models_dir))
    key, _, processors = _stanza_resources(models_dir, language)
    stanza.download(lang=key, model_dir=str(models_dir), processors=processors, package=None)
    clear_analyzer_cache()
    analyzer = get_analyzer(language, "stanza", str(models_dir.resolve()))
    return {"models_dir": str(models_dir), "analyzer": analyzer.provenance.as_dict()}


def list_models(models_dir: Path) -> list[dict[str, Any]]:
    """List locally present Stanza language resources without loading a model."""
    try:
        resources = json.loads((models_dir / "resources.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    results = []
    for directory in sorted(path for path in models_dir.iterdir() if path.is_dir()):
        language = directory.name
        entry = resources.get(language, {})
        processors = sorted(
            child.name
            for child in directory.iterdir()
            if child.is_dir() and any(child.glob("*.pt"))
        )
        if entry or processors:
            results.append(
                {"language": language, "installed": bool(processors), "processors": processors}
            )
    return results
