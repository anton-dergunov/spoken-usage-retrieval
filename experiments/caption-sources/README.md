# Which captions can we trust?

**Status:** step 1 of 3 complete (24 December 2026). No decision about caption quality yet.

Carries out [Plan 28](../../plans/28-which-captions-to-trust.md): for each language, use YouTube's automatic captions
(path 1) or recognize the speech ourselves (path 2). The decision limits and sample sizes were fixed in
[`config-v1.json`](config-v1.json) before any result was seen.

| Step | Question | State |
| --- | --- | --- |
| 1 | Which captions exist? | Complete, below |
| 2 | Do they agree with Whisper? | Not started |
| 3 | Does the owner hear the highlighted word? | Not started |

## Step 1: which captions exist

### Result

- **18 of 19 languages have enough automatic captions for path 1**, by a wide margin. 83–99% of their videos have them.
- **Chinese does not, and needs path 2** (or creator captions, if step 2 shows that they match the speech). Only 2 of 47
  videos had automatic captions of the Chinese speech.
- **Ignoring creator captions costs little outside Chinese.** 229 of the 296 videos with creator captions (77%) also have
  automatic ones.
- **Automatic captions from before 2026 usually have no punctuation**: 48 of 61 tracks, against 2 of 94 from 2026.

This says only that the captions exist. Whether they match the speech is for steps 2 and 3.

### Counts by language

Every channel weighs the same. The denominator is videos not known to be in another language. "Recent" is up to one year
old. "Enough" means an estimated 250 videos with automatic captions, with no channel giving more than 50 of them.

| Language | Channels | Videos | Automatic | of which also creator | Creator only | None | Automatic, recent | Automatic, old | Creator videos that also have automatic | Enough for path 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| pt | 29 | 142 | **99%** | 2% | 0% | 1% | 99% | 100% | 3 of 3 | yes |
| ru | 30 | 137 | **98%** | 4% | 0% | 2% | 100% | 96% | 6 of 6 | yes |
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

All 2,725 sampled videos of the catalogue channels: 2,175 automatic only, 229 both, 81 creator only, 134 none, 61 in another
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
| 2026 | 94 | 2 |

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

- **Sample:** 549 catalogue channels and the 63 rejected ones. Up to 500 uploads were listed for each, Shorts and videos under
  3 minutes left out. Taken: the two videos already read by the channel research (or the newest two), then three at even
  steps to the oldest listed one.
- **Reuse:** 924 of the 3,037 videos come from the saved channel checks, only where these were conclusive.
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
