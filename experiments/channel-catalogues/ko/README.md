# Korean channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/ko.json`, the Korean catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Korean talk:
web-variety talk shows, street conversation and interviews, a live talk podcast, vlogs and travel,
sketch comedy and web drama, documentaries and news, science, regional broadcasters, and North
Korean defectors. The aim is a corpus that returns real examples of a word or phrase in use, so
channels about the language itself are left out. Acervo's starter is ko-KR, so South Korea makes
up almost the whole file, with regional broadcasters for Gyeongsang, Jeolla and Jeju speech and a
short final section of North Korean speakers. All channels are disabled, and the owner has not
reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic (for Korean, the share of Hangul
  letters in a title). It counted videos under 90 s as Shorts and probed two recent videos longer
  than 180 s with `yt-dlp -J`, without downloading media or caption text. Thresholds: `inactive`
  means the newest probed upload is more than 730 days old and the channel lists fewer than 50
  videos; `shorts-or-music` means a Shorts share of 0.6 or more; the title-language threshold is
  0.4.
- **Run chronology:** a first run of 67 candidates, then a resumed run that added three regional
  candidates (70 in all), with no rate-limit back-offs. Handles were confirmed before the run with
  YouTube's search through yt-dlp. The two `unreachable` handles were not retried.
- **Candidates:** from knowledge of Korean media, checked against web searches and YouTube search:
  learner "best Korean YouTube channels" lists (used only to find native-speech channels and the
  street-interview learner channels), Korean press coverage of web variety (핑계고, 문명특급,
  피식대학 and the like), the YouTube line-ups of KBS, MBC, SBS, EBS, JTBC, YTN and Channel A, the
  regional stations of Busan, Andong, Jeonju and Jeju, and searches for dialect content
  (경상도 / 전라도 / 제주 사투리) and defector talk shows.
- **Captions:** Korean web variety often burns 자막 into the picture without a caption track, so
  the probes' caption lists decided inclusion. In this run every kept channel had a Korean track
  on its probes: creator-authored `ko` on 뜬뜬, 채널십오야, 워크맨 and 과학쿠키, and original-language
  automatic captions (`ko-orig`) everywhere else.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 70 |
| `unreachable` | 2 |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 0 |
| `wrong-language` | 2 |
| `no-source-captions` | 2 |
| `titles-other-language` | 49 |
| Clean (no flag) | 17 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

Kept per section:

- South Korea, talk shows and web variety: 6
- South Korea, street talk, interviews and podcasts: 4
- South Korea, vlogs and travel: 3
- South Korea, comedy, sketches and web drama: 4
- South Korea, broadcasting, documentary and news: 5
- South Korea, science and education: 2
- South Korea, regional broadcasters and dialects: 4
- North Korean speakers: 2

The 49 `titles-other-language` flags come from YouTube's translated titles: for most Korean
channels the flat listing returns English titles, while both probed videos were declared Korean
with `ko-orig` automatic captions. The two `wrong-language` flags are explained below. No channel
was `inactive` by the checker's rule, but several had no recent upload (see the table below).

More channels passed than fit: about 20 clean or `titles-other-language`-only channels were left
out for room and variety, and they are listed below so that a reviewer can swap them in.

## Rejected candidates

| Channel | Reason |
|---|---|
| 지식인사이드 | `wrong-language`, `no-source-captions`: both probes are declared English, with only a `ko` automatic track that is not marked as the source. Korean expert interviews, but the declared language makes the ASR track unreliable. |
| Asian Boss | `wrong-language`, `no-source-captions`: now English-language content. |
| MBC PD수첩 (`@MBCPDnote`), 엠키타카 MBC경남 (`@MBCGN_TV`) | `unreachable` in this run, although YouTube search returned both handles; not retried. 그것이 알고싶다 covers investigative journalism. |
| Easy Korean! (`@easykorean-k9b`) | Not the Easy Languages series: TOPIK listening dialogues for beginners, about the language. Easy Korean episodes live on the multilingual Easy Languages channel, so no learner channel is kept. |
| 후라이즈 시즌2 | Clean, but only one listed video. |
| 근황올림픽 | Clean, with many interviews with former celebrities, but the newest probed upload is from August 2025. |
| 나래식 | `titles-other-language`; newest probed upload December 2025, and it overlaps the kept talk shows. |
| 지편한세상 | `titles-other-language`; newest probed upload June 2026, and it overlaps 뜬뜬. |
| PLAYLIST Originals | Clean, but the newest probed upload is from December 2025, a quarter of the listing is Shorts, and one probe is dubbed into English. |
| 딩고 스토리 | Clean; staged "what if your idol visited you" scenes with K-pop idols, less useful than the sketch channels. |
| 듀비듀밥 | Clean, but recent uploads are a cancer-treatment vlog, not the Jeolla grandmother content it was found for. |
| JEMBC (Jeju MBC) | `titles-other-language`; has a Jeju-dialect drama, but most recent long videos are reruns of nationwide MBC shows. KBS제주 is kept instead. |
| KNN PRIME, 전주MBC | `titles-other-language`; good regional documentaries, left out for room because 부산MBC and KBS전주 cover the same regions. |
| 할명수, 성시경, TEO (살롱드립), 요정재형, 비보티비, 유병재 | Clean or `titles-other-language`; celebrity talk shows that overlap the six kept. Left out for room. One 할명수 probe is a music playlist declared English. |
| 삼프로TV, 슈카월드, 세바시 | `titles-other-language`; economics panels, an economics monologue stream and prepared talks. Left out for room. |
| 피디씨, 일일칠 | `titles-other-language`; celebrity interview channels (일일칠 has creator-authored captions). Left out for room. |
| 곽튜브 | Clean; a second male budget-travel vlogger overlapping 빠니보틀. |
| 너덜트, 빠더너스 | Clean or `titles-other-language`; sketch comedy overlapping 숏박스 and 피식대학. |
| KBS 다큐, KBS 교양, KBS News, MBCNEWS, SBS 뉴스, JTBC News, 스브스뉴스, 14F | `titles-other-language`; all have Korean captions. Left out to avoid redundant broadcaster and news channels; MBCNEWS and KBS News carry 17–23 % Shorts. |
| 셜록현준, 보다 BODA, 최재천의 아마존 | `titles-other-language`; architecture, science talk and ecology channels. Left out for room; one 보다 BODA probe was members-only. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| 뜬뜬 (핑계고), MMTG 문명특급, 짠한형 신동엽, 채널십오야, 워크맨, 침착맨 | `titles-other-language` | Translated English titles; Korean audio and Korean captions. The core of colloquial talk. |
| 와썹맨, 씨리얼, EO Korea, 최욱의 매불쇼 | `titles-other-language` | Translated titles; Korean audio. Street conversation, ordinary people's testimony, founders and a live political talk show. |
| 원지의하루, 엔조이커플 | `titles-other-language` | Translated titles; Korean audio. A female travel voice and domestic family speech. |
| 짧은대본 | `titles-other-language` | Translated titles; Korean audio. The only web-drama studio kept; one probe was members-only, which the description notes. |
| KBS HUMAN, 극한직업, 그것이 알고싶다, YTN | `titles-other-language` | Translated titles; Korean audio. Observational documentary, workers on the job, investigative journalism and news. |
| 과학쿠키, 안될과학 | `titles-other-language` | Translated titles; Korean audio. |
| 안동MBC PLUS, KBS전주 | `titles-other-language` | Translated titles; Korean audio. The Gyeongbuk and Jeolla regional sources. |
| 이제 만나러 갑니다, 북한에서 온 이야기 | `titles-other-language` | Translated titles; Korean audio. The only North Korean speakers; 북한에서 온 이야기 lists only 36 videos, which its description notes. |

Caveats noted in descriptions beyond the flags: 채널십오야 and 그것이 알고싶다 carry about a quarter
and a fifth Shorts, and the clean KBS제주's probed videos are short segments of seven to eight
minutes.

## Variety labels used

`South Korea`, `Gyeongsang`, `Jeolla`, `Jeju`, `North Korea`. The ko-KR starter maps to
`South Korea`, which every South Korean channel carries first. A second, regional label is added
only for the regional broadcasters whose interviewees speak the local dialect: 부산MBC and 안동MBC
PLUS (`Gyeongsang`), KBS전주 (`Jeolla`) and KBS제주 (`Jeju`). 이제 만나러 갑니다 is
`South Korea`, `North Korea` (defector panel with Seoul hosts); 북한에서 온 이야기 is
`North Korea` only. No channel is labelled `international`.

## Enabled set

None. Korean is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's older
  archive may differ in captions, language or format; burned-in subtitles without a caption track
  are common in Korean variety and may affect older videos of kept channels.
- The title-language share is a Hangul-share heuristic. Because YouTube translates the titles of
  most of these channels, the flat listing returns English titles and the share understates Korean
  titles.
- The results are from a single point in time (22 December 2026). Activity, captions, translated
  titles and members-only status change.
- No listening. The regional labels rest on what the stations cover and on video titles, not on the
  audio; how much dialect a given video holds varies, and YouTube's Korean ASR transcribes strong
  Gyeongsang, Jeolla and especially Jeju speech imperfectly.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/ko/candidates.txt \
  --language ko --output data/channel-checks/ko
```

Add `--refresh` to ignore earlier records; without it, the checker resumes from
`data/channel-checks/ko/records.jsonl`.
