# Optional audio

Audio is an opt-in cache layer, not a retrieval dependency. Nothing downloads media unless
`--with-audio` or `SPEECH_RETRIEVAL_WITH_AUDIO=true` is set, and a default acquisition run makes no
media requests and writes no media files.

```bash
# Requires ffmpeg and ffprobe on PATH; check them first.
uv run speech-retrieval doctor --json

# Acquire captions as usual, and one audio-only source for each new video and for cached ones without it.
uv run speech-retrieval update --once --with-audio

# Inspect raw and derived usage by language, channel, and video.
uv run speech-retrieval audio-cache status --json

# Preview a prune, then execute it. Ordinary pruning removes only derived clips.
uv run speech-retrieval audio-cache prune --language es --older-than-days 30
uv run speech-retrieval audio-cache prune --language es --older-than-days 30 --execute

# Deleting the immutable source audio needs a separate, explicit flag.
uv run speech-retrieval audio-cache prune --video-key vid_... --include-raw-audio --execute
```

The acquired provider file is kept exactly as delivered and treated as an immutable input; analysis
clips are 16 kHz mono PCM WAVs derived on demand and keyed by source checksum, requested range,
padding, clamped effective range, and a named preparation version, so a changed conversion contract
can never reuse an old file. Audio failures are recorded in an independent per-video manifest and
never invalidate captions or block the index rebuild; an audio-enabled run that could not acquire
everything it was asked for exits nonzero while still indexing every valid caption.

```python
from speech_retrieval import audio_availability, prepare_clip

record = audio_availability("data", language="es", video_key="vid_...")
if record.ready:
    clip = prepare_clip("data", language="es", video_key="vid_...", start=12.45, end=18.3)
    print(clip.path, clip.sample_rate, clip.duration, clip.preparation_version)
```

Media is far larger than captions: a one-hour source at a typical speech bitrate is tens of
megabytes, and each derived clip costs 32 kB per second. Measure a small sample with
`audio-cache status` before enabling audio across a whole corpus, and prune derived clips you no
longer need.

**Downloading media is a decision the operator has to make, not a default.** YouTube's Terms of
Service restrict downloading and automated access except as the service permits or with prior
permission, and its API developer policies prohibit caching audiovisual content without written
approval. Whether a particular local research use is nonetheless permitted depends on your
jurisdiction, the applicable terms, the copyright and licence of each video, any research or
teaching exception, and any permission from the channel owner. Assess that before enabling audio;
"it is for research" does not settle it. Downloaded audio, full transcripts, and model caches must
never be committed or republished.
