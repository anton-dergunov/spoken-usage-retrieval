# Italian channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/it.json`, the Italian catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Italian talk:
street interviews, video podcasts and talk radio, vlogs and travel, journalism and public
broadcasting, science, and scripted comedy. The aim is a corpus that returns real examples of a
word or phrase in use, so channels about the language itself are left out. Acervo's starter is
it-IT, so Italy comes first, with northern, central and southern speakers, then Swiss Italian. All
channels are disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic. It counted videos under 90 s as
  Shorts and probed two recent videos longer than 180 s with `yt-dlp -J`, without downloading
  media or caption text. Thresholds: `inactive` means the newest probed upload is more than 730
  days old and the channel lists fewer than 50 videos; `shorts-or-music` means a Shorts share of
  0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** one run of 62 candidates, after the checker fix for AI-dubbed videos, with
  no rate-limit back-offs. Handles were confirmed before the run with YouTube's channel search
  through yt-dlp, so none was unreachable.
- **Candidates:** from knowledge of Italian-language media, checked against web searches: learner
  "best Italian YouTube channels" lists (used only for native-speech channels such as Easy Italian
  and Fanpage), Italian video-podcast rankings and press coverage, the line-ups of Rai, La7,
  Mediaset, NOVE and RSI, Italian YouTuber rankings for travel and vlogs, and Italian sketch
  comedy, chosen so that Milan, Rome, Naples, Campania, Apulia and Sicily are represented.
- **Hand checks:** a flat listing of Cerbero Podcast showed every listed video as
  `subscriber_only`. Four `yt-dlp -J` probes of La7 Attualità clips and NOVE ("Che tempo che fa")
  interviews found no manual and no automatic captions. For Uccio De Santis and I Soldi Spicci I
  downloaded the `it-orig` automatic captions of one probed video each, once, to judge how much
  dialect the ASR has to cope with. The Mudù sketch came out as readable Apulian-accented Italian;
  the I Soldi Spicci probe turned out to be a comic song.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 62 |
| `unreachable` | 0 |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 1 |
| `wrong-language` | 2 |
| `no-source-captions` | 5 |
| `titles-other-language` | 32 |
| Clean (no flag) | 26 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- Italy, street interviews, podcasts and conversation: 10
- Italy, vlogs, travel and food: 4
- Italy, journalism and public broadcasting: 4
- Italy, science and education: 4
- Italy, scripted comedy: 6
- Switzerland: 2

The 32 `titles-other-language` flags come from YouTube's AI dubbing: for most Italian channels the
flat listing returns machine-translated English titles, while both probed videos were declared
Italian with `it-orig` automatic captions. Only Easy Italian has genuinely English titles. The
`wrong-language` flags on La7 Attualità and TG La7 are an artefact of their full episodes having no
declared language and no captions at all. No channel was `inactive` by the checker's rule, because
every candidate listed 60 videos, but several had no recent upload (see the table below).

## Rejected candidates

| Channel | Reason |
|---|---|
| Cerbero Podcast | Counted clean, but both probes and every listed video are members-only; it announces the closing of its archive channel. Nothing the pipeline can download. |
| La7 Attualità | `wrong-language`, `no-source-captions`: no captions on full episodes or on four hand-probed clips. La7 talk shows (Piazzapulita, Otto e mezzo, Propaganda Live) are therefore out. |
| La7 | `titles-other-language`, `no-source-captions`: no captions on the probes. |
| TG La7 | `wrong-language`, `no-source-captions`: news editions without captions. |
| NOVE | `no-source-captions`: "Che tempo che fa" and Crozza clips without captions, confirmed on two hand probes. |
| Sky TG24 | `titles-other-language`, `no-source-captions`; nearly half its listing is Shorts. |
| Mediaset Infinity | `shorts-or-music`: 78 % Shorts. No official Le Iene channel was found. |
| RaiNews | `titles-other-language`; 53 % Shorts, and the long videos include a daily news bulletin in English. |
| Zanzara Republic | Clean, with full "La Zanzara" episodes, but a fan re-upload collection by its own description. The official Radio 24 channel is kept instead. |
| Cachemire Podcast | `titles-other-language`; newest probed upload May 2023, and it overlaps Tintoria. |
| Pulp Podcast | `titles-other-language`; a fourth celebrity podcast, overlapping Muschio Selvaggio. Left out for room. |
| Cronache di spogliatoio | `titles-other-language`; football interviews and challenges. Left out for room; a good addition for sports speech. |
| Lo Zoo di 105 | Clean, but a radio comedy show with 30 % Shorts and a newest probed upload from August 2025. |
| theShow | Clean; social experiments and pranks with passers-by, but many uploads are members-only duplicates. Left out for room. |
| Corriere della Sera, la Repubblica | Clean or `titles-other-language`; nearly half of each listing is Shorts, and they overlap Fanpage and Il Post. |
| Da Costa a Costa (Francesco Costa) | `titles-other-language`; single-speaker US-politics commentary that overlaps Il Post. |
| Breaking Italy | `titles-other-language`; daily news monologue. Left out for room. |
| HumanSafari | `titles-other-language`; only 18 listed videos. Nicolò Balini's main channel is kept instead. |
| Daniele Doesn't Matter | Clean; reaction and "try not to laugh" videos with little sustained speech. |
| Cookaround | `titles-other-language`; recipe videos that overlap Chef Max Mariola, who talks more. |
| Rick DuFer, link4universe, Elisa True Crime, Starting Finance, Marco Montemagno | `titles-other-language`; single-speaker philosophy, astronomy, true-crime, finance and business monologues. Left out for room. link4universe's newest probed upload is from May 2026. |
| Dario Moccia (`@DarioMocciaChannel`) | Clean, but the newest probed upload is from October 2020; probably his old channel. |
| Gli Autogol | Clean; recent uploads are cartoons, songs and vlogs rather than their football sketches. |
| Nirkiop | `titles-other-language`; newest probed upload July 2023. |
| Il Terzo Segreto di Satira | Clean, but the newest probed upload is from September 2023. |
| Telebalasso (Natalino Balasso) | Clean, but recent uploads are trailers and short messages. |
| Telenorba | Clean, but its long videos are the same Mudù compilations as Uccio De Santis's channel. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Easy Italian | `titles-other-language` | Genuinely English titles. The only learner channel, kept for its street interviews; about half the recent uploads are "Super Easy Italian" vocabulary and grammar episodes, which the description warns about. |
| Tintoria Podcast | `titles-other-language` | Machine-translated titles; Italian audio. Comedians' long conversations. |
| SUPERNOVA - Ale Cattelan | `titles-other-language` | Machine-translated titles; Italian audio. A talk-show interview format. |
| esse | `titles-other-language` | Machine-translated titles; Italian audio. Young urban speakers from many cities. |
| Nicolò Balini (Human Safari) | `titles-other-language` | Machine-translated titles; Italian audio. The main travel documentary voice. |
| Stefano Tiozzo | `titles-other-language` | Machine-translated titles; Italian audio. |
| Chef Max Mariola | `titles-other-language` | Machine-translated titles; Italian audio. The strongest Roman accent in the file. |
| Fanpage.it | `titles-other-language` | Machine-translated titles; Italian audio. Naples-based journalism with many interviewees. |
| Will Media | `titles-other-language` | Machine-translated titles; Italian audio. |
| Geopop | `titles-other-language` | Machine-translated titles; Italian audio. |
| Dario Bressanini | `titles-other-language` | Machine-translated titles; Italian audio. |
| Le Coliche | `titles-other-language` | Machine-translated titles; Italian audio. Roman sketches. |
| The Jackal | `titles-other-language` | Machine-translated titles; Italian audio. Neapolitan sketches; newest probed upload June 2026. |
| Casa Surace | `titles-other-language` | Machine-translated titles; Italian audio. Southern sketches; newest probed upload July 2026. |
| Radiotelevisione svizzera (RSI) | `titles-other-language` | Machine-translated titles; Italian audio. One of two Swiss Italian sources. |

Two clean channels are kept with a caveat in their description: I Soldi Spicci (newest probed
upload May 2025, comic songs mixed in) and Rai (song performances mixed in with talk-show clips).

## Variety labels used

`Italy`, `Milan`, `Rome`, `Naples`, `Southern Italy`, `Apulia`, `Sicily`, `Switzerland`. The it-IT
starter maps to `Italy`, which every Italian channel carries first and which comes first in the
file. A second, regional label is added only where the channel has a strong regional identity in
its speech: Il Milanese Imbruttito (`Milan`), Chef Max Mariola and Le Coliche (`Rome`), The Jackal
(`Naples`), Casa Surace (`Southern Italy`, since it is about the South in general), Uccio De Santis
(`Apulia`) and I Soldi Spicci (`Sicily`). Swiss Italian from RSI is `Switzerland`. No channel is
labelled `international`.

## Enabled set

None. Italian is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share is a function-word heuristic. Because YouTube dubs most of these
  channels, the flat listing returns machine-translated titles and the share understates Italian
  titles.
- The results are from a single point in time (22 December 2026). Activity, captions, dubbing and
  members-only status change.
- No listening. The judgement of dialect in the comedy channels rests on channel knowledge and on
  reading the automatic captions of two videos, not on the audio. Neapolitan, Barese or Sicilian
  lines in those sketches will be transcribed by Italian ASR, imperfectly.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/it/candidates.txt \
  --language it --output data/channel-checks/it
```

Add `--refresh` to ignore earlier records; without it, the checker resumes from
`data/channel-checks/it/records.jsonl`.
