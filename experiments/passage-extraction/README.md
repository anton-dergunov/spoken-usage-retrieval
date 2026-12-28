# Can a model cut captions into better passages than the rules?

**Status:** complete, 27 December 2026. This was the pilot of Plan 25, which is finished and removed from the roadmap.

**Decision: yes, where captions have no punctuation.** There, and in Chinese, a small sentence-splitting model together with the pauses replaces the rules.
Where captions have punctuation, it is enough that a pause no longer cuts. Both are in the product since version 0.10.0 ([report](../better-cuts/README.md)).

A **passage** is what a learner reads and hears. Until now one set of hand-written rules cut it, and nobody had compared them with anything.
No method uses audio: they read the caption text and the times in the caption file.

## Result

Share of clips whose passage is good enough to show to a learner:

| Clips | Judge | Rules (today) | Pause rule | SaT | **SaT + pause** | Gemini |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Spanish without punctuation, 24 | owner | 17% | 21% | 75% | **88%** | 79% |
| Spanish with punctuation, 16, only where methods differ | owner | 38% | 63% | 63% | **69%** | 75% |
| Spanish without punctuation, 60 | Sonnet | 3% | 10% | 62% | **73%** | 77% |
| Spanish with punctuation, 40, only where methods differ | Sonnet | 16% | 35% | 58% | **56%** | 65% |
| Chinese, 60 | Sonnet | 23% | 38% | 73% | **80%** | 88% |

Difference in points, with a paired 95% bootstrap interval:

| Clips | Judge | SaT + pause − rules | Pause rule − rules | SaT + pause − pause rule |
| --- | --- | ---: | ---: | ---: |
| Spanish without punctuation | owner | **+71** (46 to 92) | +4 (−17 to 25) | **+67** (42 to 88) |
| Spanish with punctuation | owner | +31 (0 to 63) | **+25** (6 to 50) | +6 (−19 to 31) |
| Spanish without punctuation | Sonnet | **+69** (57 to 80) | +7 (−2 to 16) | **+63** (49 to 74) |
| Spanish with punctuation | Sonnet | **+40** (23 to 56) | **+19** (4 to 34) | **+21** (10 to 34) |
| Chinese | Sonnet | **+57** (43 to 71) | **+15** (3 to 27) | **+42** (26 to 57) |

- **Without punctuation the model wins clearly**, and does about as well as Gemini, which stands for the best result we could hope for.
- **With punctuation most of the gain needs no model.** On these captions the pause rule means that a pause never cuts. What the model adds on top is open for the owner; Sonnet sees more.
- **The gain with punctuation is smaller than it looks**, because only clips where the methods differ were judged. They are 29% of all (100 of 344 drawn).
  Over all punctuated clips the owner's numbers mean about 7 points for the pause rule and 9 for SaT + pause.
- **This grows with the corpus.** Of the local Spanish videos, all 36 from 2022–2024 have no punctuation, 16 of 72 from 2025, and none of 174 from 2026. A larger corpus reaches further back.

### What the owner wants from a passage

- **Not too short.** "Too short" was marked 5 times for SaT alone and once for SaT + pause, which cuts less. That is one more reason for the combination.
- **One or two complete sentences.** The best passages had about 20 words (the middle half: 13 to 28).

| Words in the passage | 1–5 | 6–10 | 11–15 | 16–22 | 23–28 | 29 or more |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Good, of all passages judged | 2 of 10 | 6 of 14 | 13 of 20 | 22 of 37 | 12 of 18 | 10 of 32 |

- **Something the pilot could not see:** in 60 of the punctuated Spanish videos, 47% of the 18,434 passages have fewer than 6 words. All methods agree on them, since a written
  sentence end stands there, so they were never judged. Whether such sentences should join their neighbour is the most useful open question, and Plan 38 answers it before labels are collected.

## How the decision was made

**The rule, fixed before judging:** if Gemini beats the rules by at least 20 points and SaT or SaT + pause wins back half of that, go on to the full comparison
("stage 2") of more methods and languages. All three groups gave that answer.

**We did not follow it, and ship instead.** This is a departure, decided by the owner on 27 December 2026 after seeing the results:

- Stage 2 meant about 360 more screens in Spanish, English and Russian. At the owner's pace (68 seconds between screens, median) that is about 7 hours.
- It would mostly confirm what is clear: the difference without punctuation is large in both judges' eyes.
- English and Russian get a check by Sonnet before the release instead.

**Chinese ships on a language model's judgement alone.** Plan 25 had ruled that out. The owner changed the rule, because Sonnet passed every check set in advance:

| Check on Sonnet | Limit | Result |
| --- | --- | --- |
| Rejects deliberately wrong cuts, in both of its passes | 8 of 10 per language | 10 of 10 Spanish, 10 of 10 Chinese |
| Agrees with the owner in Spanish (kappa, 131 passages) | 0.4 | **0.66**, the same answer for 83% |
| Agrees with itself, with the passages in another order (kappa, 576 passages) | — | 0.86 |
| The owner agrees with themselves (4 clips again, 13 passages) | — | 13 of 13 |

## The methods

All share the reading of the captions, the limits (15 seconds, 32 words), the joining of very short groups and the times of the clip. Only the choice of cuts differs.

| Name | Method |
| --- | --- |
| Rules | The rules of version 0.9.0: sentence marks, change of speaker, a pause of 0.9 s, the limits |
| Pause rule | The same, with a pause length from the video itself (its 85th percentile). With punctuation, a pause never cuts |
| SaT | `sat-12l-sm`, which gives every word a probability that a sentence ends there. The best set of cuts within the limits |
| SaT + pause | The same, with the pause added to the score. A written sentence end always cuts |
| Gemini | `gemini-3.1-pro-preview` with high thinking. The ceiling; it can never be shipped |

**Pauses come from the caption file.** Automatic captions give only the start of each word, so the step to the next word is compared with the usual step in that video.
A slowly spoken word, music or laughter looks the same as silence. Chinese captions time whole lines, so there the gap between two lines counts.

**Settings without anyone's labels.** 48 punctuated learner videos lost their punctuation and capitals, and YouTube's own sentence ends were the answer to find. Half of them set the
settings, the other half gave these scores:

| | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| Rules | 0.50 | 0.36 | 0.42 |
| Pause rule | 0.44 | 0.59 | 0.51 |
| SaT | 0.62 | 0.78 | 0.69 |
| SaT + pause | 0.71 | 0.74 | **0.72** |

- With punctuation kept, the rules find YouTube's sentence ends with F1 0.88, and 0.96 if a pause never cuts.
- Gemini reached 0.77 on 40 windows of the test half, where SaT + pause had 0.72.
- Chinese has no punctuated captions to tune on. It uses SaT's threshold 0.25 and the Spanish weight for pauses, both untested.

**What the methods do to the corpus** (without the videos used for tuning):

| | Videos | Passages by the rules | Ended by the length limit, rules → SaT + pause | Mean length, rules → SaT + pause |
| --- | ---: | ---: | --- | --- |
| Spanish without punctuation | 52 | 2,898 | 52% → 17% | 9.5 s → 5.6 s |
| Spanish with punctuation | 172 | 59,905 | 3% → 4% | 2.5 s → 2.6 s |
| Chinese | 38 | 5,992 | 78% → 70% | 11.1 s → 8.3 s |

In Chinese most passages still end at a place the model does not call a sentence end. It picks better places, but creators' lines rarely end a sentence clearly.

## The sample

- Drawn with a fixed seed before any Gemini or Sonnet output existed, at most 2 clips per video. The searched word or phrase comes from common, middle and rare frequency bands.
- **Spanish:** 60 clips from 52 videos without punctuation (`easy-spanish`, `spanish-after-hours`), and 40 from punctuated videos, only where the local methods disagree.
  The owner judged the first 24 and 16 of them.
- **Chinese:** 60 clips of `dashu-mandarin` (30), `mr-wildman` (15) and `mediastorm` (15). The slower channels for learners were not on the server yet.
- The owner heard each stretch and each passage in Goldset, with shuffled letters and no word about methods. Sonnet read the same passages, the text around them and the pauses.
- Everything ran on 26 and 27 December 2026.

## What the clips show

**A clear win.** `estudiar`, without punctuation. The rules begin inside a sentence and run into the next:

> *Rules, not good:* para aplicar en o para llevar vuestra rutina de **estudiar** español no para que pueda ser un poco más dinámica un poco más eficiente puede ser un poco más divertido perfecto
>
> *SaT + pause, best:* y hoy queremos ofreceros un par de técnicas sencillas para aplicar en o para llevar vuestra rutina de **estudiar** español

**A win without a model.** `lavandería`, with punctuation. The speaker only paused:

> *Rules, not good:* En esta **lavandería** también hay una mesa y encima de la mesa
>
> *All others, best:* En esta **lavandería** también hay una mesa y encima de la mesa hay muchas toallas.

**A borderline clip.** `Entonces`. The owner chose the longest passage and noted "The excerpt itself is bad": the speech is unclear, and no cut repairs that.

> *SaT + pause:* Y nos dieron las y las dos y las 12 me acuerdo hablaba de que nos dieron est a la hora esa y tenías que estar allí no **Entonces** esto Te recuerda

**A failure of the winner.** `has`. It begins after *cuéntanos en los comentarios*, which only Gemini kept:

> *SaT + pause, not good:* si **has** estado en alguna de estas dos ciudades Queremos saber qué opinas

**The owner's notes on single clips**

- `levant`: "Levant is probably levantaba in this case." The captions misheard the word, so the search found a word that was not said.
- `prestas`: "“serio me prestas dinero bu me salvas la vida eh genial” Is the best and what I hear on both b and d." Two different texts sounded the same, probably because every clip
  starts 0.35 s early and ends 0.65 s late.
- `un punto en`: "B is better, but missing the start part."

### Where Sonnet and the owner differ

All 27 Spanish passages with a different or divided answer were read:

- **Sonnet is stricter.** It refused 15 passages twice that the owner accepted. Five begin with *y*, *porque* or *pero*; most others begin or end a few words inside a sentence. The owner accepts these if they can be understood.
- **The other way there are 3**, all accepted by Sonnet twice. One was too long for the owner (`prestas`), one began inside a sentence (`dice`), and one is hard to explain: `voy` without
  its last words "si no" was refused, while the version with them was accepted.
- For 9 more, Sonnet's two passes disagreed. The owner had accepted 7 of them.
- A judge for later work should be told that a passage may begin with a conjunction.

**Chinese, read by Claude, not by a person:** 10 of the 13 clips where SaT + pause was refused at least once, and 6 where it was accepted twice.

- Most refusals are right: `您有真的遇到过` stops inside the question, and another passage ends on `这个男生吧`, the start of the next sentence.
- Where Sonnet seems wrong, it is mostly too kind to long passages of the *rules* that run several turns together. So the advantage of SaT + pause does not come from Sonnet's mistakes.
- In one clip the captions repeat the same line again and again. Every method except SaT alone shows it as 0.4 seconds of speech.

### One clip followed by hand

`tomado`, video `BVRBeWBFA5I`. In the caption file *esta* starts at 36.92 s, *tomado* at 38.20 and *melocotón* at 39.84, and the next word at 40.84. SaT + pause gives the passage 36.92–40.24, because a
word lasts at most 0.4 s, and the clip 36.57–40.89. On screen `6b48c644e628cc` this was card A. The owner marked it good and best, and the rules' 15.6 seconds "too long". Sonnet accepted it in both passes.
In `clips.jsonl` it is clip `1d5a3a91185ed8`.

## Limits

- **One person judged, and few clips.** 40 Spanish clips, of which 16 with punctuation, so the intervals there are wide.
- **The page could not say that an excerpt itself is bad.** Some were, because people mumble, rush or are misheard. The owner asks to take single answers with a grain of salt. Such clips are for ranking and
  selection to avoid ([Plan 26](../../plans/26-evaluation-labeling-and-llm-judge.md)).
- **Sonnet reads and does not hear.** That it agrees with the owner in Spanish does not prove that it is right in Chinese.
- **Only two channels** supply all Spanish captions without punctuation, both made for learners and clearly spoken.
- **English, Russian and the other languages were not tested.**
- **Speed was not measured on the server.** SaT ran on a Mac's GPU, from the original weights. Its published ONNX file gives the same probabilities within 0.0046.

## Departures from the plan

- `gemini-4-argon`, the stronger Gemini, answered 429 to nearly every trial call and was dropped by the rule in the plan. It answered 2 of 40 windows.
- How often the methods disagree was counted on all videos of the four enabled Spanish channels that were not used for tuning, not on the whole corpus.
- 44 of Sonnet's second passes were asked again, before any Spanish answer was read, because the passages had come in the same order as in the first.
- Sonnet's Spanish answers stayed unread until the owner had finished.

## Files

| File | Content | Committed? |
| --- | --- | --- |
| `config-v1.json`, `ceiling-prompt.md`, `judge-prompt.md` | Seed, sizes, models, decision rule, prompts | yes |
| `passages.py`, `run_passages.py`, `listening_task.py`, `providers.py`, `goldset_ui/` | Methods, stages, the judging task, the calls to models | yes |
| `results.json`, `tuning.json`, `trial-result.json` | All numbers above | yes |
| `clips.jsonl` | 160 clips and 20 planted controls: passages, methods, the answers of the owner and of Sonnet | yes. The surrounding text of one clip is left out because of its content |
| `owner-labels.json`, `judge-replies.jsonl` | The answers as given | yes |
| `data/experiments/passage-extraction/` | Captions, audio, SaT's probabilities, Gemini's replies, costs | no |

## Doing it again

```bash
uv sync --extra passage-experiments --extra audio-experiments
uv run --no-sync python experiments/passage-extraction/run_passages.py scores   # then tune, trial, sample, cut, judge
uv run --no-sync python experiments/passage-extraction/listening_task.py audio  # then build
goldset push data/experiments/passage-extraction/labelling/passage-cuts         # and after judging: goldset pull
uv run --no-sync python experiments/passage-extraction/run_passages.py report --labels <folder>/passage-cuts.latest.json
uv run --no-sync python experiments/passage-extraction/run_passages.py publish --labels <folder>/passage-cuts.latest.json
```

- Models: `sat-12l-sm` through `wtpsplit-lite` 0.2.0; `gemini-3.1-pro-preview` on Vertex, $7.18 in all; `claude-sonnet-5-6` with medium effort through Claude Code, 8 clips per call and two passes.
- The `split` argument of `segment_payload`, added for this experiment, changes nothing by itself: the IDs of 222,458 passages in 816 caption tracks are the same before and after.
- YouTube refused audio with HTTP 403 until yt-dlp 2026.12.12, which the project now requires. Every refused video worked on a later try.
