# Finding a word in 19 languages

**Status:** Complete, 2026-12-24

## Question

Does searching a word find the passages where it is said, in each of the 19 languages of Acervo's
starter vocabularies? Where it does not, what is the lightest change that makes it?

The decision this settled was how to split text that has no spaces between words: by character, by a
light word splitter, or with Stanza, which needs torch on the host.

**Targets, set before the change:** the headword finds its own example sentence at least 99% of the
time in Chinese and Thai, 90% in Hindi, Japanese and Korean, and 80% in Arabic; no other language
gets worse; Spanish results and their order do not change at all.

## Result

All targets were met. *Found* is the share of example sentences that searching their headword returns.

| Class | Language | Sentences | Found before | Found after |
| --- | --- | ---: | ---: | ---: |
| No spaces | Chinese | 790 | 1.9% | **100%** |
| | Japanese | 811 | 2.3% | **99.3%** |
| | Thai | 770 | 8.6% | **99.7%** |
| Attached particles, prefixes, endings | Korean | 789 | 12.4% | **99.1%** |
| | Arabic | 732 | 4.8% | **82.5%** |
| Marks that are part of the spelling | Hindi | 780 | 78.5% | **94.6%** |
| | Vietnamese | 780 | 100% | 100%, without the wrong tones (below) |
| Worked already | en, de, el, es, fr, id, it, nl, pl, pt, ru, tr | 818–895 each | 88.5–99.4% | unchanged in all twelve |

**Decision: characters and a word splitter together.** Characters find the word wherever a splitter
put its boundaries; the splitter ranks whole words first and gives dictionary forms, suggestions and
counts. `jieba` alone found only 76% of the Chinese sentences in a first estimate, because it joins
what a learner looks up apart (`墙上`, "on the wall", for `墙`). Stanza was not needed.

### Real captions

About 100 headwords per language that occur in the sample, on 8 videos per language (10 for Chinese).
*Contain the letters* counts passages with the word's letters anywhere, so also inside other words: an
upper bound for Chinese, Japanese and Thai, and too high for the others.

| Language | Passages | Words with a result, before → after | Passages found, before → after | Of the passages that contain the letters, found |
| --- | ---: | ---: | ---: | ---: |
| Chinese | 941 | 9 → 100 | 66 → 2,397 | 2,358 of 2,358 |
| Japanese | 2,720 | 70 → 100 | 1,076 → 4,210 | 3,924 of 3,924 |
| Thai | 2,998 | 80 → 100 | 5,473 → 5,138 | 5,138 of 5,276 |
| Korean | 3,990 | 69 → 91 | 406 → 1,882 | 1,553 of 3,444 |
| Arabic | 3,566 | 10 → 84 | 20 → 2,227 | 2,027 of 3,992 |
| Hindi | 1,768 | 97 → 89 | 1,304 → 936 | 350 of 535 |
| Vietnamese | 1,947 | 99 → 97 | 4,379 → 2,076 | 1,619 of 3,077 |

Hindi, Vietnamese and Thai find **fewer** passages because the old matches were largely other words. On
the starter sentences only 36% of the old Hindi matches and 51% of the Vietnamese ones had the spelling
searched: `हाँ` (yes) matched every `ह`, and `tối` (evening) matched `tôi` (I). The Hindi words that now
have no result occur in the sample only inside others (`आग`, fire, in `आगे`, ahead).

### Wrong matches

The least certain kind of match, one per headword, at most 30 per language: matches that cross a word
boundary for Chinese, Japanese and Thai, and matches by dictionary form for the others.

| Language | Kind | In the sample | Judged wrong | Examples of wrong ones |
| --- | --- | ---: | ---: | --- |
| Chinese | crosses a word boundary | 864 of 2,397 | 5 of 30 | `葡萄` (grape) in `葡萄牙` (Portugal) |
| Thai | crosses a word boundary | 1,405 of 5,138 | 8 of 30 | `ชา` (tea) in `ชาย` (man) |
| Japanese | crosses a word boundary | 1,175 of 4,210 | 13 of 30 | `ランプ` (lamp) in `トランプ` (Trump) |
| Hindi | dictionary form | — | 4 of 30 | `पाना` (to get) for `पानी` (water) |
| Korean | dictionary form | — | 3 of 13 | `사다` (to buy) for `사고` (accident) |
| Arabic | dictionary form | — | 12 of 30 | `كتب` (wrote) for `كتبًا` (books) |

Matches that cross a boundary are mostly right (`大学` in `信州大学`), so they are kept and ranked after
every other match. These figures describe the last results of a search, not the first.

**Who judged:** Claude, from the match and ten characters on each side, with the rule "is this the
headword, or a compound in which it keeps its meaning?". No native speaker checked it. Every item and
verdict is in [`results/review.json`](results/review.json).

### What went wrong on the way

- **Arabic endings.** The first rules removed an ending when two letters remained, so `مع` (with) found
  `معين` (specific): 16 of 30 were wrong. Requiring three letters gave 28% fewer matches by base form
  and cost 1.7 points of *found*.
- **Korean dictionary forms alone.** Kiwi reads `배우다` (to learn) without a sentence as `배우` (actor)
  and `이다` (to be). The query is now also tried as written when the index has it as a dictionary form.
- **SudachiDict-small** splits `図書館` (library) in two, so the full dictionary is used.

### Still not found

- **Arabic:** irregular plurals (`سائح` / `سياح`) and present-tense verbs (`عرف` / `تعرف`).
- **Hindi:** phrases with a word between their parts, and forms `simplemma` does not know (`पकड़ो`).
- **Japanese:** the same word in another script (`咳` / `せき`).

### Passages

The same change taught the segmenter these languages' punctuation and lengths.

| Language | Passages ending at punctuation | Passages cut by the length limit |
| --- | ---: | ---: |
| Hindi | 72% → 98% | 18% → 1% |
| Japanese | 19% → 77% | 53% → 15% |
| Arabic | 45% → 59% | 31% → 24% |
| Thai | 41% → 49% | 47% → 37% |
| Chinese | 0% → 5% | 70% → 70% |

Chinese stays poor because most of its authored captions here have no punctuation at all.

### Cost

For the 68 videos and 17,930 passages of the caption sample, on an Apple silicon laptop:

| | Before | After |
| --- | ---: | ---: |
| Index build | 20 s | 29 s |
| Index size | 160 MB | 225 MB |
| Peak memory of the build | 341 MB | 1.1 GB |
| Installed packages (Linux x86-64) | 98 MB | 617 MB with the `languages` extra |

The median query took 2–13 ms per language when nothing else ran; the slowest was 124 ms. Korean needs
the most memory, about 870 MB while its model loads; the others about 200–300 MB each.

## Method

- **Code:** "before" is commit `abe2e94` (index schema 5, `unicode-regex-v1`); "after" is schema 6 with
  `unicode-script-v2`. The same script ran on both through the public Python API.
- **Packages:** jieba 0.42.1, SudachiPy 0.7.0 with SudachiDict-core 20261015, PyThaiNLP 5.4.1,
  kiwipiepy 0.26.0, OpenCC 1.4.2, simplemma 1.2.0.
- **Starter sentences:** every example sentence of Acervo's 20 starter vocabularies, each indexed as an
  authored caption of its own. Arabic vowel marks were removed from the sentences, since captions have
  none. The sentences were written by a language model and are cleaner than speech: read the figures
  as a comparison between revisions, not as recall on captions.
- **Captions:** Chinese came from the production server's cache. The others were downloaded, 8 videos
  from four catalogue channels each, preferring channels with human-written captions. Words were
  sampled with seed 22 from the headwords the sample contains.
- **Spanish check:** all 60,704 segment IDs, the suggestions, and every result with its order and score
  were identical before and after, for 558 headwords with and without a variety.

## Files

`results/` holds the raw output of every run: each query, its counts and short excerpts. The captions
stay in the ignored `data/experiments/word-search-by-language/`.

```bash
uv run --with pyyaml python experiments/word-search-by-language/measure.py starters \
  --vocabularies <acervo>/vocabularies --output starters.json
uv run --with pyyaml python experiments/word-search-by-language/measure.py captions \
  --vocabularies <acervo>/vocabularies --data-dir <indexed data folder> \
  --only ar hi-IN ja-JP ko-KR th-TH vi-VN zh-CN --output captions.json
```
