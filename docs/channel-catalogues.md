# Channel catalogues

A catalogue is the list of YouTube channels the corpus is built from, one file per source language
under [`config/channels/`](../config/channels/). It is editorial content: each entry says why the
channel is worth indexing, so the corpus can be audited by reading the file.

## What a catalogue does

- **Discovery and acquisition** read only `enabled: true` channels. `update` downloads captions for
  them round-robin, and a language whose catalogue enables nothing is skipped without error.
- **Index builds** leave out cached videos of a channel marked `enabled: false`, so disabling a
  channel takes its clips out of search at the next build, and enabling it again brings them back
  without a download. A channel removed from the file altogether keeps its clips.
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
  release, so enable channels deliberately.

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
- `sections` is non-empty and **every section has at least one channel**. An empty section is an
  error, not a placeholder.
- Section IDs, channel IDs and channel URLs are unique within the file. Channel IDs are kebab-case
  and stable: they key a channel's videos in the cache and index, so never rename one.
- No keys beyond those shown. `varieties` and `speech_style` are optional arrays of free-text
  labels. Varieties are descriptive (“Rioplatense”, “Latin America”), not language identity.

Check a file with:

```bash
uv run python -c "from pathlib import Path; from speech_retrieval.catalogue import load_catalogue; print(load_catalogue(Path('config/channels/zh.json')))"
```

## Curation rules

These are what made the Spanish catalogue good, and they apply to every language:

- Prefer contemporary native speech, and mix speech styles (street interviews, unscripted
  conversation, podcasts, vlogs, travel, documentary, journalism, education, scripted comedy) and,
  where the language has them, regional varieties. Include both clear, controlled speech and natural
  conversation.
- Learner-oriented channels are welcome when the speakers are native and the speech is useful
  evidence, but they should not dominate the enabled set.
- A channel needs usable source-language captions: creator-authored or original-language automatic.
  YouTube's advertised auto-translations do not count.
- Judge music, Shorts, dubbing and mirrors by their actual retrieval value and provenance rather
  than banning whole categories.
- Descriptions say concretely what the channel contributes (region, register, speaker profile,
  acoustic conditions) and its limitations.
- A generated suggestion is not accepted without a live check: availability, caption coverage,
  embedding and upload activity change over time.
- Enable a small complementary starter set, normally about four channels; leave the rest disabled.

## Which languages

The wanted set is the languages of Acervo's starter vocabularies (`vocabularies/catalogue.json` in
the Acervo repository): 20 starters in 19 languages. Spanish has two starters (Mexico and Spain), and
both are served by `es.json`. Where a starter names a region, that variety comes first in the
catalogue, but others are included.

Generating the missing catalogues is [Plan 20](../plans/20-starter-language-catalogues.md). The
manual chat-assistant prompt used for the Chinese draft is kept in
[`channel-catalogue-prompt.md`](channel-catalogue-prompt.md).

## Tracker

“Reviewed” means the owner has curated the file. A generated catalogue stays “Generated” until then.

| Language | Starter | File | State | Enabled |
| --- | --- | --- | --- | --- |
| Spanish | es-MX, es-ES | `es.json` | Reviewed | 4 starter channels |
| Chinese (Mandarin) | zh-CN | `zh.json` | Drafted with a chat assistant, hand-edited | 5 |
| English | en-US | — | Not started (Plan 20) | starter set planned |
| Russian | ru | — | Not started (Plan 20) | starter set planned |
| German | de-DE | — | Not started (Plan 20) | none |
| French | fr-FR | — | Not started (Plan 20) | none |
| Italian | it-IT | — | Not started (Plan 20) | none |
| Portuguese | pt-BR | — | Not started (Plan 20) | none |
| Japanese | ja-JP | — | Not started (Plan 20) | none |
| Korean | ko-KR | — | Not started (Plan 20) | none |
| Arabic | ar | — | Not started (Plan 20) | none |
| Hindi | hi-IN | — | Not started (Plan 20) | none |
| Turkish | tr-TR | — | Not started (Plan 20) | none |
| Vietnamese | vi-VN | — | Not started (Plan 20) | none |
| Indonesian | id-ID | — | Not started (Plan 20) | none |
| Polish | pl-PL | — | Not started (Plan 20) | none |
| Dutch | nl-NL | — | Not started (Plan 20) | none |
| Greek | el-GR | — | Not started (Plan 20) | none |
| Thai | th-TH | — | Not started (Plan 20) | none |

A language is searchable by exact match as soon as it has a corpus. Lemma search needs an analyzer
for it; see the README's “Word forms and optional language models”.
