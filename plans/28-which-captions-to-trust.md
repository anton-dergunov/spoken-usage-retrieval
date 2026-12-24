# Plan 28: Which captions can we trust?

**Status:** In progress. **This is the next task.** It decides how the rest of the indexing work is done.
Step 1 is complete; steps 2 and 3 are next. See "Hand-off" at the end.

**Depends on:** nothing. Audio is downloaded only for this experiment's own sample, with the tools that already
exist. No separate audio task comes first.

## The question

A learner looks up a word, sees a sentence, and hears a native speaker say it. That promise holds only if the word
on the screen is really said, at the moment it is highlighted, clearly enough to follow. All of this rests on
captions, and there are three possible sources:

| Source | What it is | Word times |
| --- | --- | --- |
| **Creator captions** | Uploaded by the channel. YouTube lists them apart from the automatic ones. | Only per line |
| **Automatic captions** | YouTube's own speech recognition of the original audio. | For every word |
| **Our own recognition** | A model such as Whisper, run by us on downloaded audio. | For every word |

The result chooses between two paths, **for each language separately**:

- **Path 1:** use YouTube's automatic captions. No audio, recognition or alignment is needed.
- **Path 2:** download the audio and recognize the speech ourselves.

## Background

**What the owner has seen** while using the clips in Acervo and labelling the pilot:

- Creator captions look cleaner, but they often are not what was said. Creators write what they meant to say,
  tidy up the sentence, and leave out filler words. The app then highlights a word that nobody says.
- Creator captions are often badly timed, typically shown well before the words are spoken.
- Automatic captions are sometimes a little garbled, mostly where the speech itself is unclear. Such a clip is a
  poor example anyway, so a mismatch may be a useful sign that a clip should rank lower or be dropped.
- Failures are frequent enough to notice, but far from every clip. Some defects are acceptable.

**Decided:** preferring creator captions, as the code does today, is almost certainly wrong (the owner is about 95%
sure) and will change. It is not changed yet: this experiment confirms it and shows what to use instead.

**What is known from data:**

- **The code prefers creator captions and stores only the track it chose.** None of 335 locally cached videos has
  both kinds in its own language, so the two cannot be compared without downloading the other track.
- **Most videos have automatic captions.** The channel research of December 2026 read the caption lists of the two
  most recent long videos per channel. For the channels that were kept, in 17 languages:

  | Captions in the target language | Videos (of 1,003) |
  | --- | ---: |
  | Automatic only | 876 (87%) |
  | Both kinds | 101 (10%) |
  | Creator only | 13 (1%) |
  | None | 13 (1%) |

  So 101 of the 114 videos with creator captions also had automatic ones. These figures are too optimistic: channels without
  captions were usually dropped, and only recent videos were read. Among all researched channels, kept or not, about 8% of videos
  had none. Spanish and Chinese were not part of that check.
- **Easy Spanish is safe.** All 100 of its videos in the local index use automatic captions. So did both videos checked on
  each of the 13 other Easy channels (German, French, Italian and so on).
- **Chinese is different.** On 24 December 2026 the newest available video of 11 Chinese catalogue channels was checked. One was in
  German and one in English. Of the other nine, two had creator captions, one had automatic captions of the Chinese speech, and **six
  had no Chinese captions at all** except machine translations. This is one video per channel, so step 1 must confirm it. Four videos
  checked earlier, from two of these channels, all had creator captions.
- **A caption track's language label can mislead in two ways.** Both were seen in Chinese videos:
  - *A dub.* The video has a second, English audio track, and YouTube's only "original" automatic captions (`en-orig`) belong to
    that dub. They are a fluent English translation. The "Chinese" automatic tracks next to them are machine translations too.
    Seen on `O6HbQiMC0To`, `raivKbhnCzk` and `HtIQ_V1dMqU`.
  - *A wrong label.* `QA6-Zq5TqxI` is declared English and its track is called `en-orig`, but the text is good Chinese with punctuation.
    So YouTube can recognize Mandarin, though it does not offer it: Mandarin is not on its list of supported languages.
- **Automatic captions carry a time for every word** in nearly all cases, in all nine languages that were looked at.
- **Their punctuation varies.** It is good in English, Russian, Hindi, Japanese, Korean and Vietnamese, almost absent in
  Thai, and mixed in Arabic. 32 of the 203 Spanish videos have almost none, and all 32 are from 2024 or 2025.

**What the pilot of 7 September 2026 is worth.** 21 clips were judged. Five of them, all automatic, were played with a dubbed
audio track in another language, because of a bug that is now fixed. Leaving those out, the rest is still usable evidence:

| Captions | Judged | Correct | Acceptable | Wrong |
| --- | ---: | ---: | ---: | ---: |
| Creator | 13 | 4 | 8 | 1: its text belonged to earlier speech |
| Automatic | 3 | 2 | 1 | 0 |

It agrees with what the owner has seen, but it is far too small to decide on, and the 13 creator clips come from one channel. The details are in
[`experiments/audio-caption-reliability/`](../experiments/audio-caption-reliability/README.md).

## Step 1: count what exists

**Complete.** [Report](../experiments/caption-sources/README.md): 18 languages have automatic captions on 83–99% of their videos, enough
for path 1. Chinese has almost none and needs path 2, or creator captions. The text below is the plan it followed.

No audio, and nothing for the owner to do. This comes first because it can already show that some languages need path 2.

Sample the catalogue channels of all 19 languages, enabled or not: about five videos per channel, spread from recent to
old. Reuse the two videos per channel that were already read. Read only the video's metadata, pause between
requests, stop when YouTube refuses, and continue later from the saved records.

Put each video in one group:

- automatic captions of the original speech, and creator captions in the target language;
- only automatic;
- only creator;
- neither, with the language YouTube reports for the audio and the captions that do exist;
- unclear, for example when the label, the audio tracks and the text disagree.

An automatic track counts only if it was made from the original audio. A machine translation or the captions of a dubbed
track does not count. Decide this with three checks, in this order:

1. **Origin:** take only a track that YouTube made by recognition (`-orig`, or the equivalent when there is no suffix), never a translated one.
2. **Audio:** if the video has several audio tracks, the captions must be in the language of the original one. The channel checker
   trusts a single `-orig` track more than the declared language. That is wrong for a dubbed video and must be fixed first. In the 2,135 saved
   checks the two disagree in only 11, so the table above hardly changes.
3. **Text:** detect the language from the caption text itself. This drops tracks in another language and rescues tracks with a wrong
   label. It cannot replace the first check, because a machine translation into Chinese is perfectly good Chinese.

Report per language and per channel:

1. The share of each group. Give every channel equal weight, and show recent and old videos separately.
2. **The overlap:** of the videos with creator captions, how many also have automatic ones? Name the channels that would be lost
   if creator captions were ignored.
3. Whether path 1 can supply 250 videos from at least five channels, the target of [Plan 24](24-corpus-growth.md).
4. From the caption files of a small sample, the share of automatic tracks without punctuation, by language and year.
5. The same count for the channels that the research rejected for having no captions, to see what path 2 would gain.

## Step 2: compare the captions with Whisper

This is automatic. It tests the expectation that **automatic captions agree with the speech more than creator captions
do**.

1. Take about 40 videos that have **both** kinds, from several languages and at most three per channel. Using the same video for
   both removes differences between channels. Download both tracks and the audio.
2. Recognize one stretch of about 60 seconds from each with Whisper `large-v3`. Short clips are recognized less well, so do not cut the
   audio to single sentences. Whisper must not see the captions.
3. Check that the audio is the original track and that Whisper hears the expected language. Record a mismatch as a failure, and do not replace
   the video silently.
4. Compare the words, ignoring case and punctuation: word error rate, or character error rate for Chinese, Japanese and Thai.
5. For every caption word that does not match, tell the two failures apart: it is **said at another time** nearby (bad timing) or **not said** at
   all (different text). Report how early or late creator captions are.
6. Do the same for the clips of step 3, so that Whisper can be compared with the owner's answers.
7. For Chinese, compare creator captions with Whisper, since there may be nothing else.

Whisper is not the truth. It can make the same mistakes as YouTube's recognizer, and it can leave out filler words. So this step
ranks the two kinds of captions, and step 3 decides.

**Cost.** In the pilot, `large-v3` needed 489 s for 38 clips with 214 s of audio on the laptop. Time ten stretches first and adjust the
sample if needed. Run one model at a time, in 8-bit form, within the laptop's memory limit.

## Step 3: the owner listens

About **150 clips**: 40 automatic each in Spanish, English and Russian, and 30 creator clips from videos that have both kinds, mostly
Spanish and English. At most two clips per video, from at least five channels per language where the captions allow it. Each clip is the passage
the product would show for a word a learner might look up, chosen before any Whisper result is seen.

The page is a task in Goldset, the owner's labelling server. It plays the clip and highlights words as the product does. It does not say which kind of
captions is shown. The questions:

1. Is the highlighted word said when it is highlighted? **Yes / said at another time / not said**
2. Does the text match what is said? **Yes / small differences / no**
3. Is it easy to understand? **Yes / with effort / no**
4. Only after these are saved, the Whisper text appears: which is closer to the speech? **Captions / Whisper / same / neither**

An answer "cannot judge" and a note are always possible. Repeat about ten clips to see how consistent the answers are.

**Then test the ranking idea:** are the clips where captions and Whisper disagree also the ones marked wrong or hard to understand? Call it
useful if, among the quarter with the most disagreement, such clips are at least twice as common as among the rest. If
there are too few bad clips to tell, say so.

## How the result decides

These limits are set before any result is seen.

| Automatic captions: highlighted word said at the right time | Decision for the language |
| --- | --- |
| At least 95% | **Path 1**, unless Whisper is clearly better |
| 90–95% | Read the failures. **Path 1** if they come from a group that can be left out, such as a channel or old videos. Otherwise path 2. |
| Below 90% | **Path 2** |

- "Clearly better" means that the owner prefers Whisper's text in at least 10 percentage points more clips than the captions' text.
- With 120 automatic clips, a result of 95% means a true value between about 90% and 98%. With 40 per language it is rougher still, so decide on all three
  languages together unless one is plainly different.
- A language where step 1 finds too few automatic captions needs path 2, or creator captions if step 2 shows they agree with the speech.
- For the other languages, run step 2 on about ten stretches each. A language that agrees much less than Spanish, English and
  Russian is checked further before it follows them.

## What happens next

### Either way

- Stop preferring creator captions, and remove their bonus from `quality_score`.
- **Close a hole:** when a video has no other captions in the language, the code accepts any automatic track with that
  language's name, even a machine translation of another language. Require captions of the original audio, using the three checks of step 1.
- Store with each passage which kind of captions it came from, and say so in the API as today.
- Release this together with [Plan 23](23-passage-fixes.md) if possible. Both change passages and their IDs, and stored clips and labels depend on
  those IDs.
- Do indexing work before ranking work, and keep ranking simple.

### Path 1: use YouTube's automatic captions

1. Choose automatic captions of the original audio first. Skip videos without them and report how many were skipped. Keep creator captions
   only for a language that this experiment approved, perhaps Chinese.
2. Download the automatic track for videos now indexed from creator captions: 48 Spanish ones in the local index.
3. Go on with Plans 23, 24, 25, 26 and 27 in that order. Plan 25 matters most for captions without punctuation, such as Thai.
4. Shelve [Plan 29](29-forced-alignment.md), because every word already has a time, and [Plan 34](34-target-language-speech-spans.md), except for videos that only
   path 2 can use. [Plan 32](32-incremental-background-indexing.md) can wait.
5. If the disagreement with Whisper proved useful, keep it as an optional ranking signal. It needs audio, so it is not worth building path 2 for it alone.

### Path 2: recognize the speech ourselves

The benefit is that any video can be used, whatever its captions. The price is audio and a lot of computing. The pipeline the owner has in mind, for each
video:

1. **Download** the original audio, both kinds of captions where they exist, and note which kind is which.
2. **Find the speech in the target language** ([Plan 34](34-target-language-speech-spans.md)). This must come before recognition, because Whisper does not reject
   other languages: it turned English speech into fluent Chinese. **Drop the video** if it has few or only short stretches in the target
   language. The method has been tried: 96% of the accepted stretches were right, and all 18 judged ones of 5 seconds or more.
3. **Recognize the speech** in those stretches. Short pieces are recognized less well, so test whether to join neighbouring stretches or add
   the audio around them.
4. **Compare with YouTube's captions.** Where the texts differ a lot, the speech is probably hard to hear, so drop the passage or rank it lower. A creator's text
   that differs may also mean that the speaker misspoke. Step 3 of this experiment gives the first evidence for the limit.
5. **Time the words.** Whisper already gives word times. Use forced alignment ([Plan 29](29-forced-alignment.md)) only if it is measurably better. It does
   not recognize speech: it takes a text and finds when each word is said. A complete failure to align is one more sign of a bad passage, but its confidence did
   not predict timing errors in Spanish.
6. **Delete the audio.** Keep the text, word times, agreement and model versions. Nothing else needs the audio, and the index never contains it.

Order of work on path 2:

1. **Measure the speed on the Synology NAS first**, with a model small enough for it, and check that this model is still better than YouTube's captions. The
   target of 250 videos in 19 languages is roughly 1,700–2,700 hours of audio. At the speed of speech that is 70–110 days without a pause. It may run slowly at night, but
   it must not disturb the NAS. If it is too slow, use path 2 only for the languages and videos that need it.
2. [Plan 32](32-incremental-background-indexing.md) moves to the front: a video must be processed once, and an interrupted night must continue the next one.
3. Then Plan 34, recognition, comparison, and Plan 29 if needed.
4. Reconsider [Plan 25](25-passage-extraction-comparison.md), since Whisper's text has its own punctuation. Labels (26) and ranking (27) come last.

### Some languages on each path

This is a likely result, with path 1 for most languages and path 2 for a few such as Chinese. Build path 1 first, because it is nearly free, and path 2 afterwards for the
languages that need it.

## Implementation work

1. Create `experiments/caption-sources/` with a frozen configuration: sample sizes, seed, limits and models. Reuse the channel checker
   (`scripts/check_channels.py`) for step 1, and the audio download, clip preparation, text normalization and scoring of the pilot for step 2.
2. Run step 1 and report it before starting step 2. Tell the owner at once if a language clearly needs path 2.
3. Freeze the sample for steps 2 and 3. Record in the configuration that the owner has authorized downloading and keeping audio for this project.
4. Build and push the Goldset task, following its `AGENT-GUIDE.md`. Keep the Whisper results out of sight until the owner has labelled.
5. Run Whisper, pull the labels, and write the report with examples of good, borderline and failed clips.
6. Apply the decision table. Update this directory for the chosen path, move what is lasting to `docs/`, and delete this plan.

## Verification

- Tests for sorting videos into groups, including machine translations, captions of a dub, and Chinese text labelled as English, as in the Chinese examples.
- Tests that tell "said at another time" from "not said" on small made-up examples.
- Every number in the report states its denominator in clips, videos and channels. Missing audio and failed runs are counted, not hidden.
- Counts, labels and scores are committed. Audio and whole transcripts are not, and the audio can be deleted once the report is accepted.

## Non-goals

- Changing which captions production uses. That follows the result.
- Building path 2, or testing many recognition models.
- Judging which captions look better. Only what matches the speech counts.
- Acoustic quality scores and speaking rate, which the earlier version of this plan included. Their code stays, unused, until ranking needs it.

## Hand-off: what the next session needs

Read this plan and the [step 1 report](../experiments/caption-sources/README.md). Do steps 2 and 3 up to pushing the Goldset task, then stop for the
owner's labels. A third session scores and decides.

**Already there:** `experiments/caption-sources/` with the frozen `config-v1.json` (also for steps 2 and 3), `caption_sources.py`, `run_step1.py`
(its `Journal` and `Paced` can be reused) and `results-step1.json`, whose `both` group is the pool for step 2. Videos of 3–60 minutes with both kinds:
German 40 on 14 channels, English 29 on 9, Dutch 20 on 11, Polish 15 on 5, Spanish 13 on 6, French 13 on 5, Russian 5 on 5.

**Decisions made while planning:**

- Whisper must run on the listening clips *before* the task is pushed, because question 4 shows its text. Put that text in one data file per clip,
  loaded only after questions 1–3 are saved. Do not show the owner any result of step 2 before the labels are in.
- The product highlights automatic captions word by word, but a creator passage as one block. Keep that on the page. The owner may therefore guess the
  kind; the path limits use automatic clips only, so this affects just the creator comparison. Say so in the report.
- Recognize about 60 s and score only the middle 40 s. A matching word can also be badly timed: *on time* is within 0.5 s of its word (automatic) or
  line (creator), *another time* is up to 10 s away, otherwise *not said*.
- Choose clips as the product would: one small index per caption kind with `build_index`, content words drawn with the seed, the top passage from
  `Corpus.search`. `_download_track` in `acquisition.py` accepts an explicitly chosen track.
- Take captions from the Acervo server first where it has them.
- `large-v3` must be downloaded again (about 3 GB). Use `int8`, `nice -n 15`, one model at a time, and time ten stretches first. The pilot's
  speed suggests about four hours in total.

**For the plans that follow:** automatic captions from before 2026 usually have no punctuation (48 of 61 tracks, against 2 of 94 from 2026), which matters
for Plans 24 and 25. Three Chinese catalogue channels (`lazy-chinese`, `xiaolin-shuo-finance`, `zaobao`) answer 404, and `radio-canada-info` does not resolve.
