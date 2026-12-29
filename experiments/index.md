# Experiment index

The 21 experiments behind the design, by theme and with the newest first. Each states its question, method, results and limits, and those that failed are listed like the others. Generated caption files and acquisition reports remain under the gitignored `data/experiments/` directory. Small derived benchmark metrics may be committed alongside the experiment, with short caption excerpts where they are the evidence, but never whole transcripts.

## Ranking and evaluation

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [Which cheap signals put good examples first?](ranking-signals/README.md) | 2026-12-29 | Complete | The old order was not shown to beat a random one. A simple sum of seven faults, most of them about how a passage was cut, raises NDCG@10 from 0.595 to 0.684 on 12 words nothing was tuned on, and good clips in the first five from 47% to 60%. Fixed expressions and music labels did not help. A learned pairwise model was not clearly better, so the simple score ships. Next: whether a clip can be understood alone. |
| [How many search results are good examples?](../evaluation/clips-v1/README.md) | 2026-12-28 | Complete | 995 clips for 40 Spanish words, judged by Claude Opus 5.6, and 80 of them by the owner. The two agree on "good or usable" at a kappa of 0.63 (0.34 to 0.84; the limit was 0.5). Half of the first ten results are good, and 39 of 56 meanings have a good clip in the first 20. 1,500 videos are enough for every meaning of which a good clip was found. The set is the test for ranking and for Acervo's prompt. |

## Cutting speech into passages

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [What do the better cuts cost?](better-cuts/README.md) | 2026-12-28 | Complete | The large sentence-splitting model fits the server: 1.3 GB, about 1.7 hours for the first full build and 32 to 72 minutes for 100 new videos that need it. It beats the rules in all 18 languages tested, and by 71 and 47 points in judged English and Russian clips. Joining short sentences ships for punctuated captions and Chinese, not where the model cuts captions without punctuation. In version 0.10.0. |
| [Can a model cut better passages than the rules?](passage-extraction/README.md) | 2026-12-27 | Complete | Yes, where captions have no punctuation. The owner found 88% of the passages by a small sentence-splitting model plus pauses good, against 17% by the rules; in Chinese, judged by Sonnet, 80% against 23%. With punctuation it is enough that a pause no longer cuts. No audio is needed. Nearly half of the passages with punctuation have fewer than 6 words, which is still open. |
| [Do the new passage rules cut better?](passage-fixes/README.md) | 2026-12-25 | Complete | On 554 caption tracks in 19 languages the known defects are gone and no language got worse overall. Joining short turns of two speakers beats a strict split. 192 of 412 clips stored in Acervo lose their passage, 183 of them because their video used creator captions. |

## Finding words

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [Finding a word in 19 languages](word-search-by-language/README.md) | 2026-12-24 | Complete | Searching a headword finds its own sentence 100% of the time in Chinese (1.9% before), 99% in Japanese, Thai and Korean, 95% in Hindi and 83% in Arabic; the other languages are unchanged. Characters find the word and a light splitter ranks it, so Stanza is not needed. |
| [Ten-language morphology and compact index](morphological-retrieval-multilingual/README.md) | 2026-09-06 | Complete | Stanza led coverage-adjusted quality in all ten languages; token positions preserved retrieval semantics while reducing measured storage by 85.1%. Both are now in production. |
| [Morphological retrieval](morphological-retrieval/README.md) | 2026-09-05 | Complete | Default lemma retrieval expands `estar` from 24 to 499 occurrences; measured index and query costs are recorded with analyzer limitations. |

## Speech and word times

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [Do Chinese captions need forced alignment?](chinese-word-timing/README.md) | 2026-12-26 | Complete | No. The times of the caption lines, which the index drops today, put 83% of the words within 0.3 s of Whisper's time, against 5% now. The best of three aligners reaches 84%. The aligners themselves are within 0.03 s of hand-checked times, and Whisper starts words about 0.12 s early. A second round on 28 December measured the slow learner channels: sharing a line's time among its words puts 83% of them within 0.3 s, against 21% for a whole line. It narrowly missed its rule, and the owner shipped it after watching. |
| [Which seconds are in the language being taught?](target-language-speech-spans/README.md) | 2026-09-20 | Complete, not shipped | Voice activity detection, language identification on 2-second windows and a Viterbi smoother find the spans from sound alone: 123 of 128 were right (0.961) on 42 minutes of real lessons labelled by the owner, after tuning on synthetic ones. It narrowly missed its target of 0.97 and finds 79% of the long spans. |
| [Forced alignment timing](forced-alignment/README.md) | 2026-09-08 | Spanish complete, review pending | Alignment cuts authored-caption word error from 333 ms to 59 ms (98% within 200 ms); the Apache-2.0 model matches the non-commercial one to 4 ms; automatic captions already agree within the models' own noise, so alignment is recommended for authored tracks only. |
| [Which captions can we trust?](caption-sources/README.md) | 2026-12-25 | Complete | Of 2,720 videos on 548 catalogue channels, 83–99% have automatic captions in 18 languages, enough to rely on them. Chinese has almost none, because YouTube does not offer them for Mandarin. The owner heard the marked word at the right time in 118 of 118 automatic clips and preferred YouTube's text to Whisper's, so those 18 languages use automatic captions. Creator captions agree slightly better with Whisper but have no word times. Clips without punctuation had text errors five times as often. |
| [How often do captions disagree with Whisper?](audio-caption-reliability/README.md) | 2026-09-07 | Pilot, invalid | No conclusion about captions. Listening showed that some of the 48 sampled clips had the sound of a dubbed version, a defect in this project, so the numbers measured the wrong thing. The question was answered later in "Which captions can we trust?". |

## Translation

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [Fixed-token translation and word alignment](target-language-word-alignment/README.md) | 2026-09-07 | Complete | Two-stage fixed-token alignment achieved 39/40 held-out structural validity and 0.879 end-to-end micro F1 across five source languages; valid translation now survives graph failure. |
| [Target-language translation and alignment](target-language-text/README.md) | 2026-09-06 | Superseded | Historical free-chunk study identified coarse/repeated-group failures that motivated the fixed-token graph experiment. |
| [Authored English literalness](authored-english-literalness/README.md) | 2026-09-04 | Complete | Authored translations were generally fluent and semantically useful, but not consistently literal or reliable enough to be the learner-facing authority. |

## Corpus and operation

| Experiment | Date | Status | Main finding |
| --- | --- | --- | --- |
| [Is an updated index as good as a rebuilt one?](incremental-indexing/README.md) | 2026-12-26 | Complete | Yes. On 314 local videos an update that indexes only what changed gave the same rows and the same answers to 300 searches as a full rebuild. Adding 20 videos took 4.5 s instead of 75.8 s, whatever the size of the index. |
| [Growing the corpus](corpus-growth/README.md) | 2026-12-25 | Complete | 250 videos find 97% of common Spanish words, but only 65% have the 20 passages Acervo chooses from, so the target is 500. Two real updates each added all 20 videos they were allowed, with no refusals. Three Chinese channels without captions were replaced by five that have them, and most of those a day later by 14 easier ones for learners, four of which wait because their captions contain pinyin. A more compact index is half the size with identical search results. Rebuild time was the next limit, and is solved since 0.9.0. |
| [Starter-language channel catalogues](channel-catalogues/README.md) | 2026-12-23 | Complete, reviewed by the owner | 1,096 channels checked from metadata for 17 languages; 507 kept in catalogues of 29–30 channels, only en and ru enabled (4 each, 8/8 smoke transcripts each). Three checker defects found during the run (AI-dubbed `-orig` tracks, translated titles, locale durations) were fixed and the affected languages re-checked. |
| [Which videos do not play embedded?](embedded-playback/README.md) | 2026-12-26 | Complete | YouTube refuses some videos, 9% of a random sample, on a page opened by IP address, with the same error as for forbidden embedding. They play on `localhost` or a host name. Videos that really forbid embedding are rare and already refused by updates. Of 555 channels, 1 enabled one forbade it on every video and was replaced. |
| [English track download coverage](english-track-download-coverage/README.md) | 2026-09-04 | Complete | All 10 videos advertised automatic English, but automatic-track retrieval failed with HTTP 429 for 7/7 attempted videos; authored English succeeded for 3/3. |

Each experiment directory contains its qualitative report and the script used to collect or prepare the evidence.
