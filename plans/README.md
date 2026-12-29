# Roadmap

Open work only. Each numbered plan can be carried out in one focused development session, or a few.
A completed plan is deleted once anything lasting in it has moved into [`docs/`](../docs/). Git
history keeps the full text, and numbers are not reused: Plans 01–08, 19–28, 31, 32 and 37–40 are completed work.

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

Statuses are `Planned`, `In progress`, `Blocked`, `Waiting` (for a stated trigger), `Optional`, `Shelved`, and `Later`. A plan that nothing needs for now moves to [`postponed/`](postponed/README.md). Experimental decision gates can finish with a
documented negative result; they do not have to justify shipping a model.

## Open plans

**The work rests until the corpus is larger.** It grows by itself for the first months of 2027. Then ranking goes on, with Plan 41 first. Audio waits too.

In the order of work. Everything serves one path: a video's captions are cut into **passages**, more
videos give more to choose from (every update now adds some), search **ranks** them ([measured](../experiments/ranking-signals/README.md) on the [judged clips](../evaluation/clips-v1/README.md); 41 and 33 go on), Acervo's model **chooses** one or none, and the player shows it
in time with the voice. What is said just before and after it comes along as context. The captions are YouTube's automatic ones, except in Chinese, where they come from the creators:
[the experiment behind this](../experiments/caption-sources/README.md).

**Acervo's clip prompt is measured** (`experiments/clip-selection/` in its repository). On 116 new words in 19 languages, the stronger model picks better clips with it, and it is now shown the context before and after each passage. For most of the owner's words without a clip the corpus holds too few passages or none, so **more videos help most now**.

Everything that needs audio models on the server is [postponed](postponed/README.md): forced alignment (29), deployment portability (30), target-language speech spans (34), Chinese
speech recognition (35) and the job queue (36). The times of Chinese words are estimated from the creators' caption lines, which the owner [found useful enough](../experiments/chinese-word-timing/README.md#second-round-slow-channels).

| Plan | Status | Depends on | Needs the owner | Outcome |
| --- | --- | --- | --- | --- |
| Clips again (`docs/plans/clip-prompt.md` in Acervo's repository) | Later | a larger corpus | A little | The words without a clip searched once more, and the choice measured in more languages. |
| [33 · Learned reranker](33-learned-multilingual-reranker.md) | Optional | 41 (track 1) | No | A neural ranker. The experiment may run for the research; it ships only for a clear gain. |
| [41 · Ranking research](41-ranking-research.md) | Later | about 1,500 Spanish videos | A little | What makes a good example, tried in depth: more judged words, learned rankers, meanings, sound, other languages. |

## Watching the corpus grow

Version 0.7.0 went live on 26 December 2026. Its first update took 26 minutes and added 100 videos (34 English, 33 Spanish, 33 Chinese). It
also switched 63 older videos to automatic captions. YouTube refused nothing. The index then held 311 videos. Four things to watch:

- **How long indexing takes on the server.** A rebuild took 4 minutes for these 311 videos, and until version 0.9.0 each night added about 1.5 minutes.
  The first update with 0.10.0 builds everything once more with the sentence model, estimated at 1.7 hours; its real time belongs here too.
  From the second update with 0.9.0 on, it should stay near 1.5 minutes for 100 new videos. That is an estimate: read `summary.index.seconds` in
  `GET /api/v1/corpus/operations` and write the measured time here. Downloading them takes far longer, about 13 minutes or more.
- **Whether pinyin is really gone in Chinese.** YouTube refused the caption files on 26 December 2026, so the rule for pinyin rows was tested on written examples and not on whole files of
  `dada-mandarin`, `mandarin-with-yoyo`, `johnny-chinese` and `mandarin-chinese-podcast`. After the first update with them, look for passages with letters like `ǎ` or `ì` (known videos with pinyin:
  `jVxbIsKMmmI`, `j00hS1QfRlg`, `X90wE4Dc1b0`, `1M0ZZfWgpg4`, `aAzfKwH-iNs`), and for 🕺 or 💃 in `learn-chinese-through-podcast`. Watch one clip of the slow `jiayou-chinese` too: its lines overlap.
- **Whether the corpus helps.** Before 0.7.0, 340 of Acervo's 957 Spanish words had a clip. When Spanish has 500 videos, search again for the other 617 and count
  (Acervo searches only once, when a word is saved). Acervo sets the target to 1,500 since the better cuts.
- **Whether the new Chinese channels are the right ones.** On 26 December 2026 the owner replaced five of the seven channels by easier ones for learners
  ([evidence](../experiments/corpus-growth/README.md#easier-chinese-channels)). At about 250 Chinese videos, count the starter words without a clip again: before the change, 30 videos gave a clip to 80% of the 517.

## Sequencing

**Cuts before labels.** A passage's ID is made from its times and text, so changing where passages are
cut discards the labels, features and alignments attached to the old ones. So the
[better cuts](../experiments/better-cuts/README.md) were released before the [clips were judged](../evaluation/clips-v1/README.md).

**One set of labels, two sessions.** [Ranking](../experiments/ranking-signals/README.md) and Acervo's prompt need the same judgement: is this clip a good example of this meaning? So they share the same clips, and the owner labelled once. They are
tuned separately, each with the other half fixed, because otherwise nobody could tell which one helped. Track 0 of [Plan 41](41-ranking-research.md) then checks both together.

**The owner's time decides.** Claude judges every clip, and the owner's labels show how far to trust it. Every report says how well the two agree.

**A larger corpus after the cuts.** The owner decided on 27 December 2026 to raise the target from 500 to 1,500 videos per language. Older videos are the ones without punctuation, so this came after the better cuts.
