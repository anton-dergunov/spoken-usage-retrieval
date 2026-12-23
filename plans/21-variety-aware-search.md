# Plan 21: Search that prefers a regional variety

**Status:** Planned

**Depends on:** nothing open (the starter catalogues and their variety labels exist since December
2026). It is independent of Plans 11
and 12, but should be designed together with Plan 12's diversification (see Decisions).

## Outcome

A search request can name a preferred regional variety, for example `es-MX` or `es-ES`. Clips whose
channel's speakers come from that region rank first, and clips of other varieties follow, so that
nothing is hidden. A separate strict option returns only the preferred variety, for a caller that
wants it. Without the parameter, results are unchanged.

## Why

Acervo's vocabularies carry a region (`vocabularies.region`, such as `MX` or `ES`), and everything
that reads and writes the language already follows it. The one exception is spoken examples. Its
plan [`docs/plans/languages/accents.md`](../../../products/acervo-llm-dictionary/docs/plans/languages/accents.md)
(item 1, "Clips") asks for "its own region's speakers first", as a preference that never hides the
other varieties. It also says that the change belongs here, as a field on the search request, and
that Acervo re-pins this repository to use it.

## Current state

- Each catalogue channel has optional `varieties`: free-text labels such as `Mexico`, `Spain`,
  `Rioplatense`, `Latin America` or `international`. The 17 starter catalogues generated in
  December 2026 follow a convention: English country or region names, the starter's region first, and `international` for
  mixed channels. Each language's evidence README lists its label set.
- Acquisition copies the channel's varieties into each video's cached metadata
  (`src/speech_retrieval/acquisition.py`, in `_download_one`). The index build stores them in
  `videos.varieties_json` (`src/speech_retrieval/indexing.py`), and search returns them on every
  result (`video.varieties`).
- **Index builds read varieties from the cache, not from the catalogue.** A change to a channel's
  varieties reaches search only after the video is downloaded again. `enabled`, by contrast, is read
  from the catalogue at build time (`_disabled_channels` in `indexing.py`).
- Ranking (`Corpus.search` in `src/speech_retrieval/search.py`) orders candidates by match type and
  quality, then `_diversify` spreads the results across videos. Nothing considers the variety.

## Decisions to take in the plan's first session

1. **How a region code maps to labels.** There are two options:
   - (a) **Map per language in code or config**, for example `es`: `MX` → {`Mexico`}, `ES` →
     {`Spain`}, `AR` → {`Argentina`, `Rioplatense`}. This needs no schema change, but labels and map
     can drift apart. A test that every label in a catalogue is either mapped or listed as unmapped
     would catch that.
   - (b) **Add an optional `regions` field to a channel**, holding ISO 3166 codes (`["MX"]`) next to
     the free-text `varieties`. This is exact and auditable, but it changes the catalogue schema
     (allowed keys, `as_dict`, the channel API and the CLI) and needs a decision about
     `schema_version`, plus a back-fill of all 19 files.

   The current lean is (b), as an optional field under schema 1, because `load_catalogue` rejects
   unknown keys, so it must be added to the loader in any case, and a missing field means "unknown".
   Confirm this before building.
2. **Where the variety comes from at build time.** Read it from the catalogue at index build, the
   same way as `enabled`, so that correcting a label takes effect at the next build without a
   re-download. Keep the cached copy as the fallback for channels no catalogue lists any more.
3. **Ranking semantics.** The default is a stable partition: preferred-variety candidates first,
   ranked as today, then the rest. A softer boost is an option only if Plan 11's labels show that the
   partition surfaces much worse clips. Channels marked `international` or with no variety count as
   "other", not as a match. A channel with several varieties matches if any of them matches.
4. **Interaction with diversification.** `_diversify` runs within each partition, so the preferred
   group stays diverse across videos. Plan 12's later diversity reranking must treat the variety as a
   constraint, not as one more feature to trade away. Record this in Plan 12 when this plan lands.
5. **Strict mode** (`variety_mode=prefer|only`, default `prefer`). `only` with no matching clips
   returns an empty result with totals, not an error.
6. **Totals.** The response reports how many of the occurrences matched the variety, so Acervo can
   say "3 clips from Mexico, 12 from elsewhere".

## Work

1. Catalogue: add the field or the mapping chosen in Decision 1, with a test that every label used
   in `config/channels/*.json` is covered.
2. Index build: resolve each video's varieties (and regions) from the catalogue at build time, with
   the cached value as the fallback. Add an index column if (b) is chosen.
3. Search: an optional `variety` parameter on `Corpus.search`, `GET /api/v1/search` and the CLI
   `search`, plus `variety_mode`. Add the partition and the totals to the response contract
   (`src/speech_retrieval/contracts.py`), and document it in the API contract docs.
4. Tests: a fixture index with es-MX and es-ES channels. Check the partition order, that results
   without the parameter are identical to today's, strict mode, the totals, an `international`
   channel, and that a label edited in the catalogue takes effect at rebuild.
5. Documentation: `docs/channel-catalogues.md` (what `varieties` and regions now do downstream), the
   README's search section, and a note for Acervo's re-pin.

## Acceptance

- Without `variety`, search results and their order are unchanged (asserted by a test on a fixture
  index).
- With `variety=es-MX`, every Mexico-labelled result ranks above every other result, and the other
  varieties still appear.
- `variety_mode=only` returns only matching clips.
- A variety label edited in a catalogue changes search at the next index build, without a
  re-download.
- `uv run pytest` passes, and the API contract and docs describe the new parameters.

## Non-goals

- Detecting a speaker's accent from audio. Variety is a channel-level editorial label.
- Per-video or per-speaker varieties. A channel with mixed speakers is labelled as mixed.
- The Acervo side of the change (its request field and settings). That happens in Acervo after the
  re-pin.
