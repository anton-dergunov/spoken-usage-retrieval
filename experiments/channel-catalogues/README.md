# Channel catalogues for the starter languages (Plan 20)

## Purpose

Plan 20 (completed and deleted; its text is in git history) asked for a YouTube channel catalogue for
each of the 17 languages of Acervo's starter vocabularies that had none. The corpus they feed exists
to find **real examples of native speakers using a word or phrase**, so the catalogues keep channels
where natives talk, and leave out channels about the language itself (grammar, vocabulary and
pronunciation lessons, teacher monologues, linguistics outreach).

The files were generated and lightly checked, then reviewed and accepted by the owner on
23 December 2026.

## Method

- **Date:** 22–23 December 2026, with yt-dlp 2026.8.19.
- **Generation:** one agent per language, briefed with [`BRIEF.md`](BRIEF.md) plus a paragraph of
  language specifics: the starter region first, the varieties to cover, typical channel kinds, and
  caption caveats. Each agent researched about 35–45 candidates with web search, checked them, wrote
  the catalogue and its evidence, and reported back. The main session spot-checked each file and
  cross-checked them all at the end (below).
- **Check:** [`scripts/check_channels.py`](../../scripts/check_channels.py) reads metadata only, with
  no downloads and no caption text. Per channel it fetches one flat listing of up to 60 recent
  uploads and probes two recent videos over 3 minutes with `yt-dlp -J`. From these it derives the
  share of Shorts (under 90 s), the spoken language (the `-orig` ASR track, or the declared language
  for dubbed videos), the source-language caption tracks (creator-authored or original-language
  automatic, never YouTube's translations), the latest probed upload, and the share of titles in the
  target language (a heuristic). Flags: `unreachable`, `empty`, `inactive` (no probed upload for
  about 2 years and under 50 videos), `shorts-or-music`, `wrong-language`, `no-source-captions`, plus
  the informational `titles-other-language`.
- **Decisions:** channels flagged `empty`, `wrong-language` or `shorts-or-music` were dropped, and so
  were channels about the language. Channels flagged `inactive` or `no-source-captions` were kept,
  disabled, only when still clearly valuable, with the reason written into their description. Each
  catalogue stops at 30 channels; most languages had more clean candidates than that, and each
  README lists the best ones left out.
- **Enabled sets:** English and Russian each enable four complementary channels (Plan 29's
  multilingual validation needs them). A bounded smoke acquisition (`--limit 8 --scan-limit 10`)
  confirmed that captions download: 8 of 8 transcripts for each language, at least one per enabled
  channel. Every other language enables nothing, so Acervo's nightly update skips it.

### Checker changes during the run

Three problems were found and fixed while the run was under way. Each language's README says which
version it used.

1. **Dubbed videos (after en, ru and de).** Videos with YouTube's AI-dubbed audio list one `-orig`
   caption track per dub, and the first version took the first one as the spoken language. That
   produced false `wrong-language` and `no-source-captions` flags (all 12 English `wrong-language`
   flags, 22 in Russian). The declared language now picks among several `-orig` tracks, and the
   three languages were re-checked.
2. **English titles (from ko on).** By default YouTube serves creator-provided or machine-translated
   English titles, which made `titles-other-language` mostly noise and would have made the
   titles-only `wrong-language` fallback unreliable. Titles now come from a listing in the target
   language's locale.
3. **Locale durations (found in id).** That locale listing also supplied durations, and Indonesian
   writes `53.48` for 53 min 48 s, which yt-dlp reads as seconds. The Indonesian agent worked around
   it with [`id/check_channels_id.py`](id/check_channels_id.py). Durations now come from the default
   listing and only titles from the locale one. hi, tr, vi, ko, pl and nl, checked with the earlier
   version, show no sign of the problem (no channel flagged Shorts-only without probes).

A fourth was fixed after the run, on 24 December 2026, for [the caption experiment](../caption-sources/README.md).
The saved records were not re-made. The declared and the recognized language disagree in only 11 of the 2,135
saved probes, so few flags could change.

4. **Captions of a dub.** A Chinese video with one English dub lists a single `en-orig` track, and the checker took
   it as the spoken language. The audio track that YouTube marks as original now decides, then the declared
   language, and a single `-orig` track only when neither is known. An automatic track also counts as source
   captions only if YouTube recognized it: machine translations carry `tlang` in their URL.

## Results

| Language | Tag | Records | Distinct reachable | Usable in check¹ | Kept | Sections | Enabled | Variety labels |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [English](en/README.md) | `en` | 66 | 60 | 57 | 30 | 10 | 4 | Australia, Canada, Ireland, New Zealand, United Kingdom, United States, international |
| [Russian](ru/README.md) | `ru` | 55 | 54 | 48 | 29 | 8 | 4 | Belarus, Estonia, Kazakhstan, Russia, international |
| [German](de/README.md) | `de` | 58 | 58 | 56 | 30 | 7 | — | Austria, Germany, Switzerland |
| [French](fr/README.md) | `fr` | 111 | 81 | 71 | 30 | 10 | — | Belgium, Burkina Faso, Cameroon, Côte d'Ivoire, France, Québec, Switzerland |
| [Italian](it/README.md) | `it` | 62 | 62 | 56 | 30 | 6 | — | Apulia, Italy, Milan, Naples, Rome, Sicily, Southern Italy, Switzerland |
| [Portuguese](pt/README.md) | `pt` | 64 | 64 | 60 | 29 | 7 | — | Angola, Brazil, Minas Gerais, Mozambique, Northeast Brazil, Portugal, Rio de Janeiro, Southern Brazil, São Paulo |
| [Japanese](ja/README.md) | `ja` | 74 | 73 | 58 | 30 | 7 | — | Aichi, Hokkaido, Japan, Kansai, Okinawa, Tokyo |
| [Korean](ko/README.md) | `ko` | 70 | 68 | 66 | 30 | 8 | — | Gyeongsang, Jeju, Jeolla, North Korea, South Korea |
| [Arabic](ar/README.md) | `ar` | 72 | 72 | 68 | 30 | 8 | — | Modern Standard Arabic, Egypt, Levant (Jordan, Lebanon, Palestine, Syria), Gulf (Kuwait, Saudi Arabia, UAE), Iraq, Maghreb (Algeria, Morocco, Tunisia), international |
| [Hindi](hi/README.md) | `hi` | 61 | 57 | 52 | 30 | 7 | — | Bihar, Delhi, India, Madhya Pradesh, Mumbai, Pakistan, Rajasthan, Uttar Pradesh, Uttarakhand |
| [Turkish](tr/README.md) | `tr` | 68 | 67 | 61 | 30 | 9 | — | Black Sea, Central Anatolia, Istanbul, Northern Cyprus, Southeast Turkey, Turkey |
| [Vietnamese](vi/README.md) | `vi` | 64 | 64 | 59 | 30 | 8 | — | Central Vietnam, Northern Vietnam, Southern Vietnam, overseas |
| [Indonesian](id/README.md) | `id` | 62 | 62 | 56 | 30 | 7 | — | Eastern Indonesia, Indonesia, Jakarta, Java, Sumatra |
| [Polish](pl/README.md) | `pl` | 60 | 60 | 59 | 30 | 8 | — | Podhale, Podlasie, Poland, Silesia |
| [Dutch](nl/README.md) | `nl` | 78 | 73 | 60 | 30 | 9 | — | Brabant, Flanders, Groningen, Limburg, Netherlands, Suriname |
| [Greek](el/README.md) | `el` | 55 | 55 | 49 | 29 | 7 | — | Athens, Crete, Cyprus, Greece |
| [Thai](th/README.md) | `th` | 66 | 66 | 57 | 30 | 9 | — | Isan, Northern Thailand, Southern Thailand, Thailand |
| **Total** | | **1,146** | **1,096** | | **507** | | **8** | |

¹ Records with no flag other than the informational `titles-other-language`. "Records" counts every
checked URL, including wrong handles that were corrected and checked again; "Distinct reachable"
counts the channels behind the reachable records.

**Changed afterwards.** On 25 December 2026 one Russian channel that the owner blocked was removed from the records and all
counts, and some video titles were removed from the `title_sample` lists and probes. `title_language_share` was measured on the
complete lists.

**Cross-check across all 17 files (main session):** every channel has a check record (matched by
handle, or by channel ID for the two channels without a working handle). Every flag a kept channel
carries is reflected in its description. Every URL is an uploads (`/videos`) URL. Nothing is enabled
outside en and ru. No machine paths or credentials appear; the only "cookies" in `check.json` files
are yt-dlp's standard age-restriction error text. The full test suite passes with all 19 catalogues
present.

## Regions

On 24 December 2026 every channel in all 19 catalogues (these 17 plus the earlier `es` and `zh`; 548
channels) got a `regions` list: the ISO 3166 codes of the countries its main speakers come from, which
regional search matches on. The values are **derived from the `varieties` labels above by a lookup
table, without a model and without a new check of the channels**, so a wrong label gives a wrong region.

- **Table:** all 123 (language, label) pairs were mapped by hand. A country label gives its code; a
  place inside a country gives that country (Kansai → `JP`, Québec → `CA`, Flanders → `BE`, Rioplatense →
  `AR`, Isan → `TH`, Northern Cyprus → `CY`). Labels that name no single country give nothing: Latin
  America, Levant, Gulf, Maghreb, Modern Standard Arabic, Mandarin, Greater China, international,
  overseas.
- **Channel value:** the union over its labels, in label order.
- **Decided per channel:** 37 channels where the labels alone do not settle it (several countries,
  `international`, or no country) were read one by one, by description, and the owner approved the list:

| Regions | Channels |
| --- | --- |
| None (17) | ar: al-jazeera-documentary, al-jazeera-arabic, aj-plus-arabi, dw-arabic, asharq-podcasts, atheer, al-mokhbir-al-eqtisadi · en: lex-fridman, veritasium · es: dreaming-spanish, vice-en-espanol, dw-espanol, bbc-news-mundo · vi: little-saigon-tv, nguoi-viet-daily-news · zh: shuoshuochinese, phoenix-tv |
| One home country (14) | ar: thmanyah-podcasts `SA` · de: servustv `AT` · en: the-diary-of-a-ceo `GB` · es: luisito-comunica `MX`, alan-por-el-mundo `MX`, enchufetv `EC` · ko: story-from-north-korea `KP` · ru: the seven channels also labelled `international`, `RU` |
| Several (6) | ar: easy-arabic `EG` `PS` `TN` · es: easy-spanish `ES` `MX` · ko: now-on-my-way `KR` `KP` · zh: dashu-mandarin `CN` `TW`, lazy-chinese `TW` `CN`, laogao `CN` `SG` |

**Effect on the local Spanish corpus** (251 videos from four enabled channels): a search for `es-MX`
matches 103 videos, but 100 of them are Easy Spanish, which counts as both Spain and Mexico. A clip that
ranks first for `es-MX` may therefore still have a speaker from Spain. Enabling more single-country
Mexican channels is what would sharpen this.

## Patterns worth knowing for review

- **Learner channels drift towards lessons.** Easy English, Easy Italian, Easy Portuguese, Easy Dutch,
  Easy Greek and Easy Arabic now mix vocabulary and grammar episodes into their street interviews.
  They are kept disabled, with a warning. Korean, Japanese, Indonesian, Vietnamese, Hindi and Thai
  keep no learner channel, because the candidates were lesson channels.
- **Public broadcasters often lack captions.** BBC's Hindi, Vietnamese, Indonesian, Thai, Russian and
  Arabic services, La7, NOVE, Sky TG24, Nikkei, Channel 3 (Thailand), PBS NewsHour and 1News had no
  caption track on the probed videos, and several were confirmed on older videos by hand.
- **Regional broadcasters are often Shorts-heavy** (Japanese local stations, MEGA and Alpha in Greece,
  RTP's main channel).
- **Dialect labels rest on channel knowledge, titles and occasional caption word counts, not on
  listening.** This applies to Swiss and Austrian German, Cypriot Greek, Kansai, Okinawan, Isan,
  Papuan Malay (Epen Cupen), the Vietnamese regions and the Arabic dialects. Dialect speech with
  Standard-language captions is a translation, which matters most for Swiss German (SRF DOK is kept
  with a warning).
- **Declared language can be wrong.** A few channels declare English on non-English audio (Average Rob
  in Dutch, せやろがいおじさん in Japanese). The checker trusts the declaration when several `-orig`
  tracks exist, and the acquisition picks the target-language `-orig` track when one is present.

## Limitations

Two probes per channel at one point in time, from one network; a title heuristic; no listening; and
descriptions partly written from the agents' general knowledge (each README says where). Caption
quality was not measured here; [the caption experiment](../caption-sources/README.md) covers that.

## Reproduce

```bash
uv run python scripts/check_channels.py config/channels/<lang>.json \
  --output data/channel-checks/<lang>-recheck
```

Each language's README has the exact candidate-list command. Raw records and candidate lists stay in
the ignored `data/channel-checks/`.
