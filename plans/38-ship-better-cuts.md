# Plan 38: Ship the better cuts

**Status:** In progress. Steps 1 and 2 are measured ([report](../experiments/better-cuts/README.md)); step 3 is next.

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
- **The model runs only where it is needed**: captions without punctuation, and Chinese. With punctuation its extra gain is open (+6 points, −19 to 31).
- **Without the model everything still works.** It is an optional extra, downloaded only by an explicit command, like Stanza. Without it the rules run, and the status and build report say so.
- **Chinese ships on Sonnet's judgement.** The owner decided this on 27 December 2026; the report gives the reasons.

## Steps

1. ✅ **Speed on the DS923+.** `sat-12l-sm` stays: 4.9 seconds per block, 1.3 GB with 4 texts at once, 2 threads. It reads in steps of 384 tokens, Chinese in steps of 256. The first full build needs about 2.2 hours for the model,
   and 100 new videos take 32 minutes (Spanish without punctuation) to 101 minutes (Chinese). `sat-3l-sm` is four times as fast but loses too much (F1 0.674 instead of 0.723).
2. ✅ **Very short sentences: not shipped as tested.** Joining a passage under 8 words to its neighbour won by 10.8 points, but the interval (−0.8 to 22.5) includes zero. **Open for the owner:** test a better rule on new clips, which
   leaves long sentences alone, or keep today's joining. It must be decided before the release, because it changes IDs too. The code is an option of `segment_payload` (`join_below`), off by default.
3. **Move the method into the product.** `cut_by_scores`, `required_cuts`, `pause_strength`, `fused_scores`, `model_text` and `is_punctuated` go from `experiments/passage-extraction/passages.py` to `src/speech_retrieval/`; the experiment
   imports them from there. `segment_payload` already takes a `split`. Settings come from `experiments/better-cuts/tuning-384.json`; Chinese keeps the pilot's `tuning.json` with SaT's threshold as described there.
   The extra must ask for `tokenizers<1`, or `wtpsplit-lite` does not start.
4. **Keep SaT's scores.** Store them per caption track in `derived/`, under the checksum of the captions and the model's version. Otherwise each full rebuild, which every change of the indexing code causes, runs the model over the whole corpus.
   Add the new module to `INDEXING_MODULES`, and record the method in the index.
5. **Check English and Russian with Sonnet**, about 40 clips each, new cuts against today's. A copy of the server's captions is in `data/experiments/better-cuts/server`. It has no English or Russian track without punctuation, so
   half of the clips have it removed, and the report says that this is a simulation. A language where the new cuts are worse keeps the rules.
6. **Update** `docs/design.md` (segmentation), `docs/hosting.md` (the extra, its size, memory and download) and the changelog, and release. Acervo's image needs the extra and the model.
7. **After the release**, set `SPEECH_RETRIEVAL_TARGET_VIDEOS=1500` on the server (decided by the owner; 500 today). At 100 new videos a night for four languages that is about six weeks. It follows this plan because older videos are the ones without punctuation.

## What it costs

- **Changed passages get new IDs.** Clips stored in Acervo keep their text and times, but some lose the link to their passage, and their word alignment is made again. After version 0.7.0 this was 192 of 412. Count it before the release.
- The first update on the server is a full build with the model. It takes about 2.2 hours for the model plus about 6 minutes for the index. Search works meanwhile.

## Done when

- The limits hold, all words are kept in order, and passages of captions with punctuation change only where a pause cut or, if step 2 ships, where a short sentence was joined.
- An incremental update gives the same rows as a full build, with and without the model.
- Twenty passages of each language are read by hand after a real update.
- The server has done one update with the new version, and its time is written down.
