# Thai channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/th.json`, the Thai catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Thai talk:
podcasts and long-form talk, television shows and drama, comedy and creator channels, vlogs, travel
and food, news and documentary, science, history and storytelling, then regional channels from
Isan, the North and the South. The aim is a corpus that returns real examples of a word or phrase in
use, so channels about the language itself are left out. Acervo's starter is th-TH, so Central Thai
from Thailand makes up most of the file. All channels are disabled, and the owner has not reviewed
the file yet.

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:**

  ```bash
  uv run python scripts/check_channels.py data/channel-checks/th/candidates.txt \
    --language th --output data/channel-checks/th
  ```

  Run twice: 54 candidates first, then 12 more regional candidates appended to the same file (the
  checker resumes from `records.jsonl`).

- **Checker parameters:** listing of up to 60 uploads, 30 titles sampled for the title-language
  share, Shorts under 90 s, two probed videos of at least 180 s, inactive after 730 days (only when
  the listing has at most 50 videos), `shorts-or-music` above a 0.6 Shorts share, title-language
  minimum 0.4.
- **Candidates:** 66, found through web searches for Thai YouTube and podcast lists and learner
  threads, the national and regional broadcasters (Thai PBS and its Northern and Southern news
  centres, NBT, MCOT), the entertainment networks (Workpoint, GMM25, one31, Channel 3, GMMTV),
  newspapers with video channels, podcast networks, travel and food creators, sketch comedy, and
  yt-dlp searches in Thai for Isan, Kham Mueang and Southern-dialect channels. Handles were resolved
  with yt-dlp searches before the run. No "Easy Thai" street-interview channel exists, so no
  learner-oriented channel was checked; THE STANDARD's คำนี้ดี podcast was seen and not checked
  because it explains English words.
- **Dialect labels:** taken from the creator's or broadcaster's location where it was known. For
  ten regional or doubtful channels I also downloaded the original-language automatic captions of
  both probed videos and counted dialect words: Central `ไม่`, `อะไร`, `ทำไม`; Isan `บ่`, `เด้อ`,
  `เฮ็ด`, `แม่น`, `ข่อย`, `หยัง`; Northern `เจ้า`, `กิ๋น`, `ละอ่อน`, `อู้`, `ใจ๋`; Southern `พรือ`,
  `หรอย`, `แหลง`, `หลาว`, `ม้าย`. Results, per probe:

  | Channel | Central | Isan | Northern | Southern |
  |---|---|---|---|---|
  | เรื่องของกู Official | 10 / 22 | 66 / 133 | 17 / 4 | 0 / 0 |
  | หนังสั้นไทแบนด์ | 0 / 93 | 75 / 72 | 3 / 3 | 0 / 0 |
  | แบล็คกี้ อินดี้อีสาน (not kept) | 7 / 6 | 99 / 93 | 9 / 7 | 0 / 0 |
  | อินไซด์ล้านนา | 15 / 12 | 333 / 262 | 135 / 107 | 8 / 0 |
  | Pakbung Films | 2 / 38 | 15 / 35 | 13 / 77 | 0 / 0 |
  | NBT South | 30 / 56 | 0 / 1 | 3 / 10 | 1 / 2 |
  | ปักหมุดชาแนล | 131 / 329 | 36 / 14 | 30 / 13 | 1 / 12 |
  | Prawfar_kk (not kept) | 143 / 94 | 6 / 4 | 5 / 1 | 6 / 1 |

  `บ่` is shared by Isan and Kham Mueang, so the Isan column also counts Northern speech; Inside
  Lanna is labelled Northern because its Northern-only words are frequent. This is a lexical
  heuristic on ASR text, not listening. The Southern broadcasters showed almost no Southern words.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 66 |
| `no-source-captions` | 6 |
| `wrong-language` | 3 (all three also `no-source-captions`) |
| `inactive` | 2 |
| `shorts-or-music` | 1 |
| `titles-other-language` | 2 (informational) |
| `empty`, `unreachable` | 0 |
| Clean | 56 |
| Kept | 30 |
| Enabled | 0 |

Kept per section: podcasts and long-form talk 6, television shows and drama 5, comedy and creator
channels 2, vlogs, travel and food 4, news and documentary 3, science, history and storytelling 3,
Isan 2, Northern Thailand 3, Southern Thailand 2.

Captions were widespread: every kept channel had original-language Thai captions on at least one
probe, nearly all automatic (`A`); Pigkaploy and ปักหมุดชาแนล had creator-authored (`M`) Thai
captions on both. The caption problem expected for Thai variety TV hit only Channel 3.

## Rejected candidates

| Channel | Reason |
|---|---|
| The Cloud | `wrong-language`, `no-source-captions`: both probes declared English with no captions. |
| gdh TV (`@gdhtv`) | `wrong-language`, `no-source-captions`: the handle belongs to a Turkish channel, not the GDH film studio, whose channel is mostly trailers anyway. |
| ห้าโมงเย็น แชนแนล | `wrong-language`, `no-source-captions`: both probes declared English with no captions. |
| Ch3Thailand | `no-source-captions` on both probes; one31 and GMM25 cover drama. |
| SpokeDark TV | `no-source-captions`, and recent uploads are an English-speaking course (Speak Easy with Rosie), i.e. about a language. |
| BBC News ไทย | `no-source-captions` on both probes. |
| Seedangkam Family | `inactive`: six listed videos, last in 2021, mostly re-uploads of the ไทบ้าน films. |
| WE YAK | `inactive`: two videos, last in 2020. |
| jaytherabbit | `shorts-or-music` (83 % Shorts) and sponsored clips. |
| Salmon House | Clean apart from informational flags, but the long videos are advertisements. |
| Bearhug | Clean, but no upload since December 2023. |
| พิมรี่พาย | Clean, but recent uploads are music videos and short cooking clips, and one probe had no captions. |
| RawHand | Clean, but recent uploads look like game playthroughs and streams rather than essays. |
| Torpenguin | Clean; business talk overlapping Mission To The Moon. Left out for room. |
| SiroteTalk | Clean; sensational partisan political commentary. Matichon TV covers political talk. |
| VOICE TV, PPTV HD 36, Khaosod TV, The Reporters TV, 9MCOT | Clean; news channels redundant with Thai PBS, Thairath News and Matichon TV. Left out for room. |
| GMMTV | Clean; mostly promotional behind-the-scenes and fan-meeting clips for its series. |
| Nisamanee.Nutt | Clean; entertainment vlogs by a TV host. Left out for room. |
| NutApiwich, KP ตะลอนแหลก, IceBank Diary | Clean; food and travel vlogs overlapping the four kept (IceBank Diary has `M` captions and is a good substitute). Left out for room. |
| เทยเที่ยวไทย & friends | Clean, but the newest probed full episode is from January 2026 and recent uploads are Shorts-like clips. |
| Prawfar_kk | Clean; talk with her mother and family vlogs in Central Thai, not Southern as the search suggested. Left out for room. |
| แบล็คกี้ อินดี้อีสาน | Clean, strongly Isan; no upload since October 2025, and two other Isan channels are kept. |
| มังกร ชาแนล | Clean; a used-car lot's comedy clips and sale streams, short and promotional. |
| ฮักไอเดีย | Clean; dance and procession performances. |
| Ubon Connect | Clean; mixes songs, festival footage and campaigns. |
| บุญมาทีวี ตลกภาษาอิสาน | Clean, but only 18 long videos and no upload since May 2024. |
| เสกสรร ปั้น Youtube | Clean; tutorials on earning from YouTube, not Isan content. |
| เราและนาย เชียงราย | Clean; short sketches with little speech mixed with karaoke and music videos. |
| NBT ภาคเหนือ | Clean, but only 4 of 60 listed videos are long (28 % Shorts); ThaiPBS North covers Northern news. |
| PKI Channel | Clean; Roblox and FiveM gaming. |

## Kept with a flag

None. Every kept channel is clean in the check. Caveats the checker does not flag are in the
descriptions: one probe without captions for Bie The Ska and for Kaykai Salaider (the latter
declared English), Shorts shares of about a fifth for GMM25 and GoodDay Official and a quarter for
หนังสั้นไทแบนด์, no upload since March 2026 for Pakbung Films, and standard-Thai presenters on the
regional broadcasters.

## Variety labels used

`Thailand`, `Isan`, `Northern Thailand`, `Southern Thailand`. The th-TH starter maps to all four;
`Thailand` means Central (Bangkok) Thai and is used for every channel without a clear regional
character. Regional channels whose speech mixes the regional variety with Central Thai carry both
labels, regional first: หนังสั้นไทแบนด์ (`Isan`, `Thailand`), Pakbung Films and ThaiPBS North
(`Northern Thailand`, `Thailand`), and both Southern broadcasters (`Southern Thailand`, `Thailand`).
เรื่องของกู Official and อินไซด์ล้านนา carry only their regional label. No channel is labelled
`international`.

Isan speech is very close to Lao. Following the language specifics, the Isan section prefers
channels where Thai is present: หนังสั้นไทแบนด์ mixes the two; เรื่องของกู Official is strongly
Isan and is described as such. Southern Thai is weakly represented: no Southern-dialect creator
channel with captions was found, and the two Southern broadcasters mostly carry standard Thai.

## Enabled set

None. Thai is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's older
  archive may differ in captions, language or format.
- The title-language share is a heuristic on the title script; for Thai it was high for almost
  every channel and did not discriminate, except for the Turkish `@gdhtv`.
- The results are from a single point in time (23 December 2026). Activity and captions change.
- No listening. The dialect labels rest on the channels' locations and on word counts in automatic
  captions; YouTube's Thai recogniser writes Isan, Kham Mueang and Southern speech in Thai
  spelling, less accurately than Central Thai.
- The three `wrong-language` channels were declared English by YouTube with no captions; the audio
  is probably Thai, but without captions the pipeline cannot use them either way.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/th/candidates.txt \
  --language th --output data/channel-checks/th
```

Add `--refresh` to ignore earlier records; without it, the checker resumes from
`data/channel-checks/th/records.jsonl`.
