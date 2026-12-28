# What do the better cuts cost, and should short sentences be joined?

**Status:** complete, 28 December 2026. It ships with version 0.10.0. Sections 1 and 2 are the first round, sections 3 to 6 the three tests that followed from it, and section 7 a fourth one that came out of the third. Section 8 checks the product against what was tested. Section 9 judges what was still open: English, Russian, and joining where the model cuts. Section 10 is the last look before the release.

**Decisions**

- **The large model `sat-12l-sm` runs on the server, in steps of 384 tokens.** That is about a quarter less work than 256. Only Arabic and Thai keep 256.
- **The model beats today's rules in all 18 languages that could be tested**, so no language keeps the rules.
- **Chinese moves to 384 too.** Judged passages were no worse: +2.7 points, interval −4.3 to 9.8. This replaces "Chinese keeps 256" in section 1.
- **Short sentences are joined up to 25 words ("join all").** With a judge that weighs faults as the owner does it is 7.1 points ahead of today, interval −1.7 to 16.6. This replaces the result of section 2.
- **The torn-off end of a long sentence is never put in front of another one.** Where this matters it is 46.7 points better, interval 36.3 to 57.1.
- **English and Russian keep the model.** Judged against the rules it is 71 and 47 points better.
- **Joining stays on in Chinese and goes off in other captions that the model cuts.** Without written punctuation the neighbour is too often a badly cut piece itself. The difference there is small and unsure (−2.8 points).
- **The small model `sat-3l-sm` is out.** It is four times as fast but finds sentence ends clearly less well.

The [pilot](../passage-extraction/README.md) chose the method. This experiment measures what it left open. No audio and no request to YouTube: the captions are a copy of the server's cache from 27 December 2026.

## 1. Speed on the DS923+

**The rule, fixed before measuring:** take the large model, unless it adds more than about an hour to a night with 100 new videos that all lack punctuation. Then take the larger step or the small model, if F1 falls by at most 0.02.

Measured on the server's AMD R1600 with 2 threads at low priority, outside Docker, while the server was otherwise idle (94%):

| Model | Texts at once | Seconds per block | Peak memory |
| --- | ---: | ---: | ---: |
| `sat-12l-sm` | 1 | 5.3 | 1.3 GB |
| `sat-12l-sm` | 4 | 5.0, again 4.8 | 1.3 GB |
| `sat-12l-sm` | 32 | 4.7 | 2.4 GB |
| `sat-3l-sm` | 4 | 1.2 | 1.1 GB |
| `sat-3l-sm` | 32 | 1.2 | 2.3 GB |

A block is 512 tokens, the most the model reads at once. Each setting ran once on 8 to 32 blocks of Spanish; only the second row was repeated. The model loads in 1.5 seconds. Four texts at once is the best trade.

**How many blocks there are** was counted exactly over the captions:

| | Videos | Hours | Need the model | Blocks, step 256 | Blocks, step 384 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spanish | 389 | 125 | 69 videos, 12 h | 354 | 270 |
| Chinese | 110 | 37 | 110 videos, 37 h | 1,365 | 969 |
| English | 109 | 56 | none | 0 | 0 |
| Russian | 8 | 6 | none | 0 | 0 |

**What follows from both**, at 4.9 seconds per block. These are calculations, not a measured update:

| | Step 256 | Step 384 | Chosen: 384, Chinese 256 |
| --- | ---: | ---: | ---: |
| First full build of today's corpus, model only | 2.3 h | 1.7 h | **2.2 h** |
| 100 new Spanish videos, none with punctuation | 42 min | 32 min | **32 min** |
| 100 new Chinese videos | 101 min | 72 min | **101 min** |

- A night shares its 100 videos between the languages. 33 Chinese and 33 Spanish videos without punctuation are about 45 minutes, and English has needed no model so far.
- **A night with 100 Chinese videos passes the limit of about an hour.** It can only happen when the other languages have reached their target. We accept it, for the reason below.

### Quality of the cheaper settings

Each was tuned like the pilot, on 24 Spanish videos whose punctuation was removed, and tested on 24 others:

| | Precision | Recall | F1 | Allowed? (at least 0.70) |
| --- | ---: | ---: | ---: | --- |
| `sat-12l-sm`, step 256 (pilot) | 0.71 | 0.74 | 0.724 | — |
| **`sat-12l-sm`, step 384** | 0.71 | 0.74 | **0.723** | yes |
| `sat-3l-sm`, step 256 | 0.60 | 0.78 | 0.674 | no |

**Chinese was compared differently**, because the pilot's channels have no punctuated captions. (The server now has 13 Chinese videos with punctuation, which was noticed only afterwards; Plan 38 tests on them.) Both steps were compared with a denser reading of 128, on the pilot's 38 videos. The cuts agree with it at F1 0.886 for step 256 and 0.851 for step 384. The two steps
agree with each other at only 0.834, so the step moves about one Chinese cut in six. Nobody has judged whether those cuts are worse. The 80% good passages of the pilot belong to step 256, so Chinese keeps it.
The dense reading contains the blocks of both steps, and more of those of 256, which favours 256 a little.

## 2. Short sentences

In punctuated Spanish 44% of the passages have fewer than 6 words. **The new way:** a passage under 8 words takes the next sentence, or else the previous one, until it has 8. Never over 25 words, a silence of
0.9 seconds or a change of speaker, except between a question and its answer. In both ways a pause never cuts inside a sentence.

**What it changes**, in 320 punctuated Spanish videos: 114,013 passages become 70,788. Those under 6 words fall from 49,659 (44%) to 4,123 (6%).

**What Sonnet says**, on 60 clips where the two ways differ, each judged twice:

| | Today | Joined |
| --- | ---: | ---: |
| Good passages | 73% | **84%** |
| Chosen as the better one, of 120 answers (22 equal) | 37 | 61 |

- **The difference is +10.8 points, with a 95% interval from −0.8 to 22.5.** The rule asked for 10 points or more *and* an interval above zero. So it does not ship.
- The check on Sonnet passed: it refused 10 of 10 wrong cuts in both passes, and agreed with itself on 95% of 140 cards (kappa 0.87).

**Why it is not clearer.** This was looked at only after the result, so it is an idea and no evidence:

| Today's passage has | Clips | Joined better | Joined worse |
| --- | ---: | ---: | ---: |
| fewer than 8 words | 38 | 13 | 2 |
| 8 words or more, and was joined to a short neighbour | 22 | 0 | 4 |

> *A win.* `Houston`: "Houston sería menos." → "Está compartiendo un Houston. Totalmente. Houston. Totalmente. Houston sería menos."
>
> *A loss.* `puede`: "La regla número tres dice, el perro puede estar en todas las habitaciones, …" → "**Es una televisión plana.** La regla número tres dice, el perro puede estar …"
>
> *Borderline.* `dice`: "Ari dice que ella pura ensaladita." → "Está super bueno. Ari dice que ella pura ensaladita." Sonnet accepted the longer one once and refused it once.

A short sentence gains from a neighbour, and a complete long one gains nothing. How much it really loses is less clear than the table looks:

- In two of the four the added sentence belongs to another topic (the television) or quotes somebody else.
- In a third, "¿Qué era?" stands in front of the answer "Sí, sí, es que también es como …". In the context it is probably the other speaker's question, which the captions do not mark. Sonnet accepted this passage once and refused it once.
- The fourth is an odd passage either way.

**The owner's view, given after this result:** an extra complete sentence is better than a missing one. The judge was not told so. Plan 38 repeats the test with that in the prompt, on new clips and with a third, gentler way of joining.

## 3. A judge that weighs faults

The first prompt treated every fault alike. The owner corrected this on 28 December 2026: a passage that is unclear or too short should cost about twice as much as one with too much in it, and a short extra sentence on the same subject is no fault.

| Passage | Score |
| --- | ---: |
| No fault | 1 |
| Only small faults: an extra sentence that is long or about something else (`extra`), or more than about 25 words (`too_long`) | 0.5 |
| A serious fault: `unclear`, `starts_mid`, `ends_mid`, `other` | 0 |

**The rule, fixed before asking:** use `judge-prompt-v2.md` if it agrees with the owner at kappa 0.6 or more in the first pass and refuses at least 8 of 10 wrong cuts in both passes. It was written once and not adjusted.

| On the 40 clips that the owner judged (131 passages) | First pass | Second pass |
| --- | ---: | ---: |
| Same answer as the owner, good or not | 82% | 79% |
| Kappa with the owner | **0.63** | 0.59 |

It refused 10 of 10 wrong cuts, so it is used. **It passed narrowly:** the second pass alone would have failed, and the pilot's prompt had 0.66. The judge is still stricter than the owner.
Of 130 answers about passages the owner accepted, 34 got 0 points. Of 132 about passages the owner refused, 10 got 1 point.

In sections 5 and 6, "points" are the mean of this score times 100. Every clip was judged twice. The intervals are 95% bootstrap intervals that resample whole videos, because clips of one video resemble each other.

## 4. The larger step in every language

**Method.** Captions with punctuation lost it, and their own sentence ends were the answer to find. Up to 10 videos per language, spread over channels; for Spanish the pilot's 24 test videos. F1 counts how well the cuts match, 1.0 is perfect.

**The rule, fixed before measuring:** a language keeps 256 if F1 falls by more than 0.02. It keeps the rules if the model does not beat them.

| Language | Videos | Sentence ends | Rules | Step 256 | Step 384 | 384 − 256 (interval) | Chosen |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Arabic | 6 | 941 | 0.17 | 0.356 | 0.329 | −0.027 (−0.035 to +0.015) | **256** |
| Chinese | 10 | 1,059 | 0.36 | 0.549 | 0.549 | −0.001 (−0.011 to +0.008) | 384 |
| Dutch | 9 | 2,644 | 0.19 | 0.718 | 0.714 | −0.004 (−0.011 to +0.003) | 384 |
| English | 10 | 6,339 | 0.30 | 0.803 | 0.801 | −0.002 (−0.006 to +0.002) | 384 |
| French | 9 | 2,157 | 0.17 | 0.683 | 0.685 | +0.001 (−0.008 to +0.010) | 384 |
| German | 10 | 3,405 | 0.24 | 0.672 | 0.666 | −0.006 (−0.014 to −0.001) | 384 |
| Greek | 8 | 2,572 | 0.25 | 0.666 | 0.654 | −0.012 (−0.017 to −0.006) | 384 |
| Hindi | 7 | 1,751 | 0.18 | 0.615 | 0.618 | +0.004 (−0.009 to +0.008) | 384 |
| Indonesian | 6 | 1,376 | 0.39 | 0.539 | 0.542 | +0.003 (−0.007 to +0.018) | 384 |
| Italian | 6 | 752 | 0.24 | 0.729 | 0.717 | −0.012 (−0.021 to +0.008) | 384 |
| Japanese | 7 | 2,331 | 0.41 | 0.574 | 0.576 | +0.002 (−0.006 to +0.010) | 384 |
| Korean | 7 | 2,322 | 0.40 | 0.696 | 0.701 | +0.005 (−0.005 to +0.013) | 384 |
| Polish | 8 | 2,127 | 0.18 | 0.612 | 0.613 | +0.000 (−0.015 to +0.020) | 384 |
| Portuguese | 7 | 1,184 | 0.24 | 0.660 | 0.661 | +0.001 (−0.010 to +0.010) | 384 |
| Russian | 10 | 5,237 | 0.16 | 0.663 | 0.661 | −0.002 (−0.010 to +0.003) | 384 |
| Spanish | 24 | 3,953 | 0.42 | 0.724 | 0.723 | −0.001 (−0.005 to +0.004) | 384 |
| Turkish | 9 | 3,188 | 0.25 | 0.717 | 0.716 | −0.001 (−0.011 to +0.005) | 384 |
| Vietnamese | 10 | 2,985 | 0.20 | 0.632 | 0.625 | −0.007 (−0.012 to −0.000) | 384 |
| Thai | 0 | — | — | — | — | — | 256, untested |

- **The model finds far more sentence ends than the rules everywhere.** The interval of that difference is above zero in all 18 languages. It is smallest in Indonesian (+0.15, from 0.03 to 0.34).
- **The step hardly matters**, except perhaps in Arabic. There the interval includes zero, but the rule goes by the value itself.
- **Arabic is the weakest** (0.36): the model finds only a quarter of the ends. Six videos are too few to say more.
- **Thai** has no captions with punctuation, so neither the step nor the model was tested there.
- **The Chinese answers are poor.** Creators set marks as they like. In the video that was read (`jiayou-chinese`) only the questions have one, so many right cuts count as wrong. The comparison of the two steps is fair, the height of the number is not.

Read by Claude: the same stretch of one video in each of the 17 languages other than Spanish, with the true ends and all three ways.

> *Good*, Greek. Both steps cut before "το ένα …", where the rules ran on.
>
> *Borderline*, English: "there have been many acts of cruelty | some of them on an even larger scale". The captions have no end there, but the cut does little harm.
>
> *Bad*, Russian, step 384: "это кися | а не собака такая красивая зара". It cuts inside a sentence and then runs into the next. Step 256 only runs on.

### Three leaks that were closed first

The pilot's way of removing punctuation was made for Spanish. Elsewhere part of the answer stayed in the text:

- Arabic `، ؛ ؟` and Hindi `।` were not removed.
- In Japanese (986 places) and French (166) a mark stood alone as its own word and was kept. It now belongs to the word before it.
- `>>` for a new speaker was left. Real captions without punctuation have none in Spanish and English, and 90 in 30,569 words in Russian. A change of speaker still counts as a sentence end in the answers.

For Spanish the old way was run as well and gave exactly the known values again (0.7242 and 0.7230).

## 5. The larger step in Chinese, judged

**The rule, fixed before judging:** Chinese moves to 384 if the interval of the difference stays above −10 points, the judge refuses at least 8 of 10 wrong cuts, and section 4 does not speak against it.

Clips come only from videos on the server without punctuation that the pilot did not have, and only where the two steps give different passages. Never two clips from one passage. Both steps use the pilot's settings.

| | Clips | Videos | Step 256 | Step 384 | Difference (interval) |
| --- | ---: | ---: | ---: | ---: | --- |
| Channels for learners | 86 | 15 | 68.6 | 73.0 | +4.4 (−6.5 to 16.2) |
| Other channels | 120 | 41 | 67.9 | 69.4 | +1.5 (−7.1 to 9.9) |
| **All** | **206** | **56** | **68.2** | **70.9** | **+2.7 (−4.3 to 9.8)** |

- 10 of 10 wrong cuts were refused. The judge agreed with itself on 88% of 432 passages (kappa 0.74).
- By the plain share of passages without a fault: 56% → 61%, +5.3 points (−3.9 to 14.3).
- **The two steps give another passage for only 17% of the words drawn** (669 of 3,840), so over all Chinese passages the step changes almost nothing.
- **What it saves:** 29 minutes per 100 new Chinese videos (101 → 72) and half an hour of the first full build (2.2 → **1.7 hours** for the model). Calculated from section 1, not measured.
- **"Too long" was the most common fault, marked in 24% of all answers.** The prompt says about 40 characters, a number of ours that nobody checked. If that fault is left out, the difference is +2.1 (−4.6 to 9.0), so the decision does not depend on it.

Read by Claude: 33 of the 125 clips with different scores (66 better with 384, 59 worse). Neither step has a fault of its own; they fail in the same ways at different places.

> *A win for 384.* `口味`: "…尝一下味道 根据味道来调口味 | ~~咸味不够 特别是那个盐~~". Step 256 runs into the next sentence and stops inside it.
>
> *A loss.* `本来`: 384 ends on "话虽这么说" ("having said that"), the start of the next thought.
>
> *Borderline.* `三观`: 384 leaves out the first line, "连吃东西的口味都很像". The judge accepted that once and called it unclear once.

## 6. Short sentences, again

Three ways, on 120 clips from 104 punctuated Spanish videos that neither round 1 nor the owner's clips had used:

- **today:** no joining;
- **join all:** a passage under 8 words takes a neighbour, up to 25 words together (as in section 2);
- **join gently:** the same, but only up to 15 words together, so that long sentences stay alone.

**The rule, fixed before judging:** "join all" ships if it is ahead of today and the interval stays above −5 points. "Join gently" replaces it only if it is 10 points better than "join all" with an interval above zero.

| | Today | Join all | Join gently |
| --- | ---: | ---: | ---: |
| Points | 71.3 | **78.3** | 80.2 |
| Passages without a fault | 71% | 75% | 78% |
| Marked `unclear`, of 240 answers | 56 | 11 | 18 |
| Marked `starts_mid` or `ends_mid` | 17 | 32 | 22 |
| Marked `extra` | 0 | 16 | 15 |

| Difference | Points (interval) |
| --- | --- |
| **Join all − today** | **+7.1 (−1.7 to 16.6)** |
| Join gently − today | +9.0 (1.3 to 16.9) |
| Join gently − join all | +1.9 (−4.4 to 8.2) |

**So "join all" ships.** The gentle way is a little ahead, but far from the 10 points the rule asks for. 10 of 10 wrong cuts were refused, and the judge agreed with itself on 92% of 273 passages (kappa 0.79).

- **By the plain share without a fault the gain is unclear**: +4.2 points (−5.3 to 14.3). The weights of section 3 matter here.
- The ways differ for 35% of the words drawn (166 of 478), so over all punctuated clips the gain is about 2 to 3 points.
- **What it changes** in these 239 videos: 82,970 passages become 52,287, and those under 6 words fall from 43% to 6%. (Join gently: 57,713, and 10%.) No passage grows beyond 25 words by joining.

Claude read all 46 clips where "join all" and today scored differently (26 better, 20 worse):

> *A win.* `aquí`: "Ellos también hacen aquí jardinería." → "**Y aquí detrás mío tenemos el jardín y la huerta de los vecinos de este barrio.** Ellos también hacen aquí jardinería."
>
> *A loss.* `prueba`: "No, no dijo que los que faltaron van a tener prueba sorpresa cada do días." → "**tomar ninguna prueba más. Bueno, probamos.** No, no dijo que …"
>
> *Borderline.* `manzana`: "**Están podridas.** Este árbol es un manzano y tiene una manzana." Accepted once, marked `extra` once.

**Where it still loses.** This was looked at only after the result, so by itself it is an idea and no evidence. In six clips the sentence put in front was itself the torn-off end of a long one, because the length limit had cut there. **All six were worse** (as in `prueba`).
Where the sentence in front began properly, 15 clips were better, 10 worse and 41 the same. So the idea got a test of its own, on other videos.

## 7. Torn-off ends stay out of the next passage

When a sentence reaches the limit of 15 seconds or 32 words, it is cut anywhere, and its end begins a new passage. If that end is short, "join all" puts it in front of the next sentence. **The new way ("whole") never does that.** Everything else is "join all".

**The rule, fixed before drawing:** it ships only if it is ahead of "join all" with an interval above zero and the judge refuses at least 8 of 10 wrong cuts. It joins less, and the owner prefers too much over too little, so a tie would have changed nothing.

120 clips where the two ways differ, from 102 of 135 punctuated Spanish videos that no earlier test had used, with the prompt and weights of section 3:

| | Join all | Whole |
| --- | ---: | ---: |
| Points | 13.3 | **60.0** |
| Marked `starts_mid`, of 240 answers | 203 | 81 |
| Marked `unclear` | 11 | 61 |

**Difference: +46.7 points (36.3 to 57.1).** 64 clips better, 5 worse, 51 the same. 10 of 10 wrong cuts were refused, and the judge agreed with itself on 96% of 260 passages (kappa 0.91). **So it ships.**

| The searched word is … | Better | Worse | Same |
| --- | ---: | ---: | ---: |
| in the sentence after the torn-off end | 64 | 3 | 14 |
| in the torn-off end itself | 0 | 2 | 37 |

- **It matters rarely**: for 2.8% of the words drawn (573 of 20,250). Over all punctuated clips the gain is about 1 point. The number of passages grows by 2.6%.
- **The torn-off end itself stays bad**, alone or joined. Only a better cut inside the long sentence could repair it.

Read by Claude: 20 of the 69 clips with different scores, among them all 5 losses, and 8 of the 51 without a difference.

> *A win.* `elementos`: "~~rapaces, vertientes de agua.~~ Todos estos elementos se combinan y conviven dentro del Parque Nacional San Guillermo."
>
> *A loss.* `yo tipo`: "ay, me contó que estuvo con vos. Y yo tipo, ¿cómo?" → "Y yo tipo, ¿cómo?" Here the end could be understood, and the short sentence needs it.
>
> *No difference.* `deliciosa`: "deliciosa." is unclear alone, and also with "No, me quedo en México sin problemas." after it.

## 8. The product cuts as it was tested

**The question:** steps 3 and 4 moved the method from the experiments into `src/speech_retrieval/`. Does it still cut in the same places, and what changes for captions with punctuation?

**The rule, fixed before running:** no passage may differ from the tested way, and captions with punctuation may change only where a pause used to cut or a short sentence was joined. Every difference had to be explained.

`compare_product.py` cut all 887 cached videos (19 languages, 278 of them without punctuation or Chinese) with the product, and with the tested code from commit `67adcc5`. The model did not run: both sides got the same scores, those of the experiments where there are any
and made-up ones elsewhere. That proves the cuts are equal, and says nothing about their quality.

**One difference was found, and it is on purpose.** "A pause never cuts" had a side effect that no test had shown: a sound label led speech that came long after it. In a sample of 208 videos 365 of 44,640 passages with punctuation (0.8%) began with a label and a silence.
Half of them had more than 2.7 seconds before the first word, the worst one 33.7. Now a silence after a label always separates, as it did before Plan 38. The same silence is also seen inside a passage, so sentences are no longer joined over it.

> *Before.* `[music]`, a silence, "Hell yeah. Mm." was joined to "Oh, shrimp." → *now* two passages, and the second starts with the speech.

| | |
| --- | ---: |
| Videos where another way was chosen | 0 |
| Differences from the tested way, other than this repair | 0, with and without the model |
| Places that this repair changed | 1,827 |
| Videos where a word was lost or moved (labels aside) | 0 |

**What changes for captions with punctuation**, counted in stretches between two cuts that both versions have:

| | Stretches |
| --- | ---: |
| The same | 99,520 (62%) |
| A short sentence was joined | 52,402 (32%) |
| A pause used to cut a sentence | 9,840 (6%) |
| Something else | 13 |

All 13 were read. In most of them a label inside a sentence was dropped before and stays now; in the others short pieces are grouped another way.

**The real model through the product**, on six videos (three Spanish, three Chinese) with scores from the experiments: the largest difference between two scores is 0.010, and all 223 passages are the same.

**An update gives the same index as a full build**: no row differs, except the known spelling of some suggestions, and all searches agree. Checked without the model on 309 videos (300 searches), and with it on 33 videos (96 searches).

| What it costs | |
| --- | ---: |
| Full build of 71 videos, 14 of them with the model (4 threads, this Mac) | 157 s |
| The same build again, with stored scores | 28 s |
| Memory of the serving process before, during and after (Linux container) | 49, 1,275 and 107 MB |
| Cutting one Spanish video, without the model (this Mac) | 0.20 s, before 0.11 s |

- **Without one extra call the process would have kept 550 MB**, because the C library holds on to freed memory. 107 MB stayed the same over three builds in a row; about 40 MB of it are the libraries.
- `onnxruntime` can send usage data. The product switches that off before it loads the model.

Read by Claude: 34 random passages from those 14 videos.

> *Good.* "pues como la tienda de campaña tenía agujeros empezó a entrar el agua dentro de la tienda y nos empezamos a mojar"
>
> *Borderline.* "a que se secaran en el baño y nos fuimos a la playa": clear, but it begins inside a sentence.
>
> *Bad.* "efectivamente había vaciado por completo la batería del coche y no quedaba batería entonces me bajé del coche": the length limit ended it, and a sentence end inside was missed.

**Many passages still end at the length limit** and not at a sentence end: 480 of the 1,669 in those 14 videos (29%), against 658 of the 11,130 (6%) in the 57 videos with punctuation. That is the weak spot of captions without punctuation, and step 5 should look at it.

## 9. English and Russian, and joining after the model

**The question:** steps 1 to 4 left two things unjudged. Are the model's cuts better in English and Russian too? And does joining short sentences help where the model cut, in Chinese and in captions without punctuation? These are the four languages that the server collects.

**The rules, fixed in `config-v3.json` before drawing:**

- A language keeps the rules unless `new` is ahead over all 40 clips and not behind on the real ones.
- Joining is switched off where it scores lower. A tie keeps it. The Spanish result counts for all captions without punctuation, the Chinese one for Chinese.
- Without 8 of 10 wrong cuts refused in both passes, a test decides nothing.

Prompt, weights and intervals are those of section 3, and the passages come from the product's own code. 72 calls to Sonnet judged 240 clips and 40 controls, each twice.

### English and Russian: the model stays

`new` is the model with joining, `rules` what the product does without the model. Version 0.9.0 scored the same as `rules` in both languages.

| | Clips | Videos | Rules | New | Difference (interval) | Better / worse |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| **English** | 40 | 25 | 4.4 | **75.6** | **+71.3 (57.0 to 86.3)** | 33 / 2 |
| — real | 20 | 5 | 5.0 | 61.3 | +56.3 (32.5 to 76.3) | 14 / 2 |
| — punctuation removed | 20 | 20 | 3.8 | 90.0 | +86.3 (73.8 to 96.3) | 19 / 0 |
| **Russian** | 40 | 24 | 13.8 | **60.6** | **+46.9 (30.8 to 61.9)** | 26 / 2 |
| — real | 20 | 10 | 13.8 | 65.0 | +51.3 (33.8 to 70.0) | 12 / 1 |
| — punctuation removed | 20 | 14 | 13.8 | 56.3 | +42.5 (17.5 to 64.5) | 14 / 1 |

- **Half of the clips are a simulation.** The server has no English or Russian captions without punctuation. The real ones are 5 English and 10 Russian videos that earlier experiments left; the others lost their marks, capitals and speaker signs. In English the new cuts score lower on the real ones; those that were read have more misheard words.
- 10 of 10 wrong cuts were refused in English and 9 of 10 in Russian. The judge agreed with itself on 94% and 87% of the passages (kappa 0.87 and 0.71).
- **The rules mostly run into a limit:** 31 of 40 English and 23 of 40 Russian passages end there, and score 0 and 5 points.
- The ways differ for 93% of the words drawn in English and 92% in Russian, so this gain, unlike the others in this report, holds for nearly every passage.

> *A win.* `job`: "~~those workers to carry out the president's agenda because of their significant role in Prosecuting Trump~~ many of the people who were fired by email are longtime civil servants with job protections **that allow them to appeal and Sue over their dismissal**"
>
> *A loss.* `part of`: "~~recently i came across a list of more names~~ some i recognized most i did not this list written down typed out submitted to congress part of an initiative within the fbi". The model cut off the start that the rest needs.
>
> *Borderline.* `Это`: "это Даже вопрос не к людям Это вопрос к конструкторам самолётов". Accepted once, called unclear once.

### Joining: on in Chinese, off in captions without punctuation

| | Clips | Videos | Alone | Joined | Difference (interval) | Better / worse | Decision |
| --- | ---: | ---: | ---: | ---: | --- | ---: | --- |
| Chinese | 80 | 55 | 71.9 | **80.0** | +8.1 (−1.9 to 19.2) | 20 / 15 | **stays on** |
| Spanish without punctuation | 80 | 70 | **66.3** | 63.4 | −2.8 (−16.0 to 10.8) | 16 / 20 | **goes off** |

- **The Spanish result is a tie, and the rule decided it.** The interval allows a clear gain as well as a clear loss.
- **What joining does there:** it takes away `unclear` (31 → 5 marks of 160 answers) and brings in `ends_mid` (17 → 36) and `starts_mid` (15 → 20). In 19 of the 20 losses the joined passage was marked as starting or stopping inside a sentence.
- **Why:** where nothing is written, the neighbour is often itself a badly cut piece. With punctuation, a neighbour is nearly always a whole sentence, and in section 6 joining won.
- **What it costs:** passages under 8 words stay at 32% in these 75 videos, where joining would leave 9%. The two ways differ for 19% of the words drawn; in Chinese for 6%.
- All 10 wrong cuts were refused in both tests. The judge agreed with itself on 90% (Chinese) and 92% (Spanish).

> *A win.* `desenchufar`: "desenchufar" → "desenchufar **si desenchufas la lámpara ya no nos electrocutamos vale No hay electricidad**"
>
> *A loss.* `seguro`: "seguro que aprender español es tu Hobby" → "**leer** seguro que aprender español es tu Hobby"
>
> *A win.* `好点`: "要好点" → "**这个海椒 今年子收成好不好 今年子前头（面）不干啦 （前面天气不干燥）** 要好点"
>
> *A loss.* `心意`: "不过不管用什么方式只要心意到了 收到的人都能感受到那份关心" → the same with "**时间过得真快**" after it, which belongs to the next topic.

**An idea, seen only after the result and therefore no evidence:** joining gains most for the shortest passages. A test with a limit of about 3 words would need new clips.

| Passage without joining | Spanish: clips, better / worse | Chinese: clips, better / worse |
| --- | ---: | ---: |
| 1 to 3 words | 10, 4 / 2 | 4, 3 / 0 |
| 4 to 7 words | 25, 6 / 6 | 25, 12 / 2 |
| 8 words or more | 43, 5 / 12 | 51, 5 / 13 |

(In two Spanish clips the way without joining cut through the searched words.)

### What changed in the product

`Cutter` no longer joins where the model cut captions without punctuation. Chinese, punctuated captions and the rules without a model join as before. `compare_product.py` found no difference from the tested way on all 887 videos, and the counts for punctuated captions are those of section 8.

**So some English and Russian clips were judged with a join that does not ship.** The passage is the same for 22 of the 40 English and 26 of the 40 Russian clips. Even if every other clip scored 0, the model would lead by about 47 to 4 points in English and 40 to 14 in Russian.

**The weak spot stays:** passages that end at the length limit. They are 7% of the model's passages in the English videos of this test, 14% in Russian, 22% in Spanish and 51% in Chinese. Few were judged, but they score lower: 32 points against 68 in Spanish (11 clips) and 67 against 82 in Chinese (12 clips), both with joining.

Read by Claude: all 4 clips that the model lost in English and Russian, 10 wins and all 5 ties of English, 10 wins and 5 ties of Russian, and all 71 clips with different scores in the two tests of joining.

## 10. Before the release: the server's corpus with the new version

28 December 2026. The server's caption cache of that day, 723 videos, was indexed on a laptop with the code of 0.10.0, the model and the server's channel lists. Russian was switched on for this, which
the server had off. The question was whether anything is broken that the samples above could not show. A serious fault would have stopped the release.

| | Videos | Cut by the model | Passages |
| --- | ---: | ---: | ---: |
| English | 142 | 0 | 63,035 |
| Spanish | 325 | 75 | 65,856 |
| Chinese | 88 | 88 | 9,470 |
| Russian | 8 | 0 | 3,401 |

No track was cut without the model (`model_missing`), and `compare_product.py` found no difference from the tested way on all 987 local tracks. The build took 23 minutes with 4 threads, while tests ran beside it.

**Stored clips.** Acervo had 425 clips that name a passage (snapshot of 25 December 2026, IDs only, almost all Spanish):

| | Clips |
| --- | ---: |
| Same passage | 97 |
| Had its passage in 0.9.0, and is cut differently now | 127 |
| Had lost its passage before | 201 |

For a clip without its passage, Acervo shows the saved sentence and a link that opens the video at the saved time, but not its player. For 312 of these 328 clips the new index has a passage at the same moment of the same video,
so they could be linked again; 16 have none.

**Twenty random passages of each language were read by Claude**, a random passage of a random video each (seed `0.10.0-<language>`), with the end and the start of its neighbours. The question was whether the passage is whole and could be understood.

| | Fine | Not fine | Why not |
| --- | ---: | ---: | --- |
| English | 15 | 5 | 3 of one or two words ("Okay.", "Yeah.", "Nut butter."), 2 stopped at the length limit |
| Spanish | 14 | 6 | 2 stopped at the limit, 2 begin inside a sentence, 2 too short ("Camila.", "la verdad es que sí") |
| Russian | 18 | 2 | Two very short exchanges |
| Chinese | 19 | 1 | Mixes two speakers. Five more stopped at the limit, but at the end of a caption line, and can be understood |

- **What remains is known:** passages at the length limit, and single words with nothing near enough to join. No new kind of fault appeared.
- These are random passages, not search results, so the shares say nothing about what a learner sees. One reader, 80 passages, no sound.

## Limits

- **Sonnet judged, not the owner.** With the new prompt the two agree in Spanish at kappa 0.63 and 0.59. For Chinese nobody has checked it beyond the wrong cuts. All clips named as "read" were read by Claude, not by a person.
- **Removed punctuation is a stand-in** for captions that never had any. Section 4 has 6 to 10 videos for most languages.
- Clips were drawn only where the ways differ, in section 2 for 231 of 640 words (36%). Over all clips every gain is much smaller.
- The numbers of section 6 belong to "join all" without the change of section 7.
- Section 8 compares places, not quality. Its made-up scores say nothing about languages where no real ones exist.
- **Joining was judged only in Spanish and Chinese.** English, Russian and the other languages follow the Spanish result.
- **Apart from the server's four languages nothing was judged.** The other 14 have only the automatic score of section 4, and Thai has none.
- **Section 9 has few videos in some places**: 5 real English and 10 real Russian ones. Videos that mention a subject the owner does not want in this repository were left out (`excluded_videos`).
- Speed was measured on one text and one evening. Building the index itself comes on top (354 seconds for 455 videos).

## Departures from the plan

- **Section 5 has 206 clips, not 240.** The owner had raised it from 120 to 240, half of them from channels for learners. Those 18 videos gave only 86 different passages, even after 60 draws per video. Nothing was added after judging.
- **Section 9 has 80 clips for each test of joining, not 40.** Decided before drawing, because 40 could not tell a small effect from chance.
- Intervals in sections 5 and 6 resample videos, not single clips. Decided before any result, like the weights of the faults and the closed leaks.

## Found on the way

- **`wtpsplit-lite` 0.2.0 does not work with `tokenizers` 1.0**, which a fresh install picks. The product's extra must ask for `tokenizers<1`; 0.23.2 works.
- `onnxruntime` 1.32 left a device ID in `~/.cache/Microsoft/DeveloperTools/.onnxruntime`. It can send usage data; the product switches that off (section 8).

## Files and commands

Committed, for the first round: `config-v1.json`, `judge-prompt.md` (the pilot's, plus: a passage may begin with a conjunction), `results.json`, `tuning-384.json` (the settings for step 384), `clips.jsonl` (60 clips and 10 controls with both answers), `judge-replies.jsonl`, `run_cuts.py` and `measure_speed.py`.

For the tests of sections 3 to 7: `config-v2.json` (sizes, weights and all rules), `judge-prompt-v2.md`, `results-step2.json`, `clips-step2.jsonl` (every clip with its passages and both answers; the owner's 40 clips only by ID, their text is in the pilot's file; the surrounding text of one clip is left out because of its content), `judge-replies-step2.jsonl` and `run_tests.py`.

For section 9: `config-v3.json`, `run_checks.py`, `results-step5.json`, `clips-step5.jsonl` and `judge-replies-step5.jsonl`.

The captions and raw outputs are in the ignored `data/experiments/better-cuts/`, those of sections 3 to 7 in `step2/`, those of section 9 in `step5/`.

```bash
P="uv run --no-sync python experiments/passage-extraction/run_passages.py"
$P scores --stride 384 --output data/experiments/better-cuts/sat12l-384          # then: tune, with the same --output
$P scores --model sat-3l-sm --output data/experiments/better-cuts/sat3l          # then: tune
uv run --no-sync python experiments/better-cuts/run_cuts.py blocks               # then: chinese, sample, judge, result, publish
python measure_speed.py text.txt --model sat-12l-sm --batch 4 --blocks 12        # on the server

T="uv run --no-sync python experiments/better-cuts/run_tests.py"
$T prompt                                                                        # section 3
$T ends && $T ends-result                                                        # section 4; `ends de fr` for some languages
$T steps && $T judge steps && $T result steps                                    # section 5
$T joining && $T judge joining && $T result joining                              # section 6
$T torn && $T judge torn && $T result torn                                       # section 7
$T publish

uv run --no-sync python experiments/better-cuts/compare_product.py --every 1     # section 8, about 7 minutes; 1 minute for a sample
C="uv run --no-sync python experiments/better-cuts/run_checks.py"                # section 9; all four tests can run side by side
for t in en ru es zh; do $C scores $t && $C draw $t && $C judge $t && $C result $t; done
$C publish
U="uv run --no-sync python experiments/incremental-indexing/compare_update.py --output data/experiments/better-cuts/update.json"
$U && $U --videos 36 --small 12 --added 8 --removed 3 --searches 100 --sentence-model data/experiments/better-cuts/model
```

Models: `sat-12l-sm` at `d70c72a9331b2d5a9e82baad00c64964a23a09bb`, `sat-3l-sm` at `137da054051ad9f1eac42025f758db4ac9f22535`, the tokenizer of `facebookAI/xlm-roberta-base` at
`e73636d4f797dec63c3081bb6ed5c7b0bb3f2089`, `onnxruntime` 1.29.0. Judge: `claude-sonnet-5-6`, medium effort, 8 clips per call, two passes. Sections 3 to 7 took 133 calls, section 9 took 72.
