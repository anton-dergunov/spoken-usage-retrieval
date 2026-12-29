# How many search results are good examples?

**Status:** complete, 28 December 2026. This was Plan 26, which is finished and removed from the roadmap.

995 clips that search gives for 40 Spanish words, each judged: is it a good example, and of which meaning? Two pieces of work use this set: [ranking](../../experiments/ranking-signals/README.md), which is done, and the prompt with which Acervo's model chooses among the clips.

**The judge can be trusted enough to tune with.** Claude judged every clip, and the owner judged 80 of them. The limit was fixed before: a kappa of at least 0.5 for "good or usable" on 50 random clips. **It is 0.63**, with a 95% interval of 0.34 to 0.84. So the judge's prompt was not changed.

- **Half of the first ten results are good**, and three in four are good or usable.
- **39 of 56 meanings have a good clip in the first 20.** Among all clips judged it is 43, so a better order of these clips could gain only four.
- **The corpus is large enough for common meanings.** About 34% of a word's passages are good. The meanings without a good clip are mostly rare ones.

## What a good clip is

In the owner's words: *I should hear this, and I basically should understand, even maybe abstractly, what we are talking about, and in which context this word is used.*

- **Good:** you hear it once and understand what is going on and how the word is used. One or two complete sentences, about 15 words as a guide.
- **Usable:** right meaning and understandable, but dull, a bit too long, or with a rough start or end.
- **Bad:** wrong meaning, not understandable alone, mumbled, rushed or misheard by the captions.

A clip that shows none of the meanings in the article counts as bad in every number here. The grade that was given is kept beside it.

## Method

1. **Words.** 40 words from Acervo's starter vocabulary for Spain, with the meanings of its articles, drawn with a fixed seed: 12 common (100 passages or more), 14 middle (30–99) and 14 rare (5–29). 30 have several meanings. **28 are to work with, 12 are kept aside** for one final look. Two articles with the same dictionary form (*el padre*, *los padres*) were left out of the draw.
2. **Clips.** For each word the first 20 results as Acervo asks for them (`es-ES`), 719 clips, and up to 10 random others, 276 clips. Rare words have fewer. They come from a copy of the server's index of 28 December 2026: 325 Spanish videos, 65,857 passages, built by version 0.10.0. Its digest is in `words.json`. A scan for unwanted content dropped none.
3. **Judge.** `claude-opus-5-6` at medium effort, prompt version `e61314af` ([prompt](judge-prompt.md)). It reads the text, the meanings and what is said before and after. It cannot hear. Each call holds one word and about 10 clips. Every clip was judged twice, in another order, and 164 a third time because the passes differed in meaning or grade. The majority counts, and three different grades count as "usable". That took 255 calls.
4. **The owner's 80.** 50 at random from all 995, and 30 from the other clips where the passes differed. The page played the clip and showed neither the judge's answer nor how the clip was drawn. All 80 were answered in one sitting of 69 minutes, and every video played.

The report was written and tested before any label existed. Before that, Claude had looked at 14 of the judge's answers, for *pasta* and *débil*, to try the prompt. Nobody read the judge's answers for the owner's clips until the owner had finished.

**One departure from the plan.** The 30 unsure clips should also have come from those where the judge said it hesitated. It said so for more than half of all clips, which points at nothing, so only differing passes were used. This was changed before any label existed, and the 50 random clips are the same.

## Does the judge agree with the owner?

| Clips | Question | Clips | Same answer | Kappa | 95% interval |
| --- | --- | ---: | ---: | ---: | --- |
| **Random** | **good or usable, against bad** | 50 | 86% | **0.63** | 0.34 to 0.84 |
| Random | good, against the rest | 50 | 82% | 0.63 | 0.40 to 0.83 |
| Unsure | good or usable, against bad | 30 | 77% | 0.46 | 0.07 to 0.78 |
| Unsure | good, against the rest | 30 | 67% | 0.25 | −0.11 to 0.59 |

The 50 random clips in full:

| Owner ↓ / judge → | good | usable | bad |
| --- | ---: | ---: | ---: |
| **good** | 16 | 7 | 0 |
| **usable** | 2 | 9 | 4 |
| **bad** | 0 | 3 | 9 |

- **"Good" from the judge is reliable.** The owner called 16 of 18 such clips good, the other two usable and none bad.
- **"Bad" is a little strict.** The owner found 4 of 13 usable.
- **Meaning:** the same in 42 of the 45 random clips where the owner could tell, and in 23 of 28 unsure ones. The owner could not tell in 7 clips, all graded bad.
- **The judge agrees with itself** at a kappa of 0.82 between its first two passes, over all 995 clips.

### What the owner said about these labels

- **"If an example was not perfect but still usable, I labelled it as usable."** The numbers show a little of this: on the random clips the owner said "good" for the judge's "usable" 7 times, the reverse twice.
- **"My first judgements were probably slightly more noisy."** This fits as well:

| Random clips, by time | Bad for the owner | Bad for the judge | Same answer | Kappa, good or usable |
| --- | ---: | ---: | ---: | ---: |
| First 25 | 1 | 4 | 80% | −0.07 |
| Last 25 | 11 | 9 | 92% | 0.83 |

This split was made after the labels were seen, so it explains and decides nothing. Kappa is also close to meaningless in the first half, where the owner called only one clip bad. The two halves hold different clips, and the judge too found more bad ones in the second. No label was changed or left out, and the result stays the one on all 50.

### Where they differ

All 29 clips with another grade were read, 16 random and 13 unsure. Examples, from the 28 working words:

| Clip | Owner | Judge | What happened |
| --- | --- | --- | --- |
| *Quiero pasta boloñesa.* | good | usable, too short | A complete sentence is enough for the owner, however short |
| *Entonces me dijo que bueno, pues que era una hermana muy simpática.* | good | usable, needs context | The judge asked for more context, the owner understood it without |
| *Y curioso, aquí he visto cómo se comen las papas e incluso las palomitas con palillos, así tal cual.* | usable, hard to hear | good | The text is fine, the sound is not |
| *Y el detalle de que tiene como la barbita, bueno, el bigotito mal rasurado y los pelos de la nariz que se le salen.* | usable, the example itself is bad | good | The judge has no answer for an unpleasant or odd example |
| *un un un, o sea, una especie de pájaro pero enorme.* | bad, hard to hear | usable | A torn-off start, and the sound |
| *Igual ella me platicó y pues ya desde ahí pues somos mejores amigos.* | usable | none of the meanings | Little words like *ya* have no clear border between meanings |
| *Tachán. Esto es un rollo de papel de aluminio.* | good | good, but none of the meanings | Is aluminium foil *papel*? |

The two worst cases are unsure clips that the judge called good and the owner bad. One is an advertisement. In the other direction, the owner called two clips good that count as bad for the judge, both because it saw none of the meanings (*papel de aluminio* and *Mira, ve, ven aquí para que veamos esto*).

Clips on which both agree:

- **Good:** *Tengo mucha sed. Quiero beber agua.* · *El pobre se resbaló y cayó al vacío.* · *Mientras tostamos [música] el pan, vamos a cortar el tomate con el cuchillo.*
- **Usable:** *Mirad lo que me acaba de llegar, o sea, acaba de cerrar la puerta ahora mismo.* · *llevo ya 8 años con él*
- **Bad:** *para mí bailar bailar correr* · *un papel elegir qué español quieres aprender, ¿no?*

### What the judge cannot hear

The owner ticked "hard to hear" or "misheard" for 33 of the 80 clips. **The text already gives many of them away:**

| The owner's clips | Clips | Judge: good | usable | bad | Judge: hard to follow |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hard to hear or misheard | 33 | 5 | 13 | 15 | 7 |
| The others | 47 | 24 | 15 | 8 | 1 |

`hard_to_follow` is the flag that goes with them. `misheard` does not: 3 clips in each group. Hard to hear is not the same as bad: of the 32 clips with that tick, the owner still called 4 good and 15 usable.

## Where are the good clips?

The 28 working words, by the judge's answers:

| Place in the results | Clips | Good | Good or usable |
| --- | ---: | ---: | ---: |
| 1–5 | 140 | 50% | 75% |
| 6–10 | 134 | 50% | 77% |
| 11–20 | 214 | 41% | 77% |
| Random others | 184 | 24% | 61% |

Within the first ten, this order does not put the good ones first.

**Corrected on 29 December 2026.** This report first said that the order is clearly better than chance. The table does not show that: the random others were drawn from all countries, while search puts speakers from Spain first, so the two groups come from different channels. Against a random order with the same rule, [the difference is too small to see](../../experiments/ranking-signals/README.md#how-it-was-measured-and-why). The ranking changed after this report, and the ranks here are those of version 0.10.0's index with the old order.

- **Meanings:** 39 of 56 have a good clip in the first 20: 10 of 17 for common words, 16 of 22 for middle ones and 13 of 17 for rare ones. With the random others it is 43. Those are at most 10 per word, so a common word may have more good clips that nobody judged.
- **The 13 without a good clip:** four have only usable ones (*palillo* for teeth, *pobre* for having little money), three only bad ones, and for six no clip shows the meaning at all (the *hoja* of a knife, *pasta* for money).
- **Best and worst words:** *nariz* has 14 good clips in its first 20, *cortar* and *manzana* 13. *ver* and *semana* have only 6.
- **Fixed expressions crowd out the word.** *A ver*, *tener que ver con* and *fin de semana* are none of the meanings in the article, so such clips count as bad. They are 11 of the 16 clips of *ver* with none of the meanings, and 11 of the 12 of *semana*.

## Is the corpus large enough?

The owner's guess was that one clip in ten is good. **It is about one in three:** 34%, as the mean over the 40 words, where the random others stand for all passages outside the first 20.

If a share p of a word's passages are good clips of one meaning, about 3/p passages are needed to have at least one 19 times out of 20. Over all 78 meanings:

| | Meanings |
| --- | ---: |
| Enough passages today (325 videos) | 48 |
| Enough with 1,500 videos, if passages grow with the videos | 60 |
| No good clip found, so no estimate | 18 |

**The target of 1,500 videos stays.** It is enough for every meaning of which one good clip was found. Whether more videos help the other 18 is open. Some of these meanings are rare in speech, such as *nombre* for a noun.

## One clip followed by hand

`7484baf4938c5a`, from the index to the end:

- In the index, passage `seg_20fea7138289c971c1e7` is the single word *beber*, from 406.72 to 407.12 seconds of a video that lists verbs. It ended at a punctuation mark, and the next passage starts 1.6 seconds later.
- In `candidates.jsonl` it has the same times and text, and rank 13 for *beber*.
- In `judgements.jsonl` both passes say: meaning 1, bad, `too_short` and `needs_context`. So there was no third pass.
- The owner could not tell the meaning, called it bad and wrote "Word not present in clip".
- In `labels.jsonl` it counts as bad for both. A passage of one word should not be at rank 13, which the [new ranking](../../experiments/ranking-signals/README.md) only moved to rank 20.

## Limits

- **50 clips are few.** The interval reaches down to 0.34, so the judge may be worse than the limit. Small differences between two rankings should not be believed.
- **One person judged**, once, and says the first answers are less certain.
- **The judge does not hear.** 5 of the 29 clips it called good among the owner's 80 are hard to hear.
- **The judge was told what length is good.** A ranking that prefers this length looks better partly for that reason.
- **Spanish only**, with words from a beginner's vocabulary.
- **The share of good passages is an estimate.** For *ver*, 10 random clips stand for 5,502 passages.
- YouTube sends no data to an automated browser for a clip that starts partway through a video, so the page was tested with two clips that start at second 0. The owner's sitting is the real test: every clip played.

## How to use this set

- **Take the `judge` answers for every number**, also for the 80 clips that the owner judged. Mixing the two would compare two measures. The owner's answers say how far to trust the judge.
- **Tune on the words with `"split": "work"`.** Look at the 12 with `"aside"` once, at the end. Here they count only in the agreement and the size of the corpus, and `results.json` gives no ranks for them. Do not go through their clips.
- **A new ranking brings up clips that nobody judged.** Write them as rows made by `candidate()` with a `draw` name of their own, then run `add` and `judge`. Only the new clips are asked.
- **A clip belongs to one passage.** Search in the copy of the index in `data/evaluation/clips-v1/data/`, because the server's changes every night.

| File | Content |
| --- | --- |
| `words.json` | the words, their meanings and the split; where the index came from |
| `candidates.jsonl` | the clips with everything Acervo sees. 382 of them were added for the ranking (`draw` begins with `plan27`), and no number in this report counts them |
| **`labels.jsonl`** | one row per clip: the judge's final answer, and the owner's where there is one |
| `judgements.jsonl`, `judge-replies.jsonl` | the answers of every pass, and the raw replies |
| `owner-labels.json` | the owner's 80 answers, with flags, notes and their order in time |
| `results.json` | every number in this report, by word and by meaning |
| `config.json`, `judge-prompt.md` | seeds, sizes, model, limit, and the prompt |

All of these are committed. The copy of the index and the Goldset task are in the ignored `data/evaluation/clips-v1/`.

The stages of `uv run --no-sync python evaluation/clips-v1/run_clips.py`:

```text
words --vocabulary <acervo>/vocabularies/es-ES/es   drawn once, refuses to run again
candidates --unwanted <private word list>           the same
judge                                               asks only what is missing
report --labels <pulled labels>.latest.json         without --labels it reads owner-labels.json
add <clips>.jsonl --unwanted <private word list>    more clips; then judge again
```

`owner_task.py` in the same folder draws the owner's clips and builds the Goldset task. It runs between `judge` and `report`.
