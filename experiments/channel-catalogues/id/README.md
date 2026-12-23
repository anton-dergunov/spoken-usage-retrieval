# Indonesian channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/id.json`, the Indonesian catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Indonesian
talk: video podcasts, talk shows and debate programmes, stand-up, comedy talk and sketches, news,
investigative journalism and documentary, science and history explainers, food and travel vlogs,
and regional voices. The aim is a corpus that returns real examples of a word or phrase in use, so
channels about the language itself are left out. Acervo's starter is id-ID, so every channel is
from Indonesia; Malaysian Malay is a different standard and is not included. Channels in Jakarta
colloquial speech carry a `Jakarta` label, and a closing section holds channels from Java, Sumatra
and Papua. Indonesian speakers mix in English and regional languages; every channel description
says how much. All channels are disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic (for Indonesian, a stop-word
  match). It counted videos under 90 s as Shorts and probed two recent videos longer than 180 s
  with `yt-dlp -J`, without downloading media or caption text. Thresholds: `inactive` means the
  newest probed upload is more than 730 days old and the channel lists fewer than 50 videos;
  `shorts-or-music` means a Shorts share of 0.6 or more; the title-language threshold is 0.4.
- **Duration work-around (checker problem for `id`):** the checker asks YouTube for the listing in
  the target language (`--extractor-args=youtube:lang=id`). In the Indonesian locale YouTube
  writes video lengths with dots (`53.48` for 53 min 48 s, `1.02.03` for over an hour), and yt-dlp
  2026.8.19 reads `53.48` as 53.48 seconds and drops `1.02.03`. In the first run every one of the
  52 channels came out with a Shorts share of 1.0, `shorts-or-music`, and no probes. That run was
  discarded. The run whose records are in `check.json` used
  [`check_channels_id.py`](check_channels_id.py), a small wrapper that leaves the checker
  unchanged but makes each listing call twice: once with `youtube:lang=id` (Indonesian titles) and
  once without it (lengths in the default locale), copying durations and live status onto the
  first listing by video ID. This doubles the listing calls. The checker itself should get the same
  fix (or stop asking for `lang=id` durations) before another `id` run; any other language whose
  YouTube locale writes times with dots would be hit in the same way.
- **Run chronology:** run 1 (52 candidates, unpatched checker) was discarded as above; its one
  `unreachable` handle, `@KompasTVMakassar1`, was replaced by the channel-ID URL, which then
  resolved to the same handle. Run 2 (wrapper) checked the 52 candidates with 207 yt-dlp calls and
  no rate-limit back-offs. Run 3 resumed from `records.jsonl` and added 10 candidates found while
  filling gaps (street interviews, documentary, sketch comedy), for 62 records in all.
- **Candidates:** from knowledge of Indonesian media, checked against web searches (lists of
  popular Indonesian YouTubers and podcasts, articles on regional creators from Medan and Papua,
  learner recommendation lists, used only for native-speech channels) and against YouTube's own
  search (`yt-dlp "ytsearch4:<name>"`), which gave each candidate's handle before the first run.
- **Hand checks:** seven `yt-dlp -J` probes. Deddy Corbuzier (`@corbuzier`): a repeat of one
  checker probe and two older episodes (October and November 2026) had no caption track of any
  kind. BBC News Indonesia: two older reports (October and December 2026) had none either. Agak
  Laen (`@agaklaenofficial`): both checker probes were members-only episodes; two public episodes
  (30 November and 7 December 2026, over an hour each) were declared Indonesian with `id-orig`
  automatic captions.
- **Language and captions:** every kept channel had original-language Indonesian automatic
  captions (`id-orig`) on at least one probe; Gita Wirjawan also had a creator-authored `id` track
  on an English-language episode. Titles mostly passed the heuristic; the 12
  `titles-other-language` flags come from all-caps or English-word titles, and the audio of each
  such kept channel was declared Indonesian on both probes.

## Results

| Measure | Count |
|---|---|
| Candidate records | 62 (52 in run 2 + 10 in run 3) |
| `unreachable` | 0 (one in the discarded run 1, re-checked by channel ID) |
| `empty` | 0 |
| `inactive` | 1 |
| `shorts-or-music` | 0 (52 in the discarded run 1, all caused by the duration bug) |
| `wrong-language` | 3 |
| `no-source-captions` | 4 |
| `titles-other-language` | 12 |
| Clean (no flag) | 44 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- Podcasts and long-form conversation: 6
- Talk shows and television: 4
- Stand-up, sketches and web series: 5
- News, journalism and documentary: 5
- Science, history and explainers: 3
- Vlogs, travel and food: 3
- Regional voices: 4

Many clean channels were left out for room and variety; they are listed below so that a reviewer
can swap them in. No dedicated street-interview channel in Indonesian passed: the ones found were
English-declared, AI-generated or inactive (see Rejected candidates). Street-level speech comes
instead from Kick Andy, Trans7's reality segments, Asumsi's worker portraits, Watchdoc and the food
and travel vlogs.

## Rejected candidates

| Channel | Reason |
|---|---|
| Deddy Corbuzier (Close the Door) | `no-source-captions`: no caption track of any kind on the two probes or on two older episodes probed by hand. The biggest Indonesian podcast, but the pipeline indexes captions, so it cannot use it unless captions appear. |
| BBC News Indonesia | `no-source-captions`: no captions on the two probes or on two older reports probed by hand. |
| King Judah | `wrong-language`, `no-source-captions`: videos declared English with only translated Indonesian titles and tracks. |
| Jakarta Uncensored | `wrong-language`, `no-source-captions`: probes declared English, with only a non-source Indonesian automatic track. |
| Capekann | `titles-other-language`; a single video, labelled as made with an AI video generator. |
| Analisa TV | `inactive`: 22 videos, newest probed upload April 2022 (Medan street interviews). |
| Easy Indonesian (`@easyindonesian`) | Short scripted learner dialogues ("Learn Indonesian through a real conversation"), not natural conversation; no learner channel was kept. |
| DW Dokumenter | Clean, but DW documentaries dubbed into Indonesian. |
| DW Indonesia | Clean flags, but one probe had no captions and much of the content is voiced-over international material; Narasi and Kompas TV cover news. |
| skinnyindonesian24 | `titles-other-language`; sketch archive, but the newest probed upload is February 2024 (the duo said goodbye), and one probe was declared English. |
| Orang Bener (Desta & Gofar) | `titles-other-language`; only 10 listed videos. |
| CXO Media | `titles-other-language`; youth lifestyle media, newest probed upload September 2026; overlaps the podcasts. |
| Helmy Yahya Bicara, Gofar Hilman, Soleh Solihun, Vindes, Menjadi Manusia, Risyad and Son, Daniel Mananta Network | Clean (Soleh Solihun `titles-other-language`, English show titles); podcasts and interview channels overlapping the six kept. Daniel Mananta's newest probed upload is from May 2026. Good swap-ins, especially Soleh Solihun's long musician interviews. |
| Tonight Show NET | Clean; celebrity talk show, left out for room. |
| Bintang Emon, Tim2one | Clean; stand-up and sketch channels overlapping those kept (newest probed uploads November and July 2026). |
| CNN Indonesia, Kompas.com, VOA Indonesia | CNN Indonesia `titles-other-language` (15 % Shorts); news channels overlapping Kompas TV and Narasi. VOA Indonesia's newest probed upload is from March 2025. |
| Kompas TV Medan, Kompas TV Makassar | Clean, but their listings carry mostly the same national stories as Kompas TV, so they add little regional speech. |
| Malaka, Sepulang Sekolah | Clean; explainer channels overlapping Ferry Irwandi (Malaka is his media project) and Kok Bisa?. |
| Gita Savitri Devi, Arsal Bahtiar | Clean; vlog and travel channels left out for room (Gita Savitri's newest probed upload is from July 2026). |
| Yoppi Tanjuang | Clean; Medan sketches and metal covers, overlapping Mak Beti. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Podcast Kesel Aje | `titles-other-language` | Short lowercase titles; Indonesian audio. The clearest Betawi-coloured Jakarta speech in the file. |
| Pandji Pragiwaksono | `titles-other-language` | English words and names in titles; Indonesian audio. Comedy competitions and commentary with comics from many regions. |
| Watchdoc Documentary | `titles-other-language` | Mixed titles; Indonesian audio. The only independent documentary house. |
| Agak Laen Official | `wrong-language` | False flag: both probes were members-only, so no language was read. Two public episodes probed by hand were Indonesian with `id-orig` captions. The Medan/Batak voice in the file. |
| Arif muhammad (Mak Beti) | `titles-other-language` | All-caps titles; Indonesian audio. Medan-accented sketches. |
| Epenkah Cupentoh (Epen Cupen) | `titles-other-language` | All-caps titles; audio declared Indonesian with `id-orig` captions. Largely Papuan Malay; the only Papuan voice. Newest probed upload February 2026. |

Clean channels kept: Raditya Dika, CURHAT BANG Denny Sumargo, Total Politik, Gita Wirjawan (one
probe English), Podkesmas, Najwa Shihab (newest probed upload April 2026), Kick Andy Show,
Indonesia Lawyers Club, TRANS7, Stand Up Kompas TV, MLI, Cameo Project, GJLS Entertainment (one
probe members-only), Narasi Newsroom, KOMPASTV (23 % Shorts), Tempodotco, Asumsi (28 % Shorts),
Kok Bisa?, Ferry Irwandi, guru gembul, Nex Carlos, tanboy kun, JAJAGO KELILING INDONESIA (one probe
members-only) and mojokdotco (one probe members-only).

## Variety labels used

`Indonesia`, `Jakarta`, `Java`, `Sumatra`, `Eastern Indonesia`. The id-ID starter maps to
`Indonesia`, which every channel carries first. A second label is added only where the speech is
clearly regional: `Jakarta` for Jakarta colloquial (gue/lo, Betawi-coloured) channels (Raditya
Dika, Curhat Bang, Podkesmas, Podcast Kesel Aje, MLI, Cameo Project); `Java` for Mojok
(Yogyakarta, Javanese-accented, with Javanese mixed in); `Sumatra` for Agak Laen and Mak Beti
(Medan accent, some Batak words); `Eastern Indonesia` for Epen Cupen (Papua). No channel is
labelled `international`.

## Enabled set

None. Indonesian is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. Members-only
  episodes (Agak Laen, Mojok, GJLS, Jajago) cannot be downloaded, and the share of them in each
  archive was not measured.
- The title-language share is a stop-word heuristic; all-caps clickbait titles and English show
  names lower it, and it was not used to decide inclusion.
- The amount of English or regional language in each description is a judgement from the channels'
  formats, titles and hosts, not a measurement. Papuan Malay (Epen Cupen) and Javanese passages
  (Mojok) will be transcribed less accurately by YouTube's Indonesian ASR.
- The results are from a single point in time (23 December 2026). Activity, captions and handles
  change; Deddy Corbuzier and BBC News Indonesia could become usable if they turn captions on.
- The run depended on the duration work-around above; with the unpatched checker every Indonesian
  channel is wrongly flagged.
- No listening.

## Reproduce

```bash
uv run python experiments/channel-catalogues/id/check_channels_id.py \
  data/channel-checks/id/candidates.txt --language id --output data/channel-checks/id
```

The wrapper takes the checker's arguments. Add `--refresh` to ignore earlier records; without it,
it resumes from `data/channel-checks/id/records.jsonl`. Once `scripts/check_channels.py` handles
Indonesian durations itself, the usual command works:

```bash
uv run python scripts/check_channels.py data/channel-checks/id/candidates.txt \
  --language id --output data/channel-checks/id
```

Note added after the run: the duration work-around in `check_channels_id.py` is now built into
`scripts/check_channels.py`, which takes durations from the default listing and titles from the
target-language listing. A fresh run can use the checker directly; the wrapper is kept as the record
of how this run was made.
