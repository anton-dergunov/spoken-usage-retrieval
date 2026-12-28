# Do Chinese captions need forced alignment?

**Status:** complete. First round 26 December 2026, [second round](#second-round-slow-channels) on slow channels 28 December 2026.

**Decision: no. Keep the times of the caption lines, which the index threw away until version 0.9.0.** They put 83% of the words within 0.3 seconds of Whisper's
time, against 5% now. The best alignment model reaches 84%, and needs the audio and a model for it.

Chinese is the one language that uses creator captions, and these have no word times. A Chinese passage lasts 12 seconds (median of the local index), and the player gets a single
time for all of it. The owner does not know Chinese well enough to judge by ear, so metrics decide. The rule was written into
[`config-v1.json`](config-v1.json) before any result was seen.

## What was compared

| Version | Needs | Idea |
| --- | --- | --- |
| `whole` | nothing | Today: the passage lights up at once. |
| `lines` | nothing | Each caption line keeps its time, spread evenly over its characters. A passage has about 7 lines of about 1.6 s. |
| `mms` | audio, model | The project's aligner with `mms-300m-1130-forced-aligner` (CC-BY-NC-4.0), repaired for Chinese. |
| `xlsr-zh` | audio, model | The same aligner with `wav2vec2-large-xlsr-53-chinese-zh-cn` (Apache-2.0). |
| `qwen` | audio, model | `Qwen3-ForcedAligner-0.6B-hf` (Apache-2.0), made for this task. |

**The repair.** The aligner took text between spaces as a word, so a Chinese sentence was one block. It now takes its words from the search index's own splitter, and
the readings of the characters from `pypinyin` (MIT). Numbers in digits get no time, because nobody knows how they were read.

## The decision

| Condition for alignment (all needed) | Best model, `qwen` | Met |
| --- | --- | --- |
| At least 90% of words within 0.3 s of hand-checked times | 99.8% | yes |
| At least 15 points more words than `lines` within 0.3 s of Whisper | **+2 points** (95% interval −2 to +6) | **no** |
| More recognized cuts than `lines` | 69 against 66, of 79 | yes, barely |

- **The models are good; there is just little left to gain.** A creator's line is short, and people speak it at an even pace.
- **The result does not hang on Whisper.** See [the check below](#was-whisper-a-fair-judge): with a better reference, even perfect times would gain about 12 points.
- **It does depend on the limit.** Within 0.2 s, `lines` reach only 72% in that check. Whoever needs a highlight that exact needs alignment.

## 1. Against hand-checked times

200 random sentences of the Mandarin corpus CSMSC, 1,417 words. Its sound boundaries are described as manually edited. One speaker, in a studio.

| Version | Words | Median error | Constant offset | Within 0.2 s | 0.3 s | 0.5 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `mms` | 1417 | 0.03 s | +0.03 s | 100% | 100% | 100% |
| `qwen` | 1417 | 0.03 s | −0.02 s | 100% | 100% | 100% |
| `xlsr-zh` | 1417 | 0.04 s | +0.04 s | 96% | 97% | 97% |

There are no caption lines here, so `lines` cannot be tested on it.

## 2. Against Whisper, on our own videos

87 passages from 19 videos and 11 channels, with 2,567 words. Whisper `large-v3` gave a time for 2,202 of them (86%). A word that a version cannot time counts as a miss.

| Version | Words | Median error | Constant offset | Within 0.2 s | 0.3 s | 0.5 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `whole` | 2202 | 4.82 s | −4.82 s | 3% | 5% | 8% |
| `lines` | 2202 | 0.12 s | +0.08 s | 70% | **83%** | 94% |
| `mms` | 2202 | 0.15 s | +0.15 s | 68% | 82% | 93% |
| `xlsr-zh` | 2202 | 0.16 s | +0.16 s | 65% | 79% | 91% |
| `qwen` | 2202 | 0.11 s | +0.11 s | 74% | **84%** | 94% |

The gain over `lines` within 0.3 s, with 95% intervals resampled by video: `qwen` +2 points (−2 to +6), `mms` −1 (−4 to +3), `xlsr-zh` −3 (−7 to +1).

## 3. Cut and recognize

A stand-in for the ear. In each passage three words in a row were cut out at the times each version gives, with 0.1 s on both sides, and Whisper `large-v3-turbo` wrote
down what it heard in the cut alone. A cut counts as recognized when at least half of the characters are right. 79 of the 87 passages had a suitable place.

| Cut at the times of | Recognized | By sound, ignoring wrong characters |
| --- | ---: | ---: |
| Whisper itself (control) | 70 of 79 | 73 |
| Whisper, moved by 1 s (control) | **4 of 79** | 5 |
| `lines` | 66 | 68 |
| `mms` | 68 | 73 |
| `xlsr-zh` | 70 | 73 |
| `qwen` | 69 | 72 |

The controls ran first and show that the test tells right times from wrong ones. The four versions differ by a handful of cuts, which is within chance.

## Was Whisper a fair judge?

*Added after the results were read. The decision does not use it.*

The models are nearly perfect on hand-checked times, yet against Whisper everything stops near 84%. So Whisper itself may be the least exact. A better reference is `mms` and
`qwen` together, where they agree within 0.15 s: 2,345 of 2,567 words (91%).

| Compared with the two models | Words | Median error | Constant offset | Within 0.2 s | 0.3 s | 0.5 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `lines` | 2345 | 0.13 s | −0.08 s | 72% | **88%** | 97% |
| `xlsr-zh` | 2345 | 0.03 s | +0.03 s | 98% | 98% | 98% |
| Whisper | 2066 | 0.12 s | −0.12 s | 74% | 85% | 95% |

- **Whisper starts words about 0.12 s early**, and is no more exact than the caption lines.
- **Perfect times could gain 12 points at 0.3 s**, still below the 15 of the rule. So the 15 points could hardly be reached here, which was not known when the rule was written.
- The words on which the two models disagree are left out. They are probably the harder ones, so `lines` may be a little worse than this.
- For comparison, in Spanish the owner heard a clear difference between a median error of 0.33 s and one of 0.06 s
  ([evidence](../forced-alignment/README.md)). Chinese lines are at 0.13 s.

## By channel

Share of words within 0.3 s. The last column uses the two agreeing models as the reference.

| Channel | Words | `lines`, by Whisper | `qwen`, by Whisper | `lines`, by the models |
| --- | ---: | ---: | ---: | ---: |
| `chef-wang` | 139 | 86% | 76% | 79% |
| `dashu-mandarin` | 248 | 84% | 80% | 85% |
| `dodo-men-podcast` | 147 | 89% | 81% | 92% |
| `mediastorm` | 238 | 91% | 90% | 92% |
| `mr-wildman` | 167 | 57% | 74% | 88% |
| `xiaoningzi-xnz` | 287 | 95% | 94% | 97% |
| `yit` | 174 | 70% | 77% | 89% |
| `paperclip` | 149 | 70% | 87% | 91% |
| `shuoshuochinese` | 54 | 19% | 41% | 45% |
| `taiwan-bar` | 165 | 100% | 98% | 99% |
| `zhiki77` | 434 | 85% | 88% | 83% |

The first seven were the enabled ones. **`shuoshuochinese` is the exception**: slow speech for learners with long pauses inside long lines, where an even pace is wrong. It is one video
and not enabled.

*Added later that day.* The owner replaced five of the seven channels by [easier ones for learners](../corpus-growth/README.md#easier-chinese-channels), so slow speech with pauses is now
the normal case. Version 0.9.0 therefore lit up a whole line at a time, which does not depend on an even pace. The [second round](#second-round-slow-channels) measured these channels.

**Why are line times so good?** The owner's explanation is that most creators time their captions with an alignment tool themselves. That fits the results, but was not tested.

## Examples

Median error against Whisper, in seconds.

| Case | Channel | Passage | `lines` | `qwen` |
| --- | --- | --- | ---: | ---: |
| Good | `mediastorm` | 这个东西平平无奇对吧 就是一个键盘 … (7 lines in 7 s) | 0.03 | 0.06 |
| Typical | `chef-wang` | 你看 用这个免洗的这个食品级的瓶子 | 0.14 | 0.12 |
| Bad line times | `shuoshuochinese` | 现在我要来扫地和拖地 扫地要用扫把 (2 lines in 11 s) | 1.38 | 0.38 |
| Bad line times | `mr-wildman` | 诡异 然后这个就是 溥(pǔ)仪去供奉他的先祖的地方 | 0.50 | 0.11 |

- A cut that only `qwen` got right: for 拥有更低, `lines` gave 更低的功耗 and `qwen` 想擁有更低的. There were five of these, and two the other way round.
- In both cuts that only `lines` got right, Whisper answered the good `qwen` cut with a phrase it is known to invent for short sounds.
- **Failures.** `xlsr-zh` found no usable alignment for five passages and one sentence, `mms` for one passage, `qwen` for none. The one that both failed on is an error of the creator: about 35
  characters that are shown for 0.08 seconds.

## Method

- **Sample.** The ten Chinese videos of the [caption experiment](../caption-sources/README.md), and two cached videos from each of the five newly enabled channels. One of these could not be
  downloaded (HTTP 403) and was not replaced. From each video 60 random seconds with speech, and in them every complete passage as the player plays it.
- **Words** are those of the search index. Whisper splits text differently, so a word has a reference time only where a Whisper word starts with it, in a run of at least
  two equal characters. Nothing is interpolated.
- **Machine.** MacBook Air M1, 16 GB. Aligning 27 minutes of sound took 77 s (`mms`, `xlsr-zh`) and 101 s (`qwen`), with at most 3.4 GB. All 474 cuts took 12 minutes.
- **Versions.** torch 2.14.0, transformers 5.16.1, `mlx-whisper` 0.4.3; for `qwen` torch 2.16.0 and transformers 5.28.0.dev0 from its repository. Model revisions: `mms` `49402e95`,
  `xlsr-zh` `99ccb273`, `qwen` `c07281df`, `large-v3-turbo` `a4aaeec0`.

## Limitations

- **Nobody listened.** The numbers say when a word lights up, not whether a learner is bothered by it.
- 19 videos, and one or two per channel. Channels differ a lot.
- The best model was chosen and judged on the same passages. This favours alignment, which lost anyway.
- `qwen` and Whisper may have been trained on some of this material, CSMSC included.
- The license of CSMSC was not found in writing on its publisher's site. The recordings stay local; only numbers are published.

## Reproduce

```bash
uv sync --extra dev --extra alignment --extra audio-experiments
R="nice -n 15 uv run python experiments/chinese-word-timing/run_timing.py"
$R corpus && $R download && $R recognize && $R items
$R align --system mms && $R align --system xlsr-zh   # then qwen_align.py, which explains its environment
$R cut --controls && $R cut && $R report
```

[`results.json`](results.json) has every error and cut by passage. The recordings, texts and raw model output stay in the ignored `data/experiments/chinese-word-timing/`.

## Second round: slow channels

*28 December 2026.* The first round measured mostly fast channels, and on the same day the owner replaced them by easier ones for learners. Version 0.9.0 therefore lit up a whole line at a time.
**The question:** may each word light up on its own, at an even pace inside its line, in the channels that are used now?

**Result: a narrow miss of the rule, and shipped anyway by the owner's decision.** In the 14 learner channels 83% of the words that the safe way times are within 0.3 seconds, against 21% when a whole line lights up. But three channels stay weak, and the check on the second videos reached
79.8% instead of 80%. The owner then watched clips, those of the weakest channels among them, and found it useful: *"it's not very precise in some cases, but it's still perceptually useful"*. It is in the product since version 0.12.0.

### What was compared, and the rule

| Way | Idea |
| --- | --- |
| Whole line | As before: the line lights up when it starts |
| Plain spreading | The time of the line is shared evenly among its characters, marks and spaces included, and each word gets its part |
| Safe spreading | The same, but a line under a pace limit (characters per second) stays whole |

- **The metric:** when a word lights up minus when it is said. The score is the share of words where this is at most 0.3 seconds, early or late.
- **The reference** is the mean of `mms` and `qwen` where they agree within 0.15 seconds. In the first round both were within 0.2 seconds of hand-checked times. Alignment itself cannot be scored this way.
- **To pass:** at least 80% over all learner channels, and at least 70% in every channel with 30 or more such words.
- **Not the best score wins, but the first in this order that passes:** plain, safe, whole. A strict limit always scores higher and times almost nothing.
- **The pace limit** is the lowest one that passes on the first video of each channel. It must pass again on the second video.

[`config-v2.json`](config-v2.json) held all this before any result was seen. Only the pause between downloads was changed later.

### Results

2,866 words in 156 passages, from two videos of each of the 16 enabled channels. The 14 learner channels decide; Mediastorm and Mr. Wildman are only reported.

| Way, in the learner channels | Words | Median error | Constant offset | Within 0.2 s | 0.3 s | 0.5 s | Words with a time of their own |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole line | 2266 | 0.99 s | −0.99 s | 16% | 21% | 31% | 0% |
| Plain spreading | 2266 | 0.12 s | +0.00 s | 69% | 82% | 93% | 100% |
| Safe spreading, from 1.75 characters per second | 2178 | 0.12 s | +0.01 s | 70% | 83% | 94% | 97% |

The last column counts all cached captions of these channels, not only the sample.

| Check | Overall | Channels under 70% | Passes |
| --- | ---: | --- | --- |
| Plain spreading, all videos | 82.0% | `xiaogua-chinese` 59%, `jiayou-chinese` 68%, `zhangkai-chinese` 69% | no |
| Safe, first videos (chose the limit 1.75) | 86.6% | none | yes |
| Safe, second videos | 79.8% | `learn-chinese-through-podcast` 43%, `zhangkai-chinese` 58% | **no** |

By channel, share of words within 0.3 seconds unless it says otherwise:

| Channel | Median pace | Words | Models disagree | Whole line | Plain | Safe | Safe, 0.5 s | Words timed by the safe way |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `xiaogua-chinese` | 3.1 | 108 | 8 | 28% | **59%** | **69%** | 82% | 91% |
| `jiayou-chinese` | 2.2 | 85 | 10 | 12% | **68%** | 72% | 94% | 81% |
| `zhangkai-chinese` | 3.6 | 203 | 26 | 25% | **69%** | 71% | 84% | 98% |
| `mandarin-chinese-podcast` | 4.0 | 226 | 0 | 21% | 73% | 73% | 94% | 100% |
| `learn-chinese-through-podcast` | 4.2 | 270 | 3 | 16% | 73% | 73% | 92% | 100% |
| `annie-story-chinese` | 3.2 | 186 | 11 | 18% | 75% | 75% | 93% | 97% |
| `chinese-with-mini` | 3.3 | 123 | 7 | 21% | 78% | 81% | 95% | 98% |
| `dada-mandarin` | 2.0 | 62 | 8 | 20% | 80% | 82% | 97% | 79% |
| `johnny-chinese` | 4.2 | 153 | 8 | 23% | 88% | 88% | 97% | 99% |
| `chinese-at-dawn` | 3.3 | 115 | 5 | 21% | 90% | 90% | 95% | 99% |
| `lala-chinese` | 3.7 | 171 | 15 | 22% | 91% | 91% | 95% | 97% |
| `chinese-podcast-station` | 3.3 | 211 | 5 | 23% | 92% | 92% | 100% | 100% |
| `mandarin-with-yoyo` | 3.4 | 187 | 6 | 22% | 94% | 94% | 97% | 100% |
| `chinese-daily-podcast` | 4.3 | 279 | 1 | 19% | 99% | 99% | 100% | 100% |
| `mr-wildman` | 5.0 | 248 | 39 | 27% | 87% | 87% | 98% | 99% |
| `mediastorm` | 5.8 | 239 | 19 | 27% | 90% | 90% | 99% | 100% |

By pace of the line, in the learner channels:

| Characters per second | Words | Whole line | Plain, 0.3 s | Plain, 0.5 s |
| --- | ---: | ---: | ---: | ---: |
| 0 to 2 | 127 | 21% | 53% | 65% |
| 2 to 3 | 361 | 22% | 76% | 88% |
| 3 to 4 | 787 | 21% | 83% | 96% |
| 4 to 5 | 683 | 20% | 87% | 95% |
| 5 to 6 | 268 | 20% | 88% | 99% |
| 6 to 8 | 36 | 25% | 100% | 100% |
| over 8 | 4 | 75% | 100% | 100% |

### Why words miss

| Of the 413 words that plain spreading misses | |
| --- | ---: |
| Uneven pace inside the line, mostly a pause | 354 |
| The creator's line itself is mistimed | 26 |
| Unknown: the first word of the line has no reference | 33 |

So the times of the lines are good, and forced alignment could mainly gain the pauses. **Counting punctuation as a longer pause does not help.** This was tried after the result, on the same words: the best of 32 settings gained half a point, and longer pauses made
`mandarin-chinese-podcast` worse while they helped one video of another channel ([`misses-v2.json`](misses-v2.json)). It was dropped.

### Examples

Errors in seconds after each word, for plain spreading; minus means that it lights up too early. 21 passages were read by Claude: the worst, some from the middle and the best.

| Case | Channel | Line |
| --- | --- | --- |
| Good | `learn-chinese-through-podcast` | 早上 0.0 · 人一 0.0 · 着急 +0.2, then 眼前 0.0 · 的 −0.1 · 东西 −0.1 · 也 0.0 · 会 +0.1 · 看不见 +0.1 |
| Borderline | `chinese-podcast-station` | 有 0.0 · 的 0.0 · 人 +0.1 · 一 +0.2 · 做错事 +0.3 · 就 +0.3 · 对 +0.3 · 自己 +0.3 · 很 +0.4 · 生气 +0.4 |
| Pauses at punctuation | `learn-chinese-through-podcast` | 别着急 −0.1 · 嘴 −0.7 · 就是 −0.7 · 最好 −0.6 … 小宇 −0.9 · 这次 −1.0 |
| Line shown long after it is said | `xiaogua-chinese` | 也 0.0 · 不是 +0.5 · 旅行 +1.3 · 的 +2.3 · 照片 +2.8 (6.6 s; the safe way leaves it whole) |
| Pause without any mark | `jiayou-chinese` | 我们 −0.3 · 打 −0.6 · 一个 −1.6 · 鸡蛋 −1.2 |

### What the owner saw

Five searches in the local player, with the safe way: `轮渡`, `日本人`, `面粉`, `停车场` and `搓澡`. No difference in quality was noticed between them, except that **`jiayou-chinese` looked worst, the channel whose slowest lines stay whole**. So lighting up whole lines may be a worse answer to slow speech than an imprecise estimate.
That was one look, and the limit was kept. The owner also pointed out that the eyes are on the video, the Chinese and the translation at once, so small errors are hardly seen.

### Method and limitations

- **Sample.** From each video 60 seconds with at least 30 characters in the middle 40, and in them every complete passage. The captions are a copy of the server's. The words on which the models disagree are left out: 113 of 2,379, and more than 20% in no channel, so the cut-and-recognize test was not needed.
  They are probably the harder ones. If all of them counted as misses, plain spreading would reach 78%.
- **Downloads.** Five candidate videos could not be used and were replaced: two offer no audio marked as Chinese, three gave HTTP 403. Most recordings were then downloaded on another machine and taken in with `run_slow_channels.py import`. The four of Mediastorm and Mr. Wildman are from the first round.
- **One or two videos per channel** decide a lot: `learn-chinese-through-podcast` has 97% in one video and 43% in the other. In the safe check `dada-mandarin`, `jiayou-chinese` and `xiaogua-chinese` had fewer than 30 words, so they could not fail it.
- **Nobody checked the reference by ear** in slow speech.
- **Versions.** torch 2.14.0 and transformers 5.16.1 for both models, which now run in the project's own environment. Aligning took at most 3.4 GB.

```bash
R="nice -n 15 uv run python experiments/chinese-word-timing/run_slow_channels.py"
$R download   # or put recordings and their .info.json into v2/incoming and run: $R import
$R items && $R align
nice -n 15 uv run python experiments/chinese-word-timing/qwen_align.py --folder data/experiments/chinese-word-timing/v2
$R report && uv run python experiments/chinese-word-timing/explain_misses.py
```

[`results-v2.json`](results-v2.json) has the times of every word by passage.
