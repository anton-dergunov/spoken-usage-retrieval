# English channel catalogue (Plan 20)

## Purpose

This is the evidence for the generated English catalogue, [`config/channels/en.json`](../../../config/channels/en.json),
made for [Plan 20](../../../plans/20-starter-language-catalogues.md) by following
[the brief](../BRIEF.md). The catalogue lists YouTube channels where native English speakers talk
(street interviews, podcasts, talk shows, vlogs, documentary, public broadcasting, education about
other subjects, scripted comedy), so that the corpus yields real examples of words and phrases in
use. Channels that teach English were excluded. Acervo's English starter is en-US, so United States
speech comes first, followed by the United Kingdom, Canada, Australia, New Zealand and Ireland. The
catalogue enables a four-channel starter set. It is generated and lightly checked, not yet reviewed.

## Method

- **Date:** 22 December 2026. yt-dlp 2026.08.19 (recorded in `check.json`).
- **Candidates:** 62 channels, found through web searches of "best YouTube channels" lists for
  American, British, Australian, Irish and New Zealand English, podcast rankings by country, the
  public broadcasters of each country (PBS, NPR, BBC, CBC, ABC Australia, SBS, RTÉ, RNZ, TVNZ),
  late-night and panel shows, street-interview and vlog channels, documentary and science
  channels, and sketch comedy. One learner-oriented street-interview channel (Easy English) was
  included on purpose. The list is in `data/channel-checks/en/candidates.txt` (ignored, local).
- **Check:** `scripts/check_channels.py` with its default parameters: a flat listing of up to 60
  recent uploads, Shorts below 90 s (flag at a share of 0.6 or more), 30 titles sampled for the
  title-language share (flag below 0.4), two probes of recent videos longer than 180 s, `inactive`
  after 730 days without a probed upload on channels with fewer than 50 listed videos.
- **Runs:** three. The first run covered 56 URLs; six handles were wrong (`unreachable`). The second
  run added corrected handles for four of them (Channel 5, Casey Neistat, The 2 Johnnies, RNZ) and
  six further candidates (NZ Herald, Louis Theroux, The Rest Is Politics, The Guardian, CBC Comedy,
  Off The Ball). Those two runs had a checker bug on auto-dubbed videos (see below), so after the
  checker was fixed the whole candidate list was checked again with `--refresh`. `check.json` is
  that third run: 66 records, 62 distinct channels plus 4 records of the wrong handles.
- **Hand check of the dubbing bug:** one Taskmaster video was probed by hand with
  `uv run python -m yt_dlp --ignore-config -J --skip-download <video URL>`.

## Results

Counts are from the third (fixed) run.

| Measure | Count |
| --- | ---: |
| Records in `check.json` | 66 |
| Distinct channels checked | 62 |
| Clean (no flag) | 55 |
| `unreachable` | 6 (4 resolved under a corrected handle; Aunty Donna and The Graham Norton Show not found) |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 1 (The Guardian) |
| `wrong-language` | 0 |
| `no-source-captions` | 2 (PBS NewsHour, 1News) |
| `titles-other-language` | 3 (Jubilee, SmartLess, 1News; English titles that the heuristic misreads) |
| Channels kept | 30 |
| Channels enabled | 4 |

**The first two runs had a dubbing bug, and were redone.** Many large English channels now carry
YouTube's auto-dubbed audio tracks. On such a video yt-dlp lists one original-language ASR track per
audio track (`ar-orig`, `bn-orig`, `nl-orig`, `en-orig`, …: 21 on the Taskmaster video checked by
hand), and the checker took the first `-orig` key as the spoken language, usually Arabic or Bengali.
That run flagged 12 channels `wrong-language` and 11 `no-source-captions`, all but two of them
falsely (every flagged probe declared `en-US` and had an `en-orig` track). The checker now picks the
`-orig` key matching the declared language when there are several, and the third run reports no
`wrong-language` at all. The acquisition code was never affected: it selects caption tracks by the
source language and prefers `en-orig`. One change to the catalogue followed from the fixed run:
Smarter Every Day, first dropped for its false flags, came out clean with creator-authored captions
and replaced CrashCourse (see Rejected candidates).

Kept per section: United States interviews and conversation 5, talk shows and comedy 2, vlogs and
travel 2, journalism, documentary and education 5 (14 United States in all); United Kingdom 5;
Canada 2; Australia and New Zealand 4; Ireland 2; international 2; learner-oriented 1.

## Rejected candidates

"Clean" below means no flag in the fixed run; such channels were left out for redundancy or because
something else in their record argued against them.

| Channel | Reason |
| --- | --- |
| PBS NewsHour | `no-source-captions`: neither probed video had any caption track; FRONTLINE covers PBS. |
| 1News (TVNZ) | `no-source-captions`: no caption track on either probe. |
| The Guardian | `shorts-or-music`: 68% of recent uploads are Shorts, 4 long videos in 60. |
| Aunty Donna | Handle not found (`unreachable`); not retried. |
| The Graham Norton Show | Handle not found (`unreachable`); not retried. |
| Cut | Both probed videos are members-only extended cuts; not verified, and Jubilee covers the format. |
| CrashCourse | Clean, with creator-authored captions; replaced by Smarter Every Day after the fixed run, because scripted lessons give fewer examples of natural use than on-location conversation. |
| Vox | Clean; narrated explainers, redundant with the journalism sources. |
| Best Ever Food Review Show | Clean; much of the on-screen speech is non-native or translated. |
| Casey Neistat | Clean; narrated vlogs, covered by Ryan Trahan. |
| Team Coco | Clean; redundant with Armchair Expert and Hot Ones. |
| Theo Von | Clean; dropped to keep the catalogue at 30 (would add a Southern US podcast voice). |
| SmartLess | Clean apart from the informational `titles-other-language`; redundant celebrity podcast. |
| Huberman Lab | Clean; mostly solo science monologue, redundant with the education sources. |
| The Late Show with Stephen Colbert | Clean; the show ended (last probed upload August 2026), redundant with Seth Meyers. |
| Last Week Tonight | Clean; a scripted monologue, redundant with Seth Meyers. |
| Dropout | Clean; one probe was members-only, and much of the archive is paywalled. |
| Mark Rober | Clean; redundant among science channels. |
| Johnny Harris | Clean; narrated explainers, redundant. |
| SciShow | Clean; same studio as CrashCourse, scripted. |
| Channel 4 News | Clean; redundant with BBC News. |
| The Rest Is History | Clean, but one of the two probes was members-only; redundant with other UK podcasts. |
| The Rest Is Politics | Clean, but one probe had no caption track; redundant. |
| Louis Theroux | Clean; dropped to keep the catalogue at 30. A good later addition for UK long-form interviews. |
| CBC News: The National | Clean; only 13 long videos in 60, redundant with CBC News. |
| This Hour Has 22 Minutes | Clean, but only 6 of 60 recent uploads are longer than 3 minutes. |
| CBC Comedy | Clean, but a third of uploads are Shorts and the latest probed upload is April 2026. |
| ABC News (Australia) | Clean; mostly short news clips, ABC News In-depth kept instead. |
| RTÉ News | Clean; mostly short news clips. A candidate if Ireland needs a broadcaster. |
| Off The Ball | Clean, but one probe had no caption track; sports talk only. |
| NZ Herald | Clean; RNZ and The Spinoff cover New Zealand. |
| TED | Clean; many speakers are non-native, and the talks are rehearsed. |

## Kept with a flag

| Channel | Flag | Why it was kept |
| --- | --- | --- |
| Jubilee | `titles-other-language` | Informational only: the heuristic misreads its English titles (share 0.3); both probes have English audio and `en-orig` captions. The best source of ordinary Americans arguing face to face. |

Taskmaster and The Spinoff carried false `wrong-language` and `no-source-captions` flags in the first
runs and are clean in the fixed run.

## Variety labels used

`United States`, `United Kingdom`, `Canada`, `Australia`, `New Zealand`, `Ireland`, and
`international` for channels whose speakers come from many countries (Lex Fridman, Veritasium; The
Diary Of A CEO carries both `United Kingdom` and `international`). Acervo's en-US starter maps to
`United States`, which comes first in the file and in every multi-variety list.

## Enabled set

| Channel | Variety | Role | Probe captions | Smoke transcripts |
| --- | --- | --- | --- | ---: |
| FRONTLINE PBS | United States | Clear, controlled: documentary narration and interviews | `M`, `M` | 2 (creator-authored `en-US`) |
| Good Mythical Morning | United States | Conversational: unscripted studio banter | `M`, `M` | 2 (creator-authored `en`) |
| Channel 5 with Andrew Callaghan | United States | Conversational: street interviews | `A`, `A` | 2 (automatic `en-orig`) |
| SBS Insight | Australia | Non-US: studio discussion with ordinary Australians | `M`, `M` | 2 (creator-authored `en-GB`) |

Three of the four have creator-authored captions on both probes. Channel 5 has only YouTube's ASR,
but it was preferred to the other clean street-interview candidate (Cut, whose probes were
members-only) because it is the clearest source of spontaneous speech from ordinary Americans.

Smoke command and result: `--limit 8 --scan-limit 10`, 8 transcripts requested, 8 downloaded, 0
failures, run on 22 December 2026 (report `data/scratch/plan20-en/reports/acquisition-en.json`,
ignored). Every enabled channel got 2 transcripts.

## Limitations

- Two probed videos per channel; caption availability on the rest of the archive is inferred.
- The title-language share is a heuristic, and it misreads some English titles (SmartLess 0.07).
- The first two checker runs misread auto-dubbed videos; only the fixed third run is kept as evidence.
- A single point in time: uploads, membership locks, dubbing and captions change.
- No listening: speaker nativeness, accents and audio quality come from channel knowledge and titles,
  not from hearing the videos. Mixed-speaker channels (Diary Of A CEO, WIRED, Kara and Nate) need
  per-video judgement.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/en/candidates.txt \
  --language en --output data/channel-checks/en
uv run python scripts/download_subtitles.py --channels config/channels/en.json \
  --data-dir data/scratch/plan20-en --limit 8 --scan-limit 10
```
