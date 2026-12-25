# Which captions can we trust?

**Status:** complete, 25 December 2026.

**Decision: use YouTube's automatic captions in 18 languages, and recognize the speech ourselves only for Chinese.** The
question, for each language, was whether to use those captions (path 1) or to download the audio and recognize it (path 2). The limits and
sample sizes were fixed in [`config-v1.json`](config-v1.json) before any result was seen.

| Step | Question | Answer |
| --- | --- | --- |
| 1 | Which captions exist? | Automatic ones on 83–99% of videos in 18 languages, on almost none in Chinese. |
| 2 | Do they agree with Whisper? | Mostly. Creator captions agree slightly better than automatic ones, which was not expected. |
| 3 | Does the owner hear the marked word when it lights up? | In 118 of 118 automatic clips. |

**Excluded channel.** On 25 December 2026 the owner blocked one Russian channel because of its content, and its data was deleted. The
counts of step 1 were made again without it. In steps 2 and 3 it had one stretch of the main comparison and two listening clips, both answered "yes, said at the right time".
Leaving them out changes no conclusion.

## Decision

The limits, set in advance, and what was measured on automatic captions:

| Rule | Result |
| --- | --- |
| Path 1 if the marked word is said at the right time in at least 95% of clips | **100%**: 118 of 118, 95% interval 97–100% |
| Not if the owner prefers Whisper's text in at least 10 points more clips | Whisper is **15 points behind**: 22 clips against 40 |
| Path 2 where step 1 finds too few automatic captions | Chinese only |

- Spanish, English and Russian were judged by ear. The other 15 languages follow them, as planned, on the evidence of steps 1 and 2.
- **Arabic and Hindi are provisional.** They agree with Whisper much less than the rest. The texts suggest that Whisper is the weaker side, but nobody who
  speaks them has listened.
- **Automatic captions win on word times, not on better text.** All 248 automatic tracks that were downloaded have a time for each word (13 of them lack it
  in more than a tenth of their lines). None of the 74 creator tracks has one.
- **For Chinese, creator captions are usable now** where they exist, on 29% of videos. The rest needs our own recognition.

## Step 1: which captions exist

### Result

- **18 of 19 languages have enough automatic captions for path 1**, by a wide margin. 83–99% of their videos have them.
- **Chinese does not, and needs path 2** (or creator captions, if step 2 shows that they match the speech). Only 2 of 47
  videos had automatic captions of the Chinese speech.
- **Ignoring creator captions costs little outside Chinese.** 228 of the 295 videos with creator captions (77%) also have
  automatic ones.
- **Automatic captions from before 2026 usually have no punctuation**: 48 of 61 tracks, against 2 of 93 from 2026.

This says only that the captions exist. Whether they match the speech is for steps 2 and 3.

### Counts by language

Every channel weighs the same. The denominator is videos not known to be in another language. "Recent" is up to one year
old. "Enough" means an estimated 250 videos with automatic captions, with no channel giving more than 50 of them.

| Language | Channels | Videos | Automatic | of which also creator | Creator only | None | Automatic, recent | Automatic, old | Creator videos that also have automatic | Enough for path 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| pt | 29 | 142 | **99%** | 2% | 0% | 1% | 99% | 100% | 3 of 3 | yes |
| ru | 29 | 132 | **98%** | 4% | 0% | 2% | 100% | 96% | 5 of 5 | yes |
| hi | 30 | 143 | **97%** | 8% | 0% | 3% | 100% | 92% | 12 of 12 | yes |
| fr | 29 | 141 | **96%** | 10% | 1% | 2% | 99% | 94% | 15 of 17 | yes |
| ja | 30 | 149 | **96%** | 3% | 1% | 3% | 97% | 94% | 4 of 6 | yes |
| pl | 30 | 144 | **95%** | 12% | 3% | 2% | 100% | 91% | 17 of 21 | yes |
| nl | 29 | 139 | **95%** | 16% | 4% | 1% | 93% | 97% | 21 of 26 | yes |
| id | 30 | 137 | **95%** | 0% | 2% | 4% | 100% | 90% | 0 of 2 | yes |
| vi | 30 | 149 | **95%** | 7% | 1% | 5% | 100% | 84% | 10 of 11 | yes |
| it | 30 | 148 | **95%** | 8% | 3% | 2% | 97% | 93% | 11 of 16 | yes |
| ko | 30 | 147 | **94%** | 5% | 3% | 3% | 98% | 90% | 8 of 12 | yes |
| th | 30 | 147 | **94%** | 7% | 1% | 4% | 100% | 86% | 10 of 12 | yes |
| ar | 30 | 148 | **93%** | 5% | 2% | 6% | 100% | 83% | 8 of 10 | yes |
| es | 24 | 115 | **90%** | 12% | 7% | 2% | 93% | 80% | 13 of 21 | yes |
| de | 30 | 149 | **89%** | 27% | 7% | 3% | 90% | 88% | 40 of 51 | yes |
| tr | 30 | 149 | **87%** | 7% | 1% | 11% | 96% | 79% | 10 of 12 | yes |
| en | 30 | 148 | **87%** | 23% | 9% | 4% | 88% | 87% | 34 of 48 | yes |
| el | 29 | 140 | **83%** | 5% | 2% | 15% | 96% | 67% | 7 of 10 | yes |
| zh | 12 | 47 | **4%** | 0% | 29% | 67% | 10% | 0% | 0 of 14 | **no** |

All 2,720 sampled videos of the catalogue channels: 2,171 automatic only, 228 both, 81 creator only, 134 none, 61 in another
language, 45 unreadable (34 for channel members only, 7 age-restricted, 4 other). None stayed unclear.

**Channels that would be lost** without creator captions, because no sampled video had automatic ones:
`de/pierre-m-krause`, `de/y-kollektiv`, `en/late-night-with-seth-meyers`, `en/saturday-night-live`, `en/sbs-insight`, `es/bbc-news-mundo`, `it/bsmt`, `ja/jst-science-channel`, `zh/dashu-mandarin`, `zh/paperclip`, `zh/taiwan-bar`, `zh/yit`, `zh/zhiki77`. With about five videos per channel this is an indication, not proof.

### Why Chinese has none

YouTube does not offer automatic captions for Mandarin. [Its help page](https://support.google.com/youtube/answer/6373554?hl=en)
listed about 65 languages on 24 December 2026, with Cantonese but without Mandarin. More or newer channels will not change this.

- For 39 videos YouTube reports no language and has no recognized captions.
- None of the 6 videos declared Chinese (with the original audio marked) has captions of the Chinese speech.
- The 2 successes are declared *English* and their text is good Chinese. Perhaps the declared language switches the feature
  on, but two videos from one channel do not prove it.

### Punctuation of automatic captions

A track counts as unpunctuated below 1 sentence mark per 100 words. About eight tracks per language, at most one per
channel. Thai (8 of 8 unpunctuated; Thai does not normally use full stops) and Chinese are left out here.

| Uploaded | Tracks | Without punctuation |
| --- | ---: | ---: |
| 2011–2022 | 20 | 18 |
| 2023 | 9 | 8 |
| 2024 | 17 | 14 |
| 2025 | 15 | 8 |
| 2026 | 93 | 2 |

The change falls during 2025. The sample is mostly recent, so the early years are thin. It agrees with the local Spanish
index, where all 32 unpunctuated videos are from 2024 or 2025. Reaching 250 videos per language with punctuated captions
therefore means preferring recent videos, or cutting passages without punctuation
([Plan 25](../../plans/25-passage-extraction-comparison.md)).

### Channels rejected earlier for having no captions

63 channels (ar 4, el 2, en 2, fr 7, hi 4, id 4, it 5, ja 3, ko 2, nl 6, pl 1, pt 4, ru 4, th 5, vi 5) and 312 videos: 167 without captions, 59 with automatic ones, 5 creator only, 76 in another
language, 5 unreadable. Path 2 would mainly gain those 167. Some channels were rejected on two videos and do have captions
on others.

### Examples

| Video | YouTube's label | Group | Why |
| --- | --- | --- | --- |
| `O6HbQiMC0To` (Yit) | `zh-Hans`, `zh-Hant` automatic | creator only | The only recognized track is `en-orig`, from an English dub. The Chinese automatic tracks are its translations. |
| `QA6-Zq5TqxI` (ShuoshuoChinese) | declared English, `en-orig` | automatic | The text is Chinese: "就是一周休息两天，有的时候是单休". |
| `Tah66ynZq-E` (ShuoshuoChinese) | declared English, `en-orig` | other language | The text really is English: "this is the teacher that you want". |
| `iCtEg7P3gjk` (Peggy Teaches Chinese) | English creator captions | none | Nothing in Chinese. |

### Method

- **Sample:** 548 catalogue channels and the 63 rejected ones. Up to 500 uploads were listed for each, Shorts and videos under
  3 minutes left out. Taken: the two videos already read by the channel research (or the newest two), then three at even
  steps to the oldest listed one.
- **Reuse:** 922 of the 3,032 videos come from the saved channel checks, only where these were conclusive.
- **Origin:** a track counts as automatic only if YouTube recognized it. Translations carry `tlang` in their URL.
- **Audio:** the audio track that YouTube marks as original decides. Captions of a dub never count.
- **Text:** the language of 268 tracks was detected with `lingua`, from 3,000 characters in the middle: every unclear video, the
  Chinese ones, and the punctuation sample.
- **Check against YouTube:** 12 videos, of which 6 Chinese, were compared with the track list in YouTube's own watch page. All 12
  agreed.

### Limitations

- About five videos per channel: good for a language, rough for one channel.
- On channels with more than 500 uploads the oldest videos were not reached.
- 191 videos in the "none" and "creator only" groups have no language reported by YouTube. Their speech is assumed to be the
  catalogue's language.
- Four catalogue channels could not be listed: `fr/radio-canada-info`, `zh/lazy-chinese`, `zh/xiaolin-shuo-finance`, `zh/zaobao`. The Chinese ones answer 404, so their
  addresses have probably changed.

### Reproduce

```bash
uv run python experiments/caption-sources/run_step1.py videos   # took 77 minutes for 2,728 requests; resumes after a stop
uv run python experiments/caption-sources/run_step1.py text     # about 7 minutes
uv run python experiments/caption-sources/run_step1.py report   # no network
```

[`results-step1.json`](results-step1.json) holds the counts and the facts for each video. The journals and caption files are in
`data/experiments/caption-sources/step1/` and are not committed. yt-dlp 2026.8.19.

## Steps 2 and 3: method

Written before any label or summary was seen. New settings were added to `config-v1.json` for these steps; no earlier
value was changed.

### Videos

| Use | Videos | Captions compared |
| --- | --- | --- |
| Main comparison | 40 with both kinds: es, en, ru, de, fr, nl, pl in turn, at most three per channel | Both, on the same 60 seconds |
| Other languages | 10 in each of 16 languages, every channel before a second video | Automatic; creator for Chinese |
| Listening, automatic | 25 each in es, en, ru, every channel before a second video | Automatic |
| Listening, creator | 13 in es and 24 in en, all from videos with both kinds | Creator |

283 different videos, drawn from step 1 with the seed. A video that fails is recorded and not replaced. All 283 were read successfully on 24 December
2026; 18 needed a second attempt after a refused audio download. The audio is YouTube's smallest original-language track, about 48 kbit/s.

### Listening clips

1. A small index per caption kind is built by the product's own indexer.
2. Lookup words are drawn at random from the words in it: known to the lemmatizer's dictionary, three letters or more, no
   function words. Every word has the same chance, however often it is said, so most are not very common.
3. The first passage that search returns for the word is the clip. It is skipped when its video already has two clips or
   when it overlaps another clip.
4. Result: 40 automatic clips each in es (22 videos, 20 channels), en (21, 21) and ru (22, 22); 15 creator clips each in es
   (10, 5) and en (11, 6). Ten of the 150 are heard twice, late in the order.

All clips and stretches were fixed before Whisper ran. SHA-256 of the frozen files, checked again before the blocked channel was taken out of them: `sample.json`
`db0658142ff0c57293a63beecd215c56aae694663989373aa3f65ad139287d22`, `clips.json` `edf3b1d4a84ad167e97985ef15cdce1c60767c2ef9b9c57b3359640c47e2f476`.

### Recognition

Whisper `large-v3` in 8-bit form, on the laptop's GPU with `mlx-whisper` 0.4.3. The CPU version (`faster-whisper`) had not finished one
60-second stretch after 137 seconds on the busy laptop, against 28 on the GPU. This backend has no beam search. Whisper sees 60 seconds of audio, never the captions, and detects the language itself. Another language than
expected is a failure. For a listening clip the speech is then recognized again in the expected language, so that question 4 has a text.

### Comparison

- **Text.** The words are aligned over the whole 60 seconds and errors are counted only in the middle 40. A caption shown too early is then
  a timing failure and not also a text error at the edge. Word error rate; character error rate for Chinese, Japanese and Thai. Case and punctuation do not count.
- **Timing.** Every caption word in the middle 40 seconds is *on time* (spoken within 0.5 s of its own time, or of its line for creator captions), at
  *another time* (up to 10 s away, matched to a spoken word that no other caption word uses), or *not said*. A word counts as spoken from Whisper's start to its end.

**Three rules were changed while recognition ran**, after reading single stretches and before any total was computed. (1) Whisper repeated one word through a whole stretch, because
decoding had been fixed to a single pass; its standard retry at higher temperatures is now on. (2) Whisper often starts a word in the pause before it, so
a caption is compared with the whole spoken word and not only with its start. The second change favours automatic captions slightly: a caption may now be late by the length of the word plus 0.5 s.
(3) Whisper detects loops by how well the bytes of its text compress, and normal Thai or Hindi text compresses as well as a loop. It then rejected good text and ended with its most random
attempt. Such a stretch is recognized once more in a single plain pass, which is kept unless one to six words repeat for more than ten words. If it is not kept, or the text loops anyway, the stretch is a recognition failure and is not scored. Listening clips
keep the text that the task shows.

### The listening task

`goldset_task.py` builds it. The page plays the range the product would play and lights up the words as the product does. A button plays 5 seconds
more on each side, to tell "another time" from "not said". Whisper's text is loaded only after the first three answers are saved, and
those answers are kept as they were at that moment (`first`). When both texts have the same words, "equally close" is filled in and marked as automatic. The SHA-256 of `key.json`, which maps the
items back to clips, is `684bcb9d56f0a81b074f5d689b2d87ef28c25244fc458a4a9eb9d52230249c2f`. In 2 of the 160 items the second text is empty, because Whisper skipped the passage.

### What was completed

347 stretches were recognized and 336 scored, which gives 375 comparisons, because the 39 main stretches have two kinds of captions. The 11 failures are recorded and were not replaced:

- **Heard as another language (4):** en as Maori (a listening clip), id as Japanese, ja as Korean, nl as French.
- **No reliable text from Whisper (7):** ru 2 (listening clips), hi 2, ja 2, it 1.

All 39 main stretches were scored. Japanese has 7 of its 10 left and Hindi 8, so their numbers are the least certain.

### Limitations known in advance

- **Not fully blind.** Automatic captions light up word by word and a creator line does not, so the kind can be guessed. The limits for path 1 use automatic clips only.
- **Whisper is not the truth**, and it is weaker in some languages. A low agreement in Thai or Greek may be Whisper's failure. Its word times also have an error of their own.
- Numbers written as digits by one side and as words by the other count as different.
- For languages compared by character, a common character is easily found nearby, so "another time" is overstated and "not said" understated.

## Step 2: results

"Word error" is the share of Whisper's words that the captions have differently (characters for Chinese, Japanese and Thai). Whisper is not the truth, so
this measures agreement and not correctness.

### The same speech with both kinds of captions

| 39 stretches, 7 languages | Automatic | Creator |
| --- | ---: | ---: |
| Word error | 22.6% | **16.9%** |
| Closer to Whisper, in stretches (6 equal) | 10 | **23** |
| Caption words on time | 84.0% | 84.4% |
| Said at another time nearby | 1.8% | 3.6% |
| Not said | 14.2% | 12.0% |

**The hypothesis was that automatic captions agree with the speech more. It is not confirmed.** Creator captions agree a little better in the text. The share on
time is the same, although a creator line only has to be right as a whole and an automatic word by itself. Creator lines usually appear slightly *after* the speech
starts (median 0.12 s), not well before it as expected.

Whisper also tidies up speech: it drops repetitions, as creators do. That favours creator captions here. In step 3 the owner, who heard the audio, preferred
the automatic text to Whisper's.

Polish has the largest gap between the two kinds. Its three worst stretches were read:

- `3dQPhJdSHSs` and `HwG1z457yao`: scripted scenes, where YouTube really misheard ("nazywam się wam się" for "bałam się, bałam się") and the creator had the exact words.
- `S5mZ7EWwd_s`: a failure of Whisper, which skipped most of the stretch, so 110 correct caption words count as errors. The creator text there is an edited version:
  "latem 2023 roku" for the spoken "w wakacje w 2023". Without this stretch the errors are 19.9% and 16.3%.

### Other languages

| Language | Stretches | Word error | without spelling | Language | Stretches | Word error | without spelling |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| zh (creator) | 10 | 13% | 11% | nl | 9 | 24% | 24% |
| vi | 10 | 14% | 12% | pt | 10 | 25% | 25% |
| pl | 10 | 15% | 15% | th | 10 | 27% | 27% |
| ja | 7 | 16% | 16% | id | 9 | 27% | 27% |
| de | 10 | 18% | 18% | el | 10 | 28% | 27% |
| tr | 10 | 21% | 20% | fr | 10 | 28% | 28% |
| it | 9 | 23% | 23% | ko | 10 | 30% | 30% |
| | | | | **ar** | 10 | **43%** | **33%** |
| | | | | **hi** | 8 | **57%** | **56%** |

For comparison, the stretches around the listening clips: en 8%, es 15%, ru 19%. "Without spelling" leaves out differences that search already treats as one word.
It was added after the results were read.

**Arabic and Hindi, six stretches read in each:**

- *Arabic:* a quarter of the difference is spelling, `الى` for `إلى`. In dialect, Whisper also moves towards the standard language: `هذا النوع` where YouTube has the Lebanese `هيدا النوع`.
- *Hindi:* Whisper misspells common words (`राजनीती`, `सिच्छा`, where YouTube has the correct `राजनीति`, `शिक्षा`), writes English words in Latin letters, and once returned almost nothing.
- YouTube makes errors too: `लेकर के लाइसेंस` for Whisper's "liquor के license".

## Step 3: results

One listener, the owner, answered all 160 items on 25 December 2026; none was "cannot judge". 148 clips are scored: 118 automatic (64 videos, 62 channels) and
30 creator (21 videos, 11 channels). Ten more items were repeats. Answers count as given before Whisper's text appeared; 11 were changed afterwards.

### Automatic captions

| | es | en | ru | Together |
| --- | ---: | ---: | ---: | ---: |
| Clips | 40 | 40 | 38 | 118 |
| **Marked word said when it lights up** | **40** | **40** | **38** | **118 (100%)** |
| Text matches: yes / small differences / no | 39 / 1 / 0 | 36 / 4 / 0 | 24 / 11 / 3 | 99 / 16 / 3 |
| Easy to understand: yes / with effort / no | 28 / 11 / 1 | 37 / 3 / 0 | 32 / 5 / 1 | 97 / 19 / 2 |
| Closer text: captions / Whisper / same / neither | 18 / 4 / 18 / 0 | 11 / 4 / 24 / 1 | 11 / 14 / 9 / 4 | 40 / 22 / 51 / 5 |

"Same" was filled in by the page for 40 clips, where both texts have the same words. **Russian is the weakest:** 14 of the 19 clips with text errors, and the only language
where Whisper leads, by 8 points, still under the limit of 10.

### Creator captions

- **The answer "at another time" cannot be used for them** (16 of 30 clips). The owner used it for lines that do not light up word by word, which is every creator line. In 15 of
  the 16, Whisper heard the marked word inside the clip; the last one is a word from a sound label. So "10 of 30 said at the right time" is no measurement of timing; step 2 has one.
- **4 of 30 were really wrong**, all in English: a sound label, a description of the scene, and two lines from another moment.
- In the other 26 the owner found the text right.

### Is disagreement with Whisper a ranking signal?

The planned test: among the quarter of automatic clips with the most disagreement, flawed clips should be at least twice as common as among the rest.

| Flaw | Worst quarter (29) | Rest (89) | Ratio |
| --- | ---: | ---: | ---: |
| Text not fully right | 11 (38%) | 8 (9%) | 4.2 |
| Text wrong, or not easy to understand | 9 (31%) | 13 (15%) | 2.1 |
| Text wrong, or cannot be understood | 3 | 2 | 4.6, too few to count |

**It passes, but it needs audio for every video.** So signals that cost nothing were tried afterwards. They were chosen after seeing the labels and need a new test:

| Sign in the caption alone | Text not fully right, with the sign | without | Ratio |
| --- | ---: | ---: | ---: |
| **No sentence mark in the clip** | 14 of 42 (33%) | 5 of 76 (7%) | 5.1 |
| Uploaded before 2026 | 13 of 54 (24%) | 6 of 64 (9%) | 2.6 |
| Sound label or bracket | 2 of 5 | 17 of 113 (15%) | too few |

Missing punctuation finds about as much as Whisper does. It is not only age: old clips *with* punctuation had no text errors (0 of 21), old clips without it had 13 of 33.
Most of the effect is Russian (11 of the 14); in Spanish there is none (0 of 13).

### Consistency

On the ten repeated clips the owner gave the same answer to "said", "text" and "closer" every time, and to "easy" in 8.

### Examples

| Kind | Clip | Shown | What happened |
| --- | --- | --- | --- |
| Good | es, `2Gsq26JKZZg` | "Hoy acá, antes de la largada, estaban todos entrando en calor con el buzo puesto…" | The text is right and in time. The owner still could not follow the speech. |
| Good, creator | es, `wmpXt2eNmhE` | "Pero ¿por qué fascinan estos cuentos a los niños de todo el mundo?" | The text is right, but no word lights up. |
| Borderline | ru, `C-L9CvMKI6w` | "…и приказал отпи нуть лодки" | One word is broken ("отпихнуть"). Whisper has it right. |
| Borderline | es, `pNxBfefGe4c` | "Aparte la palabra confitura Confitura me hace el de la prehistoria." | YouTube keeps the repetition; Whisper stops after "me hace". |
| Failed text | ru, `6a8-E0PV1Aw` | "все а то ли считаются взрослыми гладя для вас напали вечер…" | Whisper: "Все остальные считаются взрослыми. Клаудия, для вас это нормальный вечер?" |
| Failed, music | ru, `m5nuau0ZH4s` | "полуду [музыка] слоём ма" | A song. Neither text is right. |
| Failed, creator | en, `MvtyPQFxXpA` | "-[upbeat techno music] [Jason] Ah, I see." | The learner looked up *upbeat*, which stands only in a sound label. |

### What follows from it

- Prefer automatic captions of the original speech. The gain is word times.
- Never offer a word that stands only inside a sound label.
- Rank clips without punctuation, and clips with music, lower. They stay findable.
- Forced alignment is not needed for path 1.

### Limitations

- One listener, three languages, one clip per looked-up word. "118 of 118" leaves room for up to 3% failures.
- The owner could tell the kind of captions from the way they light up.
- The clips come from catalogue channels and from the first search result, so they are better than a random passage.
- A smaller Whisper model, which the NAS would need, was not tested.

## Reproduce steps 2 and 3

```bash
R="uv run python experiments/caption-sources/run_step2.py"
$R sample                     # no network
$R download                   # exit code 3 when YouTube refuses; run again later
$R clips
nice -n 15 $R recognize       # resumes after a stop; --limit 10 for a trial
$R score                      # full results to data/, scores without the words to this directory
uv run python experiments/caption-sources/goldset_task.py
# label the task in Goldset, then `goldset pull caption-listening --to <folder>`
uv run python experiments/caption-sources/run_step3.py collect <folder with the pulled labels>
uv run python experiments/caption-sources/run_step3.py score   # needs only the committed answers
```

| File | Content |
| --- | --- |
| [`results-step1.json`](results-step1.json) | Counts, and the facts for each video |
| [`results-step2.json`](results-step2.json) | Scores for each stretch, without the words |
| [`listening-answers.json`](listening-answers.json) | Every clip with both texts, the owner's answers and the repeats |
| [`results-step3.json`](results-step3.json) | The scores of step 3 |

Audio, whole transcripts and caption files are in `data/experiments/caption-sources/` and are not committed.
