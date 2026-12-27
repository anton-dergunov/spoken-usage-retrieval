# Plan 38: Ship the better cuts

**Status:** Planned, next.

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

1. **Speed first, on the DS923+.** Time `sat-12l-sm` on its processor for a few hours of captions, with 2 threads, and note the memory. Do the same with `sat-3l-sm`, and score it on the known sentence ends (`stage_tune`).
   Take the small one if the large one adds more than about an hour to a night with 100 new videos and the small one loses little. The server has 20 GB of memory, about 14 of them free.
2. **Settle the very short sentences.** 47% of the passages in punctuated Spanish have fewer than 6 words, and the owner accepted 2 of 10 passages that short. Compare today's joining (under 4 words, and only where no sentence ended) with
   joining a short sentence to its neighbour up to about 8 words, never over a change of speaker other than a question and its answer. Sonnet judges about 60 Spanish clips, with the prompt of the experiment changed in one point: a passage may begin
   with a conjunction. Ship it if it wins by 10 points or more and the interval excludes zero. It must be decided now, because it changes IDs too.
3. **Move the method into the product.** `cut_by_scores`, `required_cuts`, `pause_strength`, `fused_scores`, `model_text` and `is_punctuated` go from `experiments/passage-extraction/passages.py` to `src/speech_retrieval/`; the experiment
   imports them from there. `segment_payload` already takes a `split`. Settings come from `tuning.json`; Chinese uses SaT's threshold as described in the report.
4. **Keep SaT's scores.** Store them per caption track in `derived/`, under the checksum of the captions and the model's version. Otherwise each full rebuild, which every change of the indexing code causes, runs the model over the whole corpus.
   Add the new module to `INDEXING_MODULES`, and record the method in the index.
5. **Check English and Russian with Sonnet**, about 40 clips each, new cuts against today's. Take the captions from the production server, not from YouTube. A language where the new cuts are worse keeps the rules.
6. **Update** `docs/design.md` (segmentation), `docs/hosting.md` (the extra, its size, memory and download) and the changelog, and release. Acervo's image needs the extra and the model.
7. **After the release**, set `SPEECH_RETRIEVAL_TARGET_VIDEOS=1500` on the server (decided by the owner; 500 today). At 100 new videos a night for four languages that is about six weeks. It follows this plan because older videos are the ones without punctuation.

## What it costs

- **Changed passages get new IDs.** Clips stored in Acervo keep their text and times, but some lose the link to their passage, and their word alignment is made again. After version 0.7.0 this was 192 of 412. Count it before the release.
- The first update on the server is a full build with the model. Tell the owner how long it will take, from step 1.

## Done when

- The limits hold, all words are kept in order, and passages of captions with punctuation change only where a pause cut or, if step 2 ships, where a short sentence was joined.
- An incremental update gives the same rows as a full build, with and without the model.
- Twenty passages of each language are read by hand after a real update.
- The server has done one update with the new version, and its time is written down.
