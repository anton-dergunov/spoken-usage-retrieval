# Plan 37: Keep the times of caption lines, and only the Chinese ones

**Status:** Next. Small: one session and a release.

**Depends on:** nothing.

## Outcome

In a Chinese clip the highlight follows the voice line by line, instead of lighting up the whole passage for 12 seconds. A passage holds Chinese, without the pinyin that some creators
write above it.

## Why

**Times.** Chinese uses creator captions. One line is only about 8 characters, too short to learn from, so a passage joins about 7 of them. That is right and stays. What is wrong is that
`_segment_from_units` in `captions.py` then replaces the times of the lines by one time for the whole. Kept, they put 83% of the words within 0.3 seconds of the voice, against 5% today, and forced alignment
adds next to nothing ([evidence](../experiments/chinese-word-timing/README.md)).

**Pinyin.** Some captions have two rows in every line, `zhège shì nǎigài` and `这个是奶盖`. `_clean_caption` joins them, so the passage reads "zhège shì nǎigài 这个是奶盖 duì zhè shì …". This was seen in five of the
26 caption files read from the new channels, on four channels ([evidence](../experiments/corpus-growth/README.md#easier-chinese-channels)). These four are switched off until this plan is done.

## Decided

- **Light up a whole line at a time.** Do not move through it at an even pace, although that is what the experiment measured. A line's own time is known, a character's is not. The new channels
  speak slowly with pauses, and there an even pace was worst: 45% of words within 0.3 seconds on the one such video, `shuoshuochinese`.
- **A line ends at its own end, or when the next one starts, whichever is first.** Some channels are silent for up to half of the time between lines, and in one the lines overlap.
- **No new measurement on the new channels** (the owner's choice). Look at a few clips instead.

## Work

1. **Keep the Chinese row.** Where a line has a row with Chinese characters and a row with none, drop the second. Only for languages that use creator captions, and only when a good part of the track is
   written like this, so that a single "OK" on a row of its own survives. Choosing another track is not enough: of four such videos looked at, one also had a clean Simplified track, one only a clean Traditional one, and two had nothing else.
2. **One timed part per line** for a passage made from creator captions, with the line's characters and time.
3. **Check the player**: it should need no change. The API must not present these parts as word times.
4. **Lines with an impossible duration**: one passage in the experiment shows about 35 characters for 0.08 seconds.
5. **Speaker marks.** Learn Chinese Through Podcast starts lines with 🕺 or 💃. Treat them as a change of speaker and leave them out of the text, if that is simple.
6. **Read `speech_style` from the catalogue** when the index is built, as `varieties` and `regions` already are (`_video_row` in `indexing.py`). Today a corrected label never reaches videos that are already
   downloaded, and Acervo is about to show these labels.
7. **Release it.** This changes the index, so an upgraded host builds it once in full, from captions it already has.
8. **Afterwards, here and on the server:** switch on `dada-mandarin`, `mandarin-with-yoyo`, `johnny-chinese` and `mandarin-chinese-podcast`, and remove the note from their descriptions. On the server also fill in the
   labels of `mediastorm` and `mr-wildman`, which were added by hand and have none.

Passages without pinyin and emoji keep their text, bounds and IDs. The others change.

## Verification

- Tests: several lines, a gap between lines, a line that overlaps the next one, a speaker mark at the start, a passage of one line; a track with pinyin rows, one Latin row in a normal track, a line of only
  Latin letters. Automatic captions give the same parts as before.
- The timed parts of every Chinese passage in the local index reproduce its text.
- No passage of the four waiting channels has a pinyin row. Ask YouTube slowly for the few videos this needs.
- A Chinese clip in the web demo follows the voice, also in a slow channel such as `jiayou-chinese`.

## Non-goals

Audio, alignment models, shorter passages ([Plan 25](25-passage-extraction-comparison.md)), and the other languages, whose captions already time every word.
