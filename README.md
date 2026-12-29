# Spoken Usage Retrieval

[![CI](https://github.com/anton-dergunov/spoken-usage-retrieval/actions/workflows/ci.yml/badge.svg)](https://github.com/anton-dergunov/spoken-usage-retrieval/actions/workflows/ci.yml)

Search for a word or phrase in native speech, and hear a real person say it: the best short examples first, each played from the moment it is said. The corpus is built from the timed captions of native-speech videos in many languages, and the clips play in an embedded player.

It is an **information retrieval and ranking** project with a practical purpose. A language learner who looks up a word needs one clear example, and a common word has hundreds of uses, many of them mumbled, cut off or meaningless without their context. Every candidate already contains the word, so relevance as usually defined says nothing. The question is which one is a *good example*, and answering it took labelled data, ranking experiments, sentence segmentation, language-specific text analysis and speech models. The system serves [Acervo](https://github.com/anton-dergunov/acervo-llm-dictionary), the author's dictionary application, where each saved word gets such clips.

![Find a word in real speech, and hear a good example of it first. The web demo with the query "acabar de": 131 examples, the first ones with the forms acabamos de, acabo de, acababa de and acabas de marked. Beside them the player shows the second result, "Creo que acabo de perder el autobús que quería"; the words said so far are dark, and "bus" is marked in the translation while "autobús" is being said. On the right: retrieval of any form of a word or phrase, tested in 19 languages; ranking, with good clips in the first five up from 47% to 60% and NDCG@10 from 0.595 to 0.684 on 12 words nothing was tuned on; evaluation by an LLM judge checked against a person, 995 clips with a kappa of 0.63; segmentation, with good passages up from 17% to 88%; and words that light up as they are said, aligned with their translation. 21 experiments are in the repository.](assets/pictures/overview.png)

## What is in it

- **Ranking for quality, not for relevance.** Seven faults that a caption gives away, summed with equal weights. On words nothing was tuned on, NDCG@10 rose from 0.595 to 0.684. A learned pairwise model was tested and did not ship. [More](#ranking)
- **An LLM as judge, checked against a person.** 995 clips graded by a language model, with its agreement with a human measured first, words kept aside for the final test, and bootstrap intervals over words. [More](#evaluation)
- **Speech cut into passages.** A small sentence-splitting transformer combined with the pauses in the speech, for captions that have no punctuation: 88% good passages against 17% with rules. [More](#cutting-speech-into-passages)
- **Search by any word form, in 19 languages.** Lemmas, phrases of up to five words, and scripts that do not separate words. [More](#finding-words-in-19-languages)
- **Speech models, where they earn their cost.** Forced alignment, Whisper and spoken-language identification, measured before deciding whether the service needs them. [More](#speech)
- **Translation aligned word by word.** One model call translates, a second links numbered words as a graph that code validates: 39 of 40 held-out outputs valid, F1 0.879. [Report](experiments/target-language-word-alignment/README.md)
- **Built to be used.** A Python library, a command line, an HTTP service with a versioned contract, and a React player. An update indexes only what is new, and any score can be explained.

## How it works

Everything expensive happens once, while indexing. A search reads only the index, so it needs no GPU and answers quickly.

![From raw captions to the moment a word is said. While indexing, only for what changed: timed captions, mostly automatic with a time for every word; cut into passages by SaT, a small transformer, with the pauses between words, or by rules where there is punctuation; words analysed per language into lemmas and word boundaries, or characters for Chinese, Japanese and Thai; a positional index that is 85% smaller than storing every phrase. While searching: a query of up to five words; retrieval of every passage with this form or another; ranking by seven faults; diversification over videos, with speakers of a chosen country first; and the exact excerpt played. When a clip is opened, a language model translates it, a second call aligns the words, and both sides are highlighted in time with the voice. Measured on audio but not needed by the service: forced alignment with wav2vec2, MMS and Qwen3, and finding which language is spoken with VAD, VoxLingua and Whisper.](assets/pictures/pipeline.png)

[`docs/design.md`](docs/design.md) explains each stage and the alternatives that were rejected.

## Ranking

The first score was made by hand and looked reasonable. Measured properly, it was **not shown to be better than a random order**. The new one counts seven faults: no sentence mark, cut by the length limit, too long, too fast, only a few words, repeated words, and words missing from a dictionary. Each was kept only if it told good clips from bad ones *of the same word*, also within one channel.

![Every candidate has the word; which one is a good example? The first five results for "ya" before, graded usable, bad, good, bad, bad, and after, all five good, such as "Ya está, la reserva está modificada". On 12 words nothing was tuned on, NDCG@10 went from 0.595 to 0.684, a difference of +0.090 with a 95% interval of +0.038 to +0.136, and good clips in the first five from 47% to 60%. NDCG@10 on the 28 working words: random order 0.674, the hand-made score 0.686, the sum of seven faults, which ships, 0.725, and a learned pairwise model 0.740. The learned model did not ship, since its lead of +0.016 has an interval of −0.018 to +0.052. Fixed expressions, music labels and a limit per channel did not help. Next is whether a clip can be understood alone. "ya" gained most; others gained less and a few lost.](assets/pictures/ranking.png)

- **Simple against learned.** A pairwise logistic model, tested on words it had not seen, was slightly ahead but not clearly, so the sum with equal weights was taken.
- **How sure is it?** On the 28 working words alone the gain narrowly missed its own test (+0.038, −0.004 to +0.084). It shipped by decision, and the 12 words kept aside, opened once afterwards, showed it clearly. They are few, Spanish, and graded by a language model.

The [report](experiments/ranking-signals/README.md) has every signal, including those that failed, the clips that moved, and what the score cannot see.

## Evaluation

Ranking for this needs labels that say which uses of a word are good examples, so a set was made. A language model graded 995 clips from real searches, and a person graded 80 of them by ear without seeing its answers. The limit for trusting the model, a kappa of 0.5, was set before.

![A language model grades the clips; how far can it be trusted? 40 Spanish words give 995 clips from real searches, graded two or three times by Claude Opus as good, usable or bad, and 80 of them by a person. On 50 random clips the two gave the same grade to 34; no clip was good for one and bad for the other. Kappa for "good or usable" is 0.63 with a 95% interval of 0.34 to 0.84, against a limit of 0.5. Examples: "El pobre se resbaló y cayó al vacío" is good, "llevo ya 8 años con él" usable, "para mí bailar bailar correr" bad. 12 of the 40 words were set aside and opened once, the word is the unit of evidence, and every ranking's first 20 are judged completely.](assets/pictures/judging.png)

The [judged clips](evaluation/clips-v1/README.md) are in the repository with the prompt, the raw replies and the scripts. The same judge then measured which prompt lets Acervo's model [choose the best clip](https://github.com/anton-dergunov/acervo-llm-dictionary/blob/main/experiments/clip-selection/README.md).

## Cutting speech into passages

Before anything can be ranked, a stream of words has to become passages that begin and end where a thought does. Many automatic captions have no punctuation at all.

![Speech has no full stops; where does an example begin and end? The same Spanish speech cut two ways: the rules begin inside a sentence and run into the next, while the model with pauses gives one complete thought. Good passages in Spanish without punctuation, 24 clips judged by a person who did not know the method: rules 17%, pause rule 21%, sentence model 75%, model plus pauses 88%, Gemini Pro as a ceiling 79%. In Chinese, 60 clips judged by Claude Sonnet: 23%, 38%, 73%, 80% and 88%. The small model ships where captions have no punctuation; it needs no audio, 1.3 GB of memory and a CPU. The gain over the rules in Spanish is 71 points, with an interval of 46 to 92.](assets/pictures/passages.png)

Reports: [the comparison of methods](experiments/passage-extraction/README.md), and [its cost and quality in 18 languages](experiments/better-cuts/README.md).

## Finding words in 19 languages

![What is a word, when the script does not separate them? The share of sentences found by searching their own headword, before and after: Chinese 1.9 to 100%, Japanese 2.3 to 99.3%, Thai 8.6 to 99.7%, Korean 12.4 to 99.1%, Arabic 4.8 to 82.5%, Hindi 78.5 to 94.6%; twelve other languages are unchanged at 88 to 99%. Characters find a word and a word splitter ranks whole words first, because a splitter alone found only 76% of the Chinese sentences. Looking up "estar" by its lemma found 499 uses instead of 24. Word positions instead of stored phrases made the index 85% smaller. Arabic is the weak one: 12 of 30 matches by dictionary form were wrong.](assets/pictures/languages.png)

Reports: [word search by language](experiments/word-search-by-language/README.md), and [three analysers on Universal Dependencies in ten languages](experiments/morphological-retrieval-multilingual/README.md).

## Speech

Highlighting each word as it is said needs its time, and a lesson that mixes two languages needs to know which one is spoken. Speech models can give both, at the price of processing the audio. These are experiments: the service runs without them.

![When is audio worth its cost? One, forced alignment: for captions written by people, which time whole lines, the median distance of a word's start from a recogniser's falls from 2029 ms, or 333 ms when spread evenly, to 63 ms with an openly licensed wav2vec2 model and 59 ms with MMS. Two, Chinese: spreading each short caption line evenly puts 83% of words within 0.3 s of Whisper, and the best of three aligners 84%, so alignment was not adopted. Three, mixed languages: voice activity detection, language identification on 2-second windows, Viterbi smoothing and Whisper find the spans in the taught language with a precision of 0.961, 123 of 128, and a recall of 0.79 for long spans; it narrowly missed its target of 0.97 and did not ship. A person found automatic captions on time in 118 of 118 clips.](assets/pictures/speech.png)

Reports: [forced alignment](experiments/forced-alignment/README.md), [Chinese word times](experiments/chinese-word-timing/README.md), [speech in the taught language](experiments/target-language-speech-spans/README.md).

## Experiments

![Design choices were measured, and some were dropped. Eight of the 21 experiments as question, measurement and decision. Seven simple faults rank better than the old score, NDCG@10 0.595 to 0.684, and the simple sum ships. A language model can stand in for a person's labels, kappa 0.63, with the agreement always stated. A sentence model plus pauses cuts better passages than rules, 17% to 88%. Characters find words where nothing separates them, 100% of Chinese cases against 1.9%. Chinese does not need forced alignment, 83% against 84%. Translated words are linked by translating first and then aligning, valid in 39 of 40 cases. Automatic captions can be trusted except in Chinese, 118 of 118 clips on time. The comparison of captions with Whisper was invalid, because some audio was a dubbed version, and is published as a failed pilot.](assets/pictures/experiments.png)

All 21 are in the [experiment index](experiments/index.md), by theme. Each states its question, how it was measured, its results with their denominators, examples that worked and that did not, and its limits.

## Quick start

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/). The repository has a small [example corpus](examples/corpus/README.md), written for it, so this runs offline once the packages are installed:

```bash
git clone https://github.com/anton-dergunov/spoken-usage-retrieval.git && cd spoken-usage-retrieval
uv sync --locked
uv run speech-retrieval reindex --data-dir examples/corpus
uv run speech-retrieval search correr --language es --data-dir examples/corpus --explain
```

The search finds *corrí*, *corrimos* and *corriendo* too, and says what each score is made of:

```text
23 occurrences; showing 16
1. [Ejemplo C] Primero dejamos correr el agua hasta que salga caliente.
   1.00: no fault found
...
15. [Ejemplo C] Corre, corre, corre.
   0.68: fast -0.07, repeats -0.12, very_few_words -0.12
```

[Using it](docs/usage.md) covers a corpus of your own, the web demo, the Python library and the service.

## What is next

The corpus is growing, and with it the evidence a ranker can learn from. Then the [ranking research](plans/41-ranking-research.md) goes on: more judged words, a signal for whether a clip can be understood alone, LambdaMART and other learned rankers, a small encoder distilled from the judge, and [neural rerankers](plans/33-learned-multilingual-reranker.md).

## Documentation

- [Design](docs/design.md): the architecture, the reasons behind it, and its known limits.
- [Experiments](experiments/index.md) and [judged clips](evaluation/clips-v1/README.md): the evidence behind every number on this page.
- [Using it](docs/usage.md), [searching](docs/search.md), [translation](docs/translation.md), [audio](docs/audio.md) and [hosting](docs/hosting.md).
- [Channel catalogues](docs/channel-catalogues.md), [roadmap](plans/README.md) and [contributing](CONTRIBUTING.md).
- [assets/pictures/](assets/pictures/README.md): the sources of the pictures on this page, and how to redraw them.

## License

[MIT](LICENSE)
