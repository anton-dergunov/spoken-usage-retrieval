# Using it

Installing the project, building a corpus, and the ways to call it: the command line, Python, HTTP and
the React player. To run it as a service beside another application, see [hosting.md](hosting.md).

## Install and build a corpus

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
[translation](translation.md), copy `.env.example`, set `GEMINI_API_KEY`, and optionally change the model or advertised
demo languages. With no key, the player uses a directly available authored target-language caption
track when one was acquired, otherwise it remains source-only.

`update --once` is the only command here that contacts YouTube. Its limit counts new videos and is
shared between the enabled languages, so with few videos some languages get one or none. Run it again to add
more: each run goes further back in the channels, until every language has 500 usable videos (`--target`).
It indexes only what changed. Use `reindex` to build the whole index again from the immutable local caption caches. The repository scripts remain
available as compatibility wrappers, but the installed CLI exposes only the stable command set.

This downloads no audio. Search, ranking, and the viewer never require it; see [audio.md](audio.md).

`serve` is API-only unless `--web-dist` is supplied. For frontend development, run it without a web
build and then run `npm --prefix web run dev`; Vite proxies `/api` to port 8000.

## Library, CLI, and service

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
[`openapi-v1.json`](openapi-v1.json). Liveness and readiness are separate at
`/api/v1/health/live` and `/api/v1/health/ready`. Channel mutations are disabled by default. Enable
them explicitly with `SPEECH_RETRIEVAL_ENABLE_CHANNEL_MUTATIONS=true`; a non-loopback service also
requires `SPEECH_RETRIEVAL_OPERATOR_TOKEN`, sent as a bearer token. API errors have a stable
`error.code`, message, and request ID.

## React player and client

The demo consumes the same locally packable [`@spoken-usage-retrieval/react`](../packages/react/README.md)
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

## Which channels

Each language has a catalogue of curated channels under [`config/channels/`](../config/channels/), named by its
BCP-47 code, and a channel is used when it is marked as enabled. The schema, the curation rules and
the state of each language are in [`channel-catalogues.md`](channel-catalogues.md).

Source selection optimizes linguistic diversity rather than volume: street interviews, unscripted
conversation, podcasts, travel, documentary, educational material, scripted comedy, and journalism,
across several regional varieties.

## Data and licensing

Project-authored code, documentation, and synthetic test fixtures are licensed under the
[MIT License](../LICENSE). Captions, videos, audio, datasets, and models obtained from third parties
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
