# French channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/fr.json`, the French catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of French talk:
long-form interviews and podcasts, talk shows, sketches, vlogs and travel, journalism and
documentary, archives, science and comedy. The aim is a corpus that returns real examples of a word
or phrase in use, so channels about the language itself are left out. Acervo's starter is fr-FR, so
France comes first, then Québec, Belgium, Switzerland and francophone Africa. All channels are
disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic. It counted videos under 90 s as
  Shorts and probed two recent videos longer than 180 s with `yt-dlp -J`, without downloading
  media or caption text. Thresholds: `inactive` means the newest probed upload is more than 730
  days old and the channel lists fewer than 50 videos; `shorts-or-music` means a Shorts share of
  0.6 or more; the title-language threshold is 0.4. The checker already contained the AI-dubbing
  fix described in the brief.
- **Run chronology:** run 1 checked 69 candidates; 29 guessed handles did not resolve
  (`unreachable`). I looked up the right handles with `yt-dlp "ytsearch3:<name>"` and run 2, which
  resumed from `records.jsonl`, added 42 more URLs: 26 corrected handles (HugoDécrypte has two channels, and La Nouvelle Chaîne Ivoirienne was rechecked under a second spelling of its handle) and 16 new candidates.
  `check.json` holds all 111 records of both runs, including the 29 unresolved guesses; in the
  candidate file those lines are commented out as `# unresolved:`.
- **Candidates:** from knowledge of French-language media, checked against web searches and
  YouTube searches: Québec podcast rankings and press coverage of Québec podcasts on YouTube,
  Belgian and Ivorian YouTube rankings and press articles, reports of the Swiss public broadcaster's
  audience council about its youth and social-media channels, and the line-ups of the public
  broadcasters (France Télévisions, INA, Radio France, Radio-Canada, Télé-Québec, RTBF, RTS).
  French-teaching channels were not considered, except Easy French.
- **Hand checks:** for the kept channels I read the probed titles, durations, declared languages and
  caption tracks in the records, to confirm the format and to find voice-over or foreign-language
  interviews (Konbini, Brut, Envoyé spécial).

## Results

| Measure | Count |
|---|---|
| URLs checked (runs 1 and 2) | 111 |
| `unreachable` (wrong guessed handles) | 29 |
| Records of reachable channels | 82 (81 distinct channels; La Nouvelle Chaîne Ivoirienne has two records) |
| `empty` | 0 |
| `inactive` | 1 |
| `shorts-or-music` | 4 |
| `wrong-language` | 4 |
| `no-source-captions` | 7 |
| `titles-other-language` | 34 |
| Clean (no flag) | 39 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Of the 29 unresolved guesses, 20 were corrected and rechecked in run 2. Tipik's corrected handle
(`@TipikRTBF`, from a YouTube search) did not resolve either. The other eight were not pursued: Lama
Faché (list videos), Poisson Fécond (narrated list videos), Vilebrequin, Le Soir and 98.5 Montréal
(not needed once their sections were full), Temps présent (no channel of its own; its reports are
on the RTS channel), Agalawal (Parlement du rire covers Ivorian stand-up) and Les Bobodiouf (the
handle found by search did not resolve).

The 34 `titles-other-language` flags come almost all from YouTube's AI dubbing: for these
channels the flat listing returns machine-translated English titles, while the probed videos
declare French, carry `fr-orig` ASR and have French audio. The flag is informational.

Kept per section:

- France, long-form interviews and podcasts: 4
- France, TV talk shows and scripted comedy: 3
- France, vlogs, travel and adventure: 2
- France, journalism, documentary and archives: 4
- France, science and education: 2
- Québec: 6
- Belgium: 2
- Switzerland: 3
- Francophone Africa: 3
- Learner-oriented street interviews: 1 (Easy French)

## Rejected candidates

| Channel | Reason |
|---|---|
| `@brut`, `@legend` | Unrelated channels at guessed handles (`wrong-language`); the real channels are `@BrutFR` and `@legendmedia`, both kept. |
| `@RAD`, `@tipik` | Unrelated one-video channels at guessed handles (`shorts-or-music`). Rad is kept as `@Radpointca`; Tipik's real handle did not resolve and was not pursued. |
| Tout le monde en parle (`@toutlemondeenparle`) | `inactive`: seven videos, the newest from 2012. |
| France Inter | `no-source-captions` on both probes; France Culture covers filmed radio. |
| Les Grosses Têtes | `no-source-captions` on both probes. |
| M6+ Humour | `no-source-captions`; only two listed videos (Scènes de ménages clips). |
| BBC Afrique | `no-source-captions` on both probes. |
| Abidjan.net TV | `wrong-language`, `no-source-captions`: no language declared and no captions on the probes. |
| Vincent Veillon | `shorts-or-music`: four listed videos. |
| Floodcast | Clean, but only three listed videos, the newest from September 2025. |
| HugoDécrypte - Grands formats | `titles-other-language`; one probed video was in English (`en`, no source captions). |
| HugoDécrypte - Actus du jour | `titles-other-language`; a single host reading daily news; left out for room. |
| Thinkerview | Clean; multi-hour interviews, but the newest probed upload is from March 2025 and interviews with foreign guests use interpreters. A good addition if it is active again. |
| Underscore_, Clique TV | Clean or `titles-other-language`; a live tech talk show and Mouloud Achour's interviews, left out for room. Underscore_ is the first addition to make for fast informal studio talk. |
| Popcorn | `titles-other-language`; a Twitch talk show that overlaps Un bon moment and Quotidien. |
| Micode, Gaspard G | Clean; tech documentary and youth journalism, left out for room. |
| Complément d'enquête | Clean; a second France 2 investigative magazine that overlaps Envoyé spécial. |
| Le Monde, franceinfo, Le Parisien | Clean or `titles-other-language`; news and explainers, partly narrated, that overlap Brut and Envoyé spécial. |
| LCP, Public Sénat | `titles-other-language`; parliamentary channels with long debates. Left out for room; LCP is the first addition to make for formal political speech. |
| INA Officiel | `titles-other-language`; overlaps INA Société, which is more focused on ordinary people. |
| Squeezie, Mcfly et Carlito | Clean; entertainment and game formats among creators, left out for room. |
| Science Étonnante, DirtyBiology, Dr Nozman, Le Réveilleur | Clean or `titles-other-language`; single-narrator science explainers, left out for room. |
| Golden Moustache, Palmashow | Clean, but the newest probed uploads are from 2021 and 2023. |
| Cyprien | Clean; sketches with creator captions, but the newest probed upload is from May 2026 and Studio Bagel covers sketches. |
| Jamel Comedy Club | Clean; stand-up, left out for room. |
| Noovo | Clean; Québec private TV with reality-show clips (Occupation Double) and a quarter of Shorts. Left out for room. |
| Sans Filtre, Avant de mourir | Clean or `titles-other-language`; Québec interview podcasts that overlap Tout le monde s'haït. Avant de mourir's newest probed upload is from January 2026. |
| QUB | Clean, but one probe had no captions; Québec talk radio that overlaps Radio-Canada Info. |
| Urbania | `titles-other-language`; Québec digital media, left out for room. |
| Radio-Canada Archives | Clean; archive footage of Québec, left out because the Québec section was full. A good addition for older Québec speech. |
| RTBF Info | `titles-other-language`; overlaps the main RTBF channel. |
| RTS Info, RTS Archives, 52 minutes RTS | `titles-other-language` or clean; news, archives and satire that overlap the three kept RTS channels. |
| Thomas Wiesel | Clean; Swiss stand-up comedy, left out for room. |
| RTI Officiel | `titles-other-language`; Ivorian public TV news that overlaps NCI. |
| Afrique Comedy | Clean; overlaps the official Parlement du rire channel, whose clips it also posts. |
| Ma Famille | Clean; an Ivorian sitcom, but the newest probed upload is from 2017. |

## Kept with a flag

Every flag on a kept channel is `titles-other-language`, and each of these channels says so in its
description. In all cases the probed videos are French, with `fr-orig` automatic captions or
creator-authored captions.

| Channel | Flag | Why kept |
|---|---|---|
| LEGEND | `titles-other-language` | Machine-translated titles. Long life-story interviews, the main long-form source for France. |
| Konbini France | `titles-other-language` | Machine-translated titles. Celebrity interviews; interviews with foreign stars are not in French, as the description warns. |
| ZACK (Zack en roue libre) | `titles-other-language` | Machine-translated titles. Sport and youth conversation. |
| C à vous | `titles-other-language` | Machine-translated titles. Full talk-show episodes. |
| Inoxtag | `titles-other-language` | Titles partly in English. The main youth adventure vlog. |
| Bruno Maltor | `titles-other-language` | Machine-translated titles. Travel with conversation. |
| Brut | `titles-other-language` | Machine-translated titles. Portraits of ordinary people; foreign interviews subtitled, as the description warns. |
| Envoyé spécial | `titles-other-language` | Machine-translated titles. Reportage with many interviewees; voice-over on foreign speakers, as the description warns. |
| France Culture | `titles-other-language` | Machine-translated titles. Filmed radio, formal spoken French. |
| Rad | `titles-other-language` | Machine-translated titles. Young Québec journalism with creator-authored fr-CA captions. |
| RTBF | `titles-other-language` | Machine-translated titles. The main Belgian source. |
| Tataki | `titles-other-language` | Machine-translated titles. Young Swiss speakers. |
| La Nouvelle Chaîne Ivoirienne | `titles-other-language` | Machine-translated titles. Hours of Ivorian talk and news. |
| Canal2 International | `titles-other-language` | Machine-translated titles. The Cameroonian source. |
| Easy French | `titles-other-language` | English titles by design; the learner channel, kept disabled. |

## Variety labels used

`France`, `Québec`, `Belgium`, `Switzerland`, `Côte d'Ivoire`, `Burkina Faso`, `Cameroon`. The
fr-FR starter maps to `France`, which comes first in the file. Le Parlement du rire is labelled
`Côte d'Ivoire`, `Burkina Faso`, `Cameroon` because its comedians come from those countries. No
channel is labelled `international`.

## Enabled set

None. French is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format; voice-over and foreign-language
  interviews were judged from titles and channel knowledge, not measured.
- The title-language share is a function-word heuristic. Where YouTube dubs a channel, the flat
  listing returns machine-translated titles, so the share understates French titles.
- The results are from a single point in time (22 December 2026). Activity, captions and dubbing
  change.
- No listening. The amount of local-language code-switching in the African channels and of
  Shorts-like clips in Les Appendices was not measured.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/fr/candidates.txt \
  --language fr --output data/channel-checks/fr
```

The checker resumes from `data/channel-checks/fr/records.jsonl`; add `--refresh` to recheck every
candidate from scratch. Lines marked `# unresolved:` in the candidate file are the wrong handles
of run 1 and are skipped.
