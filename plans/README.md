# Roadmap

Open work only. Each numbered plan can be carried out in one focused development session, or a few.
A completed plan is deleted once anything lasting in it has moved into [`docs/`](../docs/). Git
history keeps the full text, and numbers are not reused: Plans 01–08, 19–24 and 28 are completed work.

The open plans were renumbered in December 2026 to follow the order of work. Old commits and reports use the old
numbers: 09→28, 10→29, 11→26, 12→27, 13→33, 14→24 and 32, 15→31, 16→30, 17→23 and 25, 18→34.

Where things stand: a multilingual corpus with morphological retrieval, a versioned library, CLI and
HTTP service, a packaged React player, lazily cached translation with word alignment, and an opt-in
audio cache. It is in real use behind Acervo's article examples. The remaining work is measurement,
quality and scale. Why the system is shaped as it is lives in [`docs/design.md`](../docs/design.md),
hosting in [`docs/hosting.md`](../docs/hosting.md), catalogues in
[`docs/channel-catalogues.md`](../docs/channel-catalogues.md), and measured evidence in
[`experiments/index.md`](../experiments/index.md).

## How to use these plans

1. Take an item whose dependencies are complete. "Needs the owner" in the table below says whether
   it can run unattended.
2. Re-read the named current implementation and any linked experiment before editing code.
3. Keep optional heavyweight capabilities behind extras and preserve the no-model baseline.
4. Implement the whole acceptance boundary; do not silently leave a partial public contract.
5. Run the plan's verification and update its status and this index in the same change. When the
   plan is complete, move what is lasting into `docs/` and delete it in that same change; a later
   owner review or curation pass is not a reason to keep a finished plan open.

Besides each plan's own checks, run the standard Python tests, the web tests and the production web
build whenever a session touches those surfaces. Documentation-only and isolated experiment
sessions need only the checks relevant to what they changed.

## Pragmatism rule

Prefer the smallest implementation that enables a useful product path or a meaningful experiment.
Do not add abstractions, policy engines, validation layers, background infrastructure, compatibility
machinery, or configurable knobs in anticipation of needs that have not appeared. Start with a
clear baseline, measure it, and expand it only when the next experiment or integration requires it.

Where a plan names a library or model, that is a researched starting point with its licensing and
cost noted, not a commitment. Confirm the current state of the tool when the session begins, and
record the decision either way.

Keep secrets out of Git. Treat large or copyrighted inputs cautiously, but do not impose blanket
publication bans: small fixtures, derived data, labels, reports, and model artifacts may be tracked
when their license permits it and doing so materially improves reproducibility.

Statuses are `Planned`, `In progress`, `Blocked`, `Waiting` (for a stated trigger), `Optional`, `Shelved`, and `Later`. Experimental decision gates can finish with a
documented negative result; they do not have to justify shipping a model.

## Open plans

In the order of work. Everything serves one path: a video's captions are cut into **passages** (25), more
videos give more to choose from (every update now adds some), search **ranks** them (27, 33, measured by 26), and the player shows the chosen
one in time with the voice. The captions are YouTube's automatic ones, except in Chinese (35):
[the experiment behind this](../experiments/caption-sources/README.md).

**Next: Plan 25, or Plan 32 as soon as updates take too long** (see "Waiting for the owner").

| Plan | Status | Depends on | Needs the owner | Outcome |
| --- | --- | --- | --- | --- |
| [25 · Passage comparison](25-passage-extraction-comparison.md) | **Next** | — | Yes: blind judging | Whether a model cuts passages better than the rules. |
| [26 · Evaluation and labels](26-evaluation-labeling-and-llm-judge.md) | Planned | Best after 25's pilot | Yes: labels | Judged clips to measure search with, shared with Acervo. |
| [27 · Ranking and diversity](27-ranking-features-and-diversification.md) | Planned | 26 | No | Better clips in the top 20, with an explainable score. |
| [29 · Forced alignment](29-forced-alignment.md) | Shelved | — | Yes: listening | Word times for captions that have none. Automatic captions have them. |
| [30 · Deployment portability](30-deployment-portability.md) | Planned | — | For the NAS measurement | Audio and alignment work on the server within fixed limits. |
| [31 · Release and public evidence](31-release-and-public-evidence.md) | Planned | — | Little | Documentation, licenses and reports ready for the public. |
| [32 · Incremental indexing](32-incremental-background-indexing.md) | Waiting | — | No | Only changed videos are indexed. Start when a rebuild takes about 30 minutes on the server, which is expected within weeks of deploying 0.7.0, or before Plan 35. |
| [33 · Learned reranker](33-learned-multilingual-reranker.md) | Optional | 26, 27 | No | A neural ranker, only if Plan 27 leaves good clips outside the top 20. |
| [34 · Target-language speech spans](34-target-language-speech-spans.md) | Waiting | — | Partly | Finding the speech in the target language. The first step of Plan 35. |
| [35 · Chinese speech recognition](35-chinese-speech-recognition.md) | Waiting | 32, 34 | Yes: about 40 clips | Chinese videos without captions can be used. |

## Waiting for the owner

**Version 0.7.0 is not tagged or deployed**; Acervo runs 0.6.1. It holds two changes: automatic captions with better passage cuts, and
a corpus that grows by itself. Remove this section when the steps are done.

1. Commit, tag `v0.7.0` and push the tag. GitHub then builds the release files.
2. In the Acervo repository, put the version, the tag, the file names and the checksums from the release's `SHA256SUMS` into
   `deploy/acervo/speech/pin.json`, and deploy Acervo as usual.
3. Before the first update, count how many of Acervo's Spanish words have a clip. In December 2026, 617 of 957 had none.
4. Rebuild the index on the server. Clip search is unavailable until this finishes:

   ```bash
   docker exec acervo-speech-retrieval-1 speech-retrieval reindex
   ```

5. In Acervo, press **Update now** in Settings ▸ Clips, or wait for the nightly update. It also fetches automatic captions for the 67 videos that still use
   creator captions (58 Spanish, 7 English, 2 Russian); until then they are missing from search.
6. Turn on channels for the languages you need in Settings ▸ Clips, those you are learning first. The server keeps its own channel lists, so the
   release does not enable any. All enabled languages share the 100 new videos a night.
7. For Chinese, add the five new channels (Settings ▸ Clips ▸ Add a channel also works, but cannot set the region), and turn off Mandarin Corner,
   PeggyTeachesChinese and 木曜4超玩, which have no Chinese captions:

   ```bash
   add() { docker exec acervo-speech-retrieval-1 speech-retrieval channels add --language zh --enabled "$@"; }
   add --section mainland_conversation_and_vlogs --id mediastorm --name "Mediastorm影视飓风" --url https://www.youtube.com/@mediastorm6801/videos --region CN
   add --section mainland_conversation_and_vlogs --id chef-wang --name "Chef Wang 美食作家王刚" --url https://www.youtube.com/@chefwang/videos --region CN
   add --section mainland_conversation_and_vlogs --id mr-wildman --name "野人一夫 Mr. Wildman" --url https://www.youtube.com/@wildmanyif/videos
   add --section taiwan_conversation_and_life --id dodo-men-podcast --name "跳脫Do式圈" --url https://www.youtube.com/@TheDoDoMenPodcast/videos --region TW
   add --section science_education_and_knowledge --id xiaoningzi-xnz --name "小宁子 XNZ" --url https://www.youtube.com/@xnzxnz/videos
   ```

What to expect: at least 192 of the 412 clips that Acervo had stored on 25 December 2026 lose their passage and use the saved video and time instead
([evidence](../experiments/passage-fixes/README.md)). Clips saved since then from videos with creator captions do too.

Then watch two things:

- **How long an update takes on the server.** A rebuild took 192 seconds for 215 videos with 0.6.1, about three times slower than the laptop.
  At about 30 minutes, possibly after a week or two, updates are too slow, so do this one first: [Plan 32](32-incremental-background-indexing.md).
- **Whether the corpus helps.** When Spanish has 500 videos, count the words without a clip again. If rare words still have too few, raise
  `SPEECH_RETRIEVAL_TARGET_VIDEOS`; it continues from what is there.

## Sequencing

**Passages before labels.** A passage's ID is made from its times and text, so changing where passages are
cut discards the labels, features and alignments attached to the old ones. So it is best to finish Plan 25's
pilot before collecting several hundred labels.

**Labels before ranking.** Plans 27 and 33 cannot show that they help without Plan 26. Plan 27 ships with
text and metadata features alone, and none that needs audio. The human-only held-out set remains the headline evaluation.

**Faster indexing follows more videos.** Since 0.7.0 updates add up to 100 videos a night, and each one rebuilds the whole
index. Plan 32 waits only until that is slow.

**Plan 30 loses its urgency** with Plan 29 shelved: only alignment and Plan 35 need audio on the server.
