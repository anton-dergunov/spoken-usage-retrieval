# Hosting the service

For an application that wants to run this project beside itself and query it — the Acervo
integration is the first of these, and this document is what it was written against. Acervo's side
is described in its own repository, in `docs/features/spoken-clips.md`.

The package never daemonizes. Process supervision, restart policy, persistent storage, the URL and
any credentials are the host's, and so is the container: this repository publishes artifacts, and a
host runs them.

## What a release gives you

Every `v*` tag publishes, from CI:

| Artifact | For |
| --- | --- |
| `spoken_usage_retrieval-<version>-py3-none-any.whl` | the service and its CLI |
| `spoken_usage_retrieval-<version>.tar.gz` | the source distribution |
| `spoken-usage-retrieval-react-<version>.tgz` | `@spoken-usage-retrieval/react`, the player and typed client |
| `SHA256SUMS` | so a host can verify what it downloaded |

The Python and npm versions are the same number and a test holds them to it, so a host pins one
version for both. `docs/openapi-v1.json` in the tagged tree is the contract those artifacts speak.

## Running it

```bash
pip install spoken_usage_retrieval-<version>-py3-none-any.whl
speech-retrieval serve
```

Nothing else is required at build time. In particular:

- **No ffmpeg.** It is needed only by the optional audio path, which is off by default
  (`SPEECH_RETRIEVAL_WITH_AUDIO=false`). The subtitle-only path fetches captions through `yt-dlp`,
  which is an ordinary Python dependency and needs no system binary.
- **`[languages]` for Chinese, Japanese, Thai and Korean.** Install the wheel as
  `<wheel>[languages]` to split them into words and to find other forms of Japanese and Korean words.
  It adds about 520 MB of packages, and Korean needs about 870 MB of memory while it loads. Without it
  these languages are still searched, less well. An index built with it cannot be searched without it.
- **`[sentences]` for captions without punctuation, and for Chinese.** The extra and its model cut them into sentences; without them simpler rules do, much less well. See
  [below](#the-sentence-model).
- **No model download.** `analyzer=auto` prefers a locally provisioned Stanza pipeline, falls back
  to `simplemma` or the `languages` extra, and then to Unicode analysis. It never fetches a model implicitly; only
  `speech-retrieval models download` and `models download-sentences` do that.

### The sentence model

```bash
pip install "spoken_usage_retrieval-<version>-py3-none-any.whl[languages,sentences]"
speech-retrieval models download-sentences
```

The download is 565 MB, from Hugging Face at pinned revisions. The model has the MIT licence, runs on the CPU and needs no network afterwards.

| Variable | Default | Meaning |
| --- | --- | --- |
| `SPEECH_RETRIEVAL_SENTENCE_MODEL_DIR` | `<data_dir>/models/sentences` | Where the model is. An image that carries it needs a folder **outside** the data volume, which would hide it. |
| `SPEECH_RETRIEVAL_SENTENCE_MODEL_THREADS` | 2 | More make a build faster, and search during it slower. |

- **Memory:** about 1.3 GB while an index is built, and only then. It is given back afterwards.
- **Time:** on a small server (AMD R1600) about 30 to 70 minutes for 100 new videos that all need it. Captions with punctuation do not. Each track is read once.
- **Check it:** `GET /api/v1/status` says under `sentence_model` whether it can be used and, if not, why. `model_missing` under `cut_by` in the build report counts the tracks that were cut without it.

### Configuration

Every setting is `SPEECH_RETRIEVAL_` plus the field name. The ones a container must set:

| Variable | Why |
| --- | --- |
| `SPEECH_RETRIEVAL_DATA_DIR` | The default is the **relative** `data`, which is rarely what a container wants. |
| `SPEECH_RETRIEVAL_CATALOGUE_DIR` | The default is the **relative** `config/channels`, which exists only in a source checkout. |
| `SPEECH_RETRIEVAL_HOST` | `0.0.0.0` to be reachable from another container. |
| `SPEECH_RETRIEVAL_ENABLE_CHANNEL_MUTATIONS` | Only if the host offers channel management. |
| `SPEECH_RETRIEVAL_OPERATOR_TOKEN` | **Required** with the two above: binding a non-loopback host with mutations enabled and no token makes `create_app` refuse to start. |

These decide how large the corpus gets and how fast. The defaults suit a nightly update:

| Variable | Default | Meaning |
| --- | ---: | --- |
| `SPEECH_RETRIEVAL_TARGET_VIDEOS` | 500 | Usable videos per enabled language. A language that has them gets no more. |
| `SPEECH_RETRIEVAL_ACQUISITION_LIMIT` | 100 | New videos per update, shared equally between the languages below the target. With all 19 enabled that is 5 each. |
| `SPEECH_RETRIEVAL_SCAN_LIMIT` | 500 | How many videos back in a channel an update may go. |

Allow about 4 MB of disk per hour of video, captions and index together, and room for a second copy of the index while it is
rebuilt. With all 19 languages at the target that is roughly 25 GB. Raise the acquisition limit only if updates are never refused.

### Storage, and which half is precious

`data_dir` holds two very different things, and a host that puts them on one volume will eventually
lose the expensive one:

```
<data_dir>/raw/          acquired captions, and which videos have none — not politely re-fetchable
<data_dir>/index/        the search index — rebuilt from raw/ by `reindex`
<data_dir>/derived/      translations, alignments — rebuildable, except translations
<data_dir>/reports/      what the last run did, plus the operation lock
```

**Mount `raw/` separately and never delete it.** Everything else can be thrown away and rebuilt from
it at the cost of CPU. Note that `derived/translations.sqlite3` is the one derived artifact that is
*not* free to lose — it is versioned by cache key rather than rebuilt, and reindexing never evicts
it.

### The catalogue directory must be writable, and seeded

Channel management rewrites `<catalogue_dir>/<language>.json` in place, so the mount cannot be
read-only.

It also cannot start empty. `ChannelRepository` only edits a `<language>.json` that already exists,
and the schema rejects a catalogue with no sections, so **an empty catalogue directory cannot be
filled through the API**. The wheel carries the default catalogues for this reason, and a container
should seed on every start:

```bash
speech-retrieval channels seed --into "$SPEECH_RETRIEVAL_CATALOGUE_DIR"
```

It never overwrites, so running it unconditionally is safe: a channel the operator added survives,
while a language a later version introduced is picked up. Adding a channel for a language the seed
does not cover is not currently possible through the API.

### Health

Two endpoints, and the difference matters when a host wires up a container healthcheck:

- `GET /api/v1/health/live` — 200 whenever the process is serving. **This is the healthcheck.**
- `GET /api/v1/health/ready` — 200 only once an index exists and its recorded analyzer resolves.
  Before the first `update --once` it answers 503 `not_ready`, which is honest and correct.

A container healthcheck pointed at readiness will report a brand-new deployment as failed, because
a service with no corpus yet is working exactly as intended. Show readiness in the application
instead; `GET /api/v1/status` degrades gracefully and carries counts, `built_at`, indexed languages
and the analyzer, which is what a status pane actually wants.

### Open the host application by name

**Give people an address with a host name, not an IP address.** YouTube refuses to play some videos on a page opened as `http://192.168.1.20` or
`http://127.0.0.1`, with the same error as for a video that forbids embedding. The same videos play on `localhost` or on any host name, such as `nas.local`.
In a random sample of 124 cached videos this concerned 11, all from one channel ([measured](../experiments/embedded-playback/README.md)). None of the
YouTube answers we checked tells in advance which videos these are, so they stay in the index, and the player explains the problem.

### Keeping the corpus fresh

```bash
speech-retrieval update --once
```

A scheduled invocation is all this milestone needs; there is no background worker. It is safe to run
against the same data directory as a live `serve`: it works on a copy of the index and swaps it in
with an atomic rename, and readers open a fresh read-only connection per query, so a request that
straddles the swap still sees one consistent snapshot. A PID lock in `reports/` serializes it
against another `update` or `reindex`.

**What an update does.** For each enabled language, the one with the fewest videos first:

1. It checks up to 5 cached videos that were not checked for the longest time. One that is private, removed or no longer
   embeddable leaves the index. Its captions stay cached. A failed request changes nothing. A private or removed video is asked about again and
   returns if it comes back. One that forbids embedding is not asked about again, because uploaders rarely change that. To bring such
   videos back, remove their channel with `channels remove`, which deletes its downloads, and add it again.
2. It downloads new videos, going back in each channel from the newest one, until the language has its share of the
   acquisition limit. Channels take turns, and the one with the fewest videos goes first. Cached captions are not
   downloaded again, and videos without usable captions are remembered in `raw/skipped/`. To ask about them
   again, delete that file. A channel is passed over once 5 of its videos forbid embedding, if they outnumber its usable ones; the
   language's `reports/acquisition-<language>.json` names it in `channels_not_embeddable`.

3. It indexes what changed: new videos, and those whose captions, labels or availability are different. The time depends on how many
   those are, not on the size of the corpus. In the update's `index`, `mode` is then `incremental`; `videos_added`, `videos_updated` and
   `videos_removed` count them and `seconds` is the time.

**Sometimes an update has to build the whole index**: after an upgrade that changes how passages are made, when the sentence model is
added or removed, or when `max_ngram` or the analyzer setting changes. `mode` is then `full` and `rebuild_reason` says why. It takes about 0.8 seconds per video on a small server, and longer for tracks that the sentence model has not read yet. `reindex` always does this; use it
when the index seems damaged.

**When YouTube refuses (HTTP 429), the whole update stops**, updates the index from what it has, and reports `successful: false`. The
next scheduled update goes on from there. Do not retry at once.

Each language in the summary says in `stopped` why it ended: `target`, `limit`, `exhausted` (the channels have no more), `failed` (for
example, no channel could be listed) or `refused`. Only the last two make the update unsuccessful: a language below its target is not a failure.
`GET /api/v1/status` lists the indexed videos of every channel, so a thin or one-sided language is easy to see.

**Run it from the same image that serves.** The index records which analyzer built it and readiness
refuses an index built by a different analyzer version, so one image that both builds and serves
cannot drift while two can. `docker compose exec <service> speech-retrieval update --once` is the
straightforward way to guarantee that.

**Or ask the serving process to do it.** `POST /api/v1/corpus/operations` with
`{"operation": "update"}` (or `"reindex"`) runs the same work in a worker thread of `serve` and
answers 202 with a `CorpusOperation`; follow it with `GET /api/v1/corpus/operations/{operation_id}`
until its `status` is `completed`, `failed` or `interrupted`. It is gated exactly like channel
management — enabled mutations and the operator token — because it spends the host's bandwidth.
One operation runs at a time: a request while one is active is answered 200 with the active one,
so a scheduled update and a person pressing a button cannot start two. `completed` says the
operation ran to its end; `successful` says whether every language in it did. An operation still
active when the service stops is recorded as `interrupted` at the next start, and nothing resumes.
This is the way to keep the corpus fresh without a shell into the container, and it satisfies the
same-image rule by construction.

An update can be given its own numbers: `{"target_videos": 1500, "acquisition_limit": 200}` count for that update in place of
the service's settings, so a host can offer them to its users without a restart. An update that is already running keeps its own.

**What each update brought** is at `GET /api/v1/corpus/updates`, with the same token: one small record per update, newest first, kept for
a year in `reports/corpus-updates.json`. It says how many videos were new, how many there are, how long it took, why each language
stopped, and whether YouTube refused. `target_videos` and `acquisition_limit` beside the list are the service's own settings. Only updates
started over HTTP are in it. `videos` is null for updates before 0.10.0.

**`GET /api/v1/status` is quick, also from a cold disk.** It loads no analyzer and opens no caption files. It compares the installed
analyzer versions with the ones the index names; `/health/ready` loads them all and is the full check. The audio counts are zero unless `with_audio`
is on; `speech-retrieval audio-cache status` counts always.

**Disabling a channel takes its clips out of search at the next build.** Both `update` and
`reindex` leave out cached videos of a channel its catalogue marks `enabled: false`; the captions
stay cached, so enabling it again brings them back without a download. A channel that is only missing from
the catalogue, because its line was deleted by hand, keeps its clips. The build report lists what it left out under
`excluded_disabled_channels`.

**Removing a channel deletes its downloads.** `DELETE /api/v1/channels/{language}/{channel_id}`, or
`speech-retrieval channels remove --language es --id some-channel`, takes the channel off the list and deletes its cached
captions and audio. Its clips leave search at the next `update` or `reindex`. Adding the channel again downloads everything
from the start, so disable a channel you may want back. While an update or a reindex is running, the request is refused with
409 `corpus_busy`.

**A blocked channel never appears.** The package carries a short list of blocked channels. Their videos are not
downloaded and are left out of every index build, even when a catalogue enables the channel or its captions are already
cached. After an upgrade that extends the list, run `reindex`. The build report counts these videos under
`excluded_blocked_videos`.

**Clips come from automatic captions, except in Chinese.** A cached video that has only creator captions is left
out of the index until an update has fetched its automatic ones. Every update looks through the cache for such videos,
in addition to the acquisition limit, and asks YouTube about each only once. It also checks older videos whose automatic
captions may be a machine translation. `captions_switched` and `captions_refused`
in the update's summary count them, and the build report lists the ones left out under `excluded_unusable_captions`.

### Upgrading a host to 0.13.0

- Nothing to do. The first update builds the whole index once more, although passages and `segment_id`s stay the same: a file that counts as
  indexing code changed. On a small server the last full build took 36 minutes, for 572 videos. Search keeps answering meanwhile.
- **A status no longer takes seconds after a quiet night.** On a small server, with 740 cached videos and a cold disk, it spent 4 seconds on opening
  files to count audio and 4 more on counting passages, and both grew with every video.
- An update accepts `target_videos` and `acquisition_limit`, and `GET /api/v1/corpus/updates` lists what each brought. The list
  begins with the updates that `reports/corpus-operations.json` still holds, which are the last 50 operations.

### Upgrading a host to 0.12.0

- Nothing to do, and the index is not built again. `segment_id`s do not change, and saved clips open as before.
- **Chinese clips light up word by word** instead of line by line, also in the text around a clip. `segments` now holds one part per word. These times are estimates and can be off by half a second, sometimes more.
  A line that is spoken very slowly is still one part. A host that needs whole lines cannot tell them apart any more.

### Upgrading a host to 0.11.0

- Nothing to do, and the index is not built again.
- **Clips that a host saved before a change of the cuts can be opened again**: when a saved `segment_id` is unknown, ask [by video and time](#opening-a-saved-clip).
- The player has a new button that shows and plays what is said before and after a clip. `showContext={false}` leaves it out, and `contextLabels` translates its wording. It appears only with a service of this version.
- Search answers are about twice as large, because each result carries the text around it.

### Upgrading a host to 0.10.0

- **Install the `sentences` extra and its model** (see [the sentence model](#the-sentence-model)). Without them everything works, but captions without punctuation are cut as badly as before.
- **The first update builds the whole index, and takes hours**, because the model reads every track that needs it: about 1.7 hours for 450 videos on a small server, on top of the build itself. Search keeps working with the old index
  meanwhile. What the model has read is stored, so an interrupted build does not start over.
- **Most `segment_id`s change.** Passages follow sentences, and short sentences are joined to a neighbour. A host that stored an ID should fall back to the video and the time that it saved with it
  ([since 0.11.0](#opening-a-saved-clip)).
- **An upgrade never switches on channels in a catalogue the host already has.** A host that got its catalogues before 0.7.0 has most languages without an enabled channel. To add them, enable the
  [starter channels](channel-catalogues.md#which-languages) there.
- In Russian the packaged starter channels are others than before, and one channel is gone. A host's own catalogue does not change.
- Rolling back to 0.9.0 needs nothing: its first update builds the index again with the old rules.

### Upgrading a host to 0.9.0

- Nothing to do. Search keeps working with the old index. The first update builds the whole index once more, from captions it already has; the following ones only add to it.
- **Chinese clips follow the voice line by line.** Their `segments` now hold one part per caption line instead of one for the whole passage. These are not word times.
- Chinese passages no longer contain pinyin rows or speaker emoji. A few `segment_id`s change: where a creator's lines overlapped or stood in the wrong order. Other languages are unchanged.
- **Four Chinese channels are switched on in the packaged catalogue**, which does not change a catalogue the host already has. Enable them there only after the upgrade, because 0.8.0 would mix the pinyin of `dada-mandarin`,
  `mandarin-with-yoyo`, `johnny-chinese` and `mandarin-chinese-podcast` into the clips.
- A corrected `speech_style` in a catalogue now reaches videos that are already downloaded, at the next update.
- `derived/corpora/` is no longer used. The first update deletes the `segments.jsonl.gz` files in it, whose content is in the index.
- Rolling back needs nothing either: 0.8.0 reads the new index.

### Upgrading a host to 0.8.0

Nothing to do when coming from 0.7.0. **Before rolling back**, look for a section without channels in the host's catalogues and delete
it: 0.7.0 rejects such a file.

### Upgrading a host to 0.7.0

- **Run `reindex` at once, then `update`.** The index has a new format, so search answers 503 until `reindex`
  finishes. `reindex` leaves out the videos that still have creator captions, and `update` brings them back with
  automatic ones. If YouTube refuses (HTTP 429), the next update goes on from there.
- **Many `segment_id`s change**: all of the switched videos, and the passages that the new rules cut differently. A host that
  stored one should fall back to the video and the time that it saved with it.
- **The corpus now grows by itself**, by up to 100 videos per update and to 500 per enabled language. Until now an update stopped at 10
  videos per language, cached ones included. An acquisition limit you set yourself now means new videos for all languages together.
- **Each enabled language takes a share of the 100.** Enable the languages you need first; with fewer languages each fills faster.
  The packaged catalogues now enable four channels in every language, but that does not change a catalogue you already have.
- **Watch the time of an update.** It rebuilds the whole index, which takes about 80 seconds per 60 hours of video on a
  laptop. 100 new videos are about 60 hours, so the time grows every night.
- In the update's summary, `cached` is now the number of usable videos a language already had.
- `derived/corpora/<language>/segments.jsonl` is now compressed, as `segments.jsonl.gz`.

### Upgrading a host from 0.4.0 or earlier

- **Rebuild the index at once.** The index has a new column, so search answers 503 until
  `speech-retrieval reindex` finishes. It reads the caption cache and downloads nothing.
- **Give the existing catalogue its regions.** `channels seed` never overwrites a file, so a host's
  `es.json` stays without `regions` and a preferred variety matches nothing. Only Spanish needs this:
  the other catalogues arrive with the upgrade and already have them. After the new version is
  running, with your container's name:

```bash
docker exec -i acervo-speech-retrieval-1 sh <<'EOF'
set_regions() {
  id=$1; shift
  for r in "$@"; do set -- "$@" --region "$r"; shift; done
  speech-retrieval channels update --language es --id "$id" "$@" || echo "skipped: $id"
}
set_regions easy-spanish ES MX
for id in luisito-comunica alan-por-el-mundo yordi-rosado; do set_regions "$id" MX; done
for id in spanish-after-hours linguriosa the-wild-project ter la-ruina rtve quantumfracture; do
  set_regions "$id" ES
done
for id in gelatina olga luzu-tv blender filo-news television-publica canal-encuentro \
          trasnoche-paranormal; do set_regions "$id" AR; done
set_regions enchufetv EC
speech-retrieval reindex
EOF
```

  A channel you added yourself needs its own `channels update --region`. A channel you removed is
  reported as skipped.
- **Rolling back.** Version 0.4.0 rejects a catalogue with `regions`, so remove the field from the
  host's files before going back, and `reindex` again.

## Querying it

`GET /api/v1/search?language=<bcp47>&q=<query>` with optional `match_mode` (`auto`, `exact`,
`lemma`), `order` (`ranked`, `random`), `limit` (1–50), `seed`, `variety` and `variety_mode`.

`variety` is a tag that names a country, such as `es-MX`. Clips from that country's speakers rank
first and the rest follow; `variety_mode=only` leaves the rest out, and answers an empty result, not
an error, when nothing matches. `variety_occurrences` says how many of `total_occurrences` match, so
a host can say “3 clips from Mexico, 12 from elsewhere”. A tag without a country (`es`, `es-419`) or
of another language is a 400. Without `variety`, nothing changes and `variety_occurrences` is null.

`auto` unions surface and contiguous lemma matches, so a dictionary form retrieves inflections —
which means the right thing to send is the **lemma**, not a surface form.

Each result carries a stable `segment_id`, the sentence, the matched surface with code-point offsets
into that sentence, clip and sentence timing, the video and channel, caption provenance, and rank
and score. `context_before` and `context_after` hold what is said around it, with its own timing, or null. They help
to judge or understand the sentence, and are not part of it.

### Opening a saved clip

A host that stores a selection should store the `segment_id`, the video's `url`, the start and end, and the text.
`GET /api/v1/clips/{segment_id}` returns current timing for playback. The ID is stable as long as the passage is cut the same way; an upgrade can change that. When the answer is a 404, ask for the same words by their place:

`GET /api/v1/clips?video_url=<url>&start=<seconds>&end=<seconds>&text=<saved text>`

It answers with an ordinary clip, whose `segment_id` works in every other route, or with a 404 and the code `clip_not_found`. Rounded seconds are fine. Send the text: without it the clip also takes in words of its neighbours.
The saved text and its translation can stay as they are.

Bound the candidate set. Ranking is deterministic, and asking for far more than you will use costs
the caller nothing here but usually makes whatever consumes the results worse.

## Translation, if you want it

`GET /api/v1/clips/{segment_id}` never populates `target_text`. Translation is a job:
`POST /api/v1/clips/{segment_id}/translations` returns 202 with a `TranslationJob`, already
`complete` when both stages are cached. It produces a target sentence *and* a validated word
alignment graph that `SpeechClipPlayer` renders interactively.

Without a configured provider the service still starts and still serves everything else. A clip
whose video has creator-authored captions in the target language gets that human text verbatim; one
that does not gets a job in state `unavailable`. `GET /api/v1/status` advertises which of these you
are in under `translation.provider_available`.

To use a provider other than Gemini, do not fork this: `TranslationProvider` and
`WordAlignmentProvider` are Protocols and `create_app(settings, translation_provider=…,
alignment_provider=…)` takes them, so a host serves the app itself with its own adapter injected. If
that adapter routes over several models, report a **stable** identity from its `provider` and
`model` attributes — they are inputs to the translation cache key, and reporting whichever model
happened to answer would thrash it. The two stages are cached independently and need not use the
same model.
