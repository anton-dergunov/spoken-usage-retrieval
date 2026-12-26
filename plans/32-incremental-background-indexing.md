# Plan 32: Incremental indexing

**Status:** Waiting for its trigger: a rebuild that is slow enough to hurt, or the start of
[Plan 35](35-chinese-speech-recognition.md), where each video takes a long time and must be processed only once.

**Depends on:** nothing. It also takes over the alignment and feature jobs of Plans 27, 29 and 35 when they exist.

## Outcome

Index only what changed. Today every update rebuilds the whole index from all cached captions, even when one
video is new. "Incremental" means adding that one video and leaving the rest alone. A small job list then makes
the work resumable and orders it by priority. Users would notice no difference except fresher results.

## When to start

Read how long recent updates took on the server from `GET /api/v1/corpus/operations`. Start when a rebuild
takes more than about 30 minutes there, or when alignment jobs (Plan 29) need a queue. The 30 minutes are a
proposal, not a measured limit. **Expect this soon:** updates now add up to 100 videos a night, about 60 hours of video, which
adds about 80 seconds to every rebuild at the laptop's speed. That reaches 30 minutes after about three weeks, and sooner on a
slower server. Acervo stops following an update after six hours.

## Current state

- Indexing works and is safe: the new index replaces the old one only when it is complete, so search keeps
  running during a rebuild.
- Measured on Acervo's server (a NAS) on 2026-12-25 with version 0.6.1: 215 videos with 49,671 segments in 192 s. That is about three times slower per
  segment than the laptop, so with 100 new videos a night a rebuild there may take 30 minutes after a week or two, not three.
- Measured on 2026-12-25 on the development laptop: 259 videos with 60 hours and 61,174 segments in 79 s, about 460 MB of
  memory, a 188 MB index. In proportion, 19 languages with 500 videos each (about 5,500 hours, because most channels have longer
  videos than the Spanish ones) take about two hours. The server's own time is not known.
- Most of the time is spent analyzing text in Python, spread over many small steps; writing the index is a small part. Passages do not
  change once made, so keeping their analysis between builds may already be enough.
- There is no pause, retry history, priority, or progress per stage.

## Decisions

- Use SQLite as the only coordination store. Add a small job table and per-input stage versions; do
  not introduce Redis, a broker, distributed locks, or a workflow framework.
- Keep `Indexer.update_once()` as the primary unit and preserve its existing signature: discover a
  bounded batch, enqueue missing/stale stages, perform available work, commit atomically, and return
  a structured summary. Existing callers keep working.
- Identify work by operation, stable object ID, and pipeline version so repeated discovery is safe.
  Store `pending`, `running`, `succeeded`, `retryable`, `failed`, and `cancelled` states.
- Use bounded attempts with exponential backoff and jitter for temporary external failures. Manual
  retry remains possible; permanent failures stay observable instead of blocking unrelated work.
- Start with integer priority and FIFO within a priority. Viewed-clip alignment outranks ordinary
  backfill; discovery and acquisition needed for searchable content outrank optional features.
- Disabling a channel stops future discovery but preserves acquired and indexed material. Deletion is
  an explicit, separately confirmed purge command.
- Integrate alignment and feature jobs only when those optional capabilities are configured; missing
  extras must not create endlessly failing jobs.
- The worker stays a foreground process under host supervision. Add the reserved
  `/api/v1/indexer/pause` and `resume` routes here; process lifecycle remains the host's.

## Implementation work

1. Add schema-versioned channel/video/pipeline state and job records with uniqueness constraints
   that enforce idempotency.
2. Extract current discovery, caption acquisition, segmentation, analysis, and indexing into small
   operations that consume stable IDs and commit their output or failure consistently.
3. Update only affected videos, segments, occurrences and aggregate counts. Retain `reindex` as a
   simple repair path when schema or analyzer changes make incremental migration unhelpful.
4. Implement claim/run/complete/retry transitions with recovery of abandoned `running` work after a
   process crash. Keep the single-process implementation correct before considering concurrency.
5. Add a foreground loop around `update_once()` with configurable interval, bounded cycle work,
   signal-aware shutdown, and cooperative pause/resume.
6. Add observable counts, oldest pending work, recent failures, current operation, last successful
   cycle, and per-language and per-channel freshness, extending the statistics Plan 05 already
   exposes rather than inventing a second shape.
7. Enqueue derived work for the optional capabilities that are configured, including the viewed-clip
   alignment priority Plan 29 relies on.

## Public interfaces and data

```python
summary = indexer.update_once()
```

- `update_once()` is safe to call repeatedly and returns discovered, queued, completed, retried,
  failed, skipped, and remaining counts.
- Worker controls are cooperative `run`, `pause`, `resume`, and shutdown requests; process lifecycle
  remains the host supervisor's responsibility.
- Channel repository operations distinguish enable/disable from explicit purge.
- Statistics gain job-level fields without removing any field a host already consumes.

## Acceptance tests and verification

- Running the same synthetic cycle twice creates no duplicate videos, tracks, segments, occurrences,
  or jobs.
- Adding one video processes only it; changing one pipeline version refreshes only affected derived
  stages or produces a documented full-reindex requirement.
- Tests cover temporary failure/backoff, permanent failure isolation, crash recovery, priority,
  pause/resume, clean signal shutdown, channel disable/re-enable, and explicit purge scope.
- Status remains responsive while work runs and gives enough information to diagnose stalled input.
- An incremental update gives the same search results as a full rebuild of the same captions.
- A measured local loop discovers and indexes a new test video without rebuilding unrelated rows, and
  the measurement is compared against the full-rebuild time it replaces.
- Existing Plan 05 CLI and HTTP contract tests continue to pass unchanged.

## Non-goals

- Multi-host execution, exactly-once external effects, a general workflow engine, or a web queue UI.
- Self-daemonization, service installation, process restart, or container orchestration.
- Automatically deleting material when a channel is disabled or disappears upstream.
