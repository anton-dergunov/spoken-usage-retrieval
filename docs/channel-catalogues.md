# Channel catalogues

A catalogue is the list of YouTube channels the corpus is built from, one file per source language
under [`config/channels/`](../config/channels/). It is editorial content: each entry says why the
channel is worth indexing, so the corpus can be audited by reading the file.

## What a catalogue does

- **Discovery and acquisition** read only `enabled: true` channels. `update` takes new videos from them
  in turns, so that no channel dominates a language, and a language whose catalogue enables nothing is skipped without error.
- **Index builds** leave out cached videos of a channel marked `enabled: false`, so disabling a
  channel takes its clips out of search at the next build, and enabling it again brings them back
  without a download. A channel deleted from the file by hand keeps its clips; `channels remove` also deletes
  its downloads.
- **Regional search.** A search that asks for a variety, such as `es-MX`, ranks the clips of channels
  whose `regions` include that country before all others. Index builds read `varieties` and `regions`
  from this file, so a correction takes effect at the next `reindex`, without a download. Only a
  channel that no catalogue lists any more keeps the labels cached with its videos.
- **Packaging.** Every file in `config/channels/` travels inside the wheel (the `force-include` in
  `pyproject.toml`). `speech-retrieval channels seed` copies them into a host's catalogue directory,
  one file at a time, never overwriting a file the host already has. A language file that is new in
  a release therefore arrives at the host on its next upgrade, while an operator's edits to an
  existing file are kept.
- **Starting a language.** `channels add` (and `POST /api/v1/channels`) for a language that has no
  file yet creates `<language>.json` with one section, whose ID and name are the requested
  `--section` / `section_id`; rename the section by editing the file. Because `channels seed` never
  overwrites, a packaged catalogue for that language added in a later release will not replace it.
- **Acervo** runs `channels seed` at container start and a nightly `update`. A newly committed
  catalogue with enabled channels starts costing Acervo's bandwidth and disk at the next pinned
  release. Enabling a channel in a file the host already has changes nothing there: do that in Acervo, Settings ▸ Clips.

Nothing but catalogue JSON belongs in `config/channels/`: the whole directory is packaged and loaded,
and a file that does not validate breaks loading.

## Schema (version 1)

```json
{
  "schema_version": 1,
  "language": "es",
  "description": "…",
  "sections": [
    {
      "id": "learning_and_language",
      "name": "…",
      "description": "…",
      "channels": [
        {
          "id": "easy-spanish",
          "name": "Easy Spanish",
          "url": "https://www.youtube.com/@EasySpanish/videos",
          "enabled": true,
          "varieties": ["Spain", "Mexico", "Latin America"],
          "regions": ["ES", "MX"],
          "speech_style": ["street interviews", "conversation", "language learning"],
          "description": "…"
        }
      ]
    }
  ]
}
```

What `load_catalogue` (`src/speech_retrieval/catalogue.py`) enforces:

- `language` is a canonical BCP-47 tag and matches the filename (`pt-BR.json` holds `"pt-BR"`).
- `sections` is non-empty. A section may have no channels, because a host can remove its last one. A catalogue in
  this repository has no empty sections, and a test checks that.
- Section IDs, channel IDs and channel URLs are unique within the file. Channel IDs are kebab-case
  and stable: they key a channel's videos in the cache and index, so never rename one.
- No keys beyond those shown. `varieties` and `speech_style` are optional arrays of free-text
  labels. Varieties are descriptive (“Rioplatense”, “Latin America”), not language identity.
- `regions` is an optional array of two-letter ISO 3166 country codes in capitals, without
  duplicates (`GB`, not `UK`).

A YouTube channel's `url` must end in `/videos`. A bare channel page (`https://www.youtube.com/@handle`)
lists the channel's tabs instead of its videos, so nothing is ever downloaded from it. The loader does
not reject such an address, but a test checks every catalogue in this repository.

### Choosing `regions`

List the countries the channel's **main speakers** come from. This is what regional search matches
on; `varieties` is only shown.

- A channel with a clear home gets that country even when its guests come from everywhere.
- A channel that regularly records speakers in several countries lists each of them, and matches a
  search for any of them (Easy Spanish: `ES`, `MX`).
- A pan-regional outlet, or one whose speakers' origin is unknown, gets an empty list. It never
  matches, and still appears after the preferred clips.
- For a Chinese channel that does not say where its speakers come from, captions written only in simplified characters are
  taken as `CN`. That is a guess the owner accepted, and one to correct when more is known.
- A region inside a country uses the country's code (`Kansai` → `JP`, `Flanders` → `BE`).

A missing field behaves like an empty list in search, but says that nobody has decided yet. Every
catalogue in this repository must have the field on every channel, and a test checks it. How the
December 2026 values were derived is in
[`experiments/channel-catalogues/`](../experiments/channel-catalogues/README.md#regions).

Check a file with:

```bash
uv run python -c "from pathlib import Path; from speech_retrieval.catalogue import load_catalogue; print(load_catalogue(Path('config/channels/zh.json')))"
```

## Curation rules

These are what made the Spanish catalogue good, and they apply to every language:

- The corpus is for finding real examples of native speakers using the language, so leave out
  channels that are mostly *about* the language: grammar, vocabulary and pronunciation lessons,
  teacher monologues, linguistics outreach.
- Prefer contemporary native speech, and mix speech styles (street interviews, unscripted
  conversation, podcasts, vlogs, travel, documentary, journalism, education, scripted comedy) and,
  where the language has them, regional varieties. Include both clear, controlled speech and natural
  conversation.
- Learner-oriented channels are welcome when the speakers are native and the speech is useful
  evidence, but they should not dominate the enabled set. **Chinese is an exception on purpose:** the owner is a
  beginner and chose learner channels for it, because clips of ordinary speech were too hard to follow.
- A channel needs usable source-language captions: creator-authored or original-language automatic.
  YouTube's advertised auto-translations do not count.
- Judge music, Shorts, dubbing and mirrors by their actual retrieval value and provenance rather
  than banning whole categories.
- Descriptions say concretely what the channel contributes (region, register, speaker profile,
  acoustic conditions) and its limitations.
- A generated suggestion is not accepted without a live check: availability, caption coverage,
  embedding and upload activity change over time.
- Enable a small complementary starter set, normally about four channels; leave the rest disabled.

## Checking channels

`scripts/check_channels.py` runs the live check from the curation rules, from metadata only:

```bash
uv run python scripts/check_channels.py config/channels/de.json --output data/channel-checks/de
uv run python scripts/check_channels.py candidates.txt --language de --output data/channel-checks/de
```

For each channel it reads one listing of recent uploads and probes two recent long videos, then
flags channels that are `unreachable`, `empty`, `inactive`, `shorts-or-music`, `wrong-language` (by
the spoken language yt-dlp reports), `no-source-captions` (no creator-authored or original-language
automatic track) or `not-embeddable` (every probed video forbids embedded playback, so its clips cannot be shown). `titles-other-language` is informational. It paces its requests and backs off on
HTTP 429, and it resumes from `records.jsonl` after an interruption. How the December 2026 generation used
it, and the pitfalls found on the way (AI-dubbed audio tracks, translated titles, locale-formatted durations), are
in [`experiments/channel-catalogues/`](../experiments/channel-catalogues/README.md).

## Which languages

The wanted set is the languages of Acervo's starter vocabularies (`vocabularies/catalogue.json` in
the Acervo repository): 20 starters in 19 languages. Spanish has two starters (Mexico and Spain), and
both are served by `es.json`. Where a starter names a region, that variety comes first in the
catalogue, but others are included.

All 19 now have a catalogue. The 17 that were missing were generated in December 2026 by one agent
per language, following [`experiments/channel-catalogues/BRIEF.md`](../experiments/channel-catalogues/BRIEF.md)
with the checker above, and then reviewed by the owner. The evidence per language (check records,
rejected candidates, variety labels) is in [`experiments/channel-catalogues/`](../experiments/channel-catalogues/README.md).
To add a language, follow the same brief: research about 1.5× the target count, check, write the
file with every channel disabled, and commit the evidence next to the others.

**Every language has at least four channels enabled** since 0.7.0. English has five, Russian six and Chinese sixteen. Until then 15 of them had none, because every enabled channel
was scanned each night. An update now stops asking about a language that has its videos, and limits what it downloads
in total. The starters are mostly unscripted speech, with automatic captions on at least four of five sampled videos and recent
uploads. News and politics were avoided where possible. With 500 videos wanted per language, four channels give about 125
each, so enabling more channels is what adds variety.

**Few channels forbid embedded playback.** In December 2026 one video of each of 552 reachable channels was checked, and ten more where the first was blocked. `az-once-konustum` (Turkish)
and `dreaming-spanish` forbid it on every video sampled, `france-culture` on 9 of 11 and `c-a-vous` on 4 of 10. All four are switched off
([evidence](../experiments/embedded-playback/README.md)).

**A Chinese channel is only useful when it uploads Chinese caption files**, because YouTube does not recognize Mandarin. Subtitles drawn into
the picture do not count, and many channels have only those. Three enabled channels turned out to be of this kind and were replaced
([how the new ones were chosen](../experiments/corpus-growth/README.md#better-chinese-channels)). In December 2026 the owner then moved to
[easier channels](../experiments/corpus-growth/README.md#easier-chinese-channels). They come first in the file, in the owner's order, and five earlier ones are switched off but kept. Look at the caption text as well as for its presence: some creators write pinyin above every line. A row of pinyin is removed, but pinyin inside a Chinese row is not.

The manual chat-assistant prompt used for the Chinese draft is kept in
[`channel-catalogue-prompt.md`](channel-catalogue-prompt.md).

## Tracker

“Reviewed” means the owner has curated the file. A generated catalogue stays “Generated” until then.

| Language | Starter | File | State | Enabled |
| --- | --- | --- | --- | --- |
| Spanish | es-MX, es-ES | `es.json` | Reviewed | 4 starter channels |
| Chinese (Mandarin) | zh-CN | `zh.json` | Drafted with a chat assistant, hand-edited, extended December 2026 with the owner's own choice, 37 channels | 16: 14 for learners, 2 others |
| English | en-US | `en.json` | Reviewed (generated December 2026), 30 channels | 5 starter channels |
| Russian | ru | `ru.json` | Reviewed (generated December 2026), 28 channels | 6 channels chosen by the owner |
| German | de-DE | `de.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| French | fr-FR | `fr.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Italian | it-IT | `it.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Portuguese | pt-BR | `pt.json` | Reviewed (generated December 2026), 29 channels | 4 starter channels |
| Japanese | ja-JP | `ja.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Korean | ko-KR | `ko.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Arabic | ar | `ar.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Hindi | hi-IN | `hi.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Turkish | tr-TR | `tr.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Vietnamese | vi-VN | `vi.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Indonesian | id-ID | `id.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Polish | pl-PL | `pl.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Dutch | nl-NL | `nl.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |
| Greek | el-GR | `el.json` | Reviewed (generated December 2026), 29 channels | 4 starter channels |
| Thai | th-TH | `th.json` | Reviewed (generated December 2026), 30 channels | 4 starter channels |

A language is searchable by exact match as soon as it has a corpus. Lemma search needs an analyzer
for it, and Chinese, Japanese, Thai and Korean are searched best with the `languages` extra; see the
README's “Word forms and optional language models”.
