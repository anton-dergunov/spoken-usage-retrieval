# Example corpus

Three short "videos" with 30 Spanish passages, written for this project under its MIT license. Nobody
said them, the channels `Ejemplo A` to `C` do not exist, and there is no video behind them, so
nothing plays. They are here to try search and ranking without a network.

```bash
uv run speech-retrieval reindex --data-dir examples/corpus
uv run speech-retrieval search correr --language es --data-dir examples/corpus --explain
```

Three passages are bad on purpose, one in each video: one far too long and fast, one of a single
repeated word, and one with invented words, as when a recogniser mishears. All three should come last.

The files have the format of the caption cache (`raw/corpora/<language>/<video>/<track>/`), which
[`docs/design.md`](../../docs/design.md#cache-layout) describes. `metadata.json` holds the checksum of
its caption file, so a caption file cannot be edited alone. `tests/test_example_corpus.py` checks the
claims above.
