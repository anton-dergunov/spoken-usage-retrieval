# Plan 40: Light up Chinese word by word

**Status:** Planned.

**Depends on:** [Plan 38](38-ship-better-cuts.md), released. Independent of the others.

**Needs the owner:** a short look at the result in the player.

## Outcome

In a Chinese clip each word lights up when it is said, wherever its time is good enough. Today a whole caption line lights up at once, because creators time only their lines. For the owner, who is learning Chinese, this is the language where it matters most.

## Why again

[The experiment of 26 December 2026](../experiments/chinese-word-timing/README.md) found that forced alignment is not needed: a line's time spread evenly over its characters was nearly as good. But it measured mostly fast channels.
On the same day the channels were replaced by easier ones, with slower speech, and nobody measured those. The lines in the cached videos, counted on 28 December 2026:

| Channels | Videos | Typical line | Lines over 3 seconds |
| --- | ---: | ---: | ---: |
| 9 channels for learners (`learner_channels` in `experiments/better-cuts/config-v2.json`) | 20 | 2.4 s, 8 characters | 32% |
| The slowest two of them, `dada-mandarin` and `jiayou-chinese` | 6 | 3.6 to 3.8 s | 67% |
| All others | 103 | 1.6 s, 8 characters | 7% |

A slow line can hold a pause, and then an even pace is wrong. In the one slow video of the experiment only 45% of the words were within 0.3 s, against 88% over all (both against the two alignment models).

## What is compared

| Way | Needs | Idea |
| --- | --- | --- |
| Whole line | nothing | Today |
| Spread | a change in the service | A line's time is shared evenly among its characters, and each word gets its part |
| Spread, where it is safe | the same | Only in lines with a normal pace, in characters per second. A slow line lights up whole, as today |
| Forced alignment | audio and a model | The reference here, and the way to go only if spreading fails |

## Rules, fixed before any result

- **The reference** is the time on which the models `mms` and `qwen` agree within 0.15 s. Both were within 0.2 s of hand-checked times for every word, on one studio speaker. Report how many words they disagree on, by channel, because those are left out.
- **Spreading ships if at least 80% of the words that it times are within 0.3 s**, over all learner channels and in none of them below 70%. If plain spreading passes, it is used everywhere; otherwise the safe one.
- **The pace limit** is found on half of the videos and checked on the other half.
- **Alignment comes back only if** the way that ships gives fewer than half of the words in the learner channels their own time. Then Plans [29](postponed/29-forced-alignment.md) and [30](postponed/30-deployment-portability.md) return,
  because the server's image has no audio tools. That is a decision for the owner, not part of this plan.

## Steps

1. **Measure.** Two videos from each enabled Chinese channel, 60 seconds each, with a second config beside `config-v1.json` in `experiments/chinese-word-timing/`. `run_timing.py` already downloads, picks the passages and aligns; add the safe spreading and the channel table.
   The audio stays local. Read 20 passages, good and bad ones.
2. **Build what won**, if it is not the whole line. The words are those of the search index. Split the timed parts **after** the passage is cut, best when a clip is served: cuts, texts and passage IDs must not change, and no rebuild is needed.
   The player lights up whatever timed parts it gets, so it should need no change. Punctuation and the spaces between lines belong to the word before them.
3. **Say it in the contract.** `SEGMENTS` in `contracts.py` promises whole lines for creator captions; consumers must learn that a word's time is an estimate. Update `docs/openapi-v1.json`, the React types and `docs/design.md` (segmentation).
4. **Tests:** no text lost, times in order and inside their line, a line with digits or Latin letters, a slow line, and unchanged automatic captions.
5. The owner watches a few clips of slow and fast channels. Then release, and correct the two places that call line times good enough (`plans/README.md`, `plans/postponed/README.md`).

## Limits known now

- Nobody checks by ear whether the reference is right in slow speech. The cut-and-recognize test of the experiment can be repeated for the channels where the two models disagree often.
- Cutting a clip inside a line stays out: an estimated time is good enough to light up a word, not to cut there.
