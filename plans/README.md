# Roadmap

Open work only. Each numbered plan can be carried out in one focused development session, or a few.
A completed plan is deleted once anything lasting in it has moved into [`docs/`](../docs/). Git
history keeps the full text, and numbers are not reused: Plans 01–08, 19–24, 28 and 32 are completed work.

The open plans were renumbered in December 2026 to follow the order of work. Old commits and reports use the old
numbers: 09→28, 10→29, 11→26, 12→27, 13→33, 14→24 and 32, 15→31, 16→30, 17→23 and 25, 18→34. Plan 36 was the second half of 32.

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

**Next: Plan 37**, a small one that makes the highlight follow the voice in Chinese. Plan 25 follows. More Chinese, which is Plans 36, 34 and 35, waits until the server
has about 250 Chinese videos.

| Plan | Status | Depends on | Needs the owner | Outcome |
| --- | --- | --- | --- | --- |
| [25 · Passage comparison](25-passage-extraction-comparison.md) | Planned | — | Yes: blind judging | Whether a model cuts passages better than the rules. |
| [26 · Evaluation and labels](26-evaluation-labeling-and-llm-judge.md) | Planned | Best after 25's pilot | Yes: labels | Judged clips to measure search with, shared with Acervo. |
| [27 · Ranking and diversity](27-ranking-features-and-diversification.md) | Planned | 26 | No | Better clips in the top 20, with an explainable score. |
| [29 · Forced alignment](29-forced-alignment.md) | Waiting | 35, 36 | No | Better word times for videos we recognize ourselves, if they need them. |
| [30 · Deployment portability](30-deployment-portability.md) | Planned | — | For the NAS measurement | Audio and alignment work on the server within fixed limits. |
| [31 · Release and public evidence](31-release-and-public-evidence.md) | Planned | — | Little | Documentation, licenses and reports ready for the public. |
| [33 · Learned reranker](33-learned-multilingual-reranker.md) | Optional | 26, 27 | No | A neural ranker, only if Plan 27 leaves good clips outside the top 20. |
| [34 · Target-language speech spans](34-target-language-speech-spans.md) | Waiting | — | Partly | Finding the speech in the target language. The first step of Plan 35. |
| [35 · Chinese speech recognition](35-chinese-speech-recognition.md) | Waiting | 34, 36 | No: metrics | Chinese videos without captions can be used. |
| [36 · Job queue](36-job-queue.md) | Waiting | — | No | Long jobs survive a restart and are done once. Needed by 35. |
| [37 · Caption line times](37-caption-line-times.md) | **Next** | — | No | The highlight follows the voice in Chinese clips. |

## Watching the corpus grow

Version 0.7.0 went live on 26 December 2026. Its first update took 26 minutes and added 100 videos (34 English, 33 Spanish, 33 Chinese). It
also switched 63 older videos to automatic captions. YouTube refused nothing. The index then held 311 videos. Three things to watch:

- **How long indexing takes on the server.** A rebuild took 4 minutes for these 311 videos, and until version 0.9.0 each night added about 1.5 minutes.
  From the second update with 0.9.0 on, it should stay near 1.5 minutes for 100 new videos. That is an estimate: read `summary.index.seconds` in
  `GET /api/v1/corpus/operations` and write the measured time here. Downloading them takes far longer, about 13 minutes or more.
- **Whether the corpus helps.** Before 0.7.0, 340 of Acervo's 957 Spanish words had a clip. When Spanish has 500 videos, search again for the other 617 and count
  (Acervo searches only once, when a word is saved). If rare words still have too few passages, raise `SPEECH_RETRIEVAL_TARGET_VIDEOS`; it continues from what is there.

- **Whether Chinese is ready for its own recognition.** At about 250 Chinese videos, expected in early January 2027, count the words without a clip again and start Plan 36. On
  26 December 2026, 30 videos gave a clip to 80% of the 517 starter words.

## Sequencing

**Passages before labels.** A passage's ID is made from its times and text, so changing where passages are
cut discards the labels, features and alignments attached to the old ones. So it is best to finish Plan 25's
pilot before collecting several hundred labels.

**Labels before ranking.** Plans 27 and 33 cannot show that they help without Plan 26. Plan 27 ships with
text and metadata features alone, and none that needs audio. The human-only held-out set remains the headline evaluation.

**The queue before Chinese speech.** Recognizing one video takes a long time and must be done once, so Plan 36 comes before
Plan 35. All other work does without it.

**Plan 30 is needed only for Chinese:** alignment and Plan 35 are the only work that needs audio on the server.
