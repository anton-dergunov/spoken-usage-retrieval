# Plan 29: Forced alignment

**Status:** Postponed on 26 December 2026 with [Plan 35](35-chinese-speech-recognition.md), and perhaps never needed.

**Only for videos that we recognize ourselves**, if the word times of that recognition are not good enough. Whisper starts Chinese words about 0.12 s early, while the aligners
are within 0.03 s of hand-checked times. **Chinese creator captions do without it for now**: since version 0.12.0 the time of a line is shared among its words, which puts 83% of them within 0.3 s in the slow
learner channels. Read [the second round](../../experiments/chinese-word-timing/README.md#second-round-slow-channels) before taking this plan up: it has the table by channel, what alignment could still gain (mostly the pauses inside a line),
and why the owner found the estimate useful enough on 28 December 2026.

**A cheaper step to try first for slow Chinese lines.** A line under 1.75 characters per second is not divided and lights up whole. That may be why `jiayou-chinese` looked worst to the owner. There and in `dada-mandarin` about a fifth of the words are in such lines.
Setting `SLOWEST_PACE` in `word_times.py` to 0 divides them too. But in lines under 2 characters per second only 53% of the words would be within 0.3 s, and 65% within 0.5 s. Alignment would gain most in exactly these lines.

**All other languages** use automatic captions, which already time every word: in 118 of 118 clips the word was said when it lit up
([evidence](../../experiments/caption-sources/README.md)). The aligner, which handles Chinese since December 2026, its cache and the Spanish measurement are in the code, unused.

**Depends on:** [Plan 36](36-job-queue.md) and the existing audio cache. Running it on the server also
needs [Plan 30](30-deployment-portability.md): audio, ffmpeg and the alignment packages are not in the
production image.

## Outcome

Provide progressive timing for source-text character ranges when alignment is supported and
reliable, while retaining cue timing as an honest fallback. Prioritize useful viewed clips and
manual-caption material instead of requiring full-corpus alignment.

## Current state

- "Alignment" here means **when** each word is spoken, so the player can highlight words as they are
  heard. The text is already known. It does not judge or score pronunciation.
- Automatic captions already carry a start time per word. Authored captions have only the time of the
  whole cue, which is the visible gap in the player.
- Built: `Aligner` with two model profiles, the alignment cache, and `GET /clips/{segment_id}`, which
  returns a cached alignment when there is one.
- Missing: any command, job or route that produces an alignment, and any use of `alignment_groups` in
  the React player or the web demo.
- The gain covers authored captions only: 48 of the 251 Spanish videos in the local index and about 7% of
  their segments, but all 10 Chinese videos.

## Decisions

- Define a narrow `Aligner` protocol around known source text, prepared audio, and language. Aligning
  known text to audio is a CTC forced-alignment task, not a transcription task, and should not be
  approached by re-running ASR.
- Build **one algorithm over a swappable CTC-emissions backend**, not two aligners. Both candidates
  are wav2vec2-family CTC models and `torchaudio.functional.forced_align` is the same Viterbi step
  for both. Load checkpoints through `transformers` rather than `torchaudio.pipelines`, whose
  surface has been moving, and keep only `forced_align` from torchaudio. This also makes an ONNX
  backend (Plan 30) a backend change rather than a rewrite.
- Two model profiles, licensing recorded as first-class provenance:
  - `mms` — `MahmoudAshraf/mms-300m-1130-forced-aligner`, the HuggingFace port of the
    [MMS_FA bundle](https://docs.pytorch.org/audio/stable/tutorials/forced_alignment_for_multilingual_data_tutorial.html).
    1130 languages through uroman romanization. **CC-BY-NC-4.0.**
  - `permissive` — per-language Apache-2.0 wav2vec2 CTC checkpoints
    (`jonatasgrosman/wav2vec2-large-xlsr-53-*`).
- **Correction to an earlier assumption in this plan.** Aligning "the way WhisperX aligns" is *not*
  the permissive route: WhisperX's default torch models for `es`/`fr`/`de`/`it` are the VoxPopuli
  bundles, which are themselves **CC-BY-NC-4.0**. Verified against the HuggingFace model API on
  2026-09-08.
- **Default to `mms`, and keep `permissive` a fully exercised, config-selectable path.** This host
  is a personal research project, not a commercial product, so the earlier "the default must be
  permissive" rule is inverted. What makes that safe is that every cached alignment records its
  model's license, so non-commercial rows can be found and purged with one query if that ever
  changes. The measured cost of switching is 4 ms of median error in Spanish, so nothing depends on
  the default.
- Model selection resolves per language. An unmapped language returns `unavailable` rather than
  falling back to another language's checkpoint, which would produce confident nonsense.
- Align the bounded clip around a segment before considering full-video work. Return timed source
  character ranges, unmatched ranges, coverage, confidence, and provenance.
- Align only videos that we recognized ourselves. Automatic captions and creator captions do not need it.
- Fall back to original cue timing whenever a model is unavailable, the language is unsupported,
  audio is missing, or output does not meet documented sample-derived checks. Never interpolate
  fake word times to hide low coverage.

## Implementation work

Steps 1–4 and 7 are done, step 7 for Spanish only. Steps 5 and 6 are half done: reading and serving a
cached alignment works, producing and drawing one does not.

1. Specify alignment input/output types and a dependency-free unavailable/fallback result.
2. Add the aligner behind an `alignment` optional dependency with explicitly installed models,
   recording package/model/device/settings/license versions without embedding the library throughout
   the application.
3. Convert model word spans into complete, ordered source character groups. Preserve punctuation,
   whitespace, unmatched text, and many-token/one-token mappings rather than fabricating precision.
4. Cache results by source-text hash, source language, audio checksum/range, aligner identity, model,
   and relevant settings. A failed result may be retried after its inputs or implementation change.
5. Expose alignment availability and progressive timing through clip lookup, with cue-level timing in
   the same response as fallback, and pass it to the player's `sourceTiming` prop. **Left:** the player side.
6. Allow a synchronous bounded request during development and connect the work to Plan 36's priority
   queue, without inventing a separate alignment service. **Left:** all of it. Start with
   a command that aligns given segment IDs.
7. Record a benchmark comparing the permissive path against MMS and against reviewed timing on a
   small difficult sample. Document coverage, boundary error, runtime, memory, supported languages,
   licenses, and the promotion decision. Skip the comparison if the initial spike clearly fails the
   product need.

## Public interfaces and data

- `Aligner.align(text, source_language, audio_clip)` returns versioned groups containing source
  character ranges, start/end time, confidence when meaningful, and match status.
- A clip reports `alignment_status`, `alignment_coverage`, `alignment_provenance`, and timed source
  groups; consumers always retain segment-level start/end times.
- Alignment cache data is derived and replaceable. Source captions and audio provenance remain linked
  but unchanged.
- Model identity in provenance includes its license so a downstream host can tell whether a stored
  alignment came from a non-commercial model.

## Acceptance tests and verification

- Unit fixtures cover exact, punctuation-heavy, repeated-word, split/merged-token, partial, and
  unsupported-language output.
- Character groups are ordered, in bounds, and reconstruct or explicitly mark all source text.
- Opening an unaligned clip can prioritize work; missing models or audio returns cue timing without
  breaking playback.
- A dated experiment report compares candidates against reviewed examples and records why one was
  promoted, limited to certain source classes, or left experimental.
  Done for Spanish: [`experiments/forced-alignment`](../../experiments/forced-alignment/README.md),
  2026-09-08. Authored captions improve from 333 ms to 59 ms median word-start error (98% within
  200 ms); the Apache-2.0 model matches MMS to 4 ms; automatic captions already agree within the
  models' own inter-model noise. The recommendation is therefore **align authored tracks, skip
  automatic ones**, and the rule is the source class rather than a confidence threshold — mean CTC
  confidence was measured and does *not* predict timing error. The owner's listening pass over 23 clips
  is done and accepted. Other languages are outstanding.
- Configuration tests prove that the default profile is `mms`, that its non-commercial license is
  recorded, and that switching to `permissive` is one setting.
- The ordinary test suite and the exact subtitle-only player continue to work without alignment
  extras installed.

## Outstanding: multilingual validation

**Required, not started.** Everything measured so far is Spanish. The code paths for other
languages are wired and unit-tested — `tests/test_alignment_languages.py` proves model resolution,
romanization, and vocabulary folding for `es`, `en` and `ru`, and its opt-in real-checkpoint tests
(`SPEECH_RETRIEVAL_ALIGNMENT_MODEL_TESTS=1`) load all six language/profile combinations — but no
language other than Spanish has been *measured* against audio.

What is missing, in order:

1. ~~Channel catalogues for `en` and `ru`~~: done in December 2026. `config/channels/en.json` and
   `ru.json` each enable four starter channels, and a smoke run cached transcripts for all of them
   ([evidence](../../experiments/channel-catalogues/README.md)). Nothing else blocks the runs below.
2. **A measured run per language.** `config-v1.json` takes a `languages` list and the experiment
   already produces one results table per language, so adding a language is a configuration change,
   not code. `report --markdown` writes the per-language tables ready to paste.
3. **At least one language the reviewer does not speak.** Judging synchronisation does not require
   understanding the words — the reviewer hears speech and watches a highlight — so the listening
   pass extends to unfamiliar languages, and it is the only way to separate "this timing is good"
   from "I know what was said and filled in the gaps." What it cannot check in an unknown language
   is whether the caption text itself is right, so those runs judge sync only.
4. ~~Chinese~~: [measured in December 2026](../../experiments/chinese-word-timing/README.md). Its words now come from the splitter of the search index. Japanese and Thai are also
   written without spaces, and would need the same.
5. **Russian specifically, because it is the case Spanish cannot test.** MMS aligns through a
   romanized vocabulary. In Spanish that is near-identity accent folding; in Cyrillic it is a real
   transliteration where one source character can become several romanized ones. The character-range
   mapping that keeps offsets pointing into the original text is exercised properly only there.

Until those runs exist, the recommendation in the report — align authored tracks, skip automatic
ones — is a **Spanish** finding, and the report says so.

## Non-goals

- Phoneme-perfect timing, speaker diarization, or mandatory alignment of every indexed segment.
- Bundling alignment weights or requiring a GPU for core retrieval.
- Hiding low coverage behind interpolated word times.
- Re-transcribing audio; the source text is already known and is the input, not the output.
