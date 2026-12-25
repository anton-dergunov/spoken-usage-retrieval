# Growing the corpus

**Status:** complete, 25 December 2026. It backs the defaults of version 0.7.0.

**Decisions:** 500 usable videos per language instead of 250, a more compact index, and 100 new videos per update.

## How many videos does a language need?

Acervo asks for 20 candidate passages per word. For the 543 single words of its two Spanish starter vocabularies, in the 249 local Spanish videos:

| Videos | Words with 1 passage or more | 5 or more | 20 or more |
| ---: | ---: | ---: | ---: |
| 31 | 77% | 47% | 19% |
| 62 | 87% | 62% | 31% |
| 125 | 94% | 78% | 48% |
| 249 | 97% | 89% | 65% |

- **250 videos find almost every word, but give a third of them too few passages to choose from.** Each doubling still adds about 17 points in the last column. So 500
  may reach about 80%, which is an extrapolation.
- Smaller sizes are the mean of ten random draws. The words are common ones; rarer words need more. The Spanish videos average 14 minutes, and those of most other
  languages are longer, so the same number of videos holds more speech there.

## Do updates keep adding videos?

Success meant that two updates in a row both add videos, that no video is asked about twice, and that a refusal would stop the run. Two real updates with a limit of 20 each, for German
(automatic captions, new to the corpus) and Chinese (creator captions, 10 videos cached before):

| Update | Language | Added | Passed over after asking | Members only, seen in the listing | Usable after |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | German | 10 | 0 | 0 | 10 |
| 1 | Chinese | 10 | 19 without captions | 20 | 20 |
| 2 | German | 10 | 1 without captions | 0 | 20 |
| 2 | Chinese | 10 | 20 without captions | 23 | 30 |

- **Both updates added all 20 videos.** YouTube refused nothing, and there were no failures. They took 152 and 158 seconds, with 75 and 77 calls of yt-dlp, about four per new video.
  At that rate 100 new videos take about 13 minutes.
- **German spreads evenly** over its four channels (6, 5, 5 and 4 videos).
- **Chinese comes from only two of its five channels**, `dashu-mandarin` (12) and `yit` (8). `mandarin-corner`, `peggy-teaches-chinese` and `muyao-4` had no usable captions on any video asked about.
- Not tested for real: a refusal. The tests cover it at every stage.

## Are vanished videos recognized?

- Five Spanish videos that had waited longest were checked, and all still play.
- Four videos known to be unplayable gave these answers:

| Video | YouTube's answer | Taken as |
| --- | --- | --- |
| Made-up ID | "This video is unavailable" | Unclear: a second answer decides |
| Unreadable in an earlier experiment | "This video is not available" | Unclear: a second answer decides |
| For members | "available to this channel's members on level: …" | Gone |
| Age-restricted | "Sign in to confirm your age" | Gone, because it does not play when embedded |

## A smaller index

The same 259 videos (60 hours, 61,174 passages), built by the old and the new code at the same time on the development laptop:

| | Before | After |
| --- | ---: | ---: |
| Index | 395 MB | 188 MB |
| `segments.jsonl`, read only by experiments | 183 MB | 18 MB |
| Build time | 83 s | 79 s |

- **Search results are identical**: 344 searches in four modes, 300 clips and the suggestions gave the same answers, byte for byte. The median search took 3.7 ms with the new index. The old one was
  measured only once, on a cold cache (5.9 ms), so this does not show that search became faster.
- After the two updates, 299 videos with 89 hours need 4 MB per hour, captions included. 500 videos in each of 19 languages are about 5,500 hours at the average length of 35 minutes, so about
  25 GB. The length is estimated from about five videos per channel.
- **Rebuild time is the next limit.** In proportion, 5,500 hours take about two hours on this laptop. See [Plan 32](../../plans/32-incremental-background-indexing.md).

## Starter channels

All 60 channels enabled for the 15 languages that had none passed [`scripts/check_channels.py`](../../scripts/check_channels.py) on 25 December 2026: reachable, active, in the right language, and with automatic
captions on both probed videos. Six carry the informational note that their titles are in another language.

## Reproduce

```bash
uv run python experiments/corpus-growth/run_updates.py --updates 2 --limit 20 --languages de zh
uv run python experiments/corpus-growth/word_coverage.py es <acervo>/vocabularies/es-ES/es <acervo>/vocabularies/es-MX/es
```

[`results.jsonl`](results.jsonl) holds the two updates in full. yt-dlp was 2026.8.19. Captions stay in the ignored `data/`, and the word counts depend on them.
