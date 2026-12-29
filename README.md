# Native Speech Retrieval for Language Learning

[![CI](https://github.com/anton-dergunov/spoken-usage-retrieval/actions/workflows/ci.yml/badge.svg)](https://github.com/anton-dergunov/spoken-usage-retrieval/actions/workflows/ci.yml)

Find **real examples of words and phrases in native speech**, and play the exact video moment where
each one is spoken.

The project builds a searchable corpus from curated YouTube channels, retrieves occurrences of a
target word or phrase, ranks the most useful examples, and returns the precise segments where the
expression is used. It is both a reusable component for a language-learning application and an
experimental platform for information-retrieval work on phrase matching, speech–text alignment, and
example-quality ranking.

![Web demo showing Spanish-speech search results](docs/assets/web-demo.webp)

*Web demo: search results from native Spanish speech with the matching video excerpt.*

## Current state

A working multilingual subtitle-only architecture with an initial Spanish catalogue. No video is
downloaded, and no audio is downloaded unless it is explicitly enabled.

- versioned per-language channel catalogues and caption acquisition via `yt-dlp`. Clips come from the
  captions YouTube recognized from the original speech, which time every word; only Chinese uses
  captions written by the creator, whose word times are estimated from the time of each line;
- timestamp-aware reconstruction of complete utterances from caption events;
- accent-tolerant surface and morphological retrieval of words and contiguous 1–5-word phrases,
  with related word forms enabled by default;
- deterministic ranking that was [tested on judged clips](experiments/ranking-signals/README.md) and can explain every score, cross-video diversification, and a JSON API;
- a React viewer that plays only the relevant excerpt, renders progressive subtitles, and lazily
  adds an optional aligned translation in a caller-selected language.

Not yet: reviewed catalogues beyond Spanish, multilingual forced alignment,
and any learned ranking. Those are the [roadmap](plans/README.md).

## Quick start

Requirements: Python 3.12+, Node.js 22+, [uv](https://docs.astral.sh/uv/), npm, and network
access for the acquisition step.

```bash
uv sync --locked
npm ci --prefix packages/react
npm --prefix packages/react run build
npm ci --prefix web

# Cache captions of 20 new videos from the enabled channels and add them to data/index/corpus.sqlite3.
uv run speech-retrieval update --once --limit 20

# Build and serve the interface at http://localhost:8000.
npm --prefix web run build
uv run speech-retrieval serve --port 8000 --web-dist web/dist
```

The CLI reads a local, ignored `.env` without overriding exported environment variables. To enable
translation, copy `.env.example`, set `GEMINI_API_KEY`, and optionally change the model or advertised
demo languages. With no key, the player uses a directly available authored target-language caption
track when one was acquired, otherwise it remains source-only.

`update --once` is the only quick-start command that contacts YouTube. Its limit counts new videos and is
shared between the enabled languages, so with few videos some languages get one or none. Run it again to add
more: each run goes further back in the channels, until every language has 500 usable videos (`--target`).
It indexes only what changed. Use `reindex` to build the whole index again from the immutable local caption caches. The repository scripts remain
available as compatibility wrappers, but the installed CLI exposes only the stable command set.

The quick start downloads no audio. Search, ranking, and the viewer never require it.

`serve` is API-only unless `--web-dist` is supplied. For frontend development, run it without a web
build and then run `npm --prefix web run dev`; Vite proxies `/api` to port 8000.

### React player and client

The demo consumes the same locally packable [`@spoken-usage-retrieval/react`](packages/react/README.md)
package intended for host applications and the evaluation tool. It exports `SpeechClipPlayer`, the
typed `/api/v1` client, service contract types, and an isolated stylesheet. The host keeps ownership
of dialogs, navigation, routing, and persistence.

Install and verify the package separately before working on the demo:

```bash
npm ci --prefix packages/react
npm --prefix packages/react test
npm --prefix packages/react run build
npm ci --prefix web
```

### Library, CLI, and service

The supported Python surface is importable from the package root and returns immutable typed
models:

```python
from speech_retrieval import Corpus, Settings, create_app

settings = Settings(data_dir="data", catalogue_dir="config/channels")
with Corpus(settings) as corpus:
    response = corpus.search("casas", source_language="es", order="random", seed=42, limit=20)
    clip = corpus.clip(response.results[0].segment_id)

app = create_app(settings)
```

The foreground CLI provides `serve`, `update --once`, `search`, `channels`, `status`, `reindex`,
`models`, `translation-cache`, `audio-cache`, and `doctor`. Every non-server command supports `--json`.
Defaults can be supplied with `SPEECH_RETRIEVAL_*` environment variables and overridden by command
flags.

The public HTTP contract is versioned under `/api/v1`; its checked-in OpenAPI document is
[`docs/openapi-v1.json`](docs/openapi-v1.json). Liveness and readiness are separate at
`/api/v1/health/live` and `/api/v1/health/ready`. Channel mutations are disabled by default. Enable
them explicitly with `SPEECH_RETRIEVAL_ENABLE_CHANNEL_MUTATIONS=true`; a non-loopback service also
requires `SPEECH_RETRIEVAL_OPERATOR_TOKEN`, sent as a bearer token. API errors have a stable
`error.code`, message, and request ID.

### Optional audio

Audio is an opt-in cache layer, not a retrieval dependency. Nothing downloads media unless
`--with-audio` or `SPEECH_RETRIEVAL_WITH_AUDIO=true` is set, and a default acquisition run makes no
media requests and writes no media files.

```bash
# Requires ffmpeg and ffprobe on PATH; check them first.
uv run speech-retrieval doctor --json

# Acquire captions as usual, and one audio-only source for each new video and for cached ones without it.
uv run speech-retrieval update --once --with-audio

# Inspect raw and derived usage by language, channel, and video.
uv run speech-retrieval audio-cache status --json

# Preview a prune, then execute it. Ordinary pruning removes only derived clips.
uv run speech-retrieval audio-cache prune --language es --older-than-days 30
uv run speech-retrieval audio-cache prune --language es --older-than-days 30 --execute

# Deleting the immutable source audio needs a separate, explicit flag.
uv run speech-retrieval audio-cache prune --video-key vid_... --include-raw-audio --execute
```

The acquired provider file is kept exactly as delivered and treated as an immutable input; analysis
clips are 16 kHz mono PCM WAVs derived on demand and keyed by source checksum, requested range,
padding, clamped effective range, and a named preparation version, so a changed conversion contract
can never reuse an old file. Audio failures are recorded in an independent per-video manifest and
never invalidate captions or block the index rebuild; an audio-enabled run that could not acquire
everything it was asked for exits nonzero while still indexing every valid caption.

```python
from speech_retrieval import audio_availability, prepare_clip

record = audio_availability("data", language="es", video_key="vid_...")
if record.ready:
    clip = prepare_clip("data", language="es", video_key="vid_...", start=12.45, end=18.3)
    print(clip.path, clip.sample_rate, clip.duration, clip.preparation_version)
```

Media is far larger than captions: a one-hour source at a typical speech bitrate is tens of
megabytes, and each derived clip costs 32 kB per second. Measure a small sample with
`audio-cache status` before enabling audio across a whole corpus, and prune derived clips you no
longer need.

**Downloading media is a decision the operator has to make, not a default.** YouTube's Terms of
Service restrict downloading and automated access except as the service permits or with prior
permission, and its API developer policies prohibit caching audiovisual content without written
approval. Whether a particular local research use is nonetheless permitted depends on your
jurisdiction, the applicable terms, the copyright and licence of each video, any research or
teaching exception, and any permission from the channel owner. Assess that before enabling audio;
"it is for research" does not settle it. Downloaded audio, full transcripts, and model caches must
never be committed or republished.

### Word forms and optional language models

Morphology works immediately after a normal installation for simplemma-supported languages,
including Spanish, English, Portuguese, French, German, Italian, and Hindi. No model download is
needed. The viewer's **Word forms** selector compares the three retrieval modes:

```python
from speech_retrieval import Corpus, Settings

corpus = Corpus(Settings(data_dir="data"))
corpus.search("casas", source_language="es")  # auto: includes casa, surface matches first
corpus.search("casas", source_language="es", match_mode="exact")
corpus.search("casas", source_language="es", match_mode="lemma")
```

HTTP uses `/api/v1/search?language=es&q=casas&match_mode=auto`. `exact` searches the accent-folded
surface inventory, `lemma` searches dictionary-form sequences, and `auto` combines them. Results
retain original text and offsets and add `match_type`, `matched_surface`, `matched_lemma`,
`token_analysis`, and `analyzer`. `query_analyses` reports candidate lemmas by token, their origin,
and observed frequencies; it does not claim to enumerate every possible meaning.
`totals_by_mode` reports exact, lemma, and deduplicated auto occurrence counts before sentence
selection and the result limit. Exact and lemma totals can overlap.

To hear one country's speakers first, name the variety. Other varieties fill what is left of the limit:

```python
corpus.search("coche", source_language="es", variety="es-MX")  # Mexican speakers first
corpus.search("coche", source_language="es", variety="es-MX", variety_mode="only")
```

The same parameters work over HTTP (`&variety=es-MX`) and in the CLI (`--variety es-MX`). The
preference comes before match quality: a word form said by a Mexican speaker ranks above an exact
match from Spain. `variety_occurrences` reports how many of `total_occurrences` are in the variety.
The variety is an editorial label on the channel, not something detected in the audio, and a channel
with speakers from several countries matches each of them.

Chinese, Japanese, Thai and Korean need the `languages` extra to be split into words:

```bash
uv sync --locked --extra languages
uv run speech-retrieval reindex
```

| Language | With the extra | Without it |
| --- | --- | --- |
| Chinese, Thai | whole words rank before parts of longer words | found by character |
| Japanese | also finds other forms: `食べる` finds `食べました` | found by character, only as typed |
| Korean | finds a word with its particles and other forms: `도서관` finds `도서관에서` | only words standing alone |

Everything else works without it. Chinese matches Traditional and Simplified characters as one.
Vietnamese respects tones when the query has them: `tối` does not find `tôi`, and `toi` finds both.
Arabic ignores vowel marks and removes common prefixes and endings, but does not find irregular plurals
or most other verb forms. The [measurements](experiments/word-search-by-language/README.md) cover 19
languages.

Captions without punctuation, and all Chinese ones, are cut into sentences by a small model that reads the text (565 MB, about 1.3 GB of memory while an index is built). Without it simpler
rules cut them, much less well:

```bash
uv sync --locked --extra languages --extra sentences
uv run speech-retrieval models download-sentences
uv run speech-retrieval reindex
```

Stanza is a heavier alternative with explicitly installed models, preferred where one is present:

```bash
uv sync --locked --extra nlp
uv run speech-retrieval models download ja
uv run speech-retrieval reindex
```

The default model directory is `<data-dir>/models/stanza`. `models download`, `reindex`, and `serve`
accept `--models-dir`; library callers configure it through `Settings`. Downloading a model alone
does not change an existing index: rebuild it to enable that analyzer. To compare Stanza on a
language normally handled by simplemma, use `reindex --analyzer stanza`.
`--analyzer unicode` creates an exact-only baseline; `--analyzer simplemma` explicitly selects the
normal dictionary analyzer. Indexing and search never download models.

Analyzer selection belongs to index creation and applies to every language in that build:

```bash
uv run speech-retrieval reindex --analyzer unicode
uv run speech-retrieval reindex --analyzer simplemma
uv run speech-retrieval reindex --analyzer stanza --models-dir data/models/stanza
```

`auto` remains the default and resolves each language to a locally installed Stanza model, then
simplemma or the splitter of the `languages` extra, then Unicode. The build report and `/api/v1/status` expose `analyzer_selection` plus the resolved
analyzer and compatibility identity for every indexed language. Python and HTTP search requests do
not select another analyzer: they read that language's recorded provenance from the index and reuse
the same implementation automatically. Search responses expose the resolved `query_analyzer`.

Without usable morphology, `auto` returns surface matches and `morphology_available: false` with
an explanation. Explicit `lemma` raises `UnsupportedAnalysisError`; HTTP returns 400 with
`detail.code: "unsupported_analysis"` and `detail.message`. Incompatible schema or analysis versions
return a rebuild requirement (HTTP 503). This exact-only fallback applies when indexing selected and
recorded Unicode. If an existing index records another analyzer but that package or model is no
longer available to the server, every search returns HTTP 503 rather than silently analyzing the
query differently. Restore the recorded analyzer or rebuild explicitly with a lighter choice.
Indexes built before schema 7 must be rebuilt from versioned caption caches.
Raw acquisition files remain unchanged.

### Lazy translation and cache warming

Opening a clip in the demo first requests a complete literal-leaning translation, then independently
aligns stable lexical token IDs in the fixed source and target strings. Both stages are stored in
`data/derived/translations.sqlite3`, independently of the search index, and reused across requests
and reindexing. The API accepts any valid BCP-47 target; the configured language list only controls
the demo selector.

`POST /api/v1/clips/{segment_id}/translations` starts one job. A host can warm up to 50 explicitly
selected clips with `POST /api/v1/translation-batches`; status and cancellation routes are in the
checked-in OpenAPI document. Inspect or deliberately prune derived entries with:

```bash
uv run speech-retrieval translation-cache status
uv run speech-retrieval translation-cache list --target-language ru
uv run speech-retrieval translation-cache prune --target-language ru
uv run speech-retrieval translation-cache prune --older-than-days 30
```

Cache warming uses the same coalescing scheduler as interactive requests and never translates the
whole corpus implicitly.

The alignment result is a many-to-many token graph. Repeated spellings have different IDs, and
one-to-many, many-to-one, reordered, and noncontiguous edges are legal. Hover or focus explores
links in either direction; click/tap pins them. Playback highlights target neighbors of currently
timed source tokens, but one whole-sentence timing unit produces no automatic target highlight. A
valid translation stays visible when alignment fails, and its retry reuses the translation rather
than generating it again. The [multilingual evaluation report](experiments/target-language-word-alignment/README.md)
documents prompt selection, held-out AER/F1, full-pipeline translation review, failures, and prior work.

The index stores each surface or lemma token once with its position inside a segment. Phrase lookup
finds the first token and verifies successive positions in the same stream, deriving the occurrence
and highlight from the first and last character offsets. It supports the same one-to-five-token
exact, lemma, and automatic searches without storing every phrase as a separate key.

Simplemma supplies neither POS nor morphological features, so those fields are nullable. It can
miss inflections or choose an unintended lemma; related forms are candidates, not proof of the same
meaning. See the [measured performance and limitations](experiments/morphological-retrieval/README.md).

### Tests

```bash
uv sync --locked --extra dev
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run speech-retrieval smoke
npm --prefix packages/react test
npm --prefix packages/react run build
npm --prefix packages/react run verify:pack
npm --prefix web run test
npm --prefix web run build
```

The smoke command builds and queries a temporary synthetic corpus, exercises the JSON API, and uses
no network, API key, model download, or local `data/` directory.
The normal suite mocks Stanza and skips real CJK integration unless the `nlp` extra and local
models are available. Set `SPEECH_RETRIEVAL_TEST_MODELS_DIR` to test models in a custom directory;
then run `uv run pytest tests/test_stanza_analysis.py -rs`. Tests never download weights.

## How it works

```text
channel catalogue → discovery → caption cache → segmentation → index → retrieval → ranking → viewer
```

Acquired captions are immutable; segmentation, indexes, and everything downstream are rebuildable.
Acquisition, corpus representation, retrieval, ranking, and presentation stay separate, so the
pipeline is usable as a library and service without the demo.

Segments are complete utterances rather than caption cues: caption events are accumulated and closed
at the end of a sentence, a change of speaker, or a hard duration/token limit, and the reason
is kept because a segment that ended at punctuation is better evidence than one that hit the limit.
Where captions have no punctuation, a small model and the pauses say where a sentence ends.
Sound labels such as `[music]` stay visible, but words inside them are never found.

The reasoning behind these choices, the measured baseline from the first real corpus run, the known
constraints, and the open research questions are in [`docs/design.md`](docs/design.md).

## Corpus configuration

The versioned Spanish catalogue is [`config/channels/es.json`](config/channels/es.json). It preserves
all 24 curated sources and marks the four executable MVP channels as enabled. A draft Chinese
catalogue, [`config/channels/zh.json`](config/channels/zh.json), uses the same schema; every catalogue
is a canonical BCP-47 filename under `config/channels/`. The schema, the curation rules and the
language tracker are in [`docs/channel-catalogues.md`](docs/channel-catalogues.md).

Source selection optimizes linguistic diversity rather than volume: street interviews, unscripted
conversation, podcasts, travel, documentary, educational material, scripted comedy, and journalism,
across several regional varieties.

## Data and licensing

Project-authored code, documentation, and synthetic test fixtures are licensed under the
[MIT License](LICENSE). Captions, videos, audio, datasets, and models obtained from third parties
retain their own copyrights and license terms; the project license does not grant permission to
redistribute them.

Generated corpus data stays local and untracked by default:

```text
data/
├── raw/corpora/<language>/<video-key>/<track-id>/
│                                  # acquired metadata and captions; immutable inputs
├── raw/corpora/<language>/<video-key>/audio/
│                                  # optional immutable source audio and its own manifest
├── derived/audio/clips/<language>/<video-key>/<clip-key>/
│                                  # rebuildable 16 kHz mono PCM analysis clips
├── index/corpus.sqlite3         # rebuildable search index
└── reports/                     # acquisition and index-build reports
```

The multilingual cache and index carry explicit schema versions. Pre-version local data is not read;
rerun acquisition and rebuild the disposable index after upgrading. A small fixture, dataset, label
set, report, or model artifact may be deliberately published when redistribution is permitted, its
size is reasonable, and it materially improves reproducibility. Its source, license, and purpose
must be documented alongside it. Credentials, cookies, tokens, and personal environment files must
never be committed.

## Documentation

- [`docs/design.md`](docs/design.md) — architecture, design decisions, measured baseline, known
  constraints, open questions.
- [`docs/hosting.md`](docs/hosting.md) — running the service beside a host application.
- [`docs/channel-catalogues.md`](docs/channel-catalogues.md) — the channel catalogue schema,
  curation rules, and which languages have one.
- [`plans/README.md`](plans/README.md) — the roadmap of open work: measurement, ranking, scale and
  release, plus catalogues for more languages.
- [`experiments/index.md`](experiments/index.md) — dated, reproducible experiments and their
  findings, including negative results.
