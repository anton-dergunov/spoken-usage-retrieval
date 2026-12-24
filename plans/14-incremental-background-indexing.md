# Plan 14: Growing the corpus and incremental indexing

**Status:** Planned, in two parts. Part A is useful now. Part B waits until rebuilding is slow.

**Depends on:** nothing. Part B also takes over the alignment and feature jobs of Plans 09, 10 and 12 when
they exist.

## Outcome

- **Part A · Grow the corpus.** Each update adds new videos, older ones included, and videos that have
  disappeared from YouTube leave search.
- **Part B · Index only what changed.** Today every update rebuilds the whole index from all cached
  captions, even when one video is new. "Incremental" means adding that one video and leaving the rest
  alone. A small job list then makes the work resumable and orders it by priority.

## Current state

- `update --once`, or Acervo's nightly update, finds videos, downloads missing captions, and rebuilds the
  full index. Search keeps working meanwhile, because the new index replaces the old one at the end.
- **An update hardly grows the corpus.** It looks at the newest 25 videos of each channel and stops at 10
  videos per language, and videos already cached count towards those 10. Once the newest 10 are cached,
  it adds only what the channels publish next. The large Spanish set came from runs with a higher limit.
- **Nothing notices a deleted or private video.** Its clips stay in search and fail when played.
- **A full rebuild is still cheap.** Measured on 2026-12-24 on the development laptop: 261 videos and 61,645
  segments in 67 s, about 500 MB of memory, a 395 MB index. If this grows in proportion, 19 languages
  with 250 videos each would take about 20 minutes and 7 GB. The server's own time is not known.
- There is no pause, retry history, priority, or progress per stage.

## Part A: grow the corpus

1. Count only **new** videos towards the limit, and go further back in a channel when its newest videos
   are cached. Keep a limit per run, spread it over channels, and stop politely when YouTube refuses
   requests. The reports' `complete` field changes meaning, so check what Acervo reads from it.
2. Add an optional target per language, so that a language stops growing when it has enough. **The owner
   chooses** the target and the number of new videos per night.
3. Recheck a few of the oldest-checked videos in each update. Leave out of the index those that are gone or
   can no longer be embedded, and keep their cached captions. A failed request is not proof of deletion.
4. Report videos per language and channel, so that a thin or one-sided corpus is visible.

**Done when** two updates in a row with nothing new published both add videos, a target stops the growth,
and a video that has disappeared leaves search at the next build.

## Part B: when to start

Read how long recent updates took on the server from `GET /api/v1/corpus/operations`. Start when a rebuild
takes more than about 30 minutes there, when the disk cannot hold two copies of the index, or when
alignment jobs (Plan 10) need a queue. The 30 minutes are a proposal, not a measured limit. Everything
below is Part B.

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
   alignment priority Plan 10 relies on.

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
