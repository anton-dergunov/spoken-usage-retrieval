# Plan 23: Fix the known passage defects

**Status:** Planned. First in the roadmap.

**Depends on:** nothing.

## Outcome

Passages start and end where they should in the cases already known to be wrong. A passage is the sentence
or two that a learner reads and hears. No model and no blind study is needed: these are plain defects.

This comes first because a passage's ID is made from its times and text. Labels (Plan 26), features (Plan 27)
and alignments (Plan 29) are attached to that ID, so they are lost when the passage changes.

## Current state

Passages are cut in `segment_payload` and `_merge_short_segments` in `captions.py`, with the text rules in
`text.py`. Version 0.6.0 taught them the punctuation and word lengths of Chinese, Japanese, Thai, Hindi,
Arabic and Greek. Still wrong, each checked against the code on 2026-12-24:

- **Sound labels stay in the text for English, Russian, French and German**: `[music]`, `[laughter]`,
  `[музыка]`, `[смех]`. English and Russian have enabled channels. Eight cached Russian videos contain
  `[музыка]` 300 times.
- **Abbreviations end a sentence**: `El Sr. García` becomes two passages.
- **A trailing `…` ends a sentence with full confidence**, though in authored subtitles it often means that
  the sentence continues, and such a split can never be merged back.
- **Speaker changes are ignored**: `- ¿Vienes mañana conmigo` / `- No puedo` become one passage. `join_text`
  also joins text after a trailing dash without a space.

In Acervo's first reading of its chosen clips, badly cut passages were the one failure worth changing its
prompt for.

## Implementation work

1. **Sound labels.** Remove bracketed labels such as `[music]` in all 19 languages, and `♪`. Prefer a general rule
   over longer word lists, but check it on real captions first: `[Mikayla]` and `[Link]` are speaker names, and
   `[ __ ]` stands for a word YouTube has censored, so the sentence around it is incomplete.
2. **Abbreviations and numbers.** Do not end a sentence after `Sr.`, `p. ej.`, `e.g.`, a single initial, or a period
   between digits.
3. **Ellipsis.** Give a trailing `…` a boundary reason of its own with low confidence, so that a split there can be
   merged back, and join the next line when it clearly continues the sentence.
4. **Speaker changes.** Treat a leading `-`, `—`, `>>` or `NAME:` as the start of a new passage, and stop joining text
   across it. Check short exchanges: a question and its answer may be more useful together than as two tiny
   passages.
5. Remove the unused `video_id` and `video_duration` parameters from `_merge_short_segments`.
6. Ship all of it in **one** release, since the index needs a `reindex` and changed passages get new IDs. For a
   stored clip whose passage changed, Acervo falls back to the video and time it saved.

## Verification

- A test for each defect, with short real examples in more than one language.
- A before-and-after comparison on real captions in every language that has cached ones: how many passages
  changed, how they end, and how long they are. Read at least 30 changed passages in Spanish, English and Russian, and
  record examples that got better and worse. No language may get worse overall.
- Report how many of Acervo's stored clips point to a passage that changed.
- `pytest`, `ruff`, `mypy`, and the package smoke test pass.

## Non-goals

- Pause lengths, length limits, and any model. Those need a comparison, which is
  [Plan 25](25-passage-extraction-comparison.md).
