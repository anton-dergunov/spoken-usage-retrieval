# Plan 39: Show what is said around a clip

**Status:** Planned.

**Depends on:** [Plan 38](38-ship-better-cuts.md), released. It comes before [Plan 26](26-evaluation-labeling-and-llm-judge.md), which saves the context with every clip.

**Needs the owner:** a short look at the player.

## Outcome

Every clip comes with a sentence or two from before and after it, marked as context. Two readers use the same text:

- **The learner** sees it in the player, dimmed, and can hear it. A clip that was cut a little too tightly is then much less of a problem.
- **Acervo's model** reads it when it chooses a clip, and no longer has to guess what is missing (`docs/plans/clip-prompt.md` in its repository).

This is also why joining short passages is not studied further: the neighbour is visible either way.

## Decisions

- **Context stays context.** The clip keeps its own text, times and ID, and a match in the context does not count as a match. The owner wants this kept simple (28 December 2026).
- **What it is:** the neighbouring passages of the same track, whole, up to about 25 words on each side, and at least one if there is one near. Nothing from beyond a long silence; 5 seconds is a first guess. At the start or end of a video a side is empty.
- **It is looked up when a clip is served**, from the passages already in the index. No new column and no rebuild.
- **One new optional field on each side** in search results and in `GET /clips/{segment_id}`: the text, its start and end, and its timed parts, as the clip has them.
- **In the player:** the context stands before and after the clip's text in a quieter colour. One button plays with the context and one returns to the clip. This replaces the buttons for "5 seconds more", which would cut into words.
- The context is highlighted while it plays, like the clip. It is not translated. Blind mode hides it. Nothing is stored.

## Steps

1. The lookup and the API fields, with tests: start and end of a video, a long silence, a very long neighbour, Chinese. Measure what it adds to a search with 50 results. Update `docs/openapi-v1.json` and `packages/react/src/types.ts`.
2. Read the context of 20 clips in each of the four languages, and settle the 25 words and the 5 seconds.
3. The player: make the start and end of playback a state of `packages/react/src/SpeechClipPlayer.tsx`. Today they are `clip.clip_start` and `clip.clip_end` in many places: `finishClip`, the progress bar, `playerVars.end`, priming. Changing them must not load the video again.
   Labels that hosts can translate, keyboard access, and a property to hide the context.
4. Try it on an iPad and a phone: YouTube seeks to the nearest keyframe.
5. Release. In Acervo the player is in `web/src/ClipDialog.tsx`, which gets this with the next version pin. An older service sends no context, and the player then shows none.

## Not part of it

Changing where the stored clip starts and ends. Acervo's plan says when that would be worth trying.
