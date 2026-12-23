# Japanese channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/ja.json`, the Japanese catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Japanese talk:
street and long-form interviews, radio-network podcasts, comedians' variety and talk, manzai and
conte, cooking and travel vlogs, science and history, news and press conferences, and regional
broadcasters. The aim is a corpus that returns real examples of a word or phrase in use, so
channels about the language itself are left out. Acervo's starter is ja-JP, so every channel is
from Japan; channels with a clear regional identity also carry a regional label. All channels are
disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic. It counted videos under 90 s as
  Shorts and probed two recent videos longer than 180 s with `yt-dlp -J`, without downloading
  media or caption text. Thresholds: `inactive` means the newest probed upload is more than 730
  days old and the channel lists fewer than 50 videos; `shorts-or-music` means a Shorts share of
  0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** a first run of 69 candidates, then a second run that resumed from
  `records.jsonl` with five additions: Tokyo 03 by channel ID (its handle `@Tokyo03`, returned by
  YouTube's channel search, gives HTTP 404 as a URL), and four regional broadcasters (KBC, khb, and
  QAB's two channels) added after most regional news channels failed on Shorts. 74 records in all,
  for 73 distinct channels; no rate-limit back-offs.
- **Checker change during the run:** after these runs the main session changed the checker to pass
  `--extractor-args=youtube:lang=<lang>` on the listing call. Before the change YouTube returned
  English titles (creator-provided or machine-translated) for many channels, so the 40
  `titles-other-language` flags here are mostly that artefact. The change also matters for
  `wrong-language` when a record has no `audio_languages`, since titles alone then decide it. No
  record here is in that case: all three `wrong-language` records have both probes declared English,
  so nothing needed a re-check, and the records were not re-run.
- **Candidates:** handles were confirmed before the run with YouTube's channel search through
  yt-dlp. Sources were knowledge of Japanese media checked against web searches: Japanese press
  coverage of interview channels (街録ch and similar), learner "best Japanese YouTube channels"
  lists (used only to look for native-conversation channels), Japanese travel-YouTuber roundups,
  the YouTube line-ups of the national networks (NHK, TV Asahi, TBS, NTV, Fuji, TV Tokyo, Nikkei)
  and of regional broadcasters in Osaka, Hokkaido, Sendai, Fukuoka and Okinawa, radio-network
  podcast channels, Yoshimoto and other comedians' channels, and science and education channels.
  Channels voiced by synthetic speech (ゆっくり解説) were not considered.
- **Hand checks:** a flat listing of `@EASYJAPANESE` showed it is an expression-explanation podcast
  for learners, and Easy Languages' Easy Japanese street interviews have no channel of their own
  (they are on the multilingual Easy Languages channel), so neither was a candidate. A second flat
  listing confirmed that `@Tokyo03/videos` (and `@tokyo03`) returns HTTP 404.

## Results

| Measure | Count |
|---|---|
| Records (distinct channels) | 74 (73) |
| `unreachable` | 1 (`@Tokyo03`, re-checked by channel ID) |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 11 |
| `wrong-language` | 3 |
| `no-source-captions` | 4 |
| `titles-other-language` | 40 |
| Clean (no flag) | 26 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- Japan, street interviews, long-form interviews and podcasts: 6
- Japan, variety, YouTuber groups and comedians' talk: 6
- Japan, manzai and sketch comedy: 3
- Japan, vlogs, cooking and travel: 4
- Japan, science, history and education: 5
- Japan, news and press conferences: 2
- Japan, regional broadcasters and voices: 4

Captions were much better than expected. Every kept channel had Japanese original-language
automatic captions (`ja-orig`) on its probes, except the JST Science Channel, which had
creator-authored Japanese captions on one probe and none on the other. Creator-authored (`M`)
captions were rare: Nakata University on both probes, JST on one. Burned-in テロップ were not a
problem, because YouTube generates ASR captions for these channels anyway.

The main failure was Shorts: Japanese TV news channels now put most of their output into Shorts,
and 11 broadcasters reached the 0.6 threshold, including seven of the ten regional ones.

## Rejected candidates

| Channel | Reason |
|---|---|
| That Japanese Man Yuta | `wrong-language`, `no-source-captions`: both probes declared English, with English narration around Japanese interviews. |
| 【公式】サンドウィッチマン コント (`@grapecompaany`) | `wrong-language`, `no-source-captions`: only 8 listed videos, declared English with no Japanese track. No other official Sandwichman channel was found, so Tohoku has no channel. |
| せやろがいおじさん | `wrong-language`, `no-source-captions`: Japanese speech, but both videos are declared English, so YouTube made no Japanese ASR track. Also mostly single-speaker political commentary. |
| 日本経済新聞 (Nikkei) | `no-source-captions` on both probes; 32 % Shorts. |
| TBS公式 YouTuboo | `shorts-or-music`: 73 % Shorts. |
| FNNプライムオンライン, テレ東BIZ, MBS NEWS | `shorts-or-music`: 62 %, 67 % and 60 % Shorts. MBS was the Osaka candidate; KTV NEWS is kept instead. |
| HTB Hokkaido News | `shorts-or-music`: 78 % Shorts. UHB is kept for Hokkaido. |
| tbc東北放送, khb東日本放送 | `shorts-or-music`: 63 % and 70 % Shorts; the Sendai (Tohoku) candidates. |
| RKB毎日放送NEWS, KBC NEWS | `shorts-or-music`: 60 % and 62 % Shorts; the Fukuoka (Kyushu) candidates. |
| 沖縄ニュースOTV, 琉球放送 RBC NEWS | `shorts-or-music`: 65 % and 77 % Shorts. QAB's main channel is kept for Okinawa. |
| OKINAWA NEWS by QAB | Clean, but 58 % Shorts and the same station as the kept QAB channel. |
| NHK | Clean, but 53 % Shorts, and the long uploads are mostly drama trailers, previews and children's clips; one probe was unavailable. NHK's own programmes are not on its YouTube channel in a usable form. |
| TBS NEWS DIG, 日テレNEWS | `titles-other-language` or clean, but 58 % and 55 % Shorts, and both overlap ANNnewsCH. |
| NewsPicks, ABEMA Prime | `titles-other-language`; discussion and debate shows that overlap ReHacQ and PIVOT. Left out for room; ABEMA Prime is the first addition to consider. |
| 堀江貴文 ホリエモン, ひろゆき | Clean; mostly single-speaker commentary. ひろゆき also has 23 % Shorts and a newest probed upload from July 2026. Left out for room. |
| TBSラジオ公式, 文化放送, ニッポン放送 PODCAST STATION | Clean radio-talk channels that overlap TBS Podcast. Left out for room. |
| 日テレ公式チャンネル | Clean; programme clips and promotions, 32 % Shorts. |
| はじめしゃちょー | `titles-other-language`; stunts with less sustained conversation. Left out for room. |
| しもふりチューブ | Clean, but the newest probed upload is from January 2026; Kansai comedians' talk is covered. |
| 空気階段チャンネル | Clean, but the newest probed upload is from June 2026. |
| ニューヨーク, 見取り図ディスカバリーチャンネル, 千原ジュニアYouTube, ララチューン | Clean or `titles-other-language`; comedians' talk that overlaps かまいたち and カジサック. Left out for room. |
| ロバート秋山の「クリエイターズ・ファイル」 | Clean; one performer's character monologues parodying professions. Left out for room. |
| M-1グランプリ | Clean; recent uploads are pre-final promotional interviews and a music collaboration rather than manzai. よしもと漫才劇場 is kept for manzai. |
| Kimagure Cook | `titles-other-language`; one probe was members-only, and it overlaps the cooking channels. |
| SUSURU TV. | `titles-other-language`; ramen tasting with short commentary. Left out for room. |
| Travel Yamane | `titles-other-language`; overlaps ひろき / 世界旅行. |
| ヒロシちゃんねる | Clean, but solo camping with little speech; newest probed upload August 2025 and only one probe. |
| 予備校のノリで学ぶ「大学の数学・物理」 | `titles-other-language`; whiteboard maths lectures. Left out for room. |
| 両学長 リベラルアーツ大学 | `titles-other-language`; single-speaker personal-finance monologue. Left out for room. |
| Japanese with Shun | `titles-other-language`; a learner channel of slow beginner podcasts and "Easy Japanese" vlogs labelled by JLPT level, so mostly about the language. No native-conversation learner channel that passes the brief's rule was found, so the catalogue has none. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| 街角給与明細 | `titles-other-language` | English titles in the listing; Japanese audio. The one true street-interview (街頭インタビュー) channel. |
| ReHacQ | `titles-other-language` | Same. Long debates and interviews. |
| 令和の虎CHANNEL | `titles-other-language` | Same. Confrontational business pitches. |
| 東海オンエア | `titles-other-language` | Same. Aichi YouTuber group. |
| 平成フラミンゴ | `titles-other-language` | Same. Two women's conversation; some music uploads, noted in the description. |
| かまいたちチャンネル | `titles-other-language` | Same. Kansai comedians' talk. |
| Japanese Ninja Kajisac TV | `titles-other-language` | Same. Kansai family vlog and talk. |
| 料理研究家リュウジのバズレシピ, Koh Kentetsu Kitchen | `titles-other-language` | Same. Cooking talk. |
| Suit Travel, ひろき / 世界旅行 | `titles-other-language` | Same. Narrated travel. |
| 中田敦彦のYouTube大学 | `titles-other-language` | Same. Creator-authored Japanese captions on both probes. |
| ゆるコンピュータ科学ラジオ, コテンラジオ | `titles-other-language` | Same. Conversational science and history podcasts. |
| SCIENCE CHANNEL（JST） | `titles-other-language` | Same. Captions on only one of the two probes (creator-authored), which the description says. |
| ANNnewsCH | `titles-other-language` | Same. The one network news channel; 37 % Shorts. |
| THE PAGE | `titles-other-language` | Same. Unedited press conferences. |
| 北海道ニュースUHB | `titles-other-language` | Same. The only Hokkaido channel below the Shorts threshold (53 %). |
| ハイサイ探偵団 | `titles-other-language` | Same. Okinawan comedy group. |

## Variety labels used

`Japan`, `Tokyo`, `Kansai`, `Aichi`, `Hokkaido`, `Okinawa`. The ja-JP starter maps to `Japan`, which
every channel carries first. A second label is added only where the speech has a clear regional
identity: `Tokyo` for the Tokyo street interviews and Tokyo 03; `Kansai` for かまいたち, カジサック,
JaruJaru, the Osaka manzai theatres and KTV NEWS; `Aichi` for 東海オンエア; `Hokkaido` for UHB;
`Okinawa` for QAB and ハイサイ探偵団. Tohoku and Kyushu have no channel: their broadcasters failed on
Shorts and the Sandwichman candidate had no usable captions. Many national channels also carry
Kansai speakers (令和の虎, the M-1-related manzai) without being labelled. No channel is labelled
`international`.

## Enabled set

None. Japanese is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads. A channel's older archive may
  differ in captions, language or format.
- The title-language share is a script heuristic, and the listings here came before the checker
  requested Japanese titles, so `titles-other-language` mostly reflects English titles served by
  YouTube, not the channels' own titles.
- A single point in time (22 December 2026). Activity, captions, Shorts share and members-only
  status change; the Shorts share of the news channels is close to the threshold and may tip
  either way.
- No listening and no caption text read. Dialect strength, the amount of speech in vlogs, and how
  well Japanese ASR handles Kansai-ben and Okinawan speech are judged from channel knowledge,
  titles and caption availability, not from the audio.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/ja/candidates.txt \
  --language ja --output data/channel-checks/ja
```

Add `--refresh` to ignore earlier records; without it, the checker resumes from
`data/channel-checks/ja/records.jsonl`. With the current checker, listing titles are requested in
Japanese, so the `titles-other-language` counts will differ from this record.
