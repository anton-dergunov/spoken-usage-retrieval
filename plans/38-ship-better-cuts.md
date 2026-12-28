# Plan 38: Ship the better cuts

**Status:** In progress. The method is chosen, checked ([report](../experiments/better-cuts/README.md)) and in the code, released as version 0.10.0. Left: the first update on the server and its time (step 7), then this plan is deleted.

**Depends on:** nothing. It comes before Plan 26, because new cuts give passages new IDs and would throw away labels collected earlier.

**Needs the owner:** no.

## Outcome

Passages that start and end where a sentence does, also where captions have no punctuation. The methods are chosen and measured in
[the passage experiment](../experiments/passage-extraction/README.md); this plan brings them into the product and releases it.

| Captions | Today | New | Good passages, today → new |
| --- | --- | --- | --- |
| Without punctuation | Rules | SaT + pause | 17% → 88% (owner) |
| Chinese | Rules | SaT + pause | 23% → 80% (Sonnet) |
| With punctuation | Rules | Rules, but a pause never cuts | 38% → 63% where the two differ (owner) |

**No audio, at any point.** SaT reads the caption text. The pauses come from the times in the same caption file.

## Decisions

- **Rather a bit more than less, but not at any price.** The owner wants the word in its context: one or two complete sentences, about 15 words as a guide and up to about 25. Never cut more tightly to gain a point in a score.
  Made exact by the owner on 28 December 2026: a passage that is unclear or too short is about twice as bad as one with too much in it. A short extra sentence on the same subject is fine. A long one, or one about something else, is still a fault.
- **Which way for which captions**, from step 2:

  | Captions | Cut by | Settings |
  | --- | --- | --- |
  | Punctuated, not Chinese | Rules, a pause never cuts | none |
  | Without punctuation | SaT + pause, step 384 | `experiments/better-cuts/tuning-384.json` |
  | Chinese | SaT + pause, step 384 | the pilot's `tuning.json`, with SaT's threshold 0.25 |
  | Arabic and Thai without punctuation | SaT + pause, step 256 | the pilot's `tuning.json` |
  | Any, without the model | Today's rules | none |

- **Short sentences are joined by default**: a passage under 8 words takes a neighbour, up to 25 words together (`join_below=8`). A passage that begins inside a sentence, because a limit cut there, is never put in front of another one (`join_torn=False`).
  **Not where the model cut captions without punctuation** (step 5): there the neighbour is often a badly cut piece itself. Chinese keeps the joining.
- **The model runs only where it is needed**: captions without punctuation, and Chinese. With punctuation its extra gain is open (+6 points, −19 to 31).
- **Without the model everything still works.** It is an optional extra, downloaded only by an explicit command, like Stanza. Without it the rules run, and the status and build report say so.
- **Chinese ships on Sonnet's judgement.** The owner decided this on 27 December 2026; the report gives the reasons.

## Steps

1. ✅ **Speed on the DS923+.** `sat-12l-sm` stays: 4.9 seconds per block, 1.3 GB with 4 texts at once, 2 threads. `sat-3l-sm` is four times as fast but loses too much (F1 0.674 instead of 0.723).
   With step 384 the first full build needs about 1.7 hours for the model, and 100 new videos 32 minutes (Spanish without punctuation) to 72 minutes (Chinese).
2. ✅ **Four tests before the product**, 28 December 2026. The rules were fixed before any result.
   - **a. The larger step in every language.** The model beats the rules in all 18 languages. Step 384 costs at most 0.012 in F1, except in Arabic (0.027), which keeps 256. Thai could not be tested and keeps 256.
   - **b. The larger step in Chinese.** +2.7 points for 384, interval −4.3 to 9.8, on 206 clips. The limit was −10, so Chinese moves to 384.
   - **c. Short sentences.** "Join all" is 7.1 points ahead of today, interval −1.7 to 16.6. The limit was −5, so it ships. "Join gently" (up to 15 words) was not 10 points better.
   - **d. Torn-off ends**, an idea from test c, tested on 120 clips from other videos. Not putting the end of a cut sentence in front of the next one is 46.7 points better where it matters (interval 36.3 to 57.1), which is for 2.8% of the words. It ships.
3. ✅ **The method is in the product**, 28 December 2026: `sentence_cuts.py` holds the cuts and the tuned numbers, `sentence_model.py` runs the model. On 887 videos in 19 languages the product cuts exactly as tested, with one repair
   (section 8 of the report): a sound label like `[música]` no longer leads speech that comes after a silence. As tested, 0.8% of the clips would have begun with a label and then silence, at worst 33 seconds of it.
4. ✅ **SaT's scores are kept** in `derived/sentence_scores.sqlite3`, one row per caption track, valid for the text that was read, the step and the model's version. The index records the model, so adding or removing it causes one full build that names the reason.
   Search goes on during the first long build. After a build the service holds about 60 MB more than before, not the 1.3 GB of the model.
5. ✅ **English, Russian and joining, judged by Sonnet**, 28 December 2026 (section 9 of the report). The rules were fixed before any clip was drawn.
   - **English and Russian keep the model**: +71.3 points (57.0 to 86.3) and +46.9 (30.8 to 61.9) against the rules, 40 clips each. Half of them are real captions without punctuation, the others had theirs removed.
   - **Chinese keeps the joining**: +8.1 points (−1.9 to 19.2), 80 clips.
   - **Joining is off where the model cuts captions without punctuation**: −2.8 points (−16.0 to 10.8) on 80 Spanish clips. This is close to a tie; the rule decided it. 80 clips instead of the planned 40, because the effect is small.
6. ✅ **Update** `docs/design.md` (segmentation), `docs/hosting.md` (the extra, its size, memory and download) and the changelog, and release. Acervo's image needs the extra and the model.
7. **After the release**, set `SPEECH_RETRIEVAL_TARGET_VIDEOS=1500` on the server (decided by the owner; 500 today). On 28 December 2026 the owner also chose 200 new videos a night and to switch on the starter channels of all 19 languages. It follows this plan because older videos are the ones without punctuation.

## What it costs

- **Changed passages get new IDs.** Clips stored in Acervo keep their text and times, but some lose the link to their passage, and their word alignment is made again. After version 0.7.0 this was 192 of 412. Count it before the release.
- The first update on the server is a full build with the model. It takes about 1.7 hours for the model plus about 6 minutes for the index. Search works meanwhile.

## Done when

- The limits hold, all words are kept in order, and passages of captions with punctuation change only where a pause cut or where a short sentence was joined.
- An incremental update gives the same rows as a full build, with and without the model.
- Twenty passages of each language are read by hand after a real update.
- The server has done one update with the new version, and its time is written down.
