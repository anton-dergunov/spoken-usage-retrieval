# Plan 27: Ranking with cheap signals

**Status:** Planned.

**Depends on:** [Plan 26](26-evaluation-labeling-and-llm-judge.md). Can run in parallel with Acervo's clip prompt, which uses the same judged clips.

**Needs the owner:** no.

## Outcome

More good clips in the 20 results that Acervo's model sees. **The number to improve is the share of meanings with a good clip in the top 20**; second, how many of the 20 are good.

As the corpus grows from 500 to 1,500 videos per language, more words have hundreds of passages, and the top 20 depend ever more on ranking.

## Current state

- The score adds up a few signals by hand: `quality_score` in `captions.py` (why the passage ended, duration, number of words) and small bonuses in `search.py` (exact accents, position of the match).
- Fixed tiers come first, which no score can cross: exact matches, then other forms, then matches that cut through a word.
- One clip per video comes before a second from any. Nothing limits a channel.

## Signals to test

All come from the text and the caption file. **None needs audio or a model when searching**, and each lowers a clip instead of removing it.

| Signal | Why |
| --- | --- |
| Number of words, best around 11 to 28 | The owner accepted 47 of 75 passages of that length, 8 of 24 shorter ones and 10 of 32 longer ones ([evidence](../experiments/passage-extraction/README.md)) |
| Speech rate, from the times of the words | Rushed speech is hard to follow. The only cheap hint of how it sounds |
| No sentence mark in the passage | Text errors in 33% of such clips against 7% ([evidence](../experiments/caption-sources/README.md)). Found after the labels were seen, so test it again |
| Why the passage ended | One ended by the length limit is often broken off |
| `[music]` and other sound labels in or near it | Songs are poor examples |
| Rare words around the match, and words that are in no word list | Hard text, or misheard text |
| Repeated words and loose fillers | Signs of a broken-off sentence |
| Same channel again | Variety |

**Tested or known not to help:**

- YouTube's own confidence for each word (`acAsrConf`) is 0 for 95% of the words in 34 local Spanish tracks.
- Disagreement with our own speech recognition marks flawed clips, but needs the audio of every video.
- Whether the word stands at the start, in the middle or at the end makes no difference to the owner.

## Steps

1. Write today's order as the baseline, and a random order with a fixed seed. Both are measured on the clips of Plan 26.
2. Look at each signal alone: does it separate good from bad clips on the 28 working words? Drop those that do not.
3. **Simple adjustments first:** a few bonuses and penalties, set by hand from step 2.
4. **A small logistic model** on the same signals, with the words as folds. It ships only if it beats step 3 clearly, because 28 words are few. This is the more interesting research question, so record the result either way.
5. Test whether "exact before other forms" should stay a tier. For a verb looked up by its infinitive it fills the first places with infinitives.
6. A limit per channel within the 20, if channels crowd the results.
7. Look once at the 12 words kept aside. Change the default only if the main number improves there too, or at least does not fall, and say how wide the uncertainty is.
8. **The joint run with Acervo's new prompt**, once both are done: how many chosen clips are good, with old and new ranking and old and new prompt. The owner looks at the clips that changed.

## Decisions

- Signals of the passage are stored with the index; signals of the match are computed for each search. Search must stay as fast as today.
- A requested regional variety stays a constraint and is never traded against quality.
- The contributions to a score can be shown on request, so that a strange result can be explained.

## Done when

The report gives the main number for random, today's, adjusted and learned order, with intervals over words and examples of clips that moved up and down, and the best one is the default.

## Left out

Learning from use, a composite "audio quality", methods such as MMR before a simple limit is tried. Neural ranking is [Plan 33](33-learned-multilingual-reranker.md).
