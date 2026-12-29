# Searching: word forms, varieties and languages

How a query is matched, and what the optional language packages add. How results are ranked is in
[design.md](design.md#ranking).

## Word forms

Morphology works immediately after a normal installation for simplemma-supported languages,
including Spanish, English, Portuguese, French, German, Italian, and Hindi. No model download is
needed. The viewer's **Word forms** selector compares the three retrieval modes:

```python
from speech_retrieval import Corpus, Settings

corpus = Corpus(Settings(data_dir="data"))
corpus.search("casas", source_language="es")  # auto: every form, so casa too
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

## One country's speakers

To hear one country's speakers first, name the variety. Other varieties fill what is left of the limit:

```python
corpus.search("coche", source_language="es", variety="es-MX")  # Mexican speakers first
corpus.search("coche", source_language="es", variety="es-MX", variety_mode="only")
```

The same parameters work over HTTP (`&variety=es-MX`) and in the CLI (`--variety es-MX`). The
preference comes before the ranking: every clip by a Mexican speaker stands above every clip from
Spain. `variety_occurrences` reports how many of `total_occurrences` are in the variety.
The variety is an editorial label on the channel, not something detected in the audio, and a channel
with speakers from several countries matches each of them.

## Languages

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
or most other verb forms. The [measurements](../experiments/word-search-by-language/README.md) cover 19
languages.

## The sentence model

Captions without punctuation, and all Chinese ones, are cut into sentences by a small model that reads the text (565 MB, about 1.3 GB of memory while an index is built). Without it simpler
rules cut them, much less well:

```bash
uv sync --locked --extra languages --extra sentences
uv run speech-retrieval models download-sentences
uv run speech-retrieval reindex
```

## Choosing an analyzer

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
An index with an older schema must be rebuilt from the caption caches.
Raw acquisition files remain unchanged.

## How phrases are found

The index stores each surface or lemma token once with its position inside a segment. Phrase lookup
finds the first token and verifies successive positions in the same stream, deriving the occurrence
and highlight from the first and last character offsets. It supports the same one-to-five-token
exact, lemma, and automatic searches without storing every phrase as a separate key.

Simplemma supplies neither POS nor morphological features, so those fields are nullable. It can
miss inflections or choose an unintended lemma; related forms are candidates, not proof of the same
meaning. See the [measured performance and limitations](../experiments/morphological-retrieval/README.md).
