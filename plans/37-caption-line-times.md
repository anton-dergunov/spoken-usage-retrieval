# Plan 37: Keep the times of caption lines

**Status:** Next. Small: one session and a release.

**Depends on:** nothing.

## Outcome

In a Chinese clip the highlight follows the voice, instead of lighting up the whole passage for 12 seconds.

## Why

Chinese uses creator captions. A passage joins about 7 of their lines, each with its own time, and `_segment_from_units` in `captions.py` replaces these by one time
for the whole. Kept and spread over the characters of each line, they put 83% of the words within 0.3 seconds of the voice, against 5% today, and forced alignment adds next
to nothing ([evidence](../experiments/chinese-word-timing/README.md)).

## Work

1. Give a passage made from creator captions one timed part per line, with the line's characters and time. A line ends when the next one starts.
2. Decide how the player shows it, by trying both: light up a line at a time, which claims nothing that is not known, or move evenly through the line, which is what
   was measured. The API must not present spread times as measured ones.
3. Look at lines with an impossible duration: one passage in the experiment shows about 35 characters for 0.08 seconds.
4. This changes the index, so an upgraded host builds it once in full. Passages keep their text, bounds and IDs. Release it.

## Verification

- Tests: several lines, a line that overlaps the next one, a speaker mark at its start, a passage of one line. Automatic captions give the same parts as before.
- The timed parts of every Chinese passage in the local index reproduce its text.
- A Chinese clip in the web demo follows the voice.

## Non-goals

Audio, alignment models, and the other languages, whose captions already time every word.
