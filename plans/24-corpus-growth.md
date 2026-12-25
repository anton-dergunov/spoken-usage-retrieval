# Plan 24: Download more videos

**Status:** Planned.

**Depends on:** nothing. Since 0.7.0 the app chooses automatic captions.

## Outcome

Search has far more videos to find clips in: about 250 per enabled language, reached by the nightly update
without anyone raising limits by hand. Videos that have disappeared from YouTube leave search.

This is about **downloading captions**, not about indexing. Whatever is downloaded is already indexed
correctly. The gap is that updates stop downloading.

## Current state

- **An update hardly adds anything.** It looks at the newest 25 videos of each channel and stops at 10 videos
  per language, and videos it already has count towards those 10. Once the newest 10 are cached, it adds only what
  the channels publish next, and never goes back to older videos.
- The 251 Spanish videos in the local index came from runs with a higher limit. Three channels supply 248 of them.
- **15 of the 19 languages have no enabled channel**, so they have no clips at all. Spanish, English and Russian
  have four enabled channels each, Chinese five.
- In Acervo, 617 of 957 Spanish words have no clip. A small corpus is one likely reason; its share is not measured.
- **Nothing notices a deleted or private video.** Its clips stay in search and fail when played.

## Decisions

- **The target is 250 videos per enabled language.** The owner accepted the size this leads to: about 7 GB of index for
  all 19 languages, on the NAS and on the laptop.
- **At most 100 new videos per night in total**, shared between the languages that are below their target. This is a
  proposed default, not the owner's number. At that rate, filling all 19 languages takes about seven weeks. YouTube
  has answered with HTTP 429 before, so start low and raise it if there are no refusals.
- Both numbers are settings.
- **Prefer videos from 2026.** 2 of 93 automatic tracks from 2026 had no punctuation, against 48 of 61 older ones, and clips
  without punctuation had text errors five times as often ([evidence](../experiments/caption-sources/README.md)). Take older videos only when a
  channel's recent ones are used up.
- Spread new videos evenly over a language's channels, so that no channel dominates it.
- The owner decides which languages are on. Enabling channels in the packaged catalogues does not change a server that
  already has its own copy; there it is done in Acervo, Settings ▸ Clips.

## Implementation work

1. Count only **new** videos towards the limit, and go further back in a channel when its newest videos are cached.
   Remember which videos have no usable captions, so that they are not tried again every night.
2. Add the target per language and the limit per night. Stop the whole run politely when YouTube refuses requests, and
   continue the next night.
3. Redefine `complete` in the acquisition report. It now means "reached the limit", and an update is reported as
   unsuccessful without it. A language that has reached its target, or has no more videos, is a success; Acervo
   reads `successful`.
4. Recheck a few of the longest-unchecked videos in each update. Leave out of the index those that are gone or can no
   longer be embedded, and keep their cached captions. A failed request is not proof of deletion.
5. Enable starter channels for the 15 languages that have none, following
   [`docs/channel-catalogues.md`](../docs/channel-catalogues.md), and update the reason given there for keeping them off.
6. Report videos per language and channel, so that a thin or one-sided corpus is visible.

## Deployment to Acervo

**Version 0.7.0 is committed but was never tagged or deployed** (decided 25 December 2026). Acervo still runs 0.6.1, so this
plan's release brings both changes at once. The owner commits, tags and deploys; the session prepares the release and gives
these steps.

1. Choose the version. 0.7.0 is still free, because it has no tag. If the number changes, change it in `pyproject.toml`,
   `packages/react/package.json` and `uv.lock`, and in the heading "Upgrading a host to 0.7.0" in
   [`docs/hosting.md`](../docs/hosting.md). Add there whatever this plan changes for a host.
2. Tag the release and push the tag. GitHub then builds the release files.
3. In the Acervo repository, put the version, the tag, the file names and the checksums from the release's `SHA256SUMS` into
   `deploy/acervo/speech/pin.json`, and deploy Acervo as usual.
4. Rebuild the index on the server. The index has a new column, so clip search is unavailable until this finishes:

   ```bash
   docker exec acervo-speech-retrieval-1 speech-retrieval reindex
   ```

5. In Acervo, press **Update now** in Settings ▸ Clips, or wait for the nightly update. It fetches automatic captions for the 67
   videos that still use creator captions (58 Spanish, 7 English, 2 Russian); until then they are missing from search.
6. Turn on the new channels in Settings ▸ Clips. The server keeps its own channel lists, so the release does not enable any.

What to expect: at least 192 of the 412 clips that Acervo had stored on 25 December 2026 lose their passage and use the saved video and
time instead ([evidence](../experiments/passage-fixes/README.md)). Clips saved since then from videos with creator captions do too.

Filling the corpus starts only with this deployment. The checks below that need the server come after it, so they do not
keep the plan open: record them as a follow-up for the owner.

## Verification

- With nothing new published, two updates in a row both add videos, and a language at its target adds none.
- A refused request stops the run, loses nothing, and the next run continues.
- A video that has disappeared leaves search at the next build; one failed check does not remove it.
- A real run on two languages records how many videos were added, skipped and refused.
- Before and after filling Spanish on the server, count how many Acervo words the corpus has a passage for.

## Non-goals

- Indexing only the new videos, which is [Plan 32](32-incremental-background-indexing.md).
- Finding new channels.
