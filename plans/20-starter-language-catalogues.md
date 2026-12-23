# Plan 20: Channel catalogues for Acervo's starter languages

**Status:** In progress — all 17 catalogues generated and checked (2026-12-23); waiting for the
owner's review, after which this plan can be deleted

**Depends on:** nothing open. Read [`docs/channel-catalogues.md`](../docs/channel-catalogues.md)
first: it has the schema, the curation rules, what `enabled` does downstream, and the tracker this
plan fills in.

## Outcome

One catalogue in `config/channels/` for every language that has an Acervo starter vocabulary, so the
corpus, and the experiments that need languages other than Spanish, have sources to draw on. These
are **generated, lightly checked drafts**. The owner curates them later, so this plan aims for
coverage and honest flags, not a final editorial judgment.

## Languages

Re-read Acervo's `vocabularies/catalogue.json` (`../../products/acervo-llm-dictionary/` from this
repository) at the start of each session, in case starters were added. In 2026-12 it lists 20
starters in 19 languages. `es` and `zh` already have catalogues, which leaves 17:

en, ru, de, fr, it, pt, ja, ko, ar, hi, tr, vi, id, pl, nl, el, th

Name each file by its bare language tag (`pt.json`, not `pt-BR.json`): one catalogue serves every
regional starter of a language, as `es.json` serves es-MX and es-ES. The starter's region decides
which variety comes first (Brazil for `pt`, the US for `en`); other varieties are included.

## Decisions

- **Native speech, not talk about the language** (owner, 2026-12-22). The corpus is for finding
  real examples of native speakers using the language, so channels that are mostly *about* the
  language (grammar and vocabulary lessons, pronunciation, teacher monologues, linguistics outreach)
  are left out. Learner channels stay only when their content is natives talking, such as street
  interviews, and never dominate.
- **Variety labels prepare [Plan 21](21-variety-aware-search.md):** English country or region
  names, the starter's region first, `international` for mixed channels, listed per language in its
  evidence README.
- **About 15–30 channels per language,** in sections with names and descriptions in the style of
  `es.json`, spanning the speech styles listed in the curation rules. Fewer is fine for a language
  where few channels pass the checks. Say so in the report rather than padding the list.
- **Every channel passes a light check before it is written.** The check is cheap and uses
  metadata only. It catches channels that are empty, inactive, in the wrong language, Shorts or
  music only, or without source-language captions. Drop channels flagged empty, wrong-language or
  music-only. Keep borderline ones disabled, with the reason in their description ("captions on
  about half of recent videos"). Do not attempt a deep quality review.
- **Enabled policy.** All new channels are `enabled: false`, except:
  - **English and Russian:** enable about four complementary channels that pass the checks, with
    both clear and conversational speech. Plan 10's multilingual validation names these two
    languages, and the owner can review them.
  - `es` and `zh` keep their existing enabled sets. Do not touch those files, except to fix an
    error.

  Committed catalogues reach Acervo at its next pinned release, and Acervo downloads every enabled
  channel nightly. This policy keeps that to two new languages. An all-disabled catalogue is safe:
  `update` skips a language with nothing enabled.
- **Evidence is committed.** Each language's check results go to
  `experiments/channel-catalogues/<lang>/check.json`, plus a short `README.md` covering the date,
  the method, the counts per flag, the rejected candidates with their reason, and which channels are
  enabled and why. This is small metadata with no caption text. Raw yt-dlp dumps stay under the
  ignored `data/`.
- **No network-heavy work.** Many-video caption probes, audio and acquisition runs are out of
  scope, except one bounded smoke for the two enabled languages (step 4).

## Work

### 1 · Checker script (first session only)

`scripts/check_channels.py`: input is a catalogue file or a text file of channel URLs; output is one
JSON record per channel. Use yt-dlp metadata only (`--flat-playlist`, `-J`, `--skip-download`), and
reuse the runner pattern and error handling of `src/speech_retrieval/acquisition.py`
(`_run_ytdlp`, `discover_channel`). For each channel, record:

- the resolved channel URL, handle and title;
- the number of videos in the listing and the latest upload date;
- the share of the last ~30 titles whose script or language plausibly matches the target. This is a
  heuristic, so record the raw titles sample too;
- the share of very short items (under 90 s), as a Shorts or music signal;
- for 2 recent videos over 3 minutes: the keys of `subtitles` and `automatic_captions` that match
  the target language (manual versus automatic);
- `flags`: `unreachable`, `empty`, `inactive` (no upload in about 2 years and fewer than about 50
  videos), `shorts-or-music`, `wrong-language`, `no-source-captions`.

Sleep a second or two between requests, and back off on HTTP 429:
[`experiments/english-track-download-coverage`](../experiments/english-track-download-coverage/README.md)
hit 429s on automatic tracks. Add unit tests with an injected runner, like the acquisition tests.
Add a test that every file in `config/channels/` loads with `load_catalogue`, if none exists yet.

### 2 · Per language

1. Research candidates with web search: channel lists, "best YouTube channels in <language>"
   threads, the language's public broadcasters, podcast networks and street-interview channels. The
   prompt in [`docs/channel-catalogue-prompt.md`](../docs/channel-catalogue-prompt.md) lists the
   categories to cover. Gather about 1.5× the target count.
2. Run the checker over the candidates, and drop or downgrade channels by the rules above.
3. Write `config/channels/<lang>.json`: stable kebab-case IDs, `/videos` URLs, and varieties,
   styles and a concrete description per channel. No empty sections.
4. For `en` and `ru` only, enable about four channels, then run a bounded acquisition into a scratch
   data directory (about 2 videos per enabled channel) to confirm that captions really download.
   Record the counts in the report.
5. Validate the file, write the evidence directory, and update the tracker row in
   `docs/channel-catalogues.md`.
6. One commit per language.

### 3 · Running it

The work splits naturally by language. Plan on 4–5 sessions of 3–5 languages each, and close each
session by ticking the tracker below. Within a session, one subagent per language works well,
because each language is self-contained and the checker makes the verification mechanical. Suggested
order: en and ru first (they are the enabled ones and unblock Plan 10's multilingual validation),
then de, fr, it, pt, then ja, ko, then the rest.

## Tracker

- [x] Checker script and the all-catalogues-load test (`scripts/check_channels.py`; method in [`experiments/channel-catalogues/BRIEF.md`](../experiments/channel-catalogues/BRIEF.md))
- [x] en (starter set enabled) — 30 channels, 4 enabled
- [x] ru (starter set enabled) — 30 channels, 4 enabled
- [x] de — 30 channels, 0 enabled
- [x] fr — 30 channels, 0 enabled
- [x] it — 30 channels, 0 enabled
- [x] pt — 29 channels, 0 enabled
- [x] ja — 30 channels, 0 enabled
- [x] ko — 30 channels, 0 enabled
- [x] ar — 30 channels, 0 enabled
- [x] hi — 30 channels, 0 enabled
- [x] tr — 30 channels, 0 enabled
- [x] vi — 30 channels, 0 enabled
- [x] id — 30 channels, 0 enabled
- [x] pl — 30 channels, 0 enabled
- [x] nl — 30 channels, 0 enabled
- [x] el — 29 channels, 0 enabled
- [x] th — 30 channels, 0 enabled

## Acceptance

- Every new file loads, and `uv run pytest` passes with all catalogues present.
- Every channel in a new file has a check record, and every flag that was kept is explained in the
  channel's description.
- en and ru each have an enabled starter set with at least one cached transcript per enabled channel
  from the smoke run. Every other new file enables nothing.
- The tracker in `docs/channel-catalogues.md` and the checkboxes above are up to date.
- No personal notes, cookies, credentials or machine paths in catalogues or reports.

## Non-goals

- Curation beyond the light checks. That is the owner's later pass.
- Morphology, alignment or translation for the new languages.
- Changes in the Acervo repository.
- Regenerating `es.json` or `zh.json`.
