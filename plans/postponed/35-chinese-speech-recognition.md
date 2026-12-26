# Plan 35: Recognize Chinese speech ourselves

**Status:** Postponed on 26 December 2026. The owner found channels with creator captions that suit them, so Chinese uses those. If it
comes back, it starts together with [Plan 36](36-job-queue.md).

**Depends on:** [Plan 34](34-target-language-speech-spans.md) and [Plan 36](36-job-queue.md).

## Outcome

Chinese videos without captions can be searched and played like any other.

The reason is variety, more than missing words. Today's channels were chosen because they have captions, not because they are the best,
and 67% of the sampled Chinese videos have none.

## Why only Chinese

YouTube does not recognize Mandarin: 2 of 47 sampled videos had automatic captions. 29% had creator captions, which agree well with Whisper (13% of
characters differ), and 67% had nothing. In the other 18 languages 83–99% of the videos have automatic captions
([evidence](../../experiments/caption-sources/README.md)).

The cheaper first step is done: since December 2026 the catalogue enables only channels that upload their own captions
([evidence](../../experiments/corpus-growth/README.md#better-chinese-channels)). Mandarin Corner, PeggyTeachesChinese and 木曜4超玩 have none and are
switched off. Enable them again with this plan: they are the best sources of street interviews and casual talk.

## Work, in this order

1. **Measure a small model on the Synology NAS**: its speed, and how far its text is from `large-v3` and from good creator captions. Only
   `large-v3` on the laptop has been measured. 250 videos are roughly 90–140 hours of audio. If the NAS is too slow, stop, or run it on the
   laptop at night.
2. **Download** the original audio and any creator captions.
3. **Find the Chinese speech** with Plan 34. This comes before recognition, because Whisper turned English speech into fluent Chinese. Drop a video
   with little of it.
4. **Recognize it,** one job per video in the queue of Plan 36. Store the result in the caption cache; the next update then indexes it. Whisper gives word times, about 0.12 s early and 0.12 s off in the median. Take up [Plan 29](29-forced-alignment.md) only if they are not good enough.
5. **Delete the audio.** Keep the text, the times and the model's version.
6. **Check text and times with metrics.** The owner does not know Chinese well enough to judge by ear. Use the measures of the
   [word-timing experiment](../../experiments/chinese-word-timing/README.md), or ask a Chinese speaker to hear about 40 clips. For a listener the limit is the
   one of the caption experiment: the marked word is said at the right time in at least 95%.

## Non-goals

- Recognizing the other languages. Arabic and Hindi are the first to reconsider, if a listener finds YouTube's captions poor there.
