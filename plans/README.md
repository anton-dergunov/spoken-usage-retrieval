# Roadmap

Open work only. Each numbered plan can be carried out in one focused development session, or a few.
A completed plan is deleted once anything lasting in it has moved into [`docs/`](../docs/). Git
history keeps the full text, and numbers are not reused: Plans 01–08 and 19–22 are completed work.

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

Statuses are `Planned`, `In progress`, `Blocked`, `Waiting` (for a stated trigger), `Optional`, and `Later`. Experimental decision gates can finish with a
documented negative result; they do not have to justify shipping a model.

## Open plans

In the order of work. Everything serves one path: a video's captions are cut into **passages** (23, 25), more
videos give more to choose from (24), search **ranks** them (27, 33, measured by 26), and the player shows the chosen
one **in time with the voice** (29). Plan 28 decides whose captions to use.

**Next: Plan 28.** It is small, and its result decides how the indexing plans continue. Plan 23 is useful either way and
can be done before or beside it. Plans 24, 25, 29, 32 and 34 wait for the result.

| Plan | Status | Depends on | Needs the owner | Outcome |
| --- | --- | --- | --- | --- |
| [23 · Passage fixes](23-passage-fixes.md) | Planned | — | No | Known defects in where passages start and end are fixed. |
| [24 · Download more videos](24-corpus-growth.md) | Planned | 28, best after 23 | Which languages are on | About 250 videos per language, and deleted videos leave search. |
| [25 · Passage comparison](25-passage-extraction-comparison.md) | Planned | 23, 28 | Yes: blind judging | Whether a model cuts passages better than the rules. |
| [26 · Evaluation and labels](26-evaluation-labeling-and-llm-judge.md) | Planned | 23, best after 25's pilot | Yes: labels | Judged clips to measure search with, shared with Acervo. |
| [27 · Ranking and diversity](27-ranking-features-and-diversification.md) | Planned | 26 | No | Better clips in the top 20, with an explainable score. |
| [28 · Which captions to trust](28-which-captions-to-trust.md) | **In progress**, waiting for the owner's labels | — | Yes: about 150 clips | A choice per language: YouTube's automatic captions, or our own speech recognition. |
| [29 · Forced alignment](29-forced-alignment.md) | Waiting | 28 | Yes: listening | Words highlighted as they are spoken. Not needed if automatic captions are used. |
| [30 · Deployment portability](30-deployment-portability.md) | Planned | — | For the NAS measurement | Audio and alignment work on the server within fixed limits. |
| [31 · Release and public evidence](31-release-and-public-evidence.md) | Planned | — | Little | Documentation, licenses and reports ready for the public. |
| [32 · Incremental indexing](32-incremental-background-indexing.md) | Waiting | 28 | No | Only changed videos are indexed. Start when a rebuild takes about 30 minutes on the server, or first of all if we recognize speech ourselves. |
| [33 · Learned reranker](33-learned-multilingual-reranker.md) | Optional | 26, 27 | No | A neural ranker, only if Plan 27 leaves good clips outside the top 20. |
| [34 · Target-language speech spans](34-target-language-speech-spans.md) | Waiting | 28 | Partly | Finding the speech in the target language. The first step if we recognize speech ourselves. |

## Sequencing

**Captions before everything built on them.** If YouTube's automatic captions are good enough, the order below stands
and Plans 29 and 34 are shelved. If not, the order becomes: measure the NAS, incremental indexing (32), speech in the target
language (34), our own recognition, comparison with YouTube's captions, and alignment (29) if needed. Labels and ranking come last in both
cases. The full reasoning is in [Plan 28](28-which-captions-to-trust.md).

**Passages before labels.** A passage's ID is made from its times and text, so changing where passages are
cut discards the labels, features and alignments attached to the old ones. Plan 23 therefore comes before Plan 26,
and it is best to finish Plan 25's pilot as well before collecting several hundred labels.

**Labels before ranking.** Plans 27 and 33 cannot show that they help without Plan 26. Plan 27 ships with
text and metadata features alone; signals that need audio are optional later inputs. The human-only held-out set remains the headline evaluation.

**More videos before faster indexing.** More videos can give clips to words that have none, while incremental
indexing gives the user nothing until rebuilding is slow. So Plan 24 comes early and Plan 32 waits, unless we recognize speech ourselves.

**Plans 29 and 30 go together.** Plan 29 can be finished locally, but production has no audio, ffmpeg or
alignment packages. The container part of Plan 30 that Plan 29 needs comes with it; the rest can wait.
