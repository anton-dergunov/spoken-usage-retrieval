# Polish channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/pl.json`, the Polish catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Polish talk:
street interviews, long interviews and podcasts, stand-up and cabaret, sketches and sitcoms, news
and reportage, science, vlogs, travel and food, and regional speech from Silesia, Podhale and
Podlasie. The aim is a corpus that returns real examples of a word or phrase in use, so channels
about the language itself are left out. Acervo's starter is pl-PL, so every channel is from Poland.
All 30 channels are disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 23 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel (with titles requested in Polish) and sampled 30 titles for the title-language heuristic.
  It counted videos under 90 s as Shorts and probed two recent videos longer than 180 s with
  `yt-dlp -J`, without downloading media or caption text. Thresholds: `inactive` means the newest
  probed upload is more than 730 days old and the channel lists fewer than 50 videos;
  `shorts-or-music` means a Shorts share of 0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** one run of 60 candidates, with no rate-limit back-offs. It used the checker
  version from before the fix that takes durations from the default-locale listing (the Indonesian
  locale had been misreading durations). Polish listings write durations as `53:48`, and the
  records confirm they were read correctly: no channel was flagged `shorts-or-music`, and every
  channel with long videos had them probed. So no re-run was needed.
- **Candidates:** from knowledge of Polish media, checked against web searches (Polish rankings of
  YouTube channels and podcasts, searches for street-interview ("sonda uliczna") channels, and for
  Silesian, highlander and Kashubian creators and regional broadcasters). Every handle was confirmed
  with `yt-dlp "ytsearch5:<name>"` before the check, so no candidate was a guessed handle. One
  web-page fetch (a news article about dialect creators) returned an empty page and was not used.
- **Hand checks:** channel descriptions were read for six channels (Wojewódzki Wojewódzki,
  Telewizja Podhale, Polsat, Ucho Prezesa, Radio 357 TALK, Pan Babcia), and the sampled titles were
  read for about 30 channels to confirm formats and write the descriptions. No extra video probes
  were needed.

## Results

| Measure | Count |
|---|---|
| Candidates checked | 60 |
| `unreachable` | 0 |
| `empty` | 0 |
| `inactive` | 1 |
| `shorts-or-music` | 0 |
| `wrong-language` | 1 |
| `no-source-captions` | 1 |
| `titles-other-language` | 1 |
| Clean (no flag) | 58 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

The three hard flags all fall on one channel (XDDDDDDe). Two clean records hide problems: Radio
Kaszëbë's two probes both failed ("This video is not available"), and TVS's probed long videos date
from 2022 (see Rejected candidates).

Kept per section:

- Poland, street interviews: 3
- Poland, podcasts and long-form interviews: 6
- Poland, stand-up and cabaret: 4
- Poland, sketch comedy and series: 3
- Poland, news and journalism: 4
- Poland, science and education: 3
- Poland, vlogs, travel and food: 3
- Poland, regional speech: 4

Almost every candidate passed, so the cut to 30 was made for variety: one or two channels per
format rather than several of the same kind.

## Rejected candidates

| Channel | Reason |
|---|---|
| XDDDDDDe | `inactive`, `wrong-language`, `no-source-captions`: 13 videos, last 2012; the street poll found by search was a one-off. |
| Radio Kaszëbë | Clean only because both probes failed (videos unavailable). Much of the listing is a Kashubian-language course ("Gôdómë pò kaszëbskù"), and Kashubian content belongs to another language tag; its Polish interviews with local officials add little. |
| Telewizja TVS | Clean, but 57 % Shorts and promos, and the probed long videos are from 2022. Its Silesian programmes are not on this channel's recent uploads; TVP3 Katowice covers Silesia. |
| Brzoza TV | Clean; hidden-camera pranks and "social experiments" with passers-by, some apparently staged. Real reactions, but less reliable as natural speech than the street interviews kept. |
| Abelard Giza | Clean; the recent listing is mostly stand-up fragments, audio plays and readings, with only some older full recordings. Left out for room. |
| Kuba Śliwka | Clean, with creator-authored captions, but only 13 videos. A good addition for stand-up. |
| Adam Van Bendler | Clean; full stand-up specials, about a fifth Shorts. Left out for room; the first stand-up addition to make. |
| Przygody Przedsiębiorców | Clean; long interviews with entrepreneurs. Left out for room; a good addition for business vocabulary. |
| didaskalia (WP) | Clean; long interviews with scientists and psychologists. Left out for room. |
| Kanał Sportowy | Clean; sport talk shows such as "Hejt Park". Left out for room; a good addition for sports talk. |
| Dariusz Rosiak (Raport o stanie świata) | Clean; a foreign-affairs podcast. Left out for room. |
| Radio Nowy Świat | Clean; radio talk from a listener-funded station. Overlaps Radio 357 TALK; left out for room. |
| 20m2 Łukasza (Łukasz Jakóbiak) | Clean, but the newest probed upload is from December 2023. |
| G.F. Darwin | Clean; sketch series, newest probed upload December 2025. Overlaps AbstrachujeTV. |
| Polsat News | Clean; overlaps TVN24 and TVP Info. |
| Gazeta Wyborcza | Clean; interviews and commentary. Left out for room. |
| Superwizjer TVN | Clean; investigative reportage overlapping Uwaga! TVN. |
| Dzień Dobry TVN | Clean; a breakfast show of short lifestyle segments. Left out for room. |
| Radio TOK FM | Clean; radio interviews overlapping Radio 357 TALK and Onet Rano. |
| Telewizja Republika | Clean; a news channel. Left out because TVN24 and TVP Info already cover televised news; chosen by format, not by politics. |
| Newsweek Polska | Clean; interviews. Left out for room. |
| Polimaty | Clean; a popular-knowledge talk show, newest probed upload October 2022. |
| Crazy Nauka | Clean; scripted science explainers overlapping Uwaga! Naukowy Bełkot. |
| Astrofaza | Clean; astronomy explainers; one probe had no captions. Left out for room. |
| Historia Bez Cenzury (`@HistoriaBezCenzuryMB`) | Clean; humorous history narration. Left out because who runs this channel, compared with the original series, was not verified. |
| Kryminatorium | Clean; true-crime narration, a single scripted voice. Left out for room. |
| Kuba Klawiter | Clean; travel abroad, where much local speech is not Polish. |
| Krzysztof Gonciarz | Clean; vlogs, partly about life in Japan. Left out for room. |
| Przez Świat Na Fazie | Clean; travel abroad, overlapping Busem Przez Świat. |
| BezPlanu | Clean; travel documentaries abroad. Left out for room. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Easy Polish | `titles-other-language` | English titles; Polish audio and Polish ASR. Native passers-by on the street; the only learner channel kept. |

Borderline but unflagged: Ucho Prezesa (newest probed upload November 2022) is not `inactive`
because it lists more than 50 videos; its description states the date. Kacper Ruciński (26 videos)
and Pan Babcia (20 videos) have small archives, which their descriptions say.

## Variety labels used

`Poland`, `Silesia`, `Podhale`, `Podlasie`. The pl-PL starter maps to `Poland`, which is the first
label of every channel. Regional labels are added only where a channel has a clear regional
identity: TVP3 Katowice and Pan Babcia (Silesian), Telewizja Podhale (highlander), and Gienek i
Andrzej Plutycze (rural Podlasie). `Kashubia` is not used, because the only Kashubian candidate was
dropped. No channel is labelled `international`.

## Enabled set

None. Polish is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share is a function-word heuristic and says nothing about the audio.
- The results are from a single point in time (23 December 2026). Activity, captions and dubbing
  change.
- No listening. How much dialect the regional channels actually carry (Telewizja Podhale's event
  reports especially) rests on titles and channel descriptions, not on measurement. ASR captions of
  Silesian or highlander speech are likely to be poor.
- Polsat's official channel mixes music performances and trailers with full sitcom episodes and
  cabaret.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/pl/candidates.txt \
  --language pl --output data/channel-checks/pl --refresh
```

Without `--refresh`, the checker resumes from `data/channel-checks/pl/records.jsonl`.
