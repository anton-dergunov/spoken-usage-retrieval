# Russian channel catalogue (Plan 20)

## Purpose

This is the evidence behind `config/channels/ru.json`, the Russian catalogue generated for
[Plan 20](../README.md) by the method in [the brief](../BRIEF.md).
The corpus is meant to find real examples of words and phrases spoken by native speakers, so the
catalogue keeps channels where Russians talk (street interviews, long interviews and podcasts,
comedy, travel, documentary, science) and leaves out lessons about the language. Acervo's starter
is `ru` with no region, so speech from Russia comes first; Russian-speaking communities in Kazakhstan,
Belarus and Estonia have their own section. Russian is one of the two languages whose
starter set is enabled.

## Method

- **Date:** 22 December 2026. yt-dlp 2026.8.19 (recorded in `check.json`).
- **Candidates:** 55 channel URLs in `data/channel-checks/ru/candidates.txt`, collected in two passes; the
  second filled gaps and corrected one handle. One more channel was blocked by the owner later and is left out of all counts. They came from web searches for Russian
  YouTube recommendation lists, learner resource lists, podcast rankings and Kazakhstani media
  round-ups, from YouTube's own channel and video search (for street interviews, which the lists did
  not cover), and from known broadcasters, talk shows and documentary outlets. Media of different
  orientations were considered; choices were made by the value of the speech, not by politics.
- **Command:** see Reproduce. Checker parameters (from `check.json`): listing limit 60, title
  sample 30, Shorts under 90 s, probes 2 per channel on videos of at least 180 s, inactive after
  730 days, Shorts share 0.6, title-language minimum 0.4.
- **Chronology.** The first run used a checker that took the first `-orig` automatic-caption key as
  the audio language. On videos with YouTube's AI-dubbed audio tracks there is one `-orig` key per
  dub, so that run flagged 22 Russian channels `wrong-language` and 23 `no-source-captions` (the
  probes in fact declared Russian and carried `ru-orig` captions). After the checker was fixed, the
  whole candidate list was re-run with `--refresh`; every count and decision below comes from that
  second run, which is the committed `check.json`.
- **Hand probes:** one, of a Кинопоиск video, to confirm the dubbing diagnosis (Russian original
  audio, an auto-dubbed English track, and both `en-orig` and `ru-orig` caption keys).

## Results

| Measure | Count |
| --- | --- |
| Candidates checked | 55 |
| `titles-other-language` (informational) | 23 |
| `no-source-captions` | 4 |
| `wrong-language` | 3 |
| `shorts-or-music` | 2 |
| `inactive` | 1 |
| `unreachable` | 1 |
| `empty` | 0 |
| Clean (no flag at all) | 25 |
| Channels kept | 29 |
| Channels enabled | 4 |

Kept per section: street interviews 3, long-form interviews and podcasts 5, comedy and talk shows 5,
scripted comedy and series 3, travel and vlogs 3, documentary and journalism 4, science and
education 3, communities outside Russia 3.

YouTube now shows many Russian channels' titles in English to an English-locale client, so the
title heuristic undercounts Russian titles; `titles-other-language` mostly reflects that, and in
every kept case the audio and captions were Russian.

## Rejected candidates

| Channel | Reason |
| --- | --- |
| Михаил Лидин (`@MIHAILLIDIN`) | Searched for as a street-interview channel; this handle is a channel about esotericism and religion. Russian speech, but off-target. |
| 1420 by Daniil Orain | One of the two probes was narrated in English; street polls are covered by Easy Russian and Слово молвим. |
| Че Скажешь KZ | Only one video listed. |
| ещёнепознер | No upload since August 2022 in the probes; current interview channels preferred at the 30-channel limit. |
| Мы обречены | Clean; a narrow IT-career podcast, dropped for the limit. |
| ZHIZA_PODCAST | Clean apart from titles; Kazakhstani researcher interviews, but only 20 videos, and Тимур Балымбетов covers Kazakhstan. |
| Кино в деталях | Clean; actor interviews overlapping Собчак and Шихман, dropped for the limit. |
| LABELCOM | Overlaps the dedicated «Что было дальше?» channel; latest upload December 2025. |
| Кухня (сериал на СТС) | `shorts-or-music`; four videos. The series is on the СТС channel. |
| Киножурнал Ералаш | Both probed videos were unavailable (probably region-restricted); no caption evidence. |
| Орёл и решка | Clean apart from titles; presenter-driven travel show, dropped for the limit in favour of Погнали and Жизнь других. |
| Владимир Раевский | Actor's readings of literature (recitation, not conversation); 22 videos. |
| Антон Птушкін | `wrong-language`, `no-source-captions`: the channel is no longer in Russian. |
| `@redakciya` | `unreachable`: wrong handle, re-checked as `@redactsiya` (kept). |
| BBC News Русская служба | `no-source-captions`: neither probe declared a language or had any caption track. |
| Телеканал Дождь | Mostly news and political talk; Редакция kept for journalism. |
| Зеркало (Belarus) | News; Onliner kept as the more conversational Belarusian source. |
| `@ChannelOne` | `inactive`, `wrong-language`, `no-source-captions`: not the broadcaster's live channel; last upload 2010. |
| Физика от Побединского | `shorts-or-music`: five Shorts listed. |
| Научпок | No upload since September 2024; short animated narration. |
| Wylsacom | Tech product reviews, mostly monologue; dropped for the limit. |
| Utopia Show | Scripted history narration; dropped for the limit in favour of Мосфильм, the only drama source. |
| Кинопоиск | Short narrated film essays; dropped for the limit. |
| SOTAvision | Mostly political news streams and analyst interviews; Слово молвим covers Saint Petersburg street polls. |
| Редакция.Наука | No upload since October 2025; overlaps Редакция. |
| `@TNT` | `wrong-language`, `no-source-captions`: the US cable network, not Russia's ТНТ. |

## Kept with a flag

| Channel | Flag | Why kept |
| --- | --- | --- |
| Easy Russian | `titles-other-language` | English titles for learners; the speech is Russian street interviews. |
| Слово молвим | `titles-other-language` | Russian audio and captions; Saint Petersburg street polls. |
| VEKSHITO | `titles-other-language` | Russian audio and captions; street quizzes in Moscow. |
| Скажи Гордеевой | `titles-other-language` | Russian audio and captions; long interviews. |
| Мосфильм | `titles-other-language` | Russian audio and captions; the only feature-film source. |
| Жизнь других | `titles-other-language` | Russian audio and captions; travel conversations. |
| Редакция | `titles-other-language` | Russian audio and captions; documentary journalism. |
| Антропогенез.ру | `titles-other-language` | Russian audio and captions; popular-science talks. |
| ПостНаука | `titles-other-language` | Russian audio and captions; science interviews. |
| Arzamas | `titles-other-language` | Russian audio and captions; humanities lectures. |

Kept without a flag but with a limit stated in the description: Импровизация (no upload since
December 2022; the checker's inactivity rule only applies to channels with few videos), «Что было
дальше?» and СТС (latest upload December 2025), Чикен Карри (one probe age-restricted), А
поговорить? (one probe members-only), Лапенко (half the listing is Shorts; songs among the long
videos), Телеканал Культура (a third of the listing is Shorts).

## Variety labels used

`Russia`, `Kazakhstan`, `Belarus`, `Estonia`, `international`. The starter `ru` maps to
`Russia`, which comes first. Channels with many speakers who live outside Russia (emigrant media
such as вДудь, Скажи Гордеевой, Редакция, Настоящее Время. Док, Жизнь других, Варламов, А
поговорить?) carry `Russia` and `international`.

## Enabled set

**Changed by the owner on 28 December 2026.** Enabled are now Easy Russian, А поговорить?, Мосфильм, Arzamas, ПостНаука and Телеканал Культура. Осторожно: Собчак and Настоящее Время. Док are off, and Редакция is
no longer in the catalogue, so it has 28 channels. All six had automatic Russian captions in the check of 22 December. The table shows the set as it was generated.

| Channel | Role | Captions in the check | Smoke transcripts |
| --- | --- | --- | --- |
| Easy Russian | Street interviews (the one learner-oriented channel) | A, A | 3 |
| Осторожно: Собчак | Long-form interviews, Russia-based guests | A, A | 2 |
| А поговорить? | Long-form interviews | M (one probe members-only) | 1 (creator-authored track) |
| Настоящее Время. Док | Documentary, the clear and controlled source | A, A | 2 |

Smoke command as in Reproduce, run on 22 December 2026 into `data/scratch/plan20-ru` (ignored).
Report `data/scratch/plan20-ru/reports/acquisition-ru.json`: 8 requested, 8 downloaded, complete.
One failure: a members-only premiere on А поговорить? (`914GvOCUWRg`), which the scan skipped.
Seven transcripts used the Russian original-language automatic track (`ru-orig`), one the
creator-authored `ru` track. The smoke ran before the checker re-run; the enabled channels and their
probe results were the same in both runs.

## Limitations

- Two probed videos per channel: caption availability, audio language and activity are judged from
  those alone.
- The title-language share is a script heuristic, and YouTube's translated titles make it
  unreliable for Russian; it was used only as information.
- A single point in time (22 December 2026); availability and activity change.
- Nobody listened to the videos. Descriptions come from titles, probes and general knowledge of the
  channels; the owner's review is the first listening check.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/ru/candidates.txt \
  --language ru --output data/channel-checks/ru --refresh
uv run python scripts/download_subtitles.py --channels config/channels/ru.json \
  --data-dir data/scratch/plan20-ru --limit 8 --scan-limit 10
```
