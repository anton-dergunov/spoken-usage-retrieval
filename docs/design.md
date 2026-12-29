# Design

Why this system is built the way it is, what the current implementation actually does, and where the
open questions are. The [roadmap](../plans/README.md) owns what happens next; the
[experiment index](../experiments/index.md) owns measured findings. This document owns the reasoning
in between.

## The problem

Dictionaries and generated examples are useful, but they do not answer a practical question:

> How do native speakers actually use this word or phrase in real situations?

Given a query such as `dar bronca`, `apurado`, or `estar podrido de algo`, the system should return
several authentic examples from native speech, each with the utterance, an accurate timestamp, enough
surrounding context, the source video and channel, and an optional translation.

Finding textual matches is the easy half. The research problem is identifying the **best short,
self-contained examples** of an expression inside a large collection of noisy real-world video —
which means the interesting work is ranking, not lookup.

## Two purposes, one codebase

**Product.** A library and service integrated into a vocabulary-learning application. A user searches
for a word or phrase and receives ranked examples from real native speech, each linked to the precise
portion of the source video.

**Research.** A compact experimental environment for information-retrieval and ML work: phrase
retrieval, transcript normalization, lexical and semantic matching, utterance segmentation, timestamp
refinement, speech–text alignment, example-quality estimation, diversity-aware ranking, and
model-based reranking.

These pull in the same direction more often than not, but where they conflict the product wins on
defaults and the research wins on optionality: every model-based capability is an extra that the
baseline runs without.

## Layer separation

The organizing principle is that **acquisition, corpus representation, retrieval, ranking, and
presentation stay separate**.

```text
YouTube channel catalogue
        │
        ▼
channel / video discovery ────────► acquisition
        │                            (immutable inputs)
        ▼
caption cache ──────────► optional audio cache
        │
        ▼
normalization + segmentation ─────► corpus representation
        │                            (derived, rebuildable)
        ▼
search index
        │
        ▼
candidate retrieval ──────────────► retrieval
        │
        ▼
example ranking ──────────────────► ranking
        │
        ▼
Python API / CLI / HTTP / player ─► presentation
```

Two rules follow from it, and both have already paid for themselves:

- **Acquired data is immutable; everything derived is rebuildable.** Raw captions and audio are
  fetched once and never rewritten. Segmentation, indexes, alignments, features, and translations can
  all be regenerated, which is what makes an experiment cheap to re-run.
- **Presentation is replaceable.** The pipeline is usable as a library and a service without the web
  demo, so the demo can be a genuine inspection tool rather than the product.

## What exists today

A multilingual subtitle-only architecture, verified end to end with the initial Spanish corpus:

- channel discovery and caption acquisition through `yt-dlp`, with no video download and no audio
  download unless audio is explicitly enabled;
- clips from the automatic captions of the original speech, and from creator captions only in Chinese;
- timestamp-aware reconstruction of complete utterances from caption events;
- accent-tolerant surface and lemma retrieval of words and contiguous 1–5-word phrases;
- deterministic ranking, cross-video diversification, and range-limited YouTube playback with
  self-rendered progressive subtitles;
- an opt-in local audio cache with provider-format selection, immutable source retention, derived
  16 kHz mono PCM clips, storage reporting, explicit pruning, and independently optional acoustic
  features — measurement of caption reliability using it is a separate experiment, not a claim.

### Corpus representation

The indexed unit is a **segment**: one reconstructed utterance with its timing, its timed parts (words in
automatic captions, whole lines in creator captions, which are divided into words only when served), character offsets back into the original text,
a stable content-derived ID, and the provenance of the track it came from. Surface and lemma tokens
are stored once with their positions and character spans. A query seeds lookup with its first token
and verifies adjacent positions, so a match can be highlighted in the original text without
materializing every possible 1–5-gram.

Metadata travels with the segment rather than being inferred later: source language, stable
video/track identity, channel identity, regional varieties, speech style, caption kind and track
language, analyzer identity, and the boundary reason that produced the segment. Later work adds
alignment coverage and ranking features to the same row.

### Cache layout

```text
data/
├── raw/corpora/<language>/<video-key>/<track-id>/
│   ├── metadata.json            # immutable acquired input and provenance
│   └── subtitles.raw.json3      # unchanged source-caption strings
├── raw/corpora/<language>/<video-key>/audio/
│   ├── manifest.json            # optional audio readiness, provenance, failure diagnostics
│   └── source.<ext>             # provider representation kept exactly as delivered
├── derived/audio/clips/<language>/<video-key>/<clip-key>/
│   ├── clip.wav                 # rebuildable 16 kHz mono PCM analysis clip
│   └── manifest.json            # requested/effective range, checksums, preparation version
├── index/corpus.sqlite3         # derived, rebuildable
├── derived/translations.sqlite3 # persistent, lazily generated translation artifacts
├── derived/sentence_scores.sqlite3 # what the sentence model said about each track
└── reports/                     # what a local run actually did
```

Generated corpus data is deliberately untracked. The reports under `data/reports/` are what make a
local run inspectable and are the source of truth for the current corpus.

Translations are derived but deliberately live outside the rebuildable corpus index. Reindexing
never deletes them; versioned source/model/prompt/schema cache keys make stale results unreachable,
and operators prune them explicitly when desired.

The cache and database carry explicit schema versions. Pre-version prototype data is deliberately
rebuilt rather than supported through compatibility readers. Acquired captions and media retain
their source licenses and stay local by default. A deliberately published fixture,
dataset, report, label set, or model artifact must record its source, license, and reproducibility
purpose alongside it.

### Building the index

An update indexes only what changed. It copies the current index, removes the videos that changed or left, adds the new ones,
and puts the copy in place of the old file in one step. So search always reads a complete index, and a failed update changes nothing.
Copying is cheap next to cutting and analyzing passages, which is nearly all of the work. Changing the file in place was
rejected: it could make searches wait.

- **What changed** is found by comparing the videos and caption tracks that the cache and the catalogues ask for with the
  ones in the index. Nothing else has to record it, so an interrupted update is simply continued by the next one. New labels only rewrite the
  video's row. A changed analyzer re-indexes its language.
- **Totals** (suggestions, known word forms, occurrences) are kept by adding what new videos bring and subtracting what
  removed ones brought. The result is the same as after a full build, except that a suggestion may keep a
  spelling that only a removed video had.
- **A full build** happens when the index is missing or unreadable, when a setting it depends on changed, or when the code that makes passages and
  index rows changed. The index records a hash of that code, because old and new passage rules must never mix. `reindex` always builds in full,
  and also checks every caption file against its checksum.

The [measurement](../experiments/incremental-indexing/README.md) compares both ways on the local corpus.

### Segmentation

**Which captions.** Clips come from the captions that YouTube recognized from the original speech. A machine
translation (its address has `tlang`), the captions of a dub, and a text that is not in the expected
language are refused. A video without usable captions is skipped and counted. Chinese uses creator
captions, because YouTube does not recognize Mandarin. A creator track that was cached earlier stays as
a secondary track.

Subtitle cues are poor linguistic units, so segments are built by accumulating caption events and
closing a group at the first of: the end of a sentence, an ellipsis, a change of speaker, a pause above
a threshold, a hard duration or token limit, or end of track. The boundary reason is retained,
because a segment that ended at punctuation is better evidence than one that hit the hard limit, and
ranking should be able to tell the difference. The rules were checked by reading real captions
([passage fixes](../experiments/passage-fixes/README.md)):

- **Periods.** One after a title, an abbreviation, an initial inside a name, or a German date does not
  end a sentence. Where the case is open, the next word decides.
- **Speakers.** YouTube writes `>>` before a new speaker. The sign is dropped at the start of a passage and
  kept between two speakers. Before a lower-case word it is often misplaced, so it does not cut there. A dash
  means a speaker only in creator captions; in automatic ones it is a minus or stands inside a sentence.
- **Short groups.** Under four words, a group joins its neighbour unless a sentence ended there. A question
  also takes its marked answer when one of the two is that short.
- **Labels.** `[music]`, `♪` and the like stay in the text, as YouTube shows them. Words inside square
  brackets are not counted, indexed or suggested, and no phrase is found across a label. A label never
  extends a passage over a pause. `has_sound_label` marks the passage for ranking.

**Creator captions**, used for Chinese, need four more rules:

- **Every line keeps its own time.** A line ends at the latest when the next one starts. The index and the passage IDs know only lines.
- **Words get an estimated time when a clip is served** (`word_times.py`): the time of a line is shared evenly among its characters, and each word of the index gets its part. In the 14 learner channels
  83% of these words are within 0.3 seconds of the time when they are said, against 21% when a whole line lights up ([evidence](../experiments/chinese-word-timing/README.md#second-round-slow-channels)). A line under 1.75 characters
  per second stays whole, because it probably holds a pause. This way narrowly missed its test; the owner shipped it after watching clips. The estimate is for lighting up a word, never for cutting a clip.
- **Pinyin is dropped.** Some creators write it as a second row of every line. Where at least a fifth of the lines have a row with Chinese characters and a row
  without, only the first is kept. Elsewhere a second row stays, because it was probably said.
- **Lines are put in order.** What a creator adds later stands at the end of the file with an earlier time. In a gap it is speech that was missing. Over lines that are already
  there it is a remark on the screen, and is left out.
- **An emoji can mark the speaker.** One channel starts every line with 🕺 or 💃. Only a change of it counts as a new speaker, and it is not part of the text.

The intended output is a clip that starts shortly before the relevant utterance and ends when the
sentence or conversational turn is complete, which is why clips carry a small amount of padding on
each side.

**What decides where a track is cut** (`Cutter` in `sentence_cuts.py`) depends on its captions. No way needs audio:

| Captions | Cut by |
| --- | --- |
| With punctuation, not Chinese | The rules above, but a pause never cuts: people pause inside sentences |
| Without punctuation, and all Chinese | A small sentence-splitting model (`sat-12l-sm`), which reads the text, together with the pauses |
| The same, when the model is missing | The rules above, pauses included |

On clips without punctuation the owner found 17% of the passages cut by rules good, and 88% of those cut by the model and the pauses
([comparison of methods](../experiments/passage-extraction/README.md)). The model beat the rules in all 18 languages that could be tested ([evidence](../experiments/better-cuts/README.md)).

- **Rather a bit more than less.** A passage that is unclear or too short is about twice as bad as one with too much in it. So one under 8 words takes a neighbour, up to 25 words together. A piece that begins inside
  a sentence, because a limit cut there, is never put in front of another one.
- **Nothing is joined where the model cut captions without punctuation**: the neighbour is too often a badly cut piece itself. Chinese does join.
- **The scores of the model are kept** in `derived/sentence_scores.sqlite3`, one row per track, valid for the text it read and the version of the model. A rebuild asks it only about what is new.
- **The index records the model.** Adding or removing it causes one full build. The build report counts the tracks by the way they were cut (`cut_by`), so a missing model does not go unnoticed.
- **The weak spot** is long speech without a sentence end: such passages stop at the length limit, and score lower.

### Retrieval

Surface retrieval retains the script-aware token inventory (below), case and diacritic folding, an
accent-exactness ranking bonus, and offsets into the original text. Analyzer word segmentation adds
a surface stream only where it supplies different boundaries. Schema 3 stores tokens once and finds
phrases by seeding on their first token and verifying adjacent positions in the same stream; it does
not materialize every one-to-five-token key. Suggestions use analyzed word boundaries, compact
aggregate statistics, and small language-specific stopword resources; search never filters
stopwords.

**How text is split depends on its script, not on a language setting**, so a query and a caption cannot
be split differently (`text.py`). With spaces, a word is a run of letters with its marks. Without them
(Han, kana, Thai) every character is a token and a word is found as consecutive ones. A mark is dropped
only where it is an accent: in Hindi, Thai and Japanese it is a vowel, a tone or another consonant.

A word splitter alone would miss words, because it joins what a learner looks up apart; characters alone
cannot tell a word from part of a longer one. So the index keeps both streams: characters find, and the
splitter's boundaries rank. A match that begins or ends inside a word comes after all others. The
five-word query limit counts words. The evidence is in the
[19-language measurement](../experiments/word-search-by-language/README.md).

`auto` is the default: union surface and contiguous lemma matches, deduplicate physical source
spans, select the strongest occurrence in each sentence, and diversify exact examples before
lemma-only examples. `exact` and `lemma` remain explicit comparison modes. Occurrence counts are
reported for each route and their union before sentence selection and limits.

A small `TextAnalyzer` protocol isolates the toolkit. Automatic selection prefers an optional,
locally provisioned Stanza CPU pipeline with tokenization, applicable multi-word expansion, POS,
and lemmatization. It falls back to simplemma, to a light splitter for Chinese, Japanese,
Thai and Korean (the `languages` extra) or to affix rules for Arabic, and then to exact-only Unicode
analysis. Each segment is
analyzed once. Provenance records the package/model version
and settings in the index. Query analysis uses the recorded analyzer, not whatever
new toolkit happens to have been installed since indexing. The index-build selection and resolved
per-language analyzers are exposed in the build report and status API. Query endpoints deliberately
have no analyzer override. Changing an analyzer identity requires a rebuild; if the recorded package
or model is unavailable, search fails with an actionable compatibility error instead of substituting
Unicode and changing token or lemma keys.

Query candidates combine the analyzer's lemma, observed surface-to-lemma mappings, and the query
form itself when it is an attested corpus lemma. This last route matters when the dictionary form is
itself ambiguous (Portuguese `casa` can be analyzed as `casar`). Candidate sets are checked against
indexed sequences without enumerating all combinations. Available alternatives and their origins
are exposed, with no claim to resolve or enumerate every possible sense.

Shared source spans represent Stanza multi-word expansion honestly: expanded words may not have
independent character ranges. The viewer interprets offsets as Unicode code points. Lemmas and
expanded word strings never replace displayed source text.

`estar podrido de` can now retrieve contiguous inflections such as `estoy podrido de`.
Discontinuous forms such as `estaba ya podrida de` still require later work on bounded gaps or
syntactic patterns. Embedding retrieval and learned reranking also remain research.

### What is said around a passage

Every search result and clip carries `context_before` and `context_after`: the neighbouring passages of the same track, whole, up to about 25 words on each side (`surroundings.py`). The nearest one always comes whole,
however long. Nothing comes from beyond 5 seconds of silence, and at the start or end of a video a side is null. Both numbers were first guesses; reading 20 clips each in Spanish, English, Russian and Chinese gave no reason to change them.

It is there to understand the passage, for a learner or for a model that chooses, and it is not part of it: the clip keeps its own text, times and ID, and a match in the context is not a match. It is looked up when a clip is served, so it needs no
column and no rebuild. A search with 50 results grows from about 140 KB to about 300 KB, and still takes well under a quarter of a second.

### Finding a passage that was cut differently

A passage's ID comes from its times and text, so new cutting rules give most passages a new one. A host that saved a clip can ask for it by the video, the saved start and end, and the saved text (`GET /api/v1/clips`, `Corpus.clip_at`).

- **The text finds the exact words; the times only say where to look.** Saved times are often rounded, and alone they take in three or four words of the neighbours. The wording may differ, because a video can have other captions now. If less than half of the
  saved text is there, the answer is that the clip was not found, never whatever else is said at that moment. Without a text, the times decide.
- **Words that are exactly a passage of today are that passage.** Any others get the ID `cut_<track>_<start ms>_<end ms>`, which can always be opened again: it names a place in a track, whatever passages hold those words now. So translations and word
  links work for it like for any other clip.
- **Measured on 28 December 2026** on the 425 clips that Acervo had stored: 406 open again, 377 of them with exactly the saved words. By their IDs alone it was 97. Of the 19 others, 5 are from videos outside the index, 5 had wrong times from the creator's
  captions, and the rest say something that the automatic captions do not have.

### Ranking

Finding an occurrence is candidate generation. Deciding which occurrence to show is the actual
product question.

A useful example tends to have a complete self-contained sentence, clear audio, one dominant speaker,
little background noise, enough surrounding context, high subtitle confidence, natural and
representative use of the target expression, moderate length, few obscure named entities, and a good
match to the learner's intended dialect.

**What the score is now** (`ranking.py`). It counts faults that the text and the times give away: cut by the
length limit, no sentence mark, long, fast, only a few words, repeated words, words no dictionary has, and
other accents than the query's. All weigh the same, and the score is 1 minus their mean, so `explain` can
show what it is made of. It is computed while searching, from what the index holds anyway. The form that
was typed has no advantage over other forms of the word. On 12 words that nothing was tuned on, good clips
in the first five went from 47% to 60% ([evidence](../experiments/ranking-signals/README.md)). A learned
model with the same signals was not clearly better.

`quality_score` in the index is the older score of a passage. Only a clip fetched by its ID still shows it.

The intended shape stays

```text
query + candidate segment → usefulness score
```

with the features split into **query-independent segment quality** (is this a good example at all)
and **query-dependent match quality** (is this a good example *of this word*). That split is what
makes precomputation possible and what lets external written-example data inform the first group
without contaminating the second.

Diversity is a first-class part of the result set, not a tie-breaker. Five nearly identical
occurrences from one livestream are much less useful than five from different speakers, channels,
countries, contexts, grammatical forms, or speech styles.

### Translation

Translation is a derived, per-clip feature, never part of the source corpus and never part of an
index key. The target language is chosen at query time. Translations are cached independently and
generated lazily only for clips someone actually opens, so a missing provider degrades to
source-language playback rather than to failure. Hosts may explicitly warm a bounded list of stable
segment IDs through the same cache and scheduler; reindexing never removes completed translations.

Generation has two independently cached stages. The first translates the whole sentence. The second
aligns immutable, occurrence-labeled lexical tokens into a many-to-many graph; Unicode character
ranges are derived locally. A failed graph never invalidates its translation. Caption cues and future
forced-alignment timings are projections onto source graph nodes, not semantic-cache inputs, so
timing refinement does not spend another provider call.

### Optional audio

Audio is not required for lexical search, but it enables refined word timestamps, voice activity
detection, boundary estimation, acoustic quality scoring, overlap detection, ASR verification, and
forced alignment. It is therefore an optional cache layer with its own opt-in, not a dependency of
retrieval.

Audio readiness lives in its own per-video manifest rather than in the caption manifest's track
array, so a video whose audio is missing or failed stays fully usable for search and indexing, and
caption `complete` keeps meaning "the requested caption tracks were acquired". Statuses are `ready`,
`failed`, and absence meaning `missing`; bounded, sanitized attempt diagnostics are retained without
provider URLs or credentials.

The acquired provider representation is chosen by a versioned, recorded policy — audio-only formats
that clear an explicit speech-quality floor, smallest advertised size first, with a deterministic
bitrate and codec fallback when the provider advertises no size — and is then kept byte-for-byte.
It is never transcoded in place, because a transcoded "input" would make acquisition compression
indistinguishable from measured caption error later.

Analysis clips are derived, replaceable, and identified by source checksum, requested range,
padding, clamped effective range, and a named preparation version (`pcm-s16le-mono-16000-v1`). Both
the requested and the effective clamped range are recorded, so a request near a file boundary stays
distinguishable from an equivalent interior request, and changing the conversion contract makes old
files unreachable instead of silently reused.

An audio-enabled update that fails to fetch some audio still indexes every valid caption, but
reports partial failure and exits nonzero, so a requested capability never fails silently. The
`audio-cache` command reports raw and derived storage per language, channel and video, and prunes
only after a preview; deleting raw source media needs its own explicit flag.

Acoustic features are separate again: each returns a per-segment record keyed by segment ID, feature
name, and feature version, with `complete`, `unavailable`, or `failed` status and its own model and
settings provenance. A missing dependency or missing media is never a numeric zero, and feature
values are never buried only inside clip manifests, because ranking consumes them by stable ID.

## Corpus selection

Source selection optimizes linguistic diversity rather than volume. Each BCP-47 source language has
one versioned catalogue with explicit activation. The Spanish starter corpus mixes street
interviews, unscripted conversation, podcasts and streaming, travel, documentary, educational
material, scripted comedy, and journalism, across several regional varieties.

Channel entries are editorial content: each records its varieties, speech styles, and a concrete
description of retrieval value and limitations, so the corpus can be audited by reading the catalogue.
The schema, the curation rules, and which languages have a catalogue are in
[`channel-catalogues.md`](channel-catalogues.md).

Lemma retrieval was worth its false positives: in the
[ten-language analyzer comparison](../experiments/morphological-retrieval-multilingual/README.md)
Stanza led coverage-adjusted quality in every language, and compact token positions saved 85.1% of
index storage with identical results, so production prefers a locally provisioned Stanza pipeline.

## Measured baseline

From the first complete run, on 4 September 2026, over four Spanish channels:

- all ten requested videos acquired with no failed candidate; round-robin selection produced three
  Easy Spanish, three Spanish After Hours, two Luisito Comunica, and two LUZU TV videos;
- three manually authored tracks and seven original-language automatic tracks;
- 3,264 searchable utterances and 102,898 possible 1–5-gram source spans;
- 2,950 punctuation boundaries, 238 pause boundaries, 75 forced boundaries, one end-of-track
  boundary;
- about 30 MB of generated data, of which the SQLite index is about 27 MB.

Those figures describe the original schema 1 baseline. The later schema 3 benchmark used the same
caption checksum and reduced the Unicode index from 58.07 MiB to 14.96 MiB and the Simplemma index
from 81.46 MiB to 19.10 MiB by storing token positions instead of materialized phrase keys.

About 90% of segments ended at caption punctuation and only about 2.3% needed the hard limit. That
is a positive result for these sources, but it measures **caption punctuation availability**, not
true sentence accuracy, and must not be read as a quality label.

Representative exact retrieval counts were 60 occurrences for `verdad`, 110 for `entonces`, 42 for
`la verdad`, and 25 for `por ejemplo`. Leading results spanned multiple videos and produced coherent
short contexts such as “No, la verdad es que sí, pues son como cinco veces más” and “Por ejemplo,
mira, te enseño.”

The interface was rendered against this index at 1440-pixel and 500-pixel widths; the master-detail
view stayed readable and switched to a player-first stacked layout at the compact breakpoint without
horizontal overflow.

## Known constraints

- **YouTube's automatic captions are the source to trust, except in Chinese.** They exist on 83–99% of videos in 18 languages, they
  time every word, and in 118 of 118 clips the word was said when it lit up. Creator captions read slightly better but time only
  whole lines, and contain sound labels and descriptions that nobody says. YouTube does not recognize Mandarin.
  See the [caption experiment](../experiments/caption-sources/README.md).
- Automatic captions often arrive as rolling word events with limited punctuation. Pause and hard
  boundaries are useful baselines, not reliable linguistic sentence boundaries.
- Subtitle timestamps identify caption events, not acoustic word onsets. YouTube also seeks to nearby
  keyframes, so the player pads clips and enforces the end in JavaScript.
- Lemma matching can miss inflections or group unintended senses. The no-model analyzer has no
  context, POS, or features. Neither route retrieves discontinuous expressions, paraphrases, or
  spelling corrections. See the [morphology benchmark](../experiments/morphological-retrieval/README.md).
- A video can disable embedding or disappear after indexing, so the viewer always exposes a
  timestamped link back to the source.

## Open questions

What the baseline cannot yet answer. Each linked plan carries the method:

- Is speech recognition on a small server good enough for Chinese? [Postponed](../plans/postponed/README.md), because creator captions suffice for now.
- Many passages of a common word have no fault the score can see, and most bad clips among the first five
  cannot be understood without their context. Which signals tell those apart
  ([Plan 41](../plans/41-ranking-research.md), [Plan 33](../plans/33-learned-multilingual-reranker.md))?
- Would embedding retrieval add candidates that exact and lemma lookup miss? Not planned yet; it
  needs the evaluation set before it can be measured at all.

The long-term version of the same question:

> Given a vocabulary item and hundreds of authentic occurrences, can a model rank the examples in
> approximately the same order as an experienced language teacher?

## Contracts

Decisions that every part of the system relies on. Changing one is a deliberate roadmap revision,
not a side effect of a feature.

- **Language identity.** Every stored corpus object names its canonical BCP-47 source language
  (`es`, `pt-BR`, `zh-Hans`), caption provenance, analyzer or model version, and stable
  segment/object identity. A segment ID derives from provider video ID, source language, track
  identity, timing and source-text hash. A target language exists only on derived translation
  requests. A channel's `varieties` are descriptive curator labels, never language identity; its
  `regions` are the ISO countries of its main speakers, which regional search matches on.
- **Search.** `Corpus.search` accepts `source_language`, `match_mode`, `order` (`ranked` or a
  reproducible seeded `random`), `limit`, and an optional `variety` with `variety_mode` (`prefer` or
  `only`); a limit always bounds materialized results. A preferred variety is a constraint on the
  order, not a score: all its clips come first, and each part is ranked and diversified as usual. `explain` adds what each score is made of. Exact
  search works without external models; `auto` adds morphology when it is available. Results expose
  the stable segment ID, matched surface and offsets, match type, source provenance, video/channel
  metadata, timing, ranking details, and what is said just before and after.
- **Small public Python surface.** `Corpus`, `Indexer`, `ChannelRepository`, settings, result types,
  and `create_app(settings)`. Other modules are implementation details.
- **Foreground processes.** `serve`, `update --once`, `search`, `channels`, `status`, `reindex`,
  `models`, and `doctor` are reusable commands. The package never self-daemonizes; Docker, systemd,
  or another host owns supervision, scheduling, volumes, URL and credentials. `serve` shuts down
  gracefully and exits 0 on SIGINT and on SIGTERM, the signal those supervisors send.
- **HTTP.** Routes are versioned under `/api/v1`, and [`openapi-v1.json`](openapi-v1.json) is the
  checked-in snapshot a test holds the application to. A test in the React package holds its
  hand-written client to the same snapshot: the routes it calls and the response fields it reads. The service binds to loopback by default;
  mutating channel and corpus-operation routes are opt-in and protected by one operator token. No
  accounts or roles. Statistics are shaped for a host's dashboard; the dashboard belongs to the
  host.
- **Catalogue activation.** `enabled` controls future discovery, and a disabled channel's cached
  videos leave search at the next index build. A channel a catalogue no longer lists keeps its
  clips. `varieties` and `regions` are likewise read from the catalogue at each build. Channel
  mutations never purge acquired data.
- **Translation** is an asynchronous per-clip enrichment in a caller-chosen target language. It never
  blocks source playback or indexing. Sentence translation and fixed-token alignment are separately
  cached stages, so alignment can fail or retry without discarding the text.
- **Player.** `@spoken-usage-retrieval/react` exports a player, a typed client, and one prefixed
  stylesheet, with React as a peer dependency. It owns playback, not a modal: the host owns the
  modal, navigation, and persistence. Optional target-language and alignment props render
  source-only when absent, and a blind mode (no rank, score or context) serves the labeling tool.
  What is said around a clip stays closed until the user asks for it. Opening it changes the range that
  is played, never the loaded video.
- **Honest degradation.** Missing model, missing audio, missing key, and missing alignment each have
  a documented visible state, never a silently fabricated value.
- **Evaluation evidence.** A language model may judge, but only after its agreement with a person was measured on the same
  question, against a limit fixed in advance. Every report states that agreement, and every label says who gave it.
- **Data.** Credentials stay local and untracked. Other artifacts are untracked by default and may be
  published deliberately when licensing, size, and reproducibility make that reasonable. Project
  code is MIT; data and model licences are independent of it.

## Evaluation stance

Because this is partly an IR research project, evaluation is a first-class part of the repository
rather than an afterthought. A small human-labeled benchmark — even 30–50 carefully chosen words and
phrases with judgments — makes experiments meaningfully comparable, and metrics stay conventional:
Recall@K for candidate generation, MRR and NDCG for ranking, pairwise preference accuracy, phrase
recall, boundary error, and diversity.

Two commitments hold across every ranking experiment: a judge's labels count only together with its
measured agreement with a person, and a deterministic baseline plus a seeded random control are always reported alongside any model.
