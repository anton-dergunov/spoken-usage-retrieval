# Translation and word alignment

Opening a clip in the demo first requests a complete, fairly literal translation, then independently
aligns stable lexical token IDs in the fixed source and target strings. Both stages are stored in
`data/derived/translations.sqlite3`, independently of the search index, and reused across requests
and reindexing. The API accepts any valid BCP-47 target; the configured language list only controls
the demo selector.

`POST /api/v1/clips/{segment_id}/translations` starts one job. A host can warm up to 50 explicitly
selected clips with `POST /api/v1/translation-batches`; status and cancellation routes are in the
checked-in OpenAPI document. Inspect or deliberately prune derived entries with:

```bash
uv run speech-retrieval translation-cache status
uv run speech-retrieval translation-cache list --target-language ru
uv run speech-retrieval translation-cache prune --target-language ru
uv run speech-retrieval translation-cache prune --older-than-days 30
```

Cache warming uses the same coalescing scheduler as interactive requests and never translates the
whole corpus implicitly.

The alignment result is a many-to-many token graph. Repeated spellings have different IDs, and
one-to-many, many-to-one, reordered, and noncontiguous edges are legal. Hover or focus explores
links in either direction; click/tap pins them. Playback highlights target neighbors of currently
timed source tokens, but one whole-sentence timing unit produces no automatic target highlight. A
valid translation stays visible when alignment fails, and its retry reuses the translation rather
than generating it again. The [multilingual evaluation report](../experiments/target-language-word-alignment/README.md)
documents prompt selection, held-out AER/F1, full-pipeline translation review, failures, and prior work.
