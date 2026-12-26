# Do Chinese captions need forced alignment?

**Status:** complete, 26 December 2026.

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
the normal case. These channels were not measured. Version 0.9.0 therefore [lights up](../../docs/design.md#segmentation) a whole line at a time, which does not depend on an even pace.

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
