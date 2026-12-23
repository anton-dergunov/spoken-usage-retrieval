# Portuguese channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/pt.json`, the Portuguese catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Portuguese
talk: video podcasts, street interviews, talk shows, stand-up and sketches, public broadcasting,
journalism, science, cooking, travel and reality television. The aim is a corpus that returns real
examples of a word or phrase in use, so channels about the language itself are left out. Acervo's
starter is pt-BR, so Brazil comes first and makes up two thirds of the file (20 of 29 channels),
followed by Portugal (7) and one channel each from Angola and Mozambique. All channels are
disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic. It counted videos under 90 s as
  Shorts and probed two recent videos longer than 180 s with `yt-dlp -J`, without downloading
  media or caption text. Thresholds: `inactive` means the newest probed upload is more than 730
  days old and the channel lists fewer than 50 videos; `shorts-or-music` means a Shorts share of
  0.6 or more; the title-language threshold is 0.4. This run used the checker after its fix for
  YouTube's AI-dubbed videos, so no `--refresh` re-run was needed.
- **Run chronology:** run 1 checked 61 candidates. One handle (`@viagemoficial`, Rodrigo Ruas)
  came back `unreachable` although YouTube search reports it as the channel's handle, so run 2
  checked it by its channel-ID URL (it then resolved to the same handle) and added three new
  candidates (Voz das Comunidades, Renascença, Rádio Comercial). `check.json` holds all 64
  records; the unreachable handle stays in the candidate file as a comment.
- **Candidates:** from knowledge of Brazilian, Portuguese and African Portuguese-language media,
  checked against web searches (learner "best Portuguese YouTube channels" lists, used only for
  native-speech channels; Brazilian and Portuguese podcast rankings; lists of popular Brazilian
  YouTube channels) and against YouTube's own search (`yt-dlp "ytsearch3:<name>"`), which gave the
  handle of every candidate before the first run. Public broadcasters (TV Cultura, TV Brasil, Rede
  Minas, RTP, TPA), the big video podcasts, regional channels for the Northeast, Minas Gerais and
  the South, and the main Portuguese broadcasters and newspapers were searched for by name.
- **Hand checks:** six `yt-dlp -J` probes of older videos (the 8th and 20th in each listing) of
  the three Brazilian channels flagged `no-source-captions`: Mais que 8 Minutos (`@RafinhaBastos`),
  BBC News Brasil and Barbixas. None of the six had any creator-authored or automatic captions
  (Barbixas carries only `live_chat`), so all three were dropped.

## Results

| Measure | Count |
|---|---|
| Candidates checked (final `check.json`) | 64 |
| `unreachable` | 0 (1 in run 1, resolved in run 2) |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 0 |
| `wrong-language` | 1 |
| `no-source-captions` | 4 |
| `titles-other-language` | 22 |
| Clean (no flag) | 38 |
| Kept in the catalogue | 29 |
| Enabled | 0 |

Kept per section:

- Brazil, podcasts, conversation and street interviews: 6
- Brazil, TV interviews, talk shows and comedy: 4
- Brazil, public broadcasting and journalism: 2
- Brazil, science, cooking and travel: 4
- Brazil, regional voices: 4
- Portugal: 7
- Angola and Mozambique: 2

Every probed video of a kept channel declared Portuguese audio and carried original-language
automatic captions (`pt-orig`); Ciência Todo Dia also has creator-authored captions, and Porta dos
Fundos had one members-only probe that could not be read. Most kept channels have automatic
captions only. The 22 `titles-other-language` flags come from YouTube's machine-translated English
titles; the probed audio was Portuguese in every case except one Antena 3 probe (see Rejected).

## Rejected candidates

| Channel | Reason |
|---|---|
| Mais que 8 Minutos (`@RafinhaBastos`) | `no-source-captions`: no captions of any kind on the two probes or on two older hand-probed episodes. |
| BBC News Brasil | `no-source-captions`, confirmed on two older videos by hand. |
| Barbixas | `no-source-captions`, confirmed on two older videos by hand. A pity: its improvised comedy would be useful. |
| Wuant | `wrong-language`, `no-source-captions`: the probed videos are in English. |
| Venus Podcast | `titles-other-language`; the newest probed upload is from October 2025 and the show has ended. Overlaps the other podcasts. |
| Os Sócios Podcast, PodDelas, Jovem Nerd (NerdCast), Ticaracaticast, Pânico Jovem Pan | Clean or `titles-other-language`; good conversation sources left out for room, since four Brazilian podcasts and a regional podcast already cover the format. Ticaracaticast and Pânico are the first to add. |
| Põe na Roda | Clean, with creator-authored captions, but the newest probed upload is from January 2026. |
| TV Cultura, Jornalismo TV Cultura | Clean and `titles-other-language`; left out because Roda Viva covers TV Cultura's interviews and TV Brasil covers public broadcasting. Jornalismo TV Cultura is a quarter Shorts. |
| Canal GNT, Café Filosófico CPFL | Clean; talk shows and filmed lectures, left out for room. Café Filosófico is the first addition to make for lecture speech. |
| Folha de S.Paulo, Agência Pública, Canal Futura | Clean; a second and third news source after UOL, left out for room. |
| Atila Iamarino, Canal Nostalgia, Nerdologia | Clean or `titles-other-language`; narration-heavy science and history explainers that overlap Ciência Todo Dia and Manual do Mundo. |
| Mundo Sem Fim, Rodrigo Ruas | `titles-other-language`; travel vlogs that overlap Estevam Pelo Mundo, with less interaction with locals. |
| Embrulha Pra Viagem, TV Quase (Choque de Cultura), Afonso Padilha | Clean; scripted comedy and stand-up that overlap Porta dos Fundos, Multishow and Whindersson Nunes. TV Quase's newest probed upload is from April 2026. |
| Esse Menino (Rafa Chalub) | `titles-other-language`; only 21 listed videos, now mainly one interview series. |
| TV Jornal SBT (Recife) | `titles-other-language`; recent uploads are national political news rather than local Recife speech, and only 27 long videos are listed. |
| Voz das Comunidades | Clean; community journalism from Rio's Complexo do Alemão, but its recent uploads mix short news posts with music clips. A candidate for Rio street-level speech after review. |
| RTP | `titles-other-language`, Shorts share 0.55: mostly trailers, promos and music. RTP Notícias was kept instead. |
| RTP Antena 3 | `titles-other-language`; one of the two probes was declared English, and many uploads are music sessions. |
| Expresso | Clean; a second Portuguese newspaper after Público, left out for room. |
| RESET (delta Q) | Clean; conversations about failure with Portuguese guests, but only 32 listed videos. |
| Rádio Comercial | Clean, but one probe was declared English, and uploads are mostly short radio sketches and music. |
| Gilmário Vemba | Clean; the Angolan comedian's stand-up, but recorded largely for Portuguese audiences, and the newest probed upload is from March 2026. |

## Kept with a flag

| Channel | Flag | Why kept |
|---|---|---|
| Flow Podcast | `titles-other-language` | Machine-translated titles; Portuguese audio. The largest archive of multi-hour Brazilian interviews. |
| Inteligência Ltda | `titles-other-language` | Machine-translated titles; Portuguese audio. Long interviews, though recent uploads also include short devotional videos (noted in the description). |
| Marcos Nicolino | `titles-other-language` | Machine-translated titles; Portuguese audio. The only Brazilian street-interview channel apart from the learner one. |
| Easy Portuguese | `titles-other-language` | English titles by design; Portuguese audio. The one learner channel allowed, with a warning that recent uploads include lessons. |
| Roda Viva | `titles-other-language` | Machine-translated titles; Portuguese audio. TV Cultura's flagship interview programme. |
| The Noite com Danilo Gentili | `titles-other-language` | Machine-translated titles; Portuguese audio. The main late-night talk show. |
| Estevam Pelo Mundo | `titles-other-language` | Machine-translated titles; Portuguese audio. Travel with real conversations, including in Angola and Mozambique. |
| Guri de Uruguaiana | `titles-other-language` | Machine-translated titles; Portuguese audio. The only Southern Brazil (gaúcho) source. |
| TPA – Televisão Pública de Angola | `titles-other-language` | Machine-translated titles; Portuguese audio. Angola's public broadcaster. |
| STV Notícias | `titles-other-language` | Machine-translated titles; Portuguese audio. The Mozambican source. |

Maluco Beleza carries no flag (it lists more than 50 videos), but its newest probed upload is from
February 2024. It was kept for its large archive of long Portuguese interviews, and the description
says so.

## Variety labels used

`Brazil`, `São Paulo`, `Rio de Janeiro`, `Northeast Brazil`, `Minas Gerais`, `Southern Brazil`,
`Portugal`, `Angola`, `Mozambique`. The pt-BR starter maps to `Brazil`, which is the first label on
every Brazilian channel and whose sections come first in the file. A regional label follows
`Brazil` only where the channel has a strong regional identity: Podpah, Flow Podcast and
Inteligência Ltda (`São Paulo`); Charla Podcast and Porta dos Fundos (`Rio de Janeiro`); Podcast
Nordestino and Whindersson Nunes (`Northeast Brazil`); Rede Minas (`Minas Gerais`); Guri de
Uruguaiana (`Southern Brazil`). No channel is labelled `international`.

## Enabled set

None. Portuguese is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The title-language share is a function-word heuristic. Where YouTube shows machine-translated
  English titles, the share understates Portuguese titles.
- The results are from a single point in time (22 December 2026). Activity, captions and dubbing
  change.
- No listening. Regional labels come from what is known about the channels and their guests, not
  from hearing the audio, and the share of regional speech in each channel was not measured.
- Most channels have automatic captions only, whose accuracy on fast, overlapping podcast speech
  and on strong regional accents was not measured.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/pt/candidates.txt \
  --language pt --output data/channel-checks/pt
```

The checker resumes from `data/channel-checks/pt/records.jsonl`; add `--refresh` to recheck every
candidate from scratch.
