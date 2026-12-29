# Plan 41: Ranking as a research project

**Status:** Later. Start when Spanish has about 1,500 videos, or when a second language has judged clips. Track 0 can start now that Acervo's clip prompt is measured.

**Depends on:** nothing open. It continues the [ranking experiment](../experiments/ranking-signals/README.md) (Plan 27), so read its report first.

**Needs the owner:** a little, for labels in tracks 1 and 8.

## Why this plan exists

Ranking is the heart of this repository: a word has hundreds of real uses, and somebody has to choose the ones worth hearing. It is also the
owner's profession and the part of the project meant to be shown. So this plan may go further than the product needs:

- **An experiment needs a question.** It does not need a product reason.
- **Shipping still needs a gain** that is larger than the uncertainty, at a cost the server can bear.
- **A negative result is a result**, and is published like any other.
- **Each report teaches.** It says in plain words what a method does, why it was chosen, how it was tested and what would have proved it wrong.

The [pragmatism rule](README.md#pragmatism-rule) holds for the code that ships, not for what is tried here.

## Start here

The first experiment left three clear tasks. They come before the other ideas in their tracks.

1. **Confirm the new ranking on fresh words**, cheaply. The owner shipped it on 28 + 12 words and wants the larger test later. Draw 60 new words, compare only the old and the new order (version 0.13.0 against the current one), judge only the first 10 places and only the clips that differ, with one pass instead of two or three. That is about 840 clips, or $4 at list price. Judging a sample twice shows what the single pass costs in accuracy.
2. **"Can it be understood alone?"** (track 3). 19 of the 26 bad clips left in the first five need their context.
3. **Break the ties.** *ver* has 90 passages without any fault, so its first 20 are in arbitrary order. Finer signals matter more now than better weights. Also repair the dictionary signal, which counts *aquí* and *ahora* as unknown words.

## The limit that comes first: evidence

28 working words can show a difference of about 0.06 in NDCG@10 and nothing smaller. Most ideas below will gain less than that. So tracks 0 and 1 come first,
and every later track reports the smallest difference it was able to see.

Two things decide how far heavy methods may go:

- **While searching** there is about a tenth of a second and no GPU, so only stored numbers and a small model.
- **While indexing** there is much more time, and every passage is read only once. Anything that depends on the passage alone can be a large model there.

## Tracks

### 0. The joint run with Acervo

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Do better ranking and a better prompt add up? | Old and new ranking with old and new prompt on the judged clips. The owner looks at the clips that changed | The share of chosen clips that are good, for all four combinations |
| Does the order of the 20 matter to Acervo's model at all? | The same 20 clips in several random orders | How often the choice changes. If it does, position bias in the prompt is worth fixing first |

### 1. More evidence

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Is the data or the model the limit? | Train Plan 27's model on 5, 10, 20 and 28 words and draw the **learning curve** | A curve that still rises asks for words, a flat one asks for better signals |
| What do more words buy? | After the 60 above, draw 150–200 more from Acervo's vocabulary, judge about 30 clips each, and keep a new test set aside. At the cost of the first 995 clips (about $8 at list price) that is $40–50 | The smallest visible difference, before and after |
| Which clips should be judged next? | **Active learning:** those the model is least sure of, against the same number at random | Quality per label |
| How much does the judge distort the numbers? | **Prediction-powered inference:** the judge's labels on all clips, corrected by the owner's 80 | Corrected intervals, and how many owner labels would halve them |
| Is comparing two clips easier than grading one? | The same clips as pairs, judge and owner | Agreement between the two, against 0.63 for grades |
| Do old labels survive a growing corpus? | Freeze a second copy of the index at 1,500 videos and judge the new top 20s | How much each ranking's score changes when there is more to choose from |

### 2. Learning to rank

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Which loss suits few words? | Pointwise, pairwise and listwise losses on the same linear model | Differences with intervals, on words not seen |
| Do interactions between signals matter? | **LambdaMART** and **additive models** against the linear one, with directions fixed where the reason is clear | A gain on unseen words, or the finding that linear is enough |
| How good is the classic method? | **GDEX** (Kilgarriff and others, 2008), made for finding good dictionary examples in a corpus, rebuilt from its description | A baseline from the literature beside ours |
| Is the bias of the judged clips a problem? | Weight each clip by how likely it was to be drawn | Whether the weights of the signals change |

### 3. Heavy work while indexing

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Can a small model learn the judge's taste? | **Distillation:** a compact multilingual encoder trained on the judge's grades, one score per passage | Its AUC inside a word, alone and beside the cheap signals |
| Can text alone reveal misheard words? | How surprising the passage is to a small language model, for the whole and for its worst word | Agreement with the owner's "misheard" and "hard to hear" |
| Does a clip stand on its own? | References that point outside (*eso*, *él*, *allí*), a missing subject, an answer without its question. First by rules, then by a model | Agreement with the judge's `needs_context` |
| Is it at the learner's level? | Word frequency and sentence structure, against graded texts | A difficulty that Acervo could ask for |

### 4. Meaning and variety

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Can search tell meanings apart? | Embeddings of the clip and of the article's definition, compared with the judge's meaning. Search would have to receive the meanings | How often it is right, for rare meanings above all |
| Should the 20 cover every meaning? | **xQuAD** and **MMR** on top of the best score, measured with α-NDCG and the meanings covered | More meanings covered without fewer good clips |
| Can meanings be found without an article? | Cluster a word's passages by embedding and take from every cluster | Meanings covered, against the version that knows them |
| What is a typical use? | How strongly the neighbours of the word belong to it (logDice) | Whether typical clips are judged better |

### 5. Sound

Every signal here is computed once, while indexing, and needs the audio. [The audio experiments](../experiments/index.md) come first.

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Which clips are hard to hear? | Noise, music, overlapping voices and speech rate for the owner's 80 clips, 33 of which are "hard to hear" or "misheard" | AUC against the owner's ticks. The judge cannot hear, so only a person's labels count |
| Is it enough to test the best clips? | Audio only for the top 50 of the text ranking | The quality lost against the audio that need not be fetched |

### 6. Neural rerankers

[Plan 33](33-learned-multilingual-reranker.md) has the method: ready-made models first, then a fine-tuned one. Two additions:

- **An upper limit.** Let a large language model order whole lists. If it hardly beats the cheap ranking, no smaller model will.
- **Teacher and student.** If it wins clearly, train a small model on its orders.

### 7. Real use

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Do the offline numbers predict what the owner likes? | Clips kept, replaced and removed in Acervo, compared with their judged grade | Agreement between the two |
| Which of two rankings is better in use? | **Interleaving:** mix two rankings in one list and see whose clips are taken | A preference from far fewer searches than two separate groups need |

One user gives few signals, and chooses only among what was shown. So this checks the offline numbers and does not train a model.

### 8. Other languages

| Question | Cheapest test | A result is |
| --- | --- | --- |
| Does a ranker learned on Spanish work elsewhere? | Judge about 20 words each in English and Chinese. The owner checks 50 clips per language, because the judge has to be trusted anew | Quality without training there, against a ranker trained there |
| Which signals travel? | Each signal alone, by language | A list of universal ones and of those that need a setting per language |

## Order of work

0 and 1, then 2, because it is cheap once there are more words. Then 3 and 4, which promise the most. 5 to 8 when their data exists. Each track is a session or
two and ends in a report of its own. Look in the paper library first: learning to rank, evaluation and neural ranking are well covered there.

## Rules for every track

- **Words, not clips, are the unit** of evidence, of folds and of intervals.
- **Fix the deciding number and the rule for shipping before looking**, and count how many variants were tried.
- **Judge every ranking's top 20 completely** before comparing.
- **Random, today's order and Plan 27's result are always reported** beside anything new.
- **The test words are opened once.** After Plan 27 the 12 words kept aside are used up, so track 1 draws new ones.
