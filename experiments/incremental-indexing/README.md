# Is an updated index as good as a rebuilt one?

**Status:** complete, 26 December 2026. It backs version 0.9.0, where an update indexes only what changed.

**Decision:** updates change the index incrementally. `reindex` still builds it in full.

## What was tested

An incremental update had to hold the same data as a full rebuild of the same captions, give the same answers, and take a time that depends on the
new videos rather than on the size of the index. Failing either of the first two would have stopped the change.

- **Corpus:** all 314 usable videos in the local cache (Spanish, German and Chinese, 80,758 passages), with the analyzers that `auto` picks: Simplemma and jieba.
- **Sample:** 20 random videos to add and 5 to remove (seed 32). They were added once to an index of 50 videos and once to one of 294. The 5 were
  then removed from the large one.
- **Compared:** every row of every table, 300 searches (75 common and 75 random words or phrases, each in `auto` and `exact` mode), and the suggestions.
- Code: version 0.9.0, database schema 8. All numbers are in [`results.json`](results.json).

## The time

| Step | Index before | Time |
| --- | ---: | ---: |
| Add 20 videos | 50 videos, 43 MB | 6.2 s |
| Add 20 videos | 294 videos, 281 MB | 4.5 s |
| Remove 5 videos | 314 videos | 0.4 s |
| Nothing to do | 309 videos | under 0.1 s |
| **Full rebuild** | 309 videos | **75.8 s** |

- **Adding 20 videos to the large index was 17 times faster than rebuilding it,** and no slower than adding them to the small one. The small one ran first, so its
  time includes loading the analyzers' dictionaries.
- **On the server,** which is about three times slower, 100 new videos should take a bit over a minute. That is an estimate. Downloading them takes far longer.

## The content

| Compared | Different |
| --- | ---: |
| Videos, tracks, passages, token streams, word forms, all counts | 0 rows |
| Searches | 0 of 300, and all 300 found something |
| Suggestions (30 per language) | 0 |
| Spelling kept for a phrase | 372 rows |

- **The 372 rows are expected.** The index keeps one spelling per phrase to show as a suggestion, the first in sort order. When the only video with
  that spelling is removed, an update keeps it, and a rebuild finds the next one. Mostly this is a capital letter, which suggestions do not show. Searching does not use it.
- **Search is as fast:** the median was 28.8 ms with both. The updated file is 0.5% larger (297.5 and 296.0 MB).

An example that both answer alike is any of the 300 searches. No borderline or failed case came up here. Those that the tests construct (replaced captions, a disabled channel, a
language that disappears, two tracks for one video, a failure midway) are in [`tests/test_incremental_index.py`](../../tests/test_incremental_index.py).

## Limits

- One run on a laptop with an SSD. The full target of 19 languages would give an index of many gigabytes. Copying it and writing into it
  on the server's disks was not measured. Watch `seconds` in the update's report as the corpus grows.
- The five removed videos are few. The tests cover removal in small, constructed cases.
- Nothing was judged by hand. The question was only whether two indexes are equal.

## Reproduce

```bash
uv run python experiments/incremental-indexing/compare_update.py
```

It takes about four minutes, links to the cached captions from a temporary directory, and only reads `data/`. The caption cache itself is not in the repository.
