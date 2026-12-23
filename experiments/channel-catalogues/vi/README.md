# Vietnamese channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/vi.json`, the Vietnamese catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Vietnamese
talk: podcasts and long-form talk, game, reality and dating shows, vlogs, travel and food, sketch
comedy, web series and stand-up, news, science and technology, the regional broadcasters of Central
Vietnam, and Vietnamese-American media. The aim is a corpus that returns real examples of a word or
phrase in use, so channels about the language itself are left out. Acervo's starter is vi-VN, which
covers all three dialect regions, so every channel is labelled Northern, Southern or Central (or
overseas). All channels are disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:**

  ```bash
  uv run python scripts/check_channels.py data/channel-checks/vi/candidates.txt \
    --language vi --output data/channel-checks/vi
  ```

- **Checker parameters:** listing of up to 60 uploads, 30 titles sampled for the title-language
  share, Shorts under 90 s, two probed videos of at least 180 s, inactive after 730 days (only when
  the listing has at most 50 videos), `shorts-or-music` above a 0.6 Shorts share, title-language
  minimum 0.4.
- **Candidates:** 64, found through web searches for Vietnamese YouTube and podcast lists, articles
  on Vietnamese vloggers (rural, travel, food, overseas creators), the national and regional
  broadcasters (VTV, VTC, HTV, THVL, Huế, Đà Nẵng, Nghệ An), newspapers with video channels,
  diaspora media in California, game and dating shows, sketch-comedy studios and science and
  technology channels. Handles were resolved with yt-dlp searches before the run. Three channels
  were looked at but not checked: Easy Vietnamese (its recent videos explain words and phrases, so
  it is a lesson channel), Spiderum (no videos tab) and Web5ngay (handle not found).
- **Dialect labels:** taken from the creator's home province or the broadcaster's location where
  a source gives one (for example Khoai Lang Thang from Bến Tre, Sang vlog from Đồng Nai, Lâm Vlog
  from Bình Dương, Bếp bên sườn đồi from Quảng Nam). For 18 channels where that was unknown or
  mixed, I also downloaded the original-language automatic captions of one probed video and counted
  dialect markers: Northern `thế`, `đấy`, `ấy` against Southern `vậy`, `nha`, `nè`, `dạ`, `má`. The
  counts gave a clear direction for most channels (VTV Talk 209 to 72 Northern, Lâm Vlog 518 to 435
  Southern with `nha` 92 and `nè` 70, Dương Dê 146 to 24 Northern). Vietcetera came out mixed and is
  labelled both. This is a lexical heuristic on ASR text, not listening.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 64 |
| `no-source-captions` | 5 |
| `wrong-language` | 3 (all three also `no-source-captions`) |
| `inactive`, `shorts-or-music`, `empty`, `unreachable`, `titles-other-language` | 0 |
| Clean | 59 |
| Kept | 30 |
| Enabled | 0 |

Kept per section: podcasts and long-form talk 4, game shows, reality and dating 3, vlogs, travel
and food 7, comedy and web series 4, news and documentary 3, science and technology 2, Central
Vietnam 5, overseas 2.

By dialect label (a channel can carry several): Northern 14, Southern 13, Central 8 (5 of them
Central only), overseas 2.

## Rejected candidates

| Channel | Reason |
|---|---|
| Thu Trang Official | `wrong-language`, `no-source-captions`: both probes declared English with no captions. |
| Ẩm Thực Mẹ Làm | `wrong-language`, `no-source-captions`: both probes declared English with no captions; long, quiet rural cooking videos. |
| Ấn tượng VTV | `wrong-language`, `no-source-captions`: both probes declared English with no captions. |
| BBC News Tiếng Việt | `no-source-captions`. Three more long videos probed by hand (talk with a monk, two explainers) had no caption tracks at all, so the pipeline cannot use it. |
| Tinh tế | `no-source-captions`; Dương Dê covers technology reviews. |
| Hau Hoang | Clean, but recent uploads are music videos and performance clips. |
| Đạt Villa | Clean, but music videos and karaoke tracks. |
| Changmakeup | Clean, but the newest probed long video is from 2022. |
| VOA Tiếng Việt | Clean, but no upload since March 2025; overseas speech is covered by two Californian channels. |
| KÊNH VTC14 | Clean, but the channel closed in January 2025. |
| Long Chun Official | Clean; short family vlogs with little talk. |
| TRẤN THÀNH TOWN | Clean; teasers, house tours and show trailers, only 33 of 60 listed videos long. |
| Mạc Văn Khoa Official | Clean; short cooking-comedy clips; Southern comedy is well covered. |
| Huỳnh Lập Official | Clean; short films mixed with trailers, music and behind-the-scenes. Left out for room. |
| Ngô Đức Duy (Duy Thẩm) | Clean; overlaps Schannel and Dương Dê. |
| ĐÔNG TÂY PROMOTION OFFICIAL | Clean; 2 Ngày 1 Đêm highlights mixed with celebrity game streams. Left out for room. |
| Vie Channel | Clean; reality and music shows with much singing. Left out for room. |
| HTV Entertainment | Clean; many short clips (38 of 60 long). Bạn Muốn Hẹn Hò covers Southern TV shows. |
| VTV SHOWS | Clean; quiz and comedy episodes overlapping VTV3. Left out for room. |
| HTV Tin Tức | Clean, but 38 % Shorts and only 16 of 60 listed videos long. |
| Báo Tuổi Trẻ | Clean, but 35 % Shorts and only 8 of 60 listed videos long. |
| Báo Điện Tử VnExpress | Clean, 20 % Shorts; Báo Thanh Niên is kept as the newspaper channel. |
| QPVN | Clean; military-TV news bulletins, redundant with VTV24 and VTC News. |
| THVL Giải Trí | Clean, but mostly singing contests. |
| SBTNOfficial | Clean; mixes music with news. Two other overseas channels are kept. |
| Ăn Cùng Bà Tuyết | Clean; 20 % Shorts and short clips. |
| ĐI ĐÂU ĂN GÌ ? | Clean; Saigon food reviews with vendor interaction. Left out for room. |
| Thai Pham | Clean; stock-market monologues, and one probe was members-only. |
| Sử Lược | Clean; history narration whose dialect the captions did not reveal. Left out for room. |
| Văn Vở | Clean; literature summaries, close to the language-and-literature content the brief leaves out. |
| Học viện Bò và Gấu | Clean; economics explainers; left out for room. |
| Dr. Wynn Tran Official | Clean, but the newest probed long video is from January 2024. |
| Vật Vờ Studio | Clean; tech reviews overlapping Dương Dê; dialect markers mixed. |
| Duy Luân Dễ Thương | Clean; Southern tech reviews, the last channel cut to stay at 30. |

## Kept with a flag

None. Every kept channel is clean in the check. Caveats that the checker does not flag are in the
descriptions: Shorts shares of about a fifth to a third for the three Central broadcasters, sparse
narration and a newest probed upload from February 2026 for Bếp bên sườn đồi, a listing of only 25
videos for Ghiền Mì Gõ, short episode previews in the listing of Như chưa hề có cuộc chia ly,
Portuguese speech by the Angolan helpers in Quang Linh Vlogs, and Lâm Vlog's lack of a handle (it
is listed by channel ID).

## Variety labels used

`Northern Vietnam`, `Southern Vietnam`, `Central Vietnam`, `overseas`. The vi-VN starter covers
all three regional labels; within a channel, the label of its main speakers comes first. Northern
is the broadcast standard (VTV, VTC). Shows whose participants come from all regions carry all
three labels (VTV3, Như chưa hề có cuộc chia ly, Bạn Muốn Hẹn Hò), and Vietcetera carries Southern
and Northern. `overseas` marks the two Vietnamese-American channels from Orange County, whose
speech is mostly of Southern origin. No channel is labelled `international`.

## Enabled set

None. Vietnamese is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's older
  archive may differ in captions, language or format.
- The title-language share is a heuristic on the title script; for Vietnamese it was at or near
  1.0 for almost every channel and did not discriminate.
- The results are from a single point in time (23 December 2026). Activity and captions change.
- No listening. The dialect labels rest on sources about the creators, the broadcaster's location
  and caption word counts. How much local speech a regional broadcaster's video holds varies, and
  presenters there often use a more standard register; YouTube's Vietnamese ASR also transcribes
  strong Central speech less accurately.
- The three `wrong-language` channels were declared English by YouTube with no captions; the audio
  is probably Vietnamese, but without captions the pipeline cannot use them either way.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/vi/candidates.txt \
  --language vi --output data/channel-checks/vi
```

Add `--refresh` to ignore earlier records; without it, the checker resumes from
`data/channel-checks/vi/records.jsonl`.
