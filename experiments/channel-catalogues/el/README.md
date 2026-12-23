# Greek channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/el.json`, the Greek catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Greek talk:
a street-interview learner channel, podcasts and long interviews, TV satire and stand-up, vlogs,
travel and cooking, Cretan and rural sources, broadcasters and journalism, science and history
explainers, and Greek Cypriot television, podcasts and comedy. The aim is a corpus that returns
real examples of a word or phrase in use, so channels about the language itself are left out.
Acervo's starter is el-GR, so Greece makes up 25 of the 29 channels; four Cyprus channels come
last. All channels are disabled, and the owner has not reviewed the file yet.

Greek YouTube is much smaller than the other languages in Plan 20, and the catalogue has 29
channels rather than a padded 30. Most candidates passed the check; the limit was finding distinct,
speech-rich channels, not captions. Two gaps are worth knowing about: there is no large native
street-interview channel outside Easy Greek, and Cyprus's public broadcaster RIK has no YouTube
channel of its own (its programmes appear only in re-uploads by third parties).

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel (with titles requested in Greek) and sampled 30 titles for the title-language heuristic,
  which for Greek counts titles in Greek script. It counted videos under 90 s as Shorts and probed
  two recent videos longer than 180 s with `yt-dlp -J`, without downloading media or caption text.
  Thresholds: `inactive` means the newest probed upload is more than 730 days old and the channel
  lists fewer than 50 videos; `shorts-or-music` means a Shorts share of 0.6 or more; the
  title-language threshold is 0.4.
- **Run chronology:** run 1 checked 52 candidates. Run 2 added 3 candidates (a Thessaloniki
  outlet, a second health and relationships podcast, and a group podcast) after the Thessaloniki
  municipal channel turned out to be mostly Shorts. Run 2 resumed from `records.jsonl`, so
  `check.json` holds all 55 records from one checker version.
- **Candidates:** web searches in Greek and English (podcast directories, Greek media articles on
  YouTube creators, learner resource lists, used only to confirm Easy Greek), then YouTube searches
  through `yt-dlp "ytsearch6:<query>"` by genre and region: satire, stand-up, broadcasters, Cypriot
  television and comedy, Cretan media, Thessaloniki, travel, cooking, village life, history and
  science, true crime and podcasts. Every handle came from such a search result, so no candidate
  was a guessed handle. Three guessed handles for RIK (`@CyBC`, `@rikcy`, `@RIKofficial`) were
  tried by hand and belong to unrelated people; none was added.
- **Hand checks:** the channel descriptions and eight most recent titles were read for 13
  channels (Happy Traveller, Netcast Zone, Alpha Podcasts, Black Lemon TV, Louis Patsalides,
  Olympus Media Productions, GreekAdvRiders, i Mikri Ollandeza, Αντιθέσεις, Practical Thinking, The
  Strix, K-ZONE, Oneman). Happy Traveller is the host's own channel, Netcast Zone and Black Lemon
  TV are Cypriot podcast networks, and Olympus Media Productions turned out to post festival
  footage rather than street interviews. Title samples from `check.json` were read for the other
  kept channels.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 55 |
| `unreachable` | 0 |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 4 |
| `wrong-language` | 0 |
| `no-source-captions` | 2 |
| `titles-other-language` | 1 |
| Clean (no flag) | 48 |
| Kept in the catalogue | 29 |
| Enabled | 0 |

Every probed Greek video carried original-language automatic captions (`el-orig`), and four kept
channels also had creator-authored Greek captions on at least one probe (GiatiOxi Podcast, Brain
Drained Unfiltered, Γιώργος Χατζηπαύλου, Reporters United). Captions were not the constraint.

Kept per section:

- Greece, street interviews, podcasts and long-form interviews: 7
- Greece, satire, talk shows and stand-up: 3
- Greece, vlogs, travel and cooking: 4
- Greece, regional and rural speech: 2
- Greece, broadcasters, documentary and journalism: 6
- Greece, science, history and explainers: 3
- Cyprus: 4

## Rejected candidates

| Channel | Reason |
|---|---|
| MEGA TV - OFFICIAL | `shorts-or-music`: 95 % Shorts (promos). MEGA TV News carries the long programmes. |
| Alpha TV Greece | `shorts-or-music`: 80 % Shorts, mostly trailers, though some full series episodes exist. |
| TV100 Thessaloniki | `shorts-or-music`: 95 % Shorts; the municipal broadcaster's long programmes are not on this channel. |
| Voria gr (Thessaloniki) | `shorts-or-music`: 67 % Shorts, and one probe declared English audio. |
| ERT3Social | `no-source-captions`; newest probed upload September 2020. An archive of ERT3 (Thessaloniki) clips with no captions on either probe. |
| Λάμπρος Φισφής | `no-source-captions`; newest probed upload July 2023, and both probes lacked captions. Stand-up excerpts. |
| Greeks React | Clean, but one of two probes declared English audio and titles are half English; a mixed-language reaction podcast. |
| Louis Patsalides | Clean only because both probes failed (videos unavailable); short stand-up clips. His late-night show is covered by Alpha Κύπρου. |
| Olympus Media Productions | Clean, but its videos are festival and event footage from Pieria with English titles, not street interviews. |
| Luben TV | Clean; satirical commentary of 2 to 4 minutes over TV clips. Overlaps Ράδιο Αρβύλα and Ελληνοφρένεια. |
| OPEN | Clean; long news live streams that overlap ΣΚΑΪ and ΕΡΤ. A good addition for studio news. |
| Reporters United | Clean; investigative journalism, but only 38 listed videos, many short. Left out for room. |
| Oneman | Clean; interviews, reviews and podcasts from a men's lifestyle site. Overlaps LiFO TV. Left out for room. |
| Spilios Floros | Clean; long interview podcast ("Δεν παίζει άγχος"). Overlaps theSPEAKERS and K-ZONE. A good addition for podcasts. |
| Wellbe by Nadia Boule | Clean; wellness and psychology interviews that overlap GiatiOxi Podcast. |
| True Crime αλά Ελληνικά | Clean; a long-running true-crime podcast about mostly foreign cases. Left out for room. |
| The Strix | Clean; true-crime and horror narration, a read monologue. |
| Unboxholics | Clean; long gaming and group videos with heavy game noise. |
| GreekAdvRiders | Clean; group motorcycle travel in Greece and the Balkans. Left out for room; a good addition for travel talk. |
| Giorgos Vagiatas | Clean; TV travel show "The Guide", overlapping Τάσος Δούσης and Happy Traveller. |
| Αντιθέσεις στην ΚΡΗΤΗ TV | Clean; two- to three-hour studio panels on ΚΡΗΤΗ TV, with guests who speak mostly standard Greek. ΚΡΗΤΗ TV itself was kept. |
| Sigmalive | Clean; short Cypriot news explainers, read monologue. |
| Ant1 Live News - Κύπρος | Clean; short Cypriot news clips that overlap the kept Cypriot channels. |
| OMEGALIVECY | Clean; short clips from Cypriot talk shows. Left out for room; a good addition for Cypriot studio debate. |
| Black Lemon TV | Clean; a Cypriot podcast house, but one probe was an English-language film show. Left out for room. |
| Alpha Podcasts | Clean; Alpha Κύπρου's podcasts, dominated by football talk. Overlaps Netcast Zone. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Easy Greek | `titles-other-language` | English titles; Greek audio and Greek ASR. Native passers-by on the street, mostly in Athens; the only learner channel kept. Its slow lessons and vocabulary videos add nothing and should be skipped if the channel is ever enabled. |

Borderline but unflagged: Η ΚΑΘΗΜΕΡΙΝΗ lists 57 % Shorts, just under the 0.6 threshold, and ΕΡΤ 33 %,
much of it sports. One of Alpha Κύπρου's two probes (a long weekend show) had no captions. Their
descriptions say so.

## Variety labels used

`Greece`, `Athens`, `Crete`, `Cyprus`. The el-GR starter maps to `Greece`, which is the first
label of every Greek channel. `Athens` marks only Easy Greek's street interviews; `Crete` marks
ΚΡΗΤΗ TV. Greek Village Life films in several mountain regions (Agrafa, Epirus and others), so it
carries `Greece` only. The four Cypriot channels carry `Cyprus`, and their descriptions say
whether the speech is Cypriot dialect (the Sigma TV sitcom), mixed (Alpha Κύπρου, 2J) or mostly
standard Greek with a Cypriot accent (Netcast Zone). No channel is labelled `international`; no
Thessaloniki or Northern Greece channel passed (see Rejected candidates).

## Enabled set

None. Greek is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share counts Greek script in titles and says nothing about the audio.
- The results are from a single point in time (23 December 2026). Activity, captions and dubbing
  change.
- No listening. The dialect judgements for Cyprus rest on the programmes' types and titles; how
  much Cypriot dialect the Sigma TV sitcom, Alpha Κύπρου's shows and 2J actually use was not
  measured. The share of Cretan speech on ΚΡΗΤΗ TV was not measured either.
- Whether ANT1's main channel keeps posting full classic-series episodes, as search results showed,
  was not checked against its whole archive.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/el/candidates.txt \
  --language el --output data/channel-checks/el --refresh
```

Without `--refresh`, the checker resumes from `data/channel-checks/el/records.jsonl`.
