# Do the new passage rules cut better?

**Status:** complete, 25 December 2026. The rules ship in version 0.7.0.

**Result: yes in the cases that were known to be wrong, and no language got worse overall.** A passage is the sentence or two that
a learner reads and hears. Version 0.7.0 takes the captions from YouTube's speech recognition and corrects where a passage starts and ends.

## Question and criteria

The question was whether the corrections do harm elsewhere. They count as a success if

- each known defect is gone in real captions, and
- in no language more passages end in the middle of a sentence, or become very short or very long, unless reading shows that they are better.

No model is involved. Both versions cut the same files, so every difference comes from the rules.

## Data

554 cached caption tracks in 19 languages, each video once: Spanish 306, Russian 34, English 28, Chinese 17, and 10 to 15 in each other language. They come from the local
corpus, the production server's cache, and the [caption experiment](../caption-sources/README.md). Only captions that the product now uses take part: automatic
ones, and creator captions in Chinese. Two Spanish tracks that turned out to be machine translations and videos of the blocked channel are left out.

## Counts

"Changed" is the share of the old passages that no longer exist, because the text or the times are different. In several languages most of it is only the speaker
sign `>>` that is no longer shown at the start.

| Language | Videos | Changed | Ends at a sentence end | Under 4 words | Over 10 s | Two speakers |
| --- | ---: | ---: | --- | --- | --- | --- |
| es | 306 | 5% | 87.7 → 87.9% | 27.4 → 27.5% | 4.3 → 4.3% | 0 → 0% |
| ru | 34 | 18% | 80.2 → 80.8% | 16.1 → 14.2% | 9.2 → 9.1% | 2.9 → 3.1% |
| en | 28 | 26% | 91.4 → 90.9% | 21.8 → 20.5% | 2.5 → 2.4% | 3.5 → 3.2% |
| pl | 15 | 34% | 63.8 → 63.1% | 19.4 → 14.7% | 17.5 → 18.3% | 2.5 → 5.8% |
| nl | 15 | 1% | 77.7 → 77.7% | 22.3 → 22.5% | 6.8 → 6.7% | 0 → 0% |
| fr | 15 | 3% | 73.1 → 73.1% | 10.8 → 10.7% | 6.8 → 6.6% | 0 → 0% |
| de | 14 | 4% | 73.0 → 72.8% | 11.4 → 11.1% | 14.2 → 14.2% | 0 → 0% |
| ar | 10 | 22% | 60.7 → 57.3% | 12.7 → 12.0% | 25.3 → 22.9% | 6.8 → 5.7% |
| el | 10 | 25% | 83.0 → 81.5% | 19.9 → 18.3% | 8.2 → 7.9% | 5.7 → 4.5% |
| hi | 10 | 6% | 68.9 → 69.5% | 14.4 → 14.7% | 5.7 → 5.9% | 0 → 0% |
| id | 10 | 6% | 80.4 → 81.8% | 30.0 → 30.5% | 12.2 → 11.8% | 0 → 0% |
| it | 10 | 15% | 71.7 → 70.7% | 16.1 → 15.1% | 14.9 → 15.0% | 1.8 → 1.9% |
| ja | 10 | 5% | 74.4 → 74.2% | 23.5 → 23.7% | 3.0 → 3.0% | 0 → 0% |
| ko | 10 | 24% | 81.2 → 80.2% | 30.1 → 27.8% | 10.2 → 10.3% | 3.1 → 5.4% |
| pt | 10 | 28% | 73.7 → 72.9% | 18.6 → 16.1% | 5.9 → 5.9% | 4.2 → 5.6% |
| th | 10 | 64% | 2.1 → 0% | 2.6 → 4.7% | 28.8 → 13.5% | 40.1 → 23.7% |
| tr | 10 | 13% | 93.6 → 94.9% | 23.9 → 22.1% | 3.1 → 2.9% | 1.8 → 2.1% |
| vi | 10 | 22% | 87.0 → 86.9% | 16.5 → 15.5% | 0.3 → 0.4% | 3.9 → 4.6% |
| zh | 17 | 0% | 4.8 → 4.7% | 0.8 → 0.8% | 60.5 → 60.5% | 0 → 0% |

- **The share that ends at a sentence end falls by up to 3.4 points (Arabic).** An old passage that ran over a change of speaker to the next full stop is now two, and the first
  one ends where that speaker was interrupted.
- **Thai changes most.** It has almost no punctuation but many speaker signs, so passages of 32 words with several speakers become passages of 14. Its 2.1% "sentence ends"
  were periods of abbreviations.
- **Chinese does not improve.** 72% of its passages are still cut by the length limit. That was for the [comparison of methods](../passage-extraction/README.md), and version 0.10.0 [improved it](../better-cuts/README.md).

## What the captions showed

These facts changed the rules that had been planned:

- **`>>` is YouTube's speaker sign**, in 11 of the 18 languages. A dash is not one: in automatic captions it is a minus, or stands inside a Russian sentence.
- **`>>` before a lower-case word is often misplaced** ("be with a 21 >> with like a 19-year-old"), so it does not cut there.
- **Every square bracket in automatic captions names a sound**, except `[ __ ]`, a censored word. Names such as `[Alex]` occur only in creator captions.
- **`…` is nearly absent** from automatic captions: 4 cases.
- **A number with a period goes on only in German, Polish and Turkish.** Elsewhere the period ends the sentence: "covid 19. too many people".
- **A colon does not show a speaker in Chinese.** One of the two cases was "第一步：" ("step one:"), so there is no rule for `NAME:`.

## Reading

Read by the coding agent, not by the owner, and in no language by a native speaker. Samples were drawn at random with a fixed seed, without passages that lost only the
speaker sign (the first Polish, Thai and English samples still had these).

| Round | Read |
| --- | --- |
| First rules | 45 es, 35 ru, 70 en, 22 pl, 12 th; and 52 places with `>>` before a lower-case word in 8 languages |
| After four corrections | 116 places in 11 languages where a period no longer ends the sentence |
| Final rules | 16 es, 14 ru, 14 en, 5 ko, 6 pt, 5 tr; and 42 joined exchanges in en, pl and th |

The first round led to four corrections: `>>` before a lower-case word, several labels in a row, numbers with a period, and initials.

**Better**

| Defect | Before | After |
| --- | --- | --- |
| Title | "…a long, hard, cold night for Mr." / "Pra." | "…a long, hard, cold night for Mr. Pra." |
| Abbreviation | "Personalkosten von ca." / "3.300." | "Personalkosten von ca. 3.300." |
| German date | "Sie spielt im 4." / "Jahrhundert nach Christus" | "Sie spielt im 4. Jahrhundert nach Christus" |
| Speakers | "So it's a really good way to >> Yeah, and you can trade it up…" | "So it's a really good way to" / "Yeah, and you can trade it up…" |
| Question and answer | ">> Как вас зовут?" / ">> Меня Андрей зовут." | "Как вас зовут? >> Меня Андрей зовут." |
| Dash | "Юмор, комедия -это боль и дистанция." | "Юмор, комедия - это боль и дистанция." |
| Label over a pause | "[музыка] что такое жизнь девочки в Дагестане." | "что такое жизнь девочки в Дагестане." |

**Not better, or worse**

| Text now | What is wrong |
| --- | --- |
| "Google used the Burning Man symbol in their first Google uh" | The speaker was interrupted. The passage is honest, but only half a sentence. |
| "Ella es Taty R. A ver, a ver." (first rules) | A name that ends in an initial. Corrected for Spanish, still possible in English, German, Dutch and Polish. |
| "Yo di esa es mía." with `[risas]` before it | The label is right, but it can add up to about 1.3 seconds before the speech. |
| "Oh, that's delicious, Mr. >> Wow, gentlemen." | A title just before another speaker leaves an open end. |
| "to socialize cross-platform." → "socialize cross-platform." | Labels no longer count as words, so the length limit cuts one or two words later. Neither place is good. |

### Joining short turns

A strict split at every speaker sign was compared with joining turns of under four words:

| | Passages under 4 words, joined | strict |
| --- | ---: | ---: |
| en | 20.5% | 22.8% |
| pl | 14.7% | 19.8% |
| th | 4.7% | 25.9% |

The 42 joined exchanges that were read make sense together ("Czyli wczoraj wolne miałaś? >> Tak."), and the sign shows the change. So short turns are joined.

## The language of the text

`check_language.py` judges every automatic track as its own language, and ten of each language as every other one. None of the 537 tracks is refused as its own language, also not a Polish
programme with an English-speaking guest. No track passes as English that is not, and no English one passes as anything else. Close relatives are **not** told apart. Of ten tracks each,
9 Portuguese ones pass as Spanish and all 10 Spanish ones as Portuguese; 5 Dutch and 3 French ones pass as German, 3 Italian ones as Portuguese, and 1 Spanish and 1 Dutch one as Polish. The limits were set on these same tracks, so new videos may do a little worse.

## Effect on what exists

**Acervo's stored clips.** 412 clips on the production server name a passage (read on 25 December 2026, IDs only):

| Stored clips | Count | Why |
| --- | ---: | --- |
| Same passage | 220 | |
| Passage gone | 183 | The video used creator captions and is switched to automatic ones |
| Passage gone | 5 | The captions are a machine translation, so the update leaves the video out |
| Passage gone | 4 | The new rules cut it differently or show a label |

For the 192 that changed, Acervo uses the video and the times that it saved.

**Videos with creator captions.** Outside Chinese the server has 67 of them (es 58, en 7, ru 2). In the local
corpus all 48 Spanish ones were switched on 25 December 2026, in under four minutes; YouTube had automatic captions for each.

**Translated captions from older versions.** Two Spanish videos, in the local corpus and on the server, had an automatic track that is a machine translation: YouTube recognized only English
in them. An update now rechecks each cached automatic track that is not marked as recognized speech, and leaves such videos out.

## Limitations

- Ten videos per language show how the rules behave, not how often a rare defect occurs.
- Whether a passage is a good example for a learner was not judged. That was measured later, for Spanish and with newer cuts ([judged clips](../../evaluation/clips-v1/README.md)).
- The list of abbreviations is short and was written from these captions. Others will appear.

## Reproduce

```bash
uv run python experiments/passage-fixes/compare.py                 # about 20 seconds; the first run also cuts with v0.6.1
uv run python experiments/passage-fixes/compare.py --read ru 30    # prints 30 changed passages, before and after
uv run python experiments/passage-fixes/check_language.py
```

[`results.json`](results.json) and [`language-check.json`](language-check.json) hold the numbers. The changed passages with their texts are written to `data/experiments/passage-fixes/`
and are not committed, nor are the captions, so the exact counts need the same cache.
