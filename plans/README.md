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
   plan is complete, move what is lasting into `docs/` and delete it.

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

| Plan | Status | Depends on | Needs the owner | Outcome |
| --- | --- | --- | --- | --- |
| [09 · Audio and caption reliability](09-audio-and-caption-reliability.md) | In progress | — | Yes: authorization, ASR choice, review | A WER/CER study of caption trust per source class; the tooling is built, the run is pending. |
| [10 · Forced alignment](10-forced-alignment.md) | In progress | 09, 20 (en, ru) | Yes: listening pass | Spanish is measured and recommends authored-only alignment; multilingual validation is not started. |
| [11 · Evaluation, labeling, and LLM judge](11-evaluation-labeling-and-llm-judge.md) | Planned | — | Yes: labels | Human gold judgments, a review tool, a calibrated offline judge. |
| [12 · Ranking features and diversification](12-ranking-features-and-diversification.md) | Planned | 11 | After 11's labels | Reproducible features, logistic ranking, explanations, diversity metrics. |
| [13 · Learned multilingual reranker](13-learned-multilingual-reranker.md) | Planned | 11, 12 | After 11's labels | A neural reranker comparison with a promotion gate and model card. |
| [14 · Incremental background indexing](14-incremental-background-indexing.md) | Planned | — | No | Idempotent scheduled ingestion. Start only when full rebuilds become slow enough to hurt. |
| [15 · Release and public evidence](15-release-and-public-evidence.md) | Planned | 14 | Little | Package smoke tests, reconciled documentation, public release evidence. |
| [16 · Deployment portability](16-deployment-portability.md) | Planned | 10, 14 | For the NAS measurement | A container and a resource-capped derived-work worker, with an ONNX backend measured. |
| [17 · Passage extraction comparison](17-passage-extraction-comparison.md) | Planned | — | Yes: blind judging | A pluggable segmentation strategy and a per-language promotion gate. |
| [18 · Target-language speech spans](18-target-language-speech-spans.md) | In progress | 09 | Partly | Audio-only detection of target-language speech; the spike is concluded, promotion is blocked on open questions. |
| [20 · Starter-language catalogues](20-starter-language-catalogues.md) | In progress | — | Yes: review | All 17 catalogues generated and checked; en and ru enable 4 channels each. Delete once the owner has reviewed them. |
| [21 · Search that prefers a regional variety](21-variety-aware-search.md) | Planned | 20 | Decide the label mapping | A `variety` search parameter that ranks a region's own speakers first without hiding the rest, for Acervo's vocabulary regions. |

## Sequencing

**Start human labeling as early as possible.** Plan 11 needs only the packaged player and a running
service, because a person judges a clip by watching it. Collecting a few hundred judgments is
bounded by calendar time rather than code, so it should run in parallel with everything else. Plans
12 and 13 consume its labels. Plan 12 ships with text and metadata features alone; Plan 09's
acoustic features and Plan 10's alignment coverage are optional later inputs, used only where Plan
09's review found them trustworthy. The human-only held-out set remains the headline evaluation even
when judge or distant labels are used for training.

**Plan 17 is orthogonal to 11 and 12.** Those decide *which* occurrence to show; Plan 17 decides
*where the shown passage starts and ends*, holding the occurrence fixed. It depends only on cached
captions and the analyzers. Its per-arm cost measurements feed Plan 16's resource caps. Plan 18
supplies an ASR unit source for videos without target-language captions.

**Plan 14 is late on purpose.** A scheduled `update --once`, or the HTTP corpus operation Acervo
uses, keeps a small corpus fresh, so job scheduling is a scaling improvement rather than a
prerequisite.

**Plan 20 unblocks Plan 10's multilingual validation,** which needs English and Russian sources.

**Plan 21 follows Plan 20's variety labels** and should land before Plan 12 builds its diversity
reranking, which must keep the preferred variety as a constraint.
