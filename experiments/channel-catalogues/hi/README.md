# Hindi channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/hi.json`, the Hindi catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Hindi talk:
podcasts and long interviews, street interviews and rural and regional voices, news and
parliament, science and history explainers, vlogs, travel and cooking, and scripted comedy, web
series and a sitcom. The aim is a corpus that returns real examples of a word or phrase in use, so
channels about the language itself are left out. Acervo's starter is hi-IN, so India makes up
almost the whole file, with state channels for Uttar Pradesh, Bihar, Madhya Pradesh and Rajasthan,
and a single Pakistani Urdu podcast at the end. Much Indian YouTube speech is Hinglish; every
channel description says how much English is mixed in. All channels are disabled, and the owner
has not reviewed the file yet.

## Method

- **Date:** 22–23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic (for Hindi, the share of
  Devanagari letters in a title). It counted videos under 90 s as Shorts and probed two recent
  videos longer than 180 s with `yt-dlp -J`, without downloading media or caption text.
  Thresholds: `inactive` means the newest probed upload is more than 730 days old and the channel
  lists fewer than 50 videos; `shorts-or-music` means a Shorts share of 0.6 or more; the
  title-language threshold is 0.4.
- **Run chronology:** a first run of 55 candidates (156 yt-dlp calls, no rate-limit back-offs).
  Four handles were `unreachable` and one (`@RavishKumarOfficial`) resolved to a near-empty channel;
  their correct handles were found with YouTube search through yt-dlp, and a resumed run added
  those five plus NDTV Rajasthan (61 records in all). After the run, three older BBC News Hindi
  videos were probed by hand (see Rejected candidates).
- **Candidates:** from knowledge of Hindi media, checked against web searches (Hindi podcast lists
  and rankings, press coverage of Delhi vox-pop channels) and YouTube search: the big Hindi
  podcasts, Hindi digital newsrooms and the Hindi services of international broadcasters, the India
  Today group's state channels, Parliament's channel, rural media, explainer channels, family vlogs,
  travel and food channels, sketch comedy, web-series studios, stand-up and a TV sitcom, and one
  Pakistani Urdu podcast.
- **Language and captions:** titles were not used to judge language. Most Hindi channels title
  their videos in Latin script (romanised Hindi or English) or mix scripts, so the Devanagari share
  is low even where the audio is Hindi. Inclusion rested on the probes' declared audio language and
  caption tracks. Every kept channel had original-language Hindi automatic captions (`hi-orig`) on
  its probes, and DW हिन्दी, The Viral Fever, Nitish Rajput, NishaMadhulika and Zakir Khan also had
  creator-authored `hi` tracks on at least one probe.

## Results

| Measure | Count |
|---|---|
| Candidate records | 61 (55 first run + 6 corrected or added) |
| `unreachable` | 4 (all wrong handles, re-checked under the correct handle) |
| `empty` | 0 |
| `inactive` | 1 (the wrong Ravish Kumar handle) |
| `shorts-or-music` | 0 |
| `wrong-language` | 3 |
| `no-source-captions` | 4 |
| `titles-other-language` | 44 |
| Clean (no flag) | 9 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- India, podcasts and long-form interviews: 5
- India, street interviews, rural and regional voices: 6
- India, news, journalism and documentary: 5
- India, science, history and explainers: 3
- India, vlogs, travel and food: 5
- India, comedy, sketches and drama: 5
- Pakistan (Hindi-Urdu): 1

The 44 `titles-other-language` flags come from Latin-script titles, not from the audio: every one
of them that is kept had both probes declared Hindi (Raj Shamani and Dostcast had one English probe
each, noted below). About a dozen channels that passed were left out for room and variety; they are
listed below so that a reviewer can swap them in.

## Rejected candidates

| Channel | Reason |
|---|---|
| BBC News Hindi (`@BBCHindi`) | `no-source-captions`: no caption track of any kind on the two probes (same-day uploads) or on two older videos probed by hand (19 December, a 230 s clip; 6 December, a 61-minute programme); two further hand probes returned nothing. The channel appears to have captions turned off. DW हिन्दी covers the international-broadcaster role. |
| Unfiltered by Samdish | `wrong-language`, `no-source-captions`: both probes declared English. |
| Because, Why Not? | `wrong-language`, `no-source-captions`: English street interviews. |
| Mumbai Tak | `wrong-language`, `no-source-captions`: Marathi. |
| `@BBCNewsHindi`, `@UPTak`, `@RajasthanTak`, `@HarshBeniwal`, `@RavishKumarOfficial` | Wrong handles (`unreachable`, or `inactive` with one video); re-checked as `@BBCHindi`, `@UPTakofficial`, `@RajasthanTakofficial`, `@TheHarshBeniwal`, `@ravishkumar.official`. |
| Aaj Tak | `titles-other-language`; a fifth of the listing is Shorts, one probe was age-restricted, and NDTV India covers TV news. |
| Ravish Kumar Official | Clean; a journalist's daily commentary monologue in clear Hindi. Left out for room, with The Lallantop and NDTV India covering news; a good swap-in. |
| NDTV Rajasthan | Clean; overlaps Rajasthan Tak. |
| News Pinch | Clean; ground reports from Bihar and UP villages. Left out for room; overlaps Gaon Connection and the state channels. |
| RealHit, Dostcast, Prakhar Gupta, Bharti TV | `titles-other-language`; podcasts overlapping the five kept. Dostcast had one English-declared probe; one Prakhar Gupta probe was members-only; Bharti TV's newest upload is from August 2026, its videos are ten-minute clips and a fifth of its listing is Shorts. |
| Mohak Mangal, Science Journey, Fit Tuber, Abhi and Niyu | `titles-other-language`; explainer and health channels overlapping Dhruv Rathee and Nitish Rajput. Abhi and Niyu has creator-authored captions but more English. |
| Yatri Doctor, Mountain Trekker | `titles-other-language`; travel vlogs overlapping Nomadic Indian. Mountain Trekker's newest probed upload is from April 2024. |
| Chef Ranveer Brar, Kabita's Kitchen | `titles-other-language`; cooking channels overlapping NishaMadhulika. |
| Ashish Chanchlani Vines, Girliyapa | `titles-other-language`; sketch comedy and web series overlapping Harsh Beniwal and TVF (Girliyapa is a TVF label with creator-authored captions). |
| BB Ki Vines, Amit Bhadana, Round2hell | `titles-other-language`; newest probed uploads December 2024, December 2024 and May 2025. |
| Anubhav Singh Bassi | `titles-other-language`; only eight listed videos (his sets are on streaming services). |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Raj Shamani | `titles-other-language` | Latin-script titles. The biggest Hindi interview podcast; one probe (a foreign guest) was declared English with only a translated Hindi track, which the description notes. |
| Shubhankar Mishra, Ranveer Allahbadia, Puliyabaazi, Neelesh Misra | `titles-other-language` | Latin-script or mixed titles; Hindi audio with `hi-orig` captions. |
| Jeheranium, Bihar Tak | `titles-other-language` | Mixed titles; Hindi audio. The only Delhi street interviews (newest upload April 2026, short videos, some declared `en-US` with Hindi audio) and the Bihar state channel. |
| The Lallantop, DW हिन्दी, NDTV India, Sansad TV, Khabargaon | `titles-other-language` | Mixed titles; Hindi audio. Sansad TV's members switch between Hindi and English, which the description notes. |
| Dhruv Rathee, Nitish Rajput | `titles-other-language` | English titles; Hindi narration. |
| Flying Beast, Sourav Joshi Vlogs, Nomadic Indian, Delhi Food Walks, NishaMadhulika | `titles-other-language` | Latin-script titles (Hindi titles for NishaMadhulika, but under the threshold); Hindi audio. |
| The Viral Fever, Zakir Khan, Dice Media, Taarak Mehta Ka Ooltah Chashmah | `titles-other-language` | Latin-script titles; Hindi audio. Zakir Khan carries 15 % Shorts and Dice Media 10 %, and Dice Media's newest probed upload is from June 2026, as the descriptions note. |
| Nadir Ali Podcast | `titles-other-language` | English titles; Urdu audio declared Hindi, with Hindi automatic captions. The only Pakistani channel. |

Clean channels kept: Gaon Connection TV, UP Tak, MP Tak, Rajasthan Tak, Khan GS Research Centre
(newest probed upload September 2026) and Harsh Beniwal (newest probed upload April 2026).

## Variety labels used

`India`, `Delhi`, `Uttar Pradesh`, `Bihar`, `Madhya Pradesh`, `Rajasthan`, `Uttarakhand`,
`Mumbai`, `Pakistan`. The hi-IN starter maps to `India`, which every Indian channel carries first.
A second, regional label is added only where a channel has a clear regional identity: the state
channels (UP Tak, Bihar Tak, MP Tak, Rajasthan Tak), Khan GS Research Centre (Patna, `Bihar`),
Jeheranium, Flying Beast, Delhi Food Walks and Harsh Beniwal (`Delhi`), Sourav Joshi Vlogs
(Haldwani, `Uttarakhand`), Zakir Khan (Indore, `Madhya Pradesh`) and Taarak Mehta Ka Ooltah
Chashmah (`Mumbai`). Nadir Ali Podcast is `Pakistan` only. No channel is labelled
`international`.

## Enabled set

None. Hindi is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's older
  archive may differ in captions, language or format; podcasts with occasional foreign guests (Raj
  Shamani, Dostcast) hold English episodes that the probes only sampled.
- The title-language share is a Devanagari-share heuristic. Because Hindi channels title their
  videos in Latin script or mixed scripts, it understates Hindi for almost every channel and was
  not used to decide inclusion.
- The amount of English in each description is a judgement from the channels' formats and titles,
  not a measurement.
- The results are from a single point in time (22–23 December 2026). Activity, captions and
  handles change.
- No listening. The regional labels rest on where the channels are based and what they cover, not
  on the audio; how much regional accent or dialect a given video holds varies, and YouTube's Hindi
  ASR handles Bhojpuri- or Rajasthani-coloured speech and Hindi-English switching imperfectly.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/hi/candidates.txt \
  --language hi --output data/channel-checks/hi
```

Add `--refresh` to ignore earlier records; without it, the checker resumes from
`data/channel-checks/hi/records.jsonl`.
