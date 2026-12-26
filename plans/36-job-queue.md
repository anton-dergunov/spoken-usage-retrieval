# Plan 36: Job queue

**Status:** Waiting until Chinese has about 250 videos on the server, expected in early January 2027. It then starts together with its first job, the
recognition of [Plan 35](35-chinese-speech-recognition.md). Nothing else needs it.

**Depends on:** nothing. It was one half of Plan 32; the other half, indexing only what changed, is done
([how it works](../docs/design.md#building-the-index)).

## Outcome

Long jobs run one after another in the background, survive a restart, and never do the same work twice. Recognizing the
speech of one Chinese video can take longer than a whole update does today, so a stopped container must not lose it, and one
video that fails must not block the others.

## Before starting

- **Look at how well Chinese is covered then.** On 26 December 2026, 30 videos from two channels already gave a clip to 412 of the 517 words (80%) in Acervo's
  Chinese starter vocabulary. This does not make the plan unnecessary: these are the most common words, and the channels were chosen because they have
  captions, not because they are the best. Count again with `experiments/corpus-growth/word_coverage.py`, and copy the server's captions for it instead of downloading them again.
- **Write the queue together with its first job,** the recognition step of Plan 35. A queue without a job cannot be tested for real.
  If Plan 35's first measurement shows that the NAS is too slow, decide first where the worker runs.

## Current state

- Downloads need no queue. What is cached is not downloaded again, videos without usable captions are remembered, and the next update
  goes on where a refusal stopped the last one.
- The index needs none either: an update compares it with the caption cache and indexes what differs. So a job that writes
  captions into the cache is picked up by the next update without further work.
- `corpus/operations` runs one update or reindex at a time in the serving process. An operation that is interrupted does not resume.
- There is no pause, retry history, or progress per video.

## Why SQLite

The queue must survive a crash, give each job to one worker only, and remember attempts. SQLite's transactions are enough for
that, without another server on the NAS to run and back up. A worker claims a job by changing its row in one transaction. A result
stored in the same database can be saved together with "done". What is stored in files cannot, so there the job must be safe to repeat.
SQLite allows one writer at a time and one machine, which suits a few long jobs. Several machines, or
thousands of short jobs per second, would need PostgreSQL or a message broker.

## Decisions

- One job table in its own database under `derived/`, not in the index, whose file is replaced by every build. No Redis, broker,
  distributed locks, or workflow framework.
- A job is identified by operation, stable object ID, and pipeline version, so finding the same work twice adds nothing.
- States: `pending`, `running`, `succeeded`, `retryable`, `failed`, `cancelled`.
- Temporary failures are retried a limited number of times, with growing, slightly random delays. Permanent failures stay visible and do not
  block other work. A person can retry one.
- First in, first out. Add a priority only when a second kind of job needs it.
- One worker process at first. It runs in the foreground; the host starts, stops and restarts it.
- Jobs exist only for capabilities that are configured. A missing extra must not create jobs that always fail.
- The worker must not make search slow. Limit its threads and memory as [Plan 30](30-deployment-portability.md) describes.

## Implementation work

1. The job table, with a unique key that prevents duplicates.
2. Claim, complete and retry, and recovery of jobs left `running` by a process that died.
3. A foreground command that takes jobs until a signal or a pause, and finishes or returns the current one.
4. `POST /api/v1/indexer/pause` and `resume`, behind the operator token.
5. Counts per state, the oldest waiting job, recent failures and the current job in the existing statistics.
6. The first job: Chinese recognition (Plan 35). Creator captions [need no alignment](../experiments/chinese-word-timing/README.md).

## Acceptance tests and verification

- Finding the same work twice creates no second job and no second result.
- Tests cover retry and delay, a permanent failure beside healthy jobs, recovery after a killed process, order, pause and
  resume, and a clean stop on a signal.
- Two workers started by mistake never run the same job at once.
- The status answers while a job runs, and says enough to find out why nothing moves.
- On the NAS, killing the worker in the middle of a video costs at most that video's work.
- Existing CLI and HTTP contract tests pass unchanged.

## Non-goals

- Several hosts, exactly-once effects outside the database, a general workflow engine, or a web page for the queue.
- Turning downloads or the index into jobs. Both already continue where they stopped.
- Daemonizing, installing a service, or restarting processes.
