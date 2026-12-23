# Dutch channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/nl.json`, the Dutch catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Dutch talk:
podcasts, radio talk, talk shows and satire, cabaret, vlogs, journalism and documentary, science
and regional broadcasting. The aim is a corpus that returns real examples of a word or phrase in
use, so channels about the language itself are left out. Acervo's starter is nl-NL, so the
Netherlands comes first (21 of 30 channels), then Flanders and Surinamese Dutch. All channels are
disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic. It counted videos under 90 s as
  Shorts and probed two recent videos longer than 180 s with `yt-dlp -J`, without downloading
  media or caption text. Thresholds: `inactive` means the newest probed upload is more than 730
  days old and the channel lists fewer than 50 videos; `shorts-or-music` means a Shorts share of
  0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** run 1 checked 67 candidates. Four handles did not resolve. Run 2 resumed
  from `records.jsonl` and added 12 candidates: two channel-ID URLs for handles that did not
  resolve (De Vooravond, NPO Start Next) and ten new candidates, mostly Flemish comedy and
  podcasts. During run 1 the main session fixed a checker regression in which some locales' video
  lengths were misread as seconds. Dutch listings were not affected: run 1's Shorts shares are
  plausible and every reachable channel was probed. So run 1 was not repeated, and run 2 (new
  channels only) used the fixed checker. `check.json` holds 78 records: the 79 candidate lines
  minus the failed `@DeVooravond2021` handle, which I removed from the candidate file once its
  channel-ID URL was in it.
- **Candidates:** from knowledge of Dutch-language media, with handles confirmed by
  `yt-dlp "ytsearch5:<name>"` and checked against web searches: Dutch podcast rankings and
  overviews, learner "best Dutch YouTube channels" lists (used only for Easy Dutch), the public
  broadcasters' line-ups (NPO with BNNVARA, VPRO, NTR, KRO-NCRV, EO; the regional broadcasters;
  VRT and VTM in Flanders), Flemish YouTube and podcast rankings, and Surinamese media.
- **Hand checks:** three extra `yt-dlp -J` probes on ABC Suriname, and a reading of the probe
  metadata in `check.json` for every flagged channel (see Kept with a flag and Rejected
  candidates).

## Results

| Measure | Count |
|---|---|
| Candidates checked (records in `check.json`) | 78 |
| `unreachable` | 5 |
| `empty` | 0 |
| `inactive` | 1 |
| `shorts-or-music` | 2 |
| `wrong-language` | 8 |
| `no-source-captions` | 9 |
| `titles-other-language` | 2 |
| Clean (no flag) | 58 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- Netherlands, podcasts, interviews and radio talk: 4
- Netherlands, talk shows, satire, cabaret and sketches: 4
- Netherlands, vlogs and travel: 2
- Netherlands, journalism and documentary: 5
- Netherlands, science and education: 2
- Netherlands, regional broadcasters: 3
- Flanders: 8
- Suriname: 1
- Learner-oriented street interviews: 1 (Easy Dutch, Netherlands)

28 kept channels are clean; Nerdland and Average Rob are kept with flags (below). Every kept
channel's two probes carry Dutch source captions: creator-authored on Dylan Haegens, De Avondshow,
Zembla, Andere Tijden and BRUZZ (and one of the Universiteit van Nederland probes), and Dutch
original-language ASR (`nl-orig`) on the rest.

## Rejected candidates

| Channel | Reason |
|---|---|
| 3Onderzoekt (`@3Onderzoekt`) | `unreachable`. The EO youth programme has ended and has no channel under this handle; EO's other formats are on Wonder EO. |
| VRT MAX (`@vrt_max`), xoxo VRT, F.C. De Kampioenen (`@f.c.dekampioenen_vrt`) | `unreachable`: the handles from YouTube search did not resolve. Not chased further; Flanders already has eight channels. F.C. De Kampioenen (a classic Flemish sitcom) would be worth finding by channel ID. |
| ComedyTrain (`@ComedyTrain-2026`) | `wrong-language`, `no-source-captions`: the handle belongs to an unrelated Hindi channel. |
| HumorTV.nl | `no-source-captions`; no upload since 2015. |
| Wie is de Mol? | `shorts-or-music` (Shorts share 0.8). |
| Danny Ghosen (`@danny.ghosen`) | `shorts-or-music`; no long upload since 2019. |
| RTL Nieuws | `no-source-captions` on both probes. |
| VPRO Tegenlicht | `wrong-language`: the two recent probes are French and English interviews with Dutch subtitles; recent uploads are often interviews with foreign guests. |
| vpro documentary, VICE Nederland | `wrong-language`, `no-source-captions`: international documentaries in English (and Italian). |
| Studio Brussel | `wrong-language`, `no-source-captions`: recent uploads are music sessions. |
| Lieven Scheire (own channel) | `wrong-language`, `no-source-captions`, newest probe February 2024. He is on Nerdland instead. |
| ABC Suriname | `wrong-language`, `no-source-captions`. The news is in Surinamese Dutch, but the videos are declared English, and three extra probes found only English ASR (`en-orig`), so no usable Dutch captions. |
| David Galle | `titles-other-language`; only 10 listed videos, a third of them Shorts. |
| Kamal Kharmach | `inactive`: 16 videos, newest 2021. |
| Man man man, de podcast | Clean, but only 7 listed videos, newest December 2024. |
| De Vooravond | Clean, but no upload since June 2021. |
| De Wereld Draait Door (`@DWDD`) | Clean, but no upload since March 2020 (the show ended). A large archive of talk-show speech; a possible addition. |
| VPRO Dorst | Clean, but no upload since 2019. |
| VPRO | Clean, but one probe is an English interview (Club Lees); mixed language. |
| De Volksjury | Clean, but only 4 listed videos. |
| Pointer | Clean, 33 videos; overlaps Zembla. |
| Chatmo NL | Clean; challenge vlogs, not street interviews as hoped, and overlaps StukTV. |
| Kalvijn, Raoul, Charlotte Travels | Clean vlogs and travel channels, left out for room. Charlotte Travels is the first addition to make for travel speech. |
| Vandaag Inside | Clean; colloquial table talk among three men, left out for room. The first addition to make for informal talk-show speech. |
| Sluipschutters | Clean, creator-authored captions, but 45% Shorts; BNNVARA sketch comedy, left out for room. |
| Jiskefet, Jan Jaap van der Wal, Tim Fransen, Kasper van der Laan | Clean; classic sketch comedy, radio cabaret and stand-up, left out for room (Herman Finkers covers cabaret). |
| Comedy Station Nederlandstalig | Clean, but stand-up compilations with no upload since January 2024. |
| NOS | Clean, but 45% Shorts; NOS Stories and Nieuwsuur cover the NOS. |
| EenVandaag, Kassa | Clean; current affairs and consumer journalism that overlap Nieuwsuur and BOOS. |
| BNNVARA, KRO-NCRV, Wonder EO, NPO Start Next | Clean umbrella channels of the broadcasters, mixing many formats (KRO-NCRV also posts music). Left out in favour of single-format channels; Wonder EO is a good source of personal life stories. |
| AT5, Rijnmond | Clean; Amsterdam and Rotterdam regional news. Left out because their speech is less regionally distinct than Brabant, Limburg and Groningen. |
| VTM NIEUWS, HLN.be | Clean; Flemish news that overlaps VRT NWS. |
| Lukas Lelie | Clean; Flemish stand-up, left out for room (Xander De Rycke covers it). |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Nerdland | `titles-other-language` | The title heuristic misses titles such as "Nerdland Maandoverzicht"; both probes are declared Dutch with `nl-orig` ASR. Two- to three-hour Flemish science conversation. |
| Average Rob | `wrong-language`, `no-source-captions` | The creator declares videos as `en-US`, but both probes carry Dutch original-language ASR (`nl-orig`). `select_caption_track` picks `nl-orig` for a Dutch source whatever the declared language, so the pipeline can use it. A few titles are English, so some videos may be in English. |

## Variety labels used

`Netherlands`, `Brabant`, `Limburg`, `Groningen`, `Flanders`, `Suriname`. The nl-NL starter maps
to `Netherlands`, which comes first in the file. The three regional broadcasters carry
`Netherlands` plus their region, because their interviewees speak with clearly regional accents
and sometimes dialect. BRUZZ (Brussels) is labelled `Flanders`. Culturu TV, a Surinamese community
channel that films in both the Netherlands and Suriname, is labelled `Suriname`. No channel is
labelled `international`.

## Enabled set

None. Dutch is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share is a function-word heuristic; short Dutch titles without function
  words (such as "Nerdland Maandoverzicht") count as other-language.
- The results are from a single point in time (23 December 2026). Activity, captions and dubbing
  change.
- No listening. The regional and Sranantongo judgements rest on titles, channel descriptions and
  knowledge of the programmes, not on the audio. ASR quality on dialect (Limburg, Groningen,
  Sranantongo on Culturu TV) is untested.
- Easy Dutch now also posts vocabulary and grammar explanations alongside street interviews; its
  videos would need filtering by title if it were enabled.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/nl/candidates.txt \
  --language nl --output data/channel-checks/nl --refresh
```

Without `--refresh`, the checker resumes from `data/channel-checks/nl/records.jsonl`.
