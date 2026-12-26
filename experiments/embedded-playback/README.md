# Which videos do not play embedded?

**Status:** complete, 26 December 2026. It backs the address advice in the hosting guide and the `not-embeddable` flag of `scripts/check_channels.py`.

**Question.** A clip in the player ended with "This video does not allow embedded playback" (YouTube error 150). How many videos are like this, can an update recognize them, and are whole channels affected?

**Findings**

1. **That clip may be embedded. The likely cause is the address of the page.** YouTube refuses some videos on a page opened by IP address, with the same error 150. They play on `localhost` and on host names.
2. **Few videos really forbid embedding, and yt-dlp reports it correctly.** None of the 178 cached videos seen playing does. Updates already refuse such videos before downloading captions.
3. **It is mostly a setting of the whole channel.** One enabled channel of 65 sampled, `az-once-konustum` (Turkish), forbids it on every video. It was replaced.

## The address of the page

The same 25 cached videos, chosen by channel (all 3 cached ones of `mediastorm`, 22 random ones of the others):

| Page opened as | Plays | Error 150 |
| --- | ---: | ---: |
| `localhost` | 25 | 0 |
| `127.0.0.1` | 21 | 4 |
| `192.168.1.20` | 21 | the same 4 |

- **The clip that failed** is from `jWNM-9Nv7LE` (`mediastorm`). It fails on both IP addresses, and plays on `localhost`, `nas.local` and `media.example.com`. A second `mediastorm` video (`aJIrrdsq144`) behaves the same way.
- **In a random 124 of the 316 cached videos, 11 fail on `127.0.0.1` (9%)**, all from `luzu-tv`, where 38 were tested. All 11 play on `localhost`. This is a sample because the run was limited to one minute.
- **Nothing tells in advance.** For `jWNM-9Nv7LE`, yt-dlp says `playable_in_embed: true`, oEmbed answers 200, and the embed page says `"status":"OK","playableInEmbed":true`. So an update cannot find these videos without a browser, and should not remove them, because they play when the page is opened by name.

## Videos that forbid embedding

| Sample, on `localhost` | Videos | Do not play |
| --- | ---: | --- |
| Cached videos: all German and Chinese ones, 20 Spanish | 85 | 0 |
| All `mediastorm` videos longer than 12:41 among its newest 500 | 289 | 1, age-restricted (`ZXN_V0_VOCo`) |
| One recent video of each enabled channel without cached videos | 65 | 1, `az-once-konustum` |
| `az-once-konustum`, spread over its newest 60 | 13 | 13 |

- yt-dlp reported `playable_in_embed: false` for all 6 of the 13 it was asked about, and oEmbed answered 401 for all 13.
- For the age-restricted video yt-dlp gives an error, so an update skips it too. oEmbed answers 200, so it does not notice this case.

## The whole catalogue

One video of each of the 555 channels through oEmbed, then ten more, spread over the newest 60, where the answer was 401:

| Channel | Enabled then | Forbidden |
| --- | --- | ---: |
| `az-once-konustum` (tr) | yes | 11 of 11 |
| `dreaming-spanish` (es) | no | 11 of 11 |
| `france-culture` (fr) | no | 9 of 11 |
| `c-a-vous` (fr) | no | 4 of 10 |
| `zeit-im-bild` (de) | no | 1 of 11 |

- 547 channels answered 200. Three Chinese ones, all disabled, no longer exist under their address: `lazy-chinese`, `zaobao`, `xiaolin-shuo-finance`.
- `sinan-canan-acik-beyin` replaces `az-once-konustum`: 10 of 10 videos play and may be embedded, and both videos probed by the channel checker have automatic Turkish captions. Nobody listened to it.

## What changed

- An update passes over a channel once 5 of its videos forbid embedding, if they outnumber its usable ones. It no longer asks again about a cached video that forbids it.
- The channel checker flags `not-embeddable`.
- The player names the address as the likely cause when the page was opened by IP address, and the viewer moves from `127.0.0.1` to `localhost`.

## Limitations

- **Which address was open when the clip failed is not known.** The IP address explains the error and reproduces it, but the owner has not confirmed it.
- Why YouTube treats these videos differently is not known. All tests were made from one computer in one country, with headless Chrome and no YouTube account, on one day.
- One video per channel misses a channel that forbids embedding only on some videos, as `zeit-im-bild` does.

## Reproduce

```bash
uv run --no-project --with playwright python experiments/embedded-playback/check_player.py videos.txt \
    --address localhost 127.0.0.1 192.168.1.20 nas.local --output results.jsonl
uv run python experiments/embedded-playback/check_catalogue.py --videos 10 --output more.json tr/az-once-konustum
```

[`player.jsonl`](player.jsonl) holds every answer of the player, and [`catalogue.jsonl`](catalogue.jsonl) every answer of oEmbed. Most were collected with earlier versions of these scripts, which made the same
requests; the first catalogue pass took its video IDs from the [channel checks](../channel-catalogues/README.md) instead of new listings. yt-dlp was 2026.8.19.
YouTube refused nothing.
