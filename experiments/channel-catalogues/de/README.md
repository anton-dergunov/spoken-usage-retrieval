# German channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/de.json`, the German catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of German talk:
street interviews, podcasts, talk and entertainment, vlogs, reportage, news, science and comedy.
The aim is a corpus that returns real examples of a word or phrase in use, so channels about the
language itself are left out. Acervo's starter is de-DE, so Germany comes first, then Austria and
Switzerland. All channels are disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic. It counted videos under 90 s as
  Shorts and probed two recent videos longer than 180 s with `yt-dlp -J`, without downloading
  media or caption text. Thresholds: `inactive` means the newest probed upload is more than 730
  days old and the channel lists fewer than 50 videos; `shorts-or-music` means a Shorts share of
  0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** run 1 checked 53 candidates. Eighteen handles were wrong, so I looked them
  up with `yt-dlp "ytsearch4:<name>"`, and run 2 added 16 corrected handles and 7 new candidates.
  Those two runs used a checker that misread YouTube's AI-dubbed videos (see below). The main
  session then fixed the checker, and run 3 rechecked all 58 reachable candidates from scratch
  with `--refresh`. `check.json` holds run 3 only. The 18 wrong handles stay in the candidate file
  as comments.
- **Candidates:** from knowledge of German-language media, checked against web searches:
  learner "best German YouTube channels" lists (used only for native-speech channels such as Easy
  German), public-broadcaster line-ups (ARD, ZDF, funk, NDR, WDR, BR, ORF, SRF), podcast rankings,
  ORF's announcement of its Zeit im Bild channel, SRF's pages about its YouTube formats, and
  Austrian YouTube rankings.
- **Hand checks:** before the fix, nine `yt-dlp -J` probes explained the false flags. Bares für
  Rares, Fritz Meinecke, Deutschland3000, DER STANDARD, unbubble, SPIEGEL, Michael Buchinger,
  Science Busters and Jung & Naiv all had `language: de-DE`, a German "original (default)" audio
  track, an English dub track, and both `en-orig` and `de-orig` ASR. Run 3 confirms them. For
  three Swiss videos (SRF Impact, SRF DOK, SRF Wissen), I downloaded the automatic and the
  creator-authored captions once and compared them, to judge how much Swiss German dialect each
  channel contains.

## Results

| Measure | Count |
|---|---|
| Candidates checked in run 3 | 58 |
| Candidates with no channel to check | 2 (hart aber fair, Markus Lanz) |
| `unreachable` | 0 |
| `empty` | 0 |
| `inactive` | 1 |
| `shorts-or-music` | 2 |
| `wrong-language` | 1 |
| `no-source-captions` | 0 |
| `titles-other-language` | 10 |
| Clean (no flag) | 46 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- Germany, conversation and podcasts: 6
- Germany, TV talk and comedy: 4
- Germany, vlogs and travel: 2
- Germany, documentary and news: 6
- Germany, science and education: 3
- Austria: 5
- Switzerland: 4

The ten `titles-other-language` flags come mostly from YouTube's AI dubbing: for these channels the
flat listing returns machine-translated English titles, while the audio and the probed metadata
are German. MrWissen2go, ZDF Magazin Royale and Zeit im Bild each had one probed video declared as
`en` with no source captions. The other probe on each channel was German, so the checker passed
them.

## Rejected candidates

| Channel | Reason |
|---|---|
| hart aber fair | No official channel found (`@hartaberfair` does not exist). |
| Markus Lanz | No channel of its own; its clips appear on ZDFheute Nachrichten. |
| `@rezo` | The handle belongs to an unrelated Shorts channel (`shorts-or-music`, `wrong-language`); I did not look further for Rezo's own channel. |
| Die Tagespresse | `inactive`, `shorts-or-music`: no upload since 2021 in the probes. |
| SRF Impact | `titles-other-language`. Its speech is largely Swiss German dialect. On a hand check, the creator captions (`de-CH`) were Standard German translations and the ASR came out as a mix of Standard German and dialect. |
| SRF Wissen | Clean, but the probed "Einstein" episode is in dialect, as on SRF Impact. I kept one dialect-heavy Swiss channel, SRF DOK, instead. |
| Datteltäter | Clean, but its recent uploads are guessing games in which performers imitate dubbed characters, not the sketches it was known for. |
| Deutschland3000 | Clean; long interviews, but only 19 listed videos, and it overlaps Hotel Matze. |
| Hoss & Hopf | `titles-other-language`; newest probed upload December 2025, and a fourth podcast was not needed. |
| Leeroy will's wissen! | Clean, with a strong archive of conversations with ordinary people, but the newest probed upload is from November 2023. |
| reporter | Clean, but the newest probed upload is from October 2025, and it overlaps Y-Kollektiv and STRG_F. |
| follow me.reports | Clean, but the newest probed upload is from June 2025, and it overlaps the other funk reportage. |
| NDR Doku, WDR Doku | Clean; left out for room, since 37 Grad and SPIEGEL TV cover documentary speech. |
| phoenix | Clean; long unedited debates and press events. Left out for room. The first addition to make for formal speech. |
| ZDFheute Nachrichten | `titles-other-language`; news plus many Markus Lanz talk-show clips. Left out for room. The first addition to make for talk-show speech. |
| DW Deutsch | Clean; a second news channel, partly aimed at an international audience. |
| Terra X Lesch & Co, Doktor Whatson, Breaking Lab, Simplicissimus, Finanzfluss | Clean; narration-heavy science and economics explainers, left out for room. |
| extra 3, ZDF Magazin Royale | Clean; satire that overlaps heute-show. ZDF Magazin Royale ended in December 2026. |
| Tedros Teddy Teclebrhan | `titles-other-language`; recent uploads are talk episodes rather than character sketches. Left out for room. |
| Quatsch Comedy Club | Clean; stand-up compilations, newest probed upload November 2024. |
| Survival Mattin | Clean; an outdoor vlog that overlaps Fritz Meinecke. |
| DER STANDARD | Clean; interviews and documentaries. Left out because Austria already has two news and talk sources. A good Austrian addition. |
| Michael Buchinger | `titles-other-language`; a single-speaker Viennese vlog, left out for room. |
| PULS 24 | Clean; Austrian private news that overlaps Zeit im Bild. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| unbubble | `titles-other-language` | Machine-translated titles; German audio and creator-authored German captions. A rare source of unscripted debate between ordinary people. |
| Jung & Naiv | `titles-other-language` | Machine-translated titles; German audio. Multi-hour interviews and complete government press conferences. |
| Die Nervigen Podcast | `titles-other-language` | Machine-translated titles; German audio. Young, informal conversation. Paused in October 2026, with about 200 episodes. |
| Fritz Meinecke | `titles-other-language` | Machine-translated titles; German audio. The main outdoor and vlog voice in the file. |
| SRF Dokus & Reportagen | `titles-other-language` | Titles shown in English. A large Swiss archive, kept with a clear warning that much of it is in dialect with translated captions. |

## Variety labels used

`Germany`, `Austria`, `Switzerland`. The de-DE starter maps to `Germany`, which comes first in the
file. ServusTV is labelled `Austria`, `Germany`, because some of its formats are made for its
German audience. No channel is labelled `international`.

## Enabled set

None. German is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share is a function-word heuristic. Where YouTube dubs a channel, the flat
  listing returns machine-translated titles, so the share understates German titles.
- The results are from a single point in time (22 December 2026). Activity, captions and dubbing
  change.
- No listening. The Swiss dialect judgement rests on comparing ASR with captions on three
  videos, not on the audio.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/de/candidates.txt \
  --language de --output data/channel-checks/de --refresh
```

Without `--refresh`, the checker resumes from `data/channel-checks/de/records.jsonl`.
