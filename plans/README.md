# Roadmap

Open work only. Each numbered plan can be carried out in one focused development session, or a few.
A completed plan is deleted once anything lasting in it has moved into [`docs/`](../docs/). Git
history keeps the full text, and the numbers are not reused: a reference to Plans 01–08 inside an open
plan points at completed work.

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

Statuses are `Planned`, `In progress`, and `Blocked`. Experimental decision gates can finish with a
documented negative result; they do not have to justify shipping a model.

## Open plans

In the recommended order. The numbers are only names. Everything serves one path: a video's captions are
cut into **passages** (17), more videos give more to choose from (14), search **ranks** them (12, 13,
measured by 11), and the player shows the chosen one **in time with the voice** (10). Plan 09 says how far
the captions can be trusted.

| Order | Plan | Status | Depends on | Needs the owner | Outcome |
| --- | --- | --- | --- | --- | --- |
| 1 | [17 · Passage extraction](17-passage-extraction-comparison.md), stage 1 | Planned | — | No | Known defects in where passages start and end are fixed. |
| 2 | [14 · Growing the corpus](14-incremental-background-indexing.md), part A | Planned | — | How much to download | Updates add older videos too, and deleted videos leave search. |
| 3 | [17 · Passage extraction](17-passage-extraction-comparison.md), stages 2–3 | Planned | Stage 1 | Yes: blind judging | Whether a model cuts passages better than the rules. |
| 4 | [11 · Evaluation and labels](11-evaluation-labeling-and-llm-judge.md) | Planned | 17 | Yes: labels | Judged clips to measure search with, shared with Acervo. |
| 5 | [12 · Ranking and diversity](12-ranking-features-and-diversification.md) | Planned | 11 | No | Better clips in the top 20, with an explainable score. |
| Any time | [09 · Caption reliability](09-audio-and-caption-reliability.md) | In progress | — | Yes: listening | How often captions are wrong, for each kind of caption. The pilot must be repeated. |
| 6 | [10 · Forced alignment](10-forced-alignment.md) | In progress | 16 on the server | Yes: listening | Words highlighted as they are spoken, for authored captions. Not connected to the product yet. |
| 7 | [16 · Deployment portability](16-deployment-portability.md) | Planned | — | For the NAS measurement | Audio and alignment work on the server within fixed limits. |
| 8 | [15 · Release and public evidence](15-release-and-public-evidence.md) | Planned | — | Little | Documentation, licenses and reports ready for the public. |
| On a trigger | [14 · Incremental indexing](14-incremental-background-indexing.md), part B | Planned | — | No | Only changed videos are indexed. Start when a rebuild takes about 30 minutes on the server. |
| On a trigger | [13 · Learned reranker](13-learned-multilingual-reranker.md) | Planned, optional | 12 | No | A neural ranker, only if Plan 12 leaves good clips outside the top 20. |
| Paused | [18 · Target-language speech spans](18-target-language-speech-spans.md) | Paused | — | Partly | Finding the target language by ear in videos without usable captions. |

## Sequencing

**Passages before labels.** A passage's ID is made from its times and text, so changing where passages are
cut discards the labels, features and alignments attached to the old ones. Plan 17's stage 1 therefore comes
before Plan 11, and it is best to finish stage 2 as well before collecting several hundred labels.

**Labels before ranking.** Plans 12 and 13 cannot show that they help without Plan 11. Plan 12 ships with
text and metadata features alone; Plan 09's acoustic features and Plan 10's coverage are optional later
inputs. The human-only held-out set remains the headline evaluation.

**Growth before infrastructure.** More videos can give clips to words that have none, while incremental
indexing gives the user nothing until rebuilding is slow. That is why Plan 14 is split.

**Plans 10 and 16 go together.** Plan 10 can be finished locally, but production has no audio, ffmpeg or
alignment packages. The container part of Plan 16 that Plan 10 needs comes with it; the rest can wait.
