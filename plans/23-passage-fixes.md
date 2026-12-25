# Plan 23: Use automatic captions, and fix the known passage defects

**Status:** Planned. **This is the next task.**

**Depends on:** nothing.

## Outcome

Clips come from YouTube's automatic captions, so every word lights up as it is spoken. [The caption
experiment](../experiments/caption-sources/README.md) decided this for all languages except Chinese.

Passages start and end where they should in the cases already known to be wrong. A passage is the sentence
or two that a learner reads and hears. No model and no blind study is needed: these are plain defects.

This comes first because a passage's ID is made from its times and text. Labels (Plan 26), features (Plan 27)
and alignments (Plan 29) are attached to that ID, so they are lost when the passage changes.

## Current state

Passages are cut in `segment_payload` and `_merge_short_segments` in `captions.py`, with the text rules in
`text.py`. Version 0.6.0 taught them the punctuation and word lengths of Chinese, Japanese, Thai, Hindi,
Arabic and Greek. Still wrong, each checked against the code on 2026-12-24:

- **Creator captions are preferred** (`select_caption_track`), and `quality_score` gives them a bonus. They have no word
  times. 48 of the local Spanish videos use them.
- **Any automatic track with the language's name is accepted**, even a machine translation of another language or the
  captions of a dub.
- **Words inside sound labels can be looked up.** `upbeat` was offered from `[upbeat techno music]`. Labels are removed in
  some languages (`[Música]`, `[음악]`) and kept in others (`[music]`, `[музыка]`).
- **Abbreviations end a sentence**: `El Sr. García` becomes two passages.
- **A trailing `…` ends a sentence with full confidence**, though in authored subtitles it often means that
  the sentence continues, and such a split can never be merged back.
- **Speaker changes are ignored**: `- ¿Vienes mañana conmigo` / `- No puedo` become one passage. `join_text`
  also joins text after a trailing dash without a space.

In Acervo's first reading of its chosen clips, badly cut passages were the one failure worth changing its
prompt for.

## Implementation work

1. **Caption choice.** Take the automatic captions of the original speech, checked in the order of the experiment: recognized by
   YouTube and not translated (no `tlang`), in the language of the original audio track, and in the right language by their
   text. `recognized_tracks` and `original_audio_language` in `scripts/check_channels.py`, and
   `experiments/caption-sources/caption_sources.py`, already do this. Skip a video without such captions and report how many were
   skipped. **Chinese keeps creator captions**, because YouTube does not recognize Mandarin.
   Remove the creator bonus from `quality_score`, and store the kind of captions with each passage as today.
   Download the automatic track for videos indexed from creator captions; look in the server's cache first.
2. **Sound labels.** The owner wants to see what YouTube shows, so **keep** `[music]`, `[музыка]` and `♪` in the text in every language, also where
   they are removed today. Never match a word inside brackets, and mark the passage, so that ranking can use it (Plan 27). Use a general
   rule instead of word lists, but check it on real captions first: `[Mikayla]` is a speaker's name, and `[ __ ]` a censored word.
3. **Abbreviations and numbers.** Do not end a sentence after `Sr.`, `p. ej.`, `e.g.`, a single initial, or a period
   between digits.
4. **Ellipsis.** Give a trailing `…` a boundary reason of its own with low confidence, so that a split there can be
   merged back, and join the next line when it clearly continues the sentence.
5. **Speaker changes.** Treat a leading `-`, `—`, `>>` or `NAME:` as the start of a new passage, and stop joining text
   across it. Check short exchanges: a question and its answer may be more useful together than as two tiny
   passages.
6. Remove the unused `video_id` and `video_duration` parameters from `_merge_short_segments`.
7. Ship all of it in **one** release, since the index needs a `reindex` and changed passages get new IDs. For a
   stored clip whose passage changed, Acervo falls back to the video and time it saved.

## Verification

- Tests that a machine translation and the captions of a dub are refused, and that Chinese still uses creator captions.
- A test for each defect, with short real examples in more than one language.
- A before-and-after comparison on real captions in every language that has cached ones: how many passages
  changed, how they end, and how long they are. Read at least 30 changed passages in Spanish, English and Russian, and
  record examples that got better and worse. No language may get worse overall.
- Report how many of Acervo's stored clips point to a passage that changed.
- `pytest`, `ruff`, `mypy`, and the package smoke test pass.

## Non-goals

- Pause lengths, length limits, and any model. Those need a comparison, which is
  [Plan 25](25-passage-extraction-comparison.md).
