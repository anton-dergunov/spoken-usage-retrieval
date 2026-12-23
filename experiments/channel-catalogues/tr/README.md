# Turkish channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/tr.json`, the Turkish catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Turkish talk:
street interviews, open-microphone debates, long interviews and podcasts, talk shows and stand-up,
series and sketches, regional sources, vlogs and travel, documentary and journalism, science, and
Turkish Cypriot media. The aim is a corpus that returns real examples of a word or phrase in use,
so channels about the language itself are left out. Acervo's starter is tr-TR, so Turkey makes up
28 of the 30 channels; two Northern Cyprus channels come last. All channels are disabled, and the
owner has not reviewed the file yet.

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel (with titles requested in Turkish) and sampled 30 titles for the title-language
  heuristic. It counted videos under 90 s as Shorts and probed two recent videos longer than 180 s
  with `yt-dlp -J`, without downloading media or caption text. Thresholds: `inactive` means the
  newest probed upload is more than 730 days old and the channel lists fewer than 50 videos;
  `shorts-or-music` means a Shorts share of 0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** run 1 checked 53 candidates. Run 2 added 11 candidates for regional speech
  (Black Sea, Central Anatolia, Southeast, Northern Cyprus) and travel, after Ruhi Çenet and the
  first Cypriot candidates fell through. Run 3 added 4 Turkish Cypriot outlets after the public
  broadcaster BRT turned out to have no videos tab. Each run resumed from `records.jsonl`, so
  `check.json` holds all 68 records from one checker version.
- **Candidates:** from knowledge of Turkish media, checked against web searches (Turkish lists of
  popular YouTube channels and podcasts, travel-channel rankings, searches for street-interview,
  regional-dialect and Turkish Cypriot channels; learner lists were used only to confirm Easy
  Turkish). Every handle was confirmed with `yt-dlp "ytsearch6:<name>"` before the check, so no
  candidate was a guessed handle.
- **Hand checks:** six `yt-dlp -J` probes. Two older BBC News Türkçe videos (October and November
  2026) carried creator-authored `tr` captions, unlike the two newest. Ruhi Çenet's two newest
  videos are members-only, and two older ones declared English audio with `en-orig` ASR. Channel
  descriptions were read for 14 channels: Avrupa Yakası, Leyla ile Mecnun, Güldür Güldür Show and
  Cem Yılmaz call themselves official; Hercai, Sen Anlat Karadeniz and Gönül Dağı read as the
  productions' own channels; Okan Bayülgen Arşiv says it carries all his TV programmes; the
  street-interview channels' descriptions decided which of them are actually street interviews.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 68 |
| `unreachable` | 1 |
| `empty` | 0 |
| `inactive` | 2 |
| `shorts-or-music` | 2 |
| `wrong-language` | 3 |
| `no-source-captions` | 2 |
| `titles-other-language` | 2 |
| Clean (no flag) | 59 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

One clean record is misleading: Ruhi Çenet's channel passed because both probes failed on
members-only videos, so no audio language was recorded (see Rejected candidates).

Kept per section:

- Turkey, street interviews and open conversation: 4
- Turkey, podcasts and long-form interviews: 4
- Turkey, talk shows and stand-up: 3
- Turkey, series and sketch comedy: 2
- Turkey, regional speech: 4
- Turkey, vlogs, travel and cooking: 4
- Turkey, documentary and journalism: 4
- Turkey, science and education: 3
- Northern Cyprus: 2

## Rejected candidates

| Channel | Reason |
|---|---|
| Gırla | `shorts-or-music`: 5 listed videos, 3 of them Shorts. A Cypriot street-interview channel with too little material. |
| Batu Özsusuzlu | `inactive`: 30 videos, newest probed upload August 2022. |
| Fularsız Entellik (`@FularszEntellik`) | `inactive`, `wrong-language`: six videos, last 2021; the podcast itself lives elsewhere. |
| euronews (Türkçe) | `shorts-or-music`, `wrong-language`, `no-source-captions`: 90 % Shorts, and the probed long videos were English. |
| Deniz Sarı | `wrong-language`: both probes declared English audio with English creator captions; not investigated further. |
| Bayrak Radyo Televizyon Kurumu (BRT) | `unreachable`: the channel has no videos tab (live stream only). |
| Ruhi Çenet (`@ruhicenetdocs`) | Passed the check only because both probes were members-only. Two older videos probed by hand declare English audio with `en-orig` ASR; the channel now appears to publish in English with Turkish titles, so its Turkish audio may be dubbed. |
| TV 2020 (Cyprus) | `titles-other-language`; newest probed upload July 2026. Gündem Kıbrıs and Kıbrıs Postası TV cover Cypriot talk. |
| Kıbrıs Genç TV | Clean, but only 20 listed videos, largely football analysis. |
| OHA diyorum! | Clean, but its recent videos are YouTuber games and product tests, not street interviews; newest probed upload April 2024. |
| Sen Ne Dersin? | Clean; political street vox pops that overlap Tüylü Mikrofon. The first addition to make for more street speech. |
| Konuşanlar | Clean; audience improvisation, but most uploads are trailers for streaming episodes, and episodes are cut to about six minutes. |
| Kafa Radyo | Clean; radio-show talk mixed with car reviews and sponsored segments. Left out for room. |
| Nilay Örnek (Nasıl Olunur) | Clean; a strong interview podcast, newest probed upload November 2025. Left out for room. |
| Mesut Süre | Clean; relationship-quiz talk, newest probed upload May 2022. |
| Özlem Gürses | Clean; journalist's commentary, mostly monologue. Left out for room. |
| Flu (`@cnklgl`) | Clean; a varied podcast and talk network. Left out for room. A good addition for podcasts. |
| Fatih Altaylı | Clean; political commentary. His Teke Tek Bilim interviews were kept instead. |
| Cüneyt Özdemir | Clean; daily political commentary monologues, which add little beside Medyascope. |
| TRT Haber | Clean; news clips that overlap BBC News Türkçe and DW Türkçe, with many short items. |
| TRT Arşiv | Clean; decades of archived TV interviews, mixed with music performances. Left out for room. A good addition for older speech. |
| Gelecek Bilimde | Clean; science interviews, overlapping Evrim Ağacı and Açık Bilim TV. |
| Beyaz Show | Clean; a celebrity talk show that overlaps Hayrettin and Okan Bayülgen Arşiv. |
| Çok Güzel Hareketler | Clean; stage sketches that overlap Güldür Güldür Show. |
| Kafalar | Clean; parody sketches, newest probed upload January 2026. Left out for room. |
| 3 Adam | Clean; improvised comedy talk show. Left out for room. |
| Leyla ile Mecnun | Clean; an official channel of the absurdist Istanbul sitcom. Left out for room; Avrupa Yakası covers sitcom dialogue. |
| Arka Sokaklar | Clean; a police drama, left out for room. |
| Seksenler | Clean; a TRT period series in scenes, left out for room. |
| Yalı Çapkını | Clean; a series partly set in Gaziantep, overlapping Hercai for Southeast speech. |
| Yaparsın Aşkım | Clean; a couples' game show with more shouting than conversation. |
| Kumsaati Hanem | Clean; village-life documentaries with creator captions, overlapping Turgut Bayraktar Belgeselleri. A good second rural source. |
| Danla Bilic | Clean; vlogs and a podcast. Left out for room. |
| Enes Batur | Clean; challenge videos with much shouting and game noise. |
| Emre Durmuş | Clean; backpacking travel, newest probed upload October 2025. Abroad, so much local speech is not Turkish. |
| YırtıkPantolon | Clean; travel abroad, overlapping Rotasız Seyyah. |
| Mert Öztürk | Clean; travel abroad, overlapping Orkun Işıtmak and Rotasız Seyyah. |
| Okan Suvari Belgeselleri | Clean; travel documentaries abroad, where most interviewees speak other languages. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Easy Turkish | `titles-other-language` | English titles; Turkish audio and Turkish ASR. Native passers-by on the street; the only learner channel kept. |
| BBC News Türkçe | `no-source-captions` | The two newest probed videos had no captions, but two older ones probed by hand carried creator-authored Turkish captions. A major Turkish-language newsroom. |

Borderline but unflagged: Sokak Röportajları (newest probed upload March 2024), Cem Yılmaz
(October 2022, about a third Shorts) and Açık Bilim TV (July 2023) are not `inactive` because each
lists more than 50 videos. Their descriptions state the date.

## Variety labels used

`Turkey`, `Istanbul`, `Black Sea`, `Central Anatolia`, `Southeast Turkey`, `Northern Cyprus`. The
tr-TR starter maps to `Turkey`, which is the first label of every channel except the two Turkish
Cypriot ones. Regional labels are added only where a channel has a clear regional identity: Istanbul
street interviews, sitcom and cooking; the Black Sea, Central Anatolian and Mardin series. The rural
documentary channel films in several regions, so it carries `Turkey` only. No channel is labelled
`international`.

## Enabled set

None. Turkish is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share is a function-word heuristic and says nothing about the audio.
- The results are from a single point in time (23 December 2026). Activity, captions and dubbing
  change.
- No listening. The regional judgements rest on the series' settings and the channels' own
  descriptions; how much local speech the actors use was not measured.
- Whether Okan Bayülgen Arşiv is run by the rights holder was not verified.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/tr/candidates.txt \
  --language tr --output data/channel-checks/tr --refresh
```

Without `--refresh`, the checker resumes from `data/channel-checks/tr/records.jsonl`.
