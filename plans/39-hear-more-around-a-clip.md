# Plan 39: Hear more around a clip

**Status:** Planned. Small, can be done at any time.

**Depends on:** nothing.

**Needs the owner:** no.

## Outcome

When a clip is hard to follow, the learner can hear what was said just before and after it, without leaving for YouTube. This also makes a passage that was cut a little too tightly much less of a problem.

## Decisions

- **Two buttons in `SpeechClipPlayer`:** 5 seconds earlier and 5 seconds longer. Pressing again adds 5 more, up to the start or the end of the video. Replay plays the longer stretch; one more button returns to the clip.
- **The text stays that of the passage.** Outside it nothing is highlighted. Showing the neighbouring text would need a new API field; add it only if hearing alone turns out not to be enough.
- **Nothing is stored.** The next time the clip opens as it was.
- The link to YouTube stays as the last resort.

## Steps

1. Make the start and end of playback a state of `packages/react/src/SpeechClipPlayer.tsx`. Today they are `clip.clip_start` and `clip.clip_end` in many places: `finishClip`, the progress bar, `playerVars.end`, priming.
   Changing them must not load the video again.
2. Buttons with labels that hosts can translate, keyboard access, and a property to hide them. Blind mode keeps them hidden.
3. Tests for both directions, the limits, replay, and the return to the clip. Try it on an iPad and a phone: YouTube seeks to the nearest keyframe.
4. Release the package. In Acervo the player is in `web/src/ClipDialog.tsx`, which gets the buttons with the next version pin.

## Not part of it

Changing the stored passage from the player.
