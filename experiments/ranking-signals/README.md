# Which cheap signals put good examples first?

**Status:** complete, 29 December 2026. This was Plan 27, which is finished and removed from the roadmap. The research goes on in [Plan 41](../../plans/41-ranking-research.md).

A learner looks up a word and hears one real person say it. For common words there are thousands of such moments, and somebody has to choose. This experiment asks what the text and the times of a caption alone can tell about a good example.

| The 12 words nothing was tuned on | Before | **After** | Difference, with 95% interval |
| --- | ---: | ---: | --- |
| NDCG@10, the number that decides | 0.595 | **0.684** | +0.090 (+0.038 to +0.136) |
| Good clips in the first 5 | 47% | **60%** | +13 points (+8 to +18) |
| Good clips in the first 20 | 40% | **46%** | +6 points (+2 to +10) |
| Meanings with a good clip in the first 20, of 22 | 17 | **19** | |

- **The old order was not shown to be better than chance.** An earlier report said it was, because it compared clips from different channels.
- **How a passage was cut tells most.** No sentence marks, cut by the length limit, too long, spoken too fast. Cleverer ideas, such as fixed expressions, did not help.
- **A simple sum of seven faults ships.** A learned model was slightly ahead, but not clearly, so the simpler one was taken.
- **The simple score has reached its limit at the top.** Many passages have no fault at all, and most of the bad clips left there cannot be understood without their context.

## The task

Search finds every passage with the word, in any form. Speakers of the wanted country come first, here Spain. The first 20 go to a language model in the application, which picks one or none. So ranking decides what that model gets to see.

This is not ordinary search. Every candidate already contains the word, so "does it match?" is settled. The question is "is it a good example?", which no standard relevance score answers.

**Data:** the [judged clips](../../evaluation/clips-v1/README.md), 40 Spanish words from an index of 325 videos. A language model graded each clip good, usable or bad, and agrees with the owner at a kappa of 0.63 (1 is perfect, 0 is chance). 28 words are for work, 12 were kept aside.

## How it was measured, and why

The rules are in [`config.json`](config.json), written before any clip was judged for this experiment.

**NDCG@10 decides.** A good clip is worth 1, a usable one 0.5, a bad one 0. A clip counts less the lower it stands, and the sum is divided by that of the best possible order. So 1.0 is perfect.

- *Why not "meanings with a good clip in the top 20"?* That is what the product needs, so it must not fall. But 8 of the 28 words have at most 20 passages, so every order gives the same 20. It can hardly tell two rankings apart.
- *Why the first 10, when the next model reads 20?* The corpus will grow about five times. What must fit into the top 20 then stands in the first 4 or 5 now.

**The word is the unit.** 20 clips of *ver* resemble each other, so 28 words are 28 pieces of evidence and not 800. For the intervals, the 28 differences between two orders were drawn again 5,000 times (a paired bootstrap). Comparing the same words removes the effect that some are harder.

**Every first 20 was judged completely.** A new order brings up clips nobody has judged. To count them as bad would favour the old order, which had chosen most of the judged ones. 382 clips were added, in 162 calls worth $3.55 at list price.

**The random order follows the same rules.** This is where the earlier report went wrong. It compared 50% good clips at the top with 24% among random others. But search puts speakers from Spain first, and the random clips came from everywhere: 168 of 184 were from other channels. The two groups differed in their channels as well as in their order. With the same rule for both:

| 28 working words | NDCG@10 | Good in first 5 | Good in first 20 |
| --- | ---: | ---: | ---: |
| Random | 0.674 | 49% | 43% |
| Old order | 0.686 | 50% | 45% |
| Difference | +0.012 (−0.045 to +0.068) | +1 point (−9 to +13) | +3 points (0 to +6) |

This is one random draw, so its own luck is part of the interval.

## Each signal alone

Each signal is a fault from 0 to 1. The test: take a good clip and one that is not good, **of the same word**. How often does the good one have less of the fault? That is the AUC. 0.50 is a coin toss.

A signal was kept if three things held: the 10th percentile of its AUC over words is above 0.50, it also works among clips of the same channel, and the owner's own labels do not contradict it. The second guards against a signal that only recognises a channel. The third uses 131 passages the owner judged in an [earlier experiment](../passage-extraction/README.md), without any model.

| Fault | Clips with it | Good with it | Good without | AUC | Same channel | Owner | |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| No sentence mark | 253 | 22% | 47% | 0.61 | 0.61 | 0.58 | **kept** |
| Cut by the length limit | 119 | 8% | 44% | 0.59 | 0.59 | – | **kept** |
| Long, from 25 words on | 126 | 12% | 44% | 0.58 | 0.58 | 0.58 | **kept** |
| Fast, from 3 words a second on | 87 | 24% | 41% | 0.56 | 0.54 | 0.53 | **kept** |
| Words the `simplemma` dictionary lacks | 257 | 34% | 41% | 0.54 | 0.52 | 0.47 | **kept** |
| Repeated words and fillers | 57 | 30% | 40% | 0.54 | 0.50 | 0.49 | **kept** |
| At most three words | 13 | 0% | 40% | 0.51 | 0.52 | 0.52 | **kept** |
| Short, below 10 words | 68 | 25% | 40% | 0.52 | 0.53 | 0.56 | just missed |
| Rare words by `wordfreq` | 318 | 34% | 42% | 0.52 | 0.55 | 0.47 | |
| Fixed expression, by share | 92 | 41% | 39% | 0.52 | 0.52 | – | |
| `[music]` and other sounds, inside | 50 | 38% | 39% | 0.49 | 0.51 | 0.49 | |
| `[music]` and other sounds, inside or near | 120 | 46% | 38% | 0.47 | 0.46 | – | |
| Fixed expression, by association | 120 | 43% | 38% | 0.47 | 0.50 | – | |

"With it" means at least 0.5. The percentages are over all 813 clips judged by then, the AUC is the mean over words.

**Three of the faults overlap.** No sentence mark, cut by the length limit and long often come together (correlations of 0.41 to 0.67 over the 1,008 judged clips of the working words), since all three come from speech that was cut badly. No other two of the kept faults reach 0.2. So with equal weights a badly cut passage loses up to three times. This was counted afterwards and decided nothing.

**Why fixed expressions failed.** *A ver* ("let's see") is 62% of all uses of the form *ver*, and none of the meanings a learner looks up. For *ver* the signal works (0.68). But "words that often stand together" also describes natural speech, such as *la semana que viene*, so for *semana* it points the wrong way (0.34). Counting cannot tell a fixed expression from a typical use. That needs the meaning.

**Why music failed.** The labels are mostly a jingle or a laugh beside clear speech, as in *Mientras tostamos [música] el pan, vamos a cortar el tomate con el cuchillo*, which is a good clip.

**A signal that works partly by accident.** The dictionary lacks not only misheard words but also *aquí*, *ahora* and *siempre*. It was measured and shipped like this. Repairing it now would mean tuning on words that have been used up, so it is left to Plan 41.

## Two ways to combine them

**Adjusted: every fault kept weighs the same.** The score is 1 minus their mean. With little data, equal weights often do as well as fitted ones, because there is nothing to overfit. It is the bar for anything learned.

**Learned: a pairwise logistic model.** It looks at two clips of the same word and learns which is better.

- *Why pairs?* Some words have mostly good clips, others hardly any. A model that grades single clips has to explain that too. In a pair of the same word it cancels out, and a ranking compares nothing else.
- *Why so simple?* It has one weight per signal, which can be read. Boosted trees and neural models have far more to fit than 28 words can support.
- *How tested?* The model that ranks a word never saw it: 28 models, each trained on the other 27 words. How strongly the weights are held back was chosen inside those 27, or the test word would have leaked into the choice. The model was trained once, on 886 clips, before any clip it brought up was judged.

Its weights agree with the reasons: every fault that was kept has a negative weight. The largest are no sentence mark (−0.31), short (−0.21) and fast (−0.20).

Both were also tried without the rule that exact matches come before other forms, and with at most 10 clips per channel until other channels run out.

| 28 working words | NDCG@10 | Good in first 5 | Good in first 20 | Meanings, of 56 | NDCG@10 against the old order |
| --- | ---: | ---: | ---: | ---: | --- |
| Old order | 0.686 | 50% | 45% | 39 | |
| Old, any form | 0.686 | 52% | 46% | 39 | 0.000 (−0.021 to +0.015) |
| Adjusted | 0.713 | 54% | 48% | 40 | +0.026 (−0.015 to +0.071) |
| **Adjusted, any form** (ships) | **0.725** | **57%** | **50%** | **40** | +0.038 (−0.004 to +0.084) |
| Adjusted, at most 10 a channel | 0.713 | 54% | 49% | 39 | +0.026 (−0.015 to +0.071) |
| Learned | 0.715 | 52% | 46% | 39 | +0.028 (−0.012 to +0.067) |
| Learned, any form | 0.740 | 57% | 50% | 40 | +0.054 (+0.011 to +0.102) |
| Learned, at most 10 a channel | 0.715 | 52% | 47% | 39 | +0.028 (−0.012 to +0.067) |

- **Any form is better.** Someone who looks up *correr* is helped by *corrió* as much as by *correr*. Dropping the rule adds 2 points in the first 20 to the adjusted order (+1 to +4) and 4 to the learned one (+1 to +7).
- **The limit per channel changes nothing in the first 10.** Speakers from Spain come from two channels, so there is little to spread.
- **Learned against adjusted, both any form:** +0.016 (−0.018 to +0.052). Not shown.

## The decision, and where it left the rules

By the rules, the learned order had to beat the adjusted one clearly, and did not. So the simpler one wins. But the simpler one narrowly missed its own test against the old order: its interval begins at −0.004.

The owner decided to ship it, because the old order had no evidence behind it either. **This is a departure from the rule fixed beforehand.** Only afterwards were the 12 words kept aside opened, once, with the search that ships. There the gain is clear, as the first table shows. 12 words are few, and an interval from so few is probably too narrow.

**The owner's own labels point the same way.** For the 50 working-word clips the owner had judged by ear, the old score told good from not good no better than a coin (AUC 0.46). The new one reaches 0.69.

**With more to choose from the gain looks larger.** Ordering all judged clips of a word without the rule for Spain, NDCG@10 goes from 0.661 to 0.737 (+0.076, interval +0.012 to +0.140). This decided nothing. It hints at a larger corpus.

## What moved

| Word | Clip | From | To | |
| --- | --- | ---: | ---: | --- |
| *ya* | *Ya está, la reserva está modificada.* | not in 20 | 3 | good |
| *papel* | *El segundo objeto que he descrito es un rollo de papel.* | 18 | 3 | good |
| *hoja* | *Vamos a barrer las hojas. Para barrer las hojas necesitamos una escoba.* | 8 | 1 | good |
| *nombre* | *entonces simplemente mi nombre lucal ariello dcom* | 1 | not in 20 | bad, misheard |
| *ver* | *con más Unión A ver primero de todo inclusión* | 2 | not in 20 | bad |
| *semana* | *Mucha suerte. Muchas gracias. La semana que viene tendré mucho trabajo.* | 1 | not in 20 | **good, lost** |
| *beber* | *Pero voy a beber.* | 17 | 1 | **bad, came up** |
| *beber* | *beber* | 13 | 20 | bad, and still there |

*ya* (+0.39), *feo* (+0.24) and *nombre* (+0.18) gained most in NDCG@10. *beber* (−0.16), *escritorio* (−0.12) and *semana* (−0.09) lost.

## What it cannot do

- **It cannot tell clean passages apart.** *ver* has 90 passages from Spain without any fault. All of its first 20 are tied, and their order is arbitrary. That is how the good clip of *semana* was lost.
- **It does not see what a passage needs.** 26 of the 140 clips in the first five are bad. 19 of them need their context, as *Está prohibido. Ayer no la vi.* does, and 8 show none of the meanings. **"Can it be understood alone?" is the next signal to build.**

## Limits

- **The judge's taste is part of the result.** Its prompt names about 15 words as ideal and 4 words a second as rushed. Without the signals for length and speed, the gain among all speakers halves, from +0.076 to +0.038 (−0.020 to +0.099). The owner's labels support both signals, but more weakly.
- **Eight variants were compared** on the working words. The best of several always looks a little better than it is. Only the 12 other words are free of this.
- **The words kept aside were not quite untouched.** While planning, Claude printed the labels of three clips and the text of one, all for *aceite*. Nothing was tuned on them.
- **The product differs slightly from what was measured on the working words.** It splits words faster, and also marks a word written with other accents (*si* for *sí*). All of its first 20 were judged too, and no number differs by more than 0.001.
- **Spanish only.** The other languages get the same score, without the faults that make no sense there. That is a judgement, not a measurement.
- **Nobody listened.** What is hard to hear but clean in the captions stays invisible.

## Run it again

```text
uv run --no-sync python experiments/ranking-signals/run_ranking.py report
```

This rebuilds every number from committed files, without an index and without judging. A test compares them.

| File | Content |
| --- | --- |
| `config.json` | the rules, written first |
| `signals.json`, `features.jsonl` | the test of every signal, and the signals of every judged clip |
| `learned.json` | the weights, with the model for each word left out |
| `orders.json` | the first 20 of every order, as clip IDs |
| `results.json` | all numbers, also by word |
| `run_ranking.py`, `pool.py`, `signals.py`, `learned.py`, `measures.py`, `judged.py` | the code |

The other stages need the copy of the index in the ignored `data/evaluation/clips-v1/`. Those up to `features` ran with the search of version 0.13.0, whose order is called `today` in the files. They need the extra `ranking-experiments`. What ships is in [`ranking.py`](../../src/speech_retrieval/ranking.py). `speech-retrieval search ver --language es --explain` shows what each score is made of.
