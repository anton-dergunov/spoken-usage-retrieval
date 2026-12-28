# What do the better cuts cost, and should short sentences be joined?

**Status:** steps 1 and 2 of [Plan 38](../../plans/38-ship-better-cuts.md), 28 December 2026. The tests that follow from them (the rest of step 2) and the check of English and Russian (step 5) are still to come.

**Decisions**

- **The large model `sat-12l-sm` runs on the server.** It reads in steps of 384 tokens instead of 256, which is about a quarter less work with the same quality in Spanish. Chinese keeps 256 for now. No other language was tested yet.
- **The small model `sat-3l-sm` is out.** It is four times as fast but finds sentence ends clearly less well.
- **Joining short sentences does not ship as tested.** It won by 11 points, but the interval includes zero, and the rule was fixed before judging.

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

## Limits

- Sonnet judged, not the owner. In the pilot the two agreed in Spanish at kappa 0.66. All 19 clips with a different answer were read by Claude.
- The larger step was tested against real sentence ends only in Spanish.
- Clips were drawn only where the ways differ: 231 of 640 (36%). Over all punctuated clips the gain would be about 4 points.
- Speed was measured on one text and one evening. Building the index itself comes on top (354 seconds for 455 videos).

## Found on the way

- **`wtpsplit-lite` 0.2.0 does not work with `tokenizers` 1.0**, which a fresh install picks. The product's extra must ask for `tokenizers<1`; 0.23.2 works.
- `onnxruntime` 1.32 left a device ID in `~/.cache/Microsoft/DeveloperTools/.onnxruntime`. Before the release, check whether it sends usage data and switch that off.

## Files and commands

Committed: `config-v1.json`, `judge-prompt.md` (the pilot's, plus: a passage may begin with a conjunction), `results.json`, `tuning-384.json` (the settings for the product), `clips.jsonl` (60 clips and 10 controls with both answers),
`judge-replies.jsonl`, and the two scripts. The captions and raw outputs are in the ignored `data/experiments/better-cuts/`.

```bash
P="uv run --no-sync python experiments/passage-extraction/run_passages.py"
$P scores --stride 384 --output data/experiments/better-cuts/sat12l-384          # then: tune, with the same --output
$P scores --model sat-3l-sm --output data/experiments/better-cuts/sat3l          # then: tune
uv run --no-sync python experiments/better-cuts/run_cuts.py blocks               # then: chinese, sample, judge, result, publish
python measure_speed.py text.txt --model sat-12l-sm --batch 4 --blocks 12        # on the server
```

Models: `sat-12l-sm` at `d70c72a9331b2d5a9e82baad00c64964a23a09bb`, `sat-3l-sm` at `137da054051ad9f1eac42025f758db4ac9f22535`, the tokenizer of `facebookAI/xlm-roberta-base` at
`e73636d4f797dec63c3081bb6ed5c7b0bb3f2089`, `onnxruntime` 1.29.0. Judge: `claude-sonnet-5-6`, medium effort, 8 clips per call, two passes.
