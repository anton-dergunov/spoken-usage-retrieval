# Plan 38: Ship the better cuts

**Status:** In progress. Speed and a first way of joining short sentences are measured ([report](../experiments/better-cuts/README.md)). Next, in a fresh session: the three tests of step 2, then step 3.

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

- **Rather a bit more than less.** The owner wants the word in its context: one or two complete sentences, about 15 words as a guide. Never cut more tightly to gain a point in a score.
  On 28 December 2026 the owner added: an extra complete sentence is better than a missing one. So in a close case the way that keeps more wins, up to about 25 words (in the pilot only 10 of 32 passages with 29 words or more were good).
- **The model runs only where it is needed**: captions without punctuation, and Chinese. With punctuation its extra gain is open (+6 points, −19 to 31).
- **Without the model everything still works.** It is an optional extra, downloaded only by an explicit command, like Stanza. Without it the rules run, and the status and build report say so.
- **Chinese ships on Sonnet's judgement.** The owner decided this on 27 December 2026; the report gives the reasons.

## Steps

1. ✅ **Speed on the DS923+.** `sat-12l-sm` stays: 4.9 seconds per block, 1.3 GB with 4 texts at once, 2 threads. `sat-3l-sm` is four times as fast but loses too much (F1 0.674 instead of 0.723). In Spanish, steps of 384 tokens
   instead of 256 save a quarter of the work at the same quality. With 256 for Chinese and 384 elsewhere the first full build needs about 2.2 hours for the model, and 100 new videos 32 minutes (Spanish without punctuation) to 101 minutes (Chinese).
2. **Three tests before the product.** None needs the owner or YouTube. The rules below are fixed now, before any result.
   - **a. The larger step in every language, without a judge.** Remove punctuation and capitals, and compare the cuts of both steps, and of today's rules, with the real sentence ends. Earlier experiments left punctuated captions in 18 of the 19
     languages, also 13 Chinese videos; most languages have 6 to 10 videos. A language keeps 256 if F1 falls by more than 0.02. Thai has none, so it keeps 256. This also shows for the first time whether the model beats the rules
     in each language. Where it does not, the language keeps the rules.
   - **b. The larger step in Chinese, judged by Sonnet.** 120 clips where the two steps differ, from the learner channels on the server, with 10 wrong cuts as a check. Chinese moves to 384 if the interval of the difference (384 minus 256) stays above −10 points
     and test a does not speak against it. That would save 29 minutes per 100 Chinese videos and half an hour of the first build.
   - **c. Short sentences, again.** The first test compared today's joining with "a passage under 8 words takes a neighbour": +10.8 points, interval −0.8 to 22.5. Now three ways, on 120 Spanish clips from videos that were not used:
     today; the same joining as before ("join all"); and "join gently", only where both together have at most 15 words, so that long sentences stay alone.
     - The judge is told what the owner wants: an extra complete sentence is no fault, a missing one is, and beyond about 25 words a passage is too long. **This prompt is checked first** on the 40 clips that the owner judged in the pilot.
       It is used only if it agrees with the owner at kappa 0.6 or more (0.66 with the old prompt) and refuses at least 8 of 10 wrong cuts. Tests b and c both use it. If it fails, both use the prompt of the first test.
     - **"Join all" ships if it is ahead of today and the interval stays above −5 points**, since it keeps more. "Join gently" replaces it only if it beats "join all" by 10 points or more and that interval is above zero. If "join all" fails, "join gently"
       ships by the same rule against today. Otherwise today's joining stays.
     - It must be decided before the release, because it changes IDs too. The code is an option of `segment_payload` (`join_below`), off by default.
3. **Move the method into the product.** `cut_by_scores`, `required_cuts`, `pause_strength`, `fused_scores`, `model_text` and `is_punctuated` go from `experiments/passage-extraction/passages.py` to `src/speech_retrieval/`; the experiment
   imports them from there. `segment_payload` already takes a `split`. Settings come from `experiments/better-cuts/tuning-384.json`; a language with steps of 256 uses the pilot's `tuning.json`. Chinese uses SaT's threshold as described there.
   The extra must ask for `tokenizers<1`, or `wtpsplit-lite` does not start.
4. **Keep SaT's scores.** Store them per caption track in `derived/`, under the checksum of the captions and the model's version. Otherwise each full rebuild, which every change of the indexing code causes, runs the model over the whole corpus.
   Add the new module to `INDEXING_MODULES`, and record the method in the index.
5. **Check English and Russian with Sonnet**, about 40 clips each, new cuts against today's. The server has no such track without punctuation, but earlier experiments left 6 English and 13 Russian videos without it: look at them first, and use them for
   half of the clips. Only what they cannot supply comes from tracks whose punctuation was removed, and the report says so. A language where the new cuts are worse keeps the rules.
6. **Update** `docs/design.md` (segmentation), `docs/hosting.md` (the extra, its size, memory and download) and the changelog, and release. Acervo's image needs the extra and the model.
7. **After the release**, set `SPEECH_RETRIEVAL_TARGET_VIDEOS=1500` on the server (decided by the owner; 500 today). At 100 new videos a night for four languages that is about six weeks. It follows this plan because older videos are the ones without punctuation.

## What it costs

- **Changed passages get new IDs.** Clips stored in Acervo keep their text and times, but some lose the link to their passage, and their word alignment is made again. After version 0.7.0 this was 192 of 412. Count it before the release.
- The first update on the server is a full build with the model. It takes about 2.2 hours for the model (1.7 if Chinese moves to the larger step) plus about 6 minutes for the index. Search works meanwhile.

## Done when

- The limits hold, all words are kept in order, and passages of captions with punctuation change only where a pause cut or, if step 2 ships, where a short sentence was joined.
- An incremental update gives the same rows as a full build, with and without the model.
- Twenty passages of each language are read by hand after a real update.
- The server has done one update with the new version, and its time is written down.
