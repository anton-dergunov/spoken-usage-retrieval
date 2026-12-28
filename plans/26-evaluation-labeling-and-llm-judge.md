# Plan 26: One set of judged clips, for ranking and for Acervo

**Status:** In progress. 995 clips are judged by Claude, and the owner's 80 wait in Goldset. Steps 1 to 5 are done.

**Depends on:** nothing open. The [better cuts](../experiments/better-cuts/README.md) are released (0.10.0) and must be indexed on the server: a judgement belongs to one passage, and new cuts make new passages. Each clip is saved with the text around it (`context_before` and `context_after`, since version 0.11.0).

**Needs the owner:** one sitting with about 80 clips. A guess is 30 to 40 minutes: a screen with up to five passages took 68 seconds, and here each has one.

## Outcome

One set of search results in which every clip is judged: is it a good example, and of which meaning? Two sessions then use it:

- [Plan 27](27-ranking-features-and-diversification.md) brings better clips into the top 20;
- Acervo's plan `docs/plans/clip-prompt.md` makes its model choose better among them, or refuse.

**Why one set.** Both need the same judgement, and the owner's time is the scarcest thing here. **Why two sessions:** if ranking and prompt change together, nobody can tell which one helped. Each keeps the other half fixed, and
a joint run at the end checks them together. They may run in parallel. If only one can be done first, take the prompt: it makes the final choice, and only it can refuse.

## What a good clip is

In the owner's words, after judging 44 screens: *I should hear this, and I basically should understand, even maybe abstractly, what we are talking about, and in which context this word is used.*

- **Good:** you hear it once and understand what is going on and how the word is used. One or two complete sentences, about 15 words as a guide; rather a bit more than less. If you can imagine the situation, nothing is missing.
- **Usable:** right meaning and understandable, but dull, a bit too long, or with a rough start or end.
- **Bad:** wrong meaning, not understandable alone, mumbled or rushed, or the captions misheard it. A clip in which the word was never said is bad, whatever its text.
- **No fault:** natural, untidy speech; the word at the very start or end; a passage that begins with *y* or *porque*.

## Decisions

- **Claude judges every clip, and the owner judges the judge.** The judge's answers carry the numbers, and every report says how well it agreed with the owner. This replaces the rule that only human labels count as headline
  evidence, which would have cost several hundred labels. Sonnet reached a kappa of 0.66 with the owner on [passage cuts](../experiments/passage-extraction/README.md); this question is harder, so it is measured again.
- **The limit is fixed in advance:** kappa of at least 0.5 for "good or usable" on the random part of the owner's clips. Below that, improve the judge's prompt once on half of the clips and check on the other half. If it still fails, tell the owner before
  anything is tuned with it.
- **The judge cannot hear.** The owner's flags "hard to hear" and "misheard" show how much it misses, and which cheap signals (Plan 27) give such clips away.
- **Spanish first.** Acervo's plan adds 20 English words later.

## Steps

1. **Words.** 40 Spanish words, most with several meanings, common and rare, from Acervo's starter vocabularies with their articles. Nothing from the owner's own vocabulary, because this repository is public.
2. **Candidates.** For each word the 20 results Acervo would get, and 10 drawn from the rest, or the set cannot show what ranking misses. About 1,200 clips at most. Save them once with everything Acervo sees, the context around each clip included, so that both sessions work with the same. The clip is judged on its own; the context only helps to see what is missing.
3. **Judge.** For each clip: which meaning of the article or none, good / usable / bad, and flags (`misheard`, `hard_to_follow`, `needs_context`, `cut_badly`, `too_long`, `too_short`, `song_or_noise`). Reuse `ask_claude` and the two passes from
   `experiments/passage-extraction/`.
4. **The owner's 80.** 50 at random, to measure the judge, and 30 where its two passes or its meaning are unsure, where a label teaches most. A Goldset task with the packaged player in blind mode, so no audio has to be downloaded. One screen: play, meaning, good / usable / bad,
   optional flags with `hard to hear` among them, and **"the example itself is bad"**, which the last task lacked. Show the meanings as short labels, large enough for an iPad. Ask for the fast answer first; the rest is optional.
5. **Split by word**, 28 to work with and 12 kept aside. Both sessions use the same split and look at the 12 once.
6. **Report:** how many clips are good, by rank and by word; the share of meanings with a good clip in the top 20 and among all 30; the judge against the owner; which flags go with "hard to hear".
7. **Is the corpus large enough?** The owner's guess is that one clip in ten is good. If the share is p, about 3/p clips per meaning are needed to have one good one 19 times out of 20: 30 for one in ten. Compare with what 1,500 videos give, and say if the target should change.

## Files

`evaluation/clips-v1/`: words with meanings, candidates, judgements with their source (`owner` or `judge`, model, prompt version), the split, and a README with the numbers. Scan the texts and titles for blocked content before the first commit.

## Done when

The two sessions can start from the folder alone, and the judge has passed its limit or the owner knows that it did not.

## Left out

- **Training data from dictionary examples.** Written, tidy sentences say little about speech, and the judge gives labels of the right kind.
- A register of research datasets, several reviewers, more languages.
