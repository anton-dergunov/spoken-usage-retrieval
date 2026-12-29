# Plan 33: Learned multilingual reranker

**Status:** Planned, optional. It is track 6 of the [ranking research](41-ranking-research.md). **The experiment may run for the
research alone. Shipping a neural ranker needs a clear gain** over the [simple score](../experiments/ranking-signals/README.md).

**Depends on:** more judged words from track 1 of Plan 41 before anything is trained

## Outcome

Establish whether a neural reranker beats the interpretable baseline on this task, using the
[judged clips](../evaluation/clips-v1/README.md). Promote it only when it improves held-out ranking
without placing more bad examples near the top; otherwise publish the negative result and keep the
simple score.

## Why it may not be needed

- Acervo already has a language model read the top 20 and choose. A second model here only helps by
  changing *which* 20 it sees.
- Ready-made rerankers score "does this text answer this query". Here every candidate already contains
  the word, so that score may say little about whether the clip is a good example. Step 2 tests this
  cheaply, before any training.

## Current state

- The [ranking experiment](../experiments/ranking-signals/README.md) supplies an explainable baseline and the way to measure it.
- The [judged clips](../evaluation/clips-v1/README.md) are 995 clips of 40 Spanish words, judged by Claude, and 80 of them also by the owner (kappa 0.63).
- 40 words of one language are few, so training a model on them is likely to overfit. The judge can label more words cheaply.

## Decisions

- Measure an **off-the-shelf multilingual cross-encoder zero-shot first**, as the baseline any
  fine-tuned model must beat. A modern reranker may already outrank the logistic model with no
  training at all, and knowing that changes what is worth building. Candidates:
  [`BAAI/bge-reranker-v2-m3`](https://huggingface.co/BAAI/bge-reranker-v2-m3), open-licensed and
  strongly multilingual, and
  [`jina-reranker-v2-base-multilingual`](https://jina.ai/models/jina-reranker-v2-base-multilingual/),
  smaller and substantially faster.
- Then fine-tune the smallest model that clears that bar. If reranker-sized models are too heavy for
  the available label volume or latency budget, fall back to a compact encoder such as
  `multilingual-e5-small` (about 118M parameters) with a pairwise classification or regression head.
  Confirm the licenses and current model quality at implementation time rather than trusting this
  note.
- Fine-tune the three-class judgment task or an ordinal equivalent, then derive a ranking score that
  rewards `excellent` and penalizes `bad`.
- Train on the judge's labels, for more words than that set has. Test on its 12 words kept aside, and say how well the judge agreed with the owner.
- Compare against the simple score under identical candidate pools and splits. Evaluate overall and by
  language and query type when sample sizes support a meaningful reading.
- Keep artifacts external by default because of size, but permit a licensed model, config or result
  to be published when practical. Runtime loading is optional and falls back cleanly to the logistic
  ranker.
- Use a qualitative promotion gate: repeatable held-out NDCG improvement and no meaningful increase
  in bad examples near the top. Do not invent a percentage before seeing benchmark variance.

## Implementation work

1. Freeze dataset and split versions and write a single reproducible configuration covering base
   model revision, input format, seed, optimization, label weights, and hardware/software.
2. Run the zero-shot cross-encoder comparison against the simple score on the development set and
   record it as its own result row before any training.
3. Encode query, matched form, source sentence, and a small provenance marker without leaking video
   identity or target labels. Document truncation and non-Latin handling.
4. Train the variants that the zero-shot result justifies, within a modest compute budget. Save
   checkpoints only when needed for comparison.
5. Calibrate score outputs on the working words and run the unchanged test on the 12 others once for
   the final comparison.
6. Integrate the selected checkpoint behind an optional `ranking-ml` dependency and configuration
   with batched candidate inference. A load or inference failure uses the interpretable ranker and
   records why.
7. Produce a model card with intended use, languages and data, label provenance, licensing, metrics,
   limitations, environmental and compute notes, and artifact retrieval and checksum details.
8. Publish the experiment configuration and report whether promoted or rejected, including per-query
   failures.

## Public interfaces and data

- The HTTP and Python search contract does not change; configured ranked search may report the ranker
  name and version in provenance and diagnostics.
- Model metadata identifies base revision, dataset and splits, training code and config, label-source
  mix, and output calibration.
- No model download occurs during ordinary search or package installation. Explicit model setup and
  `doctor` commands report availability.

## Acceptance tests and verification

- Data-loader tests preserve split boundaries and weights and reject unlabeled provenance.
- A tiny fixture trains, loads and scores deterministically enough for CI without downloading the
  real model; the full experiment is a separately recorded command.
- The report compares deterministic, random, logistic, zero-shot cross-encoder, fine-tuned, and
  best-plus-diversity rankings on the same test candidates and metrics.
- Optional inference batches candidates and falls back to the logistic baseline on missing weights,
  unsupported runtime, or recoverable model failure.
- Latency of the promoted option is measured on the target hardware and stated next to its quality
  gain.
- Promotion or rejection and the evidence behind it are recorded in the roadmap and model card.

## Non-goals

- A large generative ranker, an online serving dependency, an architecture sweep, or claiming broad
  multilingual quality from a small Spanish-heavy test.
- Training on the test words, or presenting the judge's labels as the owner's.
- Requiring model weights for core package installation or exact retrieval.
