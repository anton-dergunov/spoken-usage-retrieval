# Experiment index

Small, reproducible investigations that inform product and pipeline decisions live here. Generated caption files and acquisition reports remain under the gitignored `data/experiments/` directory. Small derived benchmark metrics may be committed alongside the experiment when they contain no caption text.

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [Finding a word in 19 languages](word-search-by-language/README.md) | 2026-12-24 | Complete | Searching a headword finds its own sentence 100% of the time in Chinese (1.9% before), 99% in Japanese, Thai and Korean, 95% in Hindi and 83% in Arabic; the other languages are unchanged. Characters find the word and a light splitter ranks it, so Stanza is not needed. |
| [Starter-language channel catalogues](channel-catalogues/README.md) | 2026-12-23 | Complete, reviewed by the owner | 1,097 channels checked from metadata for 17 languages; 508 kept in catalogues of 29–30 channels, only en and ru enabled (4 each, 8/8 smoke transcripts each). Three checker defects found during the run (AI-dubbed `-orig` tracks, translated titles, locale durations) were fixed and the affected languages re-checked. |
| [Forced alignment timing](forced-alignment/README.md) | 2026-09-08 | Spanish complete, review pending | Alignment cuts authored-caption word error from 333 ms to 59 ms (98% within 200 ms); the Apache-2.0 model matches the non-commercial one to 4 ms; automatic captions already agree within the models' own noise, so alignment is recommended for authored tracks only. |
| [Fixed-token translation and word alignment](target-language-word-alignment/README.md) | 2026-09-07 | Complete | Two-stage fixed-token alignment achieved 39/40 held-out structural validity and 0.879 end-to-end micro F1 across five source languages; valid translation now survives graph failure. |
| [Target-language translation and alignment](target-language-text/README.md) | 2026-09-06 | Superseded | Historical free-chunk study identified coarse/repeated-group failures that motivated the fixed-token graph experiment. |
| [Ten-language morphology and compact index](morphological-retrieval-multilingual/README.md) | 2026-09-06 | Complete | Stanza led coverage-adjusted quality in all ten languages; token positions preserved retrieval semantics while reducing measured storage by 85.1%. Both are now in production. |
| [Morphological retrieval](morphological-retrieval/README.md) | 2026-09-05 | Complete | Default lemma retrieval expands `estar` from 24 to 499 occurrences; measured index and query costs are recorded with analyzer limitations. |
| [English track download coverage](english-track-download-coverage/README.md) | 2026-09-04 | Complete | All 10 videos advertised automatic English, but automatic-track retrieval failed with HTTP 429 for 7/7 attempted videos; authored English succeeded for 3/3. |
| [Authored English literalness](authored-english-literalness/README.md) | 2026-09-04 | Complete | Authored translations were generally fluent and semantically useful, but not consistently literal or reliable enough to be the learner-facing authority. |

Each experiment directory contains its qualitative report and the script used to collect or prepare the evidence.
