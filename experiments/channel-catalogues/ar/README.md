# Arabic channel catalogue (Plan 20)

## Purpose

This is the evidence for `config/channels/ar.json`, the Arabic catalogue generated for
[Plan 20](../../../plans/20-starter-language-catalogues.md) by following the
[brief](../BRIEF.md). The catalogue lists YouTube channels where native speakers of Arabic talk:
news and documentary, long-form interviews and podcasts, satire and sketches, street interviews,
vlogs and travel, and storytelling. The aim is a corpus that returns real examples of a word or
phrase in use, so channels that teach Arabic grammar or vocabulary are left out. Acervo's starter is
`ar` with no region and teaches Modern Standard Arabic (MSA) vocabulary, so MSA sources come first,
followed by one section per dialect group (Egypt, Levant, Gulf, Iraq, Maghreb). That way the owner
can include or leave out each dialect as a block. Every channel description says whether the speech
is MSA, dialect or mixed. All channels are disabled, and the owner has not reviewed the file yet.

## Method

- **Date:** 22 December 2026.
- **yt-dlp:** 2026.8.19 (recorded in `check.json`).
- **Command:** see Reproduce. The checker read one flat listing of up to 60 recent uploads per
  channel and sampled 30 titles for the title-language heuristic (the share of Arabic-script
  letters). It counted videos under 90 s as Shorts and probed two recent videos longer than 180 s
  with `yt-dlp -J`, without downloading media or caption text. Thresholds: `inactive` means the
  newest probed upload is more than 730 days old and the channel lists fewer than 50 videos;
  `shorts-or-music` means a Shorts share of 0.6 or more; the title-language threshold is 0.4.
- **Run chronology:** one run of 72 candidates. Every handle had been resolved beforehand with
  `yt-dlp "ytsearch5:<name>"`, so none was `unreachable` and no second run was needed.
- **Checker change during the run:** after this run, the checker was changed to request
  Arabic-localised listings (`--extractor-args=youtube:lang=<lang>`). Before that change, YouTube
  returned English titles (machine-translated or creator-provided) for many channels, which explains
  the `titles-other-language` flags here. The brief asks to re-check only channels dropped for
  `wrong-language` whose `audio_languages` is empty. The one `wrong-language` record (2M) had
  audio declared as `fr-FR`, so nothing needed re-checking, and this run's records were kept
  unchanged.
- **Candidates:** from knowledge of Arab media, checked against web searches: roundups of
  Arabic-language YouTube channels and podcasts, press coverage of the Saudi podcast boom
  (Thmanyah), rankings of Moroccan YouTubers, and Arabic-language lists of science and documentary
  channels. YouTube searches in Arabic filled the gaps by dialect and style ("بودكاست عراقي",
  "مقابلات الشارع السعودية", "كوميديا فلسطينية" and so on). Arabic-teaching channels were not
  considered, except Easy Arabic.
- **Hand checks:** for every reachable channel I read the sampled titles, probed titles,
  durations, declared languages and caption tracks in the records. I used them to place each
  channel in a dialect group and to spot non-Arabic content (a French-declared documentary on Al
  Jazeera Documentary, an English episode on Bidon Waraq, trailers on Telfaz11).

## Results

| Measure | Count |
|---|---|
| Candidates checked | 72 |
| `unreachable` | 0 |
| `empty` | 0 |
| `inactive` | 0 |
| `shorts-or-music` | 0 |
| `wrong-language` | 1 |
| `no-source-captions` | 4 |
| `titles-other-language` | 21 |
| Clean (no flag) | 48 |
| Kept in the catalogue | 30 |
| Enabled | 0 |

The brief caps a catalogue at 30 channels, and Arabic had more good candidates than that: 68
channels had Arabic audio with Arabic source captions. The 30 were chosen to spread the catalogue
across dialect groups and speech styles, not by rank. Several good channels were therefore left out
"for room". They are listed below and are the first additions to make if a dialect section is
enabled.

Captions: every probed Arabic video had YouTube's original-language automatic captions (`ar-orig`).
Creator-authored Arabic captions (`M`) were found on only three channels: Joe HaTTab and Ahmad
Biqawi (both kept) and one probe of DZjoker (dropped as inactive). On dialect speech, automatic
captions will be noticeably less accurate than on MSA. Nothing in this check measured that.

Kept per section:

- MSA, news, documentary and reportage: 4
- MSA, podcasts, interviews and education: 3
- Egypt: 6
- Levant (Lebanon, Syria, Jordan, Palestine): 5
- Gulf (Saudi Arabia, Kuwait, UAE): 5
- Iraq: 2
- Maghreb (Morocco, Algeria, Tunisia): 4
- Learner-oriented street interviews: 1 (Easy Arabic)

## Rejected candidates

| Channel | Reason |
|---|---|
| BBC News عربي (`@bbcnewsarabic`) | `no-source-captions`: no declared language and no captions on either probe. |
| Albernameg (Bassem Youssef) | `no-source-captions`; recent uploads are Bassem Youssef's English-language clips, newest probed November 2025. |
| الحكاية (Amr Adib, `@Elhekayashow`) | `no-source-captions` on both probes; machine-translated titles. |
| 2MTV | `wrong-language`, `no-source-captions`: the probed news bulletin is declared French, and the listing is mostly Starlight singing contest performances. |
| Chi.N.N | Clean, but the newest probed upload is from 2016. A Lebanese satire archive. |
| N2O Comedy | Clean, but the newest probed upload is from 2017. |
| DZjoker (Chemsou) | Clean, with creator captions on one probe, but the newest probed upload is from 2023. A good addition for Algerian sketches if it is active again. |
| Sarde After Dinner | `titles-other-language`; the newest probed long upload is from May 2024, and one probe had no captions. The best Lebanese conversation podcast in the candidates, but apparently inactive. |
| Syria Podcast (`@syriapodcast`) | Clean, but the newest probed upload is from September 2025; overlaps Dafeen. |
| Telfaz11 | Clean, but the recent listing is mostly trailers and promos, one probe was declared English, and the newest probed long upload is from September 2025. |
| Alaa Abu Diab | Clean, but only six listed videos. |
| Bidon Waraq | Clean, but one probe is an English-language episode. |
| العلم بالملعقة (`@science_by_the_spoon`) | `titles-other-language`; hour-long "compilation" science videos with clickbait titles. The narration may be synthetic, and that could not be checked without listening. |
| Abajora Podcast, Akhdar | Clean or `titles-other-language`; single-host self-help talks and book summaries, left out for room. |
| Mohamed Ghanayem | Clean; single-presenter explainers. His dialect was not confirmed, so the channel was left out. |
| Asharq News, Al Araby News, France 24 Arabic, Sky News Arabia, TRT Arabi | Clean or `titles-other-language`; MSA news that overlaps Al Jazeera Arabic and DW Arabic. Sky News Arabia is the first addition to make for more MSA studio talk. |
| Asharq Documentary | Clean; MSA documentaries that overlap Al Jazeera Documentary, possibly with acquired, dubbed films. |
| Al Araby Tube | `titles-other-language`; Al Araby's programmes and podcasts in mixed MSA and dialects, left out for room. |
| البروفيسور (`@TheProfShow`) | Clean; a political talk podcast whose host's dialect was not confirmed. Left out for room. |
| CBC Egypt | `titles-other-language`; mostly football talk-show clips. |
| Syria TV | `titles-other-language`; mostly MSA news reports, which the MSA section covers. |
| Shift (وطن ع وتر) | Clean; Palestinian TV satire, but the uploads are hour-long compilations. A good addition for Palestinian dialect. |
| Sowt | Clean; Jordan-based narrative and interview podcasts in several dialects, left out for room. A strong addition to the Levant. |
| Bila Ism podcast (Ismaael Alselawy) | Clean; a Jordanian life-story podcast, left out for room. |
| Ibn Hattuta Travels | Clean; a Jordanian travel vlogger who overlaps Joe HaTTab. |
| Line Up comedy, Bader's Show, Bagdons, Rotana Khalijiah | Clean; Saudi improv comedy, a streamer, street interviews (39 videos, newest January 2026) and a TV channel of talk-show and drama clips. Left out for room. |
| Alsumaria, UTV programmes | `titles-other-language` (Alsumaria, one probe without captions) or clean; Iraqi TV, including the street show ناس وناس. Alsumaria is the first addition to make for Iraq. |
| Chouf TV | `titles-other-language`; Moroccan street reports that overlap Hespress. |
| Anes Tina | Clean; four-minute Algerian sketches, left out for room. |
| Ennahar TV | `titles-other-language`; Algerian news, mostly MSA, overlapping Echorouk TV. |
| Elhiwar Ettounsi, Attessia TV, Mistkouzi | `titles-other-language` or clean; Tunisian TV entertainment, talk shows and series, and a Tunisian podcast. Left out for room; Mistkouzi is the first addition to make for Tunisian conversation. |

## Kept with a flag

Every flag on a kept channel is `titles-other-language`, and each of these channels says so in its
description. In all cases both probed videos are Arabic with `ar-orig` automatic captions, plus
creator-authored captions on Joe HaTTab.

| Channel | Flag | Why kept |
|---|---|---|
| AJ+ عربي | `titles-other-language` | Machine-translated titles. MSA-narrated short documentaries with dialect interviews. |
| MTV Lebanon | `titles-other-language` | Machine-translated titles. The only Lebanese source left after Sarde and Chi.N.N were dropped. |
| Dafeen | `titles-other-language` | Machine-translated titles. Long Syrian testimony interviews. |
| Joe HaTTab | `titles-other-language` | English titles. Jordanian travel narration with creator-authored captions. |
| Albasheer Show | `titles-other-language` | Machine-translated titles. The main Iraqi source. |
| Zyad Comedy | `titles-other-language` | Machine-translated titles. Moroccan everyday Darija in sketches. |
| Easy Arabic | `titles-other-language` | English titles by design; the learner channel, kept disabled. |

## Variety labels used

`Modern Standard Arabic`; `Egypt`; `Levant` with `Lebanon`, `Syria`, `Jordan`, `Palestine`; `Gulf`
with `Saudi Arabia`, `Kuwait`, `UAE`; `Iraq`; `Maghreb` with `Morocco`, `Algeria`, `Tunisia`; and
`international` for channels whose guests come from many countries. The `ar` starter teaches MSA,
so it maps to `Modern Standard Arabic`, and the MSA sections come first in the file. A channel
mixing MSA narration or presenters with dialect interviews carries both labels: AJ+ كبريت, Dubai
TV, Albasheer Show, Hespress and Echorouk TV carry MSA next to their dialect, and Al Jazeera
Documentary, AJ+ عربي, Asharq Podcasts and Atheer carry MSA with `international`.

## Enabled set

None. Arabic is not an enabled language in Plan 20, so I did not run a smoke download.

## Limitations

- Two probed videos per channel and one listing of up to 60 uploads per channel. A channel's
  older archive may differ in captions, language or format.
- The dialect and MSA labels come from channel knowledge, titles and programme names, not from
  listening or measurement. In particular, how much MSA versus dialect each mixed channel carries
  is an estimate.
- The title-language share counts Arabic-script letters. When YouTube returned machine-translated
  English titles, the share understates Arabic titles (the checker has since been fixed for this).
- No measure of automatic-caption quality, which is expected to be much lower on dialect,
  especially on Maghrebi dialects and their French code-switching, than on MSA.
- The results are from a single point in time (22 December 2026). Activity, captions and dubbing
  change.

## Reproduce

```bash
uv run python scripts/check_channels.py data/channel-checks/ar/candidates.txt \
  --language ar --output data/channel-checks/ar
```

The checker resumes from `data/channel-checks/ar/records.jsonl`; add `--refresh` to recheck every
candidate from scratch. The current checker requests Arabic-localised listings, so a fresh run will
report fewer `titles-other-language` flags than this one.
