# Plan 22: Search Chinese speech by word

**Status:** Planned

**Depends on:** nothing. Needs a release, and a small change in Acervo after it.

## Outcome

Searching a Chinese word finds the clips where it is spoken, in this repository's viewer and in
Acervo. `图书馆` finds `我昨天去图书馆借书`. Languages written with spaces behave exactly as before.

## Why it does not work today

1. **No word boundaries (this repository).** `TOKEN_RE` in `src/speech_retrieval/text.py` takes a run
   of letters as one word, and Chinese has no spaces, so a whole clause becomes one token:
   `我昨天去图书馆借书，图书馆很大。` gives `我昨天去图书馆借书` and `图书馆很大`. Searching `图书馆` finds
   nothing. Japanese has the same problem, and Thai is split in the middle of words because its
   vowel signs are not letters. Korean has spaces and is usable.
2. **The language name differs (Acervo).** Its Chinese vocabulary is `zh-Hans`; the catalogue and the
   index say `zh`. `find_clips` in Acervo's `src/acervo/services/clips.py` and `searchClips` in its
   `web/src/clips.ts` compare or send the tag as it is. Fixing only this would let the search through
   to an index that finds nothing, so it comes second.

Stanza already segments Chinese here (the `nlp` extra), but it needs torch and is slow. The hosted
container does not have it, and `analyzer = auto` falls back to `unicode`.

## Decision 1: how to split (do this first)

| Option | For | Against |
| --- | --- | --- |
| **A. One token per character**, words matched as a contiguous phrase | No dependency, no segmentation mistakes, the same rule works for Japanese and Thai | Matches across word boundaries; the 5-word query limit and `max_ngram` 5 become 5 characters; suggestions and frequency counts are of characters |
| **B. `jieba`** (light, pure Python, already used by Acervo) | Real words, so suggestions, counts and the query limit keep their meaning | Chinese only; a word is missed when the caption and the query are split differently |
| **C. Stanza on the host** | Best measured quality (`experiments/morphological-retrieval-multilingual/`) | torch on a small NAS, slow rebuilds |

Start by measuring A and B on about 100 vocabulary words against real captions: how many true
occurrences each finds (a plain substring search gives the upper bound) and how many matches are not
the word. Prefer B if it misses few; if it misses many, use A for matching and B only for counts.
C only if both fail.

## Work

1. **Test data.** No Chinese captions are cached locally. Copy the ones the Acervo server already has,
   from `data/speech-cache/corpora/zh` in its folder to `data/raw/corpora/zh` here, instead of
   downloading them from YouTube again. Download here only what the measurement still lacks. The
   server's first run for the five enabled channels, on 2026-12-24, got 10 videos, all from
   `yit` and `dashu-mandarin`: the videos it tried on `mandarin-corner` and `peggy-teaches-chinese` had
   no Chinese captions, and one on `muyao-4` was for members only.
2. **Splitting** by language, used for both captions and queries. It must keep character offsets,
   since highlighting and word timing depend on them.
3. **Simplified and Traditional.** Two of the enabled channels are Taiwanese and may have Traditional
   captions. Match on a Simplified form and show the original text. Check that the conversion keeps
   the length, or map the offsets.
4. **Passages** (`captions.py`, `text.py`):
   - `TERMINAL_RE` does not know `。！？`, so sentence ends are missed;
   - `join_text` and `clean_spacing` put a space between joined caption pieces;
   - `hard_tokens` (32) and the 5–25 word length score need values that suit the chosen split.
5. **Index.** Raise `DATABASE_SCHEMA_VERSION`, so an index built with the old split asks for a
   rebuild instead of quietly finding nothing.
6. **Docs, release, then Acervo:** resolve a vocabulary's language to the indexed one with
   `locales.same_language` (it already treats `zh-Hans` and `zh` as one) in both the server and the
   browser, pin the release, deploy, reindex.

Japanese and Thai are not part of this plan. Keep the split a per-language choice so they can follow,
and do not claim support for them.

## Acceptance

- The measurement behind Decision 1 is recorded with its counts and examples of misses and false
  matches, as `AGENTS.md` asks for experiments.
- Tests cover a word inside a clause, a word split across two caption pieces, highlight offsets, a
  Simplified query matching a Traditional caption, and `。！？` ending a passage.
- For Spanish, results and their order are the same before and after.
- In Acervo, a word from the `zh-Hans` vocabulary shows clips that contain it.
