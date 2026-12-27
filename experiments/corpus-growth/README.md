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
- **Chinese comes from only two of its five channels**, `dashu-mandarin` (12) and `yit` (8). `mandarin-corner`, `peggy-teaches-chinese` and `muyao-4` had no usable captions on any video asked about. They have been [replaced](#better-chinese-channels).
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
- **Rebuild time is the next limit.** In proportion, 5,500 hours take about two hours on this laptop. Since version 0.9.0 an update [indexes only what changed](../incremental-indexing/README.md), and no longer writes `segments.jsonl`.

## Starter channels

All 60 channels enabled for the 15 languages that had none passed [`scripts/check_channels.py`](../../scripts/check_channels.py) on 25 December 2026: reachable, active, in the right language, and with automatic
captions on both probed videos. Six carry the informational note that their titles are in another language.

## Better Chinese channels

YouTube does not recognize Mandarin, so a Chinese video is usable only with caption files from its creator. Three of the five enabled channels never had
them: 12 of 12 videos asked in each had none.

**How the new ones were chosen**

1. 48 channels: some from YouTube searches limited to videos with subtitles, others already in the catalogue or known. News, politics and Cantonese were left out where that was clear from the start.
   44 had long videos to look at.
2. First look: two or three videos of each, spread over the newest 120, judged by the package's own caption rule. 56 of 105 videos were usable. 19 channels had
   captions on every video asked, 15 on none.
3. Twelve finalists went through the real download, three videos each. All 36 had running speech in Chinese. This was judged by the measures below and by reading about seven lines
   from the middle of each video.
4. Deeper look at the five chosen: eight videos each, spread over the newest 500.

| Channel | Usable in the deeper look | Chinese characters per minute | Time covered by captions | Kind of speech |
| --- | ---: | ---: | ---: | --- |
| `mediastorm` 影视飓风 | 8 of 8 | 207–302 | 67–86% | Narration and group talk |
| `chef-wang` 美食作家王刚 | 8 of 8 | 174–207 | 53–68% | Explaining while cooking |
| `mr-wildman` 野人一夫 | 6 of 8 | 240–250 | 80–86% | Travel, talks with people met |
| `dodo-men-podcast` 跳脫Do式圈 | 3 of 8 | 276–303 | 97–99% | Relaxed conversation, Taiwan |
| `xiaoningzi-xnz` 小宁子 | 2 of 8 | 296–324 | 94–98% | One fast, informal speaker |

- **The last two have captions only on newer videos**: the podcast since about mid-2025, 小宁子 since about 2024. That is roughly 125 and 75 videos. Mr. Wildman has about
  60 videos in all. The other two have hundreds.
- Passed over: Rising Podcast (Malaysian business talk, 15–61% Latin letters), REALFAKE (14–20% Latin letters), HahaTai (street talks that may mix in Taiwanese; not checked).
- `silicon-valley-101` (interviews about technology) and `jiayou-chinese` (slow speech for beginners) also have captions. They are in the catalogue, switched off.

**Result.** One more real update with the new list and a limit of 15 added all 15 videos, from all seven enabled channels (1 to 3 each), and met **one video without captions**. The
two updates before it met 19 and 20, for 10 Chinese videos each. It took 85 seconds, with 48 calls of yt-dlp.

**Limitations.** Nobody listened: the text was read, but not compared with the sound. In [an earlier experiment](../caption-sources/README.md) the creator captions of ten other Chinese videos
agreed with Whisper on 87% of characters. Two or three videos are a small sample for the channels passed over. For `mr-wildman` and `xiaoningzi-xnz` it is not known where the speakers come from, so they have no region.

## Easier Chinese channels

*26 December 2026.* The five channels above have captions, but the owner, a beginner, found them too fast and too hard, and did not want cooking with meat. The owner chose 14 channels for learners. The
question here was only whether they can be used. `mediastorm` and `mr-wildman` stay on.

| Channel | Public long videos | Hours | Videos with usable captions | Files with pinyin rows | Seconds per line | Chinese characters per minute | Time covered by lines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dada-mandarin` | 28 | 6 | 5 of 6 | **1 of 2** | 4.0 / 2.4 | 70–136 | 61 / 67% |
| `jiayou-chinese` | 24 | 5 | 6 of 7 | 0 of 1 | 2.9 | 69 | 144% |
| `mandarin-with-yoyo` | 15 | 8 | 7 of 7 | **1 of 2** | 2.6 / 2.3 | 176–198 | 89 / 88% |
| `annie-story-chinese` | 188 | 60 | 7 of 7 | 0 of 2 | 6.6 / 6.4 | 106–191 | 91 / 87% |
| `xiaogua-chinese` | 285 | 78 | 6 of 7 | 0 of 2 | 2.4 / 1.9 | 89–204 | 77 / 90% |
| `lala-chinese` | 60 | 10 | **3 of 7** | 0 of 1 | 1.6 | 143 | 69% |
| `chinese-at-dawn` | 61 | 16 | 2 of 2 | 0 of 2 | 2.5 / 2.8 | 160–182 | 72 / 90% |
| `chinese-with-mini` | 65 | 15 | 2 of 2 | 0 of 2 | 2.1 / 2.2 | 119–144 | 77 / 75% |
| `zhangkai-chinese` | 93 | 19 | 2 of 2 | 0 of 2 | 2.3 / 1.9 | 135–165 | 84 / 83% |
| `johnny-chinese` | 30 | 8 | 2 of 2 | **1 of 2** | 1.4 / 1.9 | 124–142 | 53 / 72% |
| `chinese-podcast-station` | 19 | 4 | 2 of 2 | 0 of 2 | 2.6 / 2.5 | 190–211 | 94 / 91% |
| `chinese-daily-podcast` | 124 | 34 | 2 of 2 | 0 of 2 | 2.7 / 2.1 | 215–252 | 99 / 99% |
| `learn-chinese-through-podcast` | 289 | 141 | 2 of 2 | 0 of 2 | 2.3 / 2.0 | 206–210 | 95 / 96% |
| `mandarin-chinese-podcast` | 17 | 4 | 2 of 2 | **2 of 2** | 2.4 / 2.4 | 234–242 | 100 / 100% |

- **There is enough:** 1,298 public videos and about 408 hours, for a target of 500 videos. Members-only videos are left out.
- **All 57 sampled videos may be embedded**, and 50 have usable captions. All captions are from the creators.
- **Pinyin above every Chinese line** was found on four channels, in five of 26 files. The code of that day would have mixed it into the passage, so these four stayed off until version 0.9.0, which [drops such rows](../../docs/design.md#segmentation).
- **The podcasts are not slow.** They reach 190–252 characters per minute, about as fast as `mediastorm` (207–302). Their words are simpler. The vlogs are slower, down to 69.
- **Passages stay long** where captions have no punctuation: a median of 16 seconds in one video each of `mandarin-with-yoyo` and `annie-story-chinese`. That was for the [comparison of methods](../passage-extraction/README.md), and [Plan 38](../../plans/38-ship-better-cuts.md) improves it.

**Method.** Two samples, spread evenly over each channel's public uploads of two minutes and more. The first read two videos per channel, with their caption files. The second wanted five more, asked three
channels at once, and YouTube refused the caption files with HTTP 429 after about 40 in one hour. It was stopped after six channels, and gives only whether captions exist. The numbers were computed by a draft of
[`caption_lines.py`](caption_lines.py), which now asks one video at a time and stops at the first refusal; the finished script has not been run against YouTube. A file with pinyin rows is one where under half of the letters are Chinese characters.

**Regions.** All 14 channels are marked `CN`, so that a search for `zh-CN` does not put them behind others. Eight say or show a home in China, or that the speaker comes from there. For the other six (`mandarin-with-yoyo`,
`xiaogua-chinese` and the four podcasts) the owner accepted simplified captions as enough. In the short excerpts kept from the first sample (25 to 167 Chinese characters per channel) all 14 channels use
characters that exist only in simplified writing, 7 to 42 of them, and none that is only traditional. This is a sign, not proof: Singapore and Malaysia write simplified too, and a teacher from Taiwan may choose it for learners.

**Limitations.** One or two caption files per channel. A channel without pinyin here may have it in other videos. The text was not compared with the sound; the owner has listened to the channels, not to these videos.
The channel checker calls 12 of the 14 `wrong-language`, because their titles are English and YouTube declares no language. That is a false alarm.

## An English channel without automatic captions

In the first update on the server, SBS Insight added nothing: all 16 videos asked about had no automatic captions. A sample of five more, from 2016 to 2026, had none either. It was the
only enabled English channel outside the United States, so it was replaced for variety by two British ones, JOLLY (casual talk) and Easy English (street interviews). Both, and also Jubilee
and Kara and Nate, had automatic captions on five of five sampled videos ([`english-channels.jsonl`](english-channels.jsonl)). Only the presence of captions was checked.

## Reproduce

```bash
uv run python experiments/corpus-growth/run_updates.py --updates 2 --limit 20 --languages de zh
uv run python experiments/corpus-growth/channel_captions.py zh --videos 8 --depth 500 @mediastorm6801 @chefwang @wildmanyif @TheDoDoMenPodcast @xnzxnz
uv run python experiments/corpus-growth/caption_lines.py --videos 2 <file with one channel address per line>
uv run python experiments/corpus-growth/word_coverage.py es <acervo>/vocabularies/es-ES/es <acervo>/vocabularies/es-MX/es
```

[`learner-channels.jsonl`](learner-channels.jsonl) has every video of the learner channels, with the sample (`run`) it came from.

[`results.jsonl`](results.jsonl) holds the updates in full, and [`chinese-channels.jsonl`](chinese-channels.jsonl) every Chinese video asked about in steps 2 and 4, as `channel_captions.py` reports them. yt-dlp was 2026.8.19. Captions stay in the ignored `data/`, and the word counts depend on them.
