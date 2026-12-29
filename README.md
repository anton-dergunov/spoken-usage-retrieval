# Spoken Usage Retrieval

[![CI](https://github.com/anton-dergunov/spoken-usage-retrieval/actions/workflows/ci.yml/badge.svg)](https://github.com/anton-dergunov/spoken-usage-retrieval/actions/workflows/ci.yml)

Search for a word or phrase in native speech, and hear a real person say it: the best short examples first, each played from the moment it is said. The corpus is built from the timed captions of native-speech videos in many languages, and the clips play in an embedded player.

It is an **information retrieval and ranking** project with a practical purpose. A language learner who looks up a word needs one clear example, and a common word has hundreds of uses, many of them mumbled, cut off or meaningless without their context. Every candidate already contains the word, so relevance as usually defined says nothing. The question is which one is a *good example*, and answering it took labelled data, ranking experiments, sentence segmentation, language-specific text analysis and speech models. The system serves [Acervo](https://github.com/anton-dergunov/acervo-llm-dictionary), the author's dictionary application, where each saved word gets such clips.

![Search engine for words in native speech. The web demo with the query "dar un paseo" (go for a walk): 13 examples, some with the form "doy un paseo", and the first one playing, "Hoy me voy a dar un paseo y tú te vienes conmigo. Vámonos." The words said so far are dark, and "walk" is marked in the translation while "paseo" is being said. Beside it the six steps of the system. One, sentence segmentation with the SaT transformer and pauses: good clips 17% with rules, 88% now. Two, indexing of every word with its position and dictionary form, tested on 19 languages with different scripts and grammar; more can be added. Three, retrieval of all forms of a word or phrase. Four, ranking with a linear model: against the old heuristic NDCG@10 rose from 0.595 to 0.684 and precision@5 from 47% to 60%. Five, translation by an LLM and word alignment, which links each word to its translation, also when the word order differs. Six, evaluation with a human-calibrated LLM judge, Cohen's kappa 0.63. 21 documented experiments decided the design.](assets/pictures/overview.png)

## What is in it

- **Ranking by quality, not by relevance.** A linear model over seven features of a clip, chosen from 13 that were tested. On 12 test words NDCG@10 rose from 0.595 to 0.684 and precision@5 from 47% to 60%. Pairwise logistic regression was not clearly better, so the simpler model was taken. [More](#ranking)
- **A human-calibrated LLM judge.** A language model grades search results as good, usable or bad, and its agreement with a person was measured (Cohen's kappa 0.63). It is used to compare ranking models and to tune prompts. [More](#evaluation)
- **Sentence segmentation.** SaT, a multilingual transformer, combined with the pauses in the speech, cuts captions that have no punctuation: 88% good clips against 17% with rules. [More](#sentence-segmentation)
- **Search by any word form, tested on 19 languages.** Tokenization for languages without spaces, lemmatization for the forms of a word, and phrases of up to five words. [More](#word-search-in-19-languages)
- **Experiments with speech models.** Forced alignment with wav2vec 2.0, MMS and Qwen3, and spoken-language detection, to decide whether processing the audio is worth its cost. [More](#speech)
- **Translation aligned word by word, whatever the word order.** One LLM call translates, a second links numbered words, and code validates the links: precision 0.95 and recall 0.82 on 40 test sentences in five languages. [More](#translation-and-word-alignment)
- **Built to be used.** A Python library, a command line, an HTTP service with a versioned contract, and a React player. An update indexes only what is new, and any score can be explained.

## How it works

Everything expensive happens once, while indexing. A search reads only the index, so it needs no GPU and answers quickly.

![System architecture: indexing, search and playback. Indexing is incremental: captions with a start time for every word are segmented into sentences by the SaT transformer and the pauses, tokenized and lemmatized in 19 languages, and stored in a positional index in SQLite, 85% smaller than with all phrases. Search: a query of up to five words, retrieval of the forms of the word, ranking by clip quality with a linear model of 7 features, round-robin diversification over videos, and clips with start and end time as results. Use in Acervo, the author's dictionary app: an LLM selects the best of the top 20 clips for each meaning, translates it, and aligns the words, and the player lights up the words in both languages. Tested on audio but not in the running system: forced alignment with wav2vec 2.0, MMS and Qwen3, and language detection with VoxLingua107 and Whisper. Each box names the experiment behind it.](assets/pictures/pipeline.png)

[`docs/design.md`](docs/design.md) explains each stage and the alternatives that were rejected.

## Ranking

**Features.** Since every result contains the word, the features describe how good the clip is as an example. Thirteen signals were computed from the caption text and its timing, and each was tested alone: does it tell good clips from worse ones *of the same word*, also within one channel? Seven were kept.

![Ranking features: which signals predict a good clip. 13 signals from the caption text and timing, tested on 813 Spanish clips. For each: the share of good clips with and without it, and its AUC: of a good and a worse clip of the same word, how often the good one has less of the fault. 0.5 is a random guess. Used in the model: no punctuation 0.61, cut at the length limit 0.59, 29 words or more 0.58, 4 words a second or more 0.56, unknown words 0.54, repeated words and fillers 0.54, three words or fewer 0.51. Dropped: 7 words or fewer 0.52, rare words 0.52, fixed expressions 0.52 and 0.47, sound labels 0.49 and 0.47. A signal is kept if its AUC is above 0.5 in 90% of bootstrap samples, also inside one channel, and if its AUC is at least 0.45 on 131 other clips that the author graded by ear, so that a person does not disagree. The first three overlap, with correlations of 0.41 to 0.67; other pairs stay below 0.2. The score is 1 minus the mean of the seven faults.](assets/pictures/features.png)

**Models.** The first ranking was a heuristic made by hand. Measured against a random order, it was **not significantly better**. The new model is linear: 1 minus the mean of the seven features, each of which is a fault from 0 to 1.

![Ranking models: comparison and results. The top five clips for the Spanish word "ya" (already, now), with English translations: the old heuristic gives usable, bad, good, bad, bad; the new linear model gives five good ones, such as "Ya está, la reserva está modificada", done, the booking has been changed. Final test on 12 new words: NDCG@10 from 0.595 to 0.684, a difference of +0.090 with a 95% interval of +0.038 to +0.136, and precision@5 from 47% to 60%. Choosing the model, NDCG@10 on 28 development words, which are easier than the test words: random order 0.674, old heuristic 0.686, linear model with 7 features and equal weights 0.725, which was chosen, pairwise logistic regression with 12 signals 0.740. The old heuristic is not significantly better than random (+0.012), and learned weights give no clear gain (+0.016, interval −0.018 to +0.052). The main error left are clips that make sense only with the sentences before them, 19 of the 26 bad ones in the top five of the development words. "ya" gained most of all words.](assets/pictures/ranking.png)

- **Simple against learned.** A pairwise logistic regression, tested on words it had not seen, was slightly ahead but not clearly, so the model with equal weights was taken.
- **How sure is it?** On the 28 development words the gain over the heuristic was not significant (+0.038, 95% interval −0.004 to +0.084). On the 12 test words, looked at once after the decision, it was (+0.090, +0.038 to +0.136). They are few, Spanish, and graded by a language model.

The [report](experiments/ranking-signals/README.md) has every signal, including those that failed, the clips that moved, and what the score cannot see.

## Evaluation

To compare two rankings, one has to know which results are good examples of the word. 40 Spanish words were searched, a language model graded the 995 clips that came back, and a person graded 80 of them by ear without seeing its answers.

![LLM judge calibrated against human labels. 40 Spanish words are searched, which gives 995 clips: the top 20 results of each and up to 10 random others. Claude Opus 5.6 grades every clip twice, and a third time if the grades differ, as good, usable or bad. The author grades 80 of them by ear without seeing its grades. On 50 random clips both gave the same grade to 34, and none was good for one and bad for the other. For "good or usable" against "bad" they agree on 86%, where chance would give 62%, so Cohen's kappa is 0.63 with a 95% interval of 0.34 to 0.84: good enough to compare rankings, but not for small differences. An example of each grade with its translation.](assets/pictures/judging.png)

The [judged clips](evaluation/clips-v1/README.md) are in the repository with the prompt, the raw replies and the scripts.

## Clip selection with an LLM

Ranking decides which 20 clips an application gets. In Acervo a language model then picks the best one for each meaning of the word, or none. Its prompt was tuned with the same judge.

![Prompt tuning for LLM clip selection. Acervo saves one clip for each meaning of a word, and an LLM picks it from the top 20 search results, or none. The final prompt has four checks in a fixed order: is the language right (new), can the clip be understood alone (new), is it this meaning (as before), does it show the word (reworded). A good clip scores 1 point, a usable one 0.25, none 0, a bad clip or the wrong meaning −1. Versions compared with the old prompt, 0.611 points on 48 development words: one, rewritten with the four checks, −0.011; two, also shown what is said before and after the clip, −0.021; three, version two with one more change: a written verdict on every clip −0.030, 10 results instead of 20 −0.043, no translations of the meaning −0.039, no channel and caption type +0.007, not saying that "none" is usually right +0.026; four, the final prompt, version two with the last two changes, +0.034. Final test on 116 new words, points before and after: Spanish 0.681 to 0.755, English 0.632 to 0.670, Chinese 0.740 to 0.833, 16 other languages 0.449 to 0.493; over all words +0.055, interval +0.022 to +0.093. Good clips among those chosen in Spanish: 88% to 97%. The choice of the LLM matters more than the prompt.](assets/pictures/selection.png)

The [report](https://github.com/anton-dergunov/acervo-llm-dictionary/blob/main/experiments/clip-selection/README.md), the prompts and all replies are in Acervo's repository.

## Sentence segmentation

Many automatic captions have no punctuation, so they are one stream of words. Before anything can be ranked, it has to be cut into clips that begin and end where a thought does. This uses [SaT, "Segment any Text"](https://arxiv.org/abs/2406.16678) (Frohmann et al., EMNLP 2024), which gives each word the probability that a sentence ends there, together with the pauses between the words.

![Sentence segmentation of captions without punctuation. The clip for "estudiar" (to study): cut by rules it begins inside a sentence and runs into the next ones; cut by SaT and pauses it holds one thought, "and today we want to offer you a couple of simple techniques for your routine of studying Spanish". SaT, Segment any Text by Frohmann et al., EMNLP 2024, is a multilingual transformer that gives each word the probability that a sentence ends there. Captions do not mark pauses but give the start of each word: a gap longer than 85% of the gaps in the same video counts as a pause. Good clips in Spanish, 24 judged blind by the author: rules 17%, pauses only 21%, SaT 75%, SaT and pauses 88%, Gemini 3.1 Pro for reference 79%. In Chinese, 60 judged by Claude Sonnet: 23%, 38%, 73%, 80% and 88%. The 12-layer model was chosen over the 3-layer one: F1 of sentence ends 0.72 against 0.67, at 5.0 against 1.2 seconds per 512 tokens on the CPU of a home server.](assets/pictures/passages.png)

Reports: [the comparison of methods](experiments/passage-extraction/README.md), and [its cost and quality in 18 languages](experiments/better-cuts/README.md).

## Word search in 19 languages

An index must know what a word is. Some languages put no spaces between words, and in most a word has many forms. The search was tested on 19 languages that differ in script and grammar. It is not limited to them: the default lemmatizer covers 50 languages, and a language without one can still be searched by exact form.

![Word search in 19 languages: tokenization and lemmatization. Problem one: some languages have no spaces between words, so a search for the Chinese word for wall finds nothing in "on the wall there are photos". Every character is indexed, and a tokenizer marks word borders so that matches inside longer words rank last; the tokenizer jieba alone found 76%. Problem two: one word has many forms, so the index stores dictionary forms; Spanish "estar" then has 499 matches instead of 24. simplemma, a dictionary, is the default lemmatizer: 92% correct in Spanish and 66,000 words per second, against 99% and 1,400 for the neural Stanza, which is optional. Test with about 800 words per language, each searched in its own example sentence, found before and after: Chinese 1.9 to 100%, Japanese 2.3 to 99.3%, Thai 8.6 to 99.7%, Korean 12.4 to 99.1%, Arabic 4.8 to 82.5%, Hindi 78.5 to 94.6%; the other 13 stayed at 88 to 100%.](assets/pictures/languages.png)

Reports: [word search by language](experiments/word-search-by-language/README.md), and [three analysers on Universal Dependencies in ten languages](experiments/morphological-retrieval-multilingual/README.md).

## Translation and word alignment

A learner wants to see which word of the translation belongs to the word being said. Languages order their words differently, so this cannot be read off the positions. Here is one clip through every step.

![From timed captions to a word-aligned translation: one example, the German word "sprechen" (to speak). One, the captions are a stream of words, each with its start time. Two, SaT gives each word the probability that a sentence ends there: 0.97 before "Er" and after "kann", 0.00 for all words between, so the sentence is "Er ist so müde, dass er nur ganz langsam Deutsch sprechen kann". Three, each word is indexed with its dictionary form, and the search finds "sprechen", said at 806.5 seconds. Four, an LLM, Gemini 3.1 Flash-Lite, translates the whole sentence: "He is so tired that he can only speak German very slowly". Five, the words of both sentences are numbered, and a second LLM call returns which numbers belong together. Arrows show the links: the first six words keep their order, then they cross, since "kann", the last German word, is "can", the seventh English one, and "sprechen", the eleventh, is "speak", the ninth. The prompt forbids changing a word and allows crossing links; code checks that every word is linked or listed as having no counterpart. Test on 40 sentences from Spanish, German, Russian, Chinese and Japanese to English, against links set by hand: precision 0.95, recall 0.82.](assets/pictures/alignment.png)

- **Numbers instead of words.** The model never repeats the text. It gets both sentences as numbered words and returns only pairs of numbers, so it cannot change a word, and a word that is said twice stays two words. In an earlier version the model cut the sentences into pieces itself, and a repeated phrase or a whole clause lit up at once.
- **Many to many.** One word can belong to several, as the German "Fahrkartenautomat" to "ticket machine", and the links may cross.
- **A missing link is better than a wrong one.** If the reply breaks a rule, the translation is shown without links. That happened to 1 of the 40 test sentences.

The [report](experiments/target-language-word-alignment/README.md) has the test set, the alternatives and the errors.

## Speech

Highlighting each word as it is said needs its time, and a lesson that mixes two languages needs to know which one is spoken. Speech models can give both, at the price of processing the audio. These are experiments: the service runs without them.

![Speech experiments: word timing and language detection. One, forced alignment for human-written captions, which have one time for a whole line: the median error of a word's start falls from 2.03 s, or 0.33 s when the line is spread evenly, to 0.06 s with wav2vec 2.0 or MMS. It works and is kept in reserve, since the system uses automatic captions, which have word times. Two, Chinese: spreading a line's time evenly puts 82.5% of the words within 0.3 s of Whisper's time, and the best of three alignment models 84.5%, so none is used. Three, language detection in bilingual lessons with Silero VAD, VoxLingua107, Whisper and Viterbi smoothing: precision 96%, 123 of 128 parts, and recall 79% for parts of 3 s or longer. Not used yet, as precision is just below the target of 97%. In 118 of 118 automatic clips checked by ear the word was said at the moment it was marked.](assets/pictures/speech.png)

Reports: [forced alignment](experiments/forced-alignment/README.md), [Chinese word times](experiments/chinese-word-timing/README.md), [speech in the taught language](experiments/target-language-speech-spans/README.md).

## Experiments

The design was decided by tests, and those that failed are reported too.

![Experiments: questions, results and decisions. Nine of the tests behind the design. Ranking features: 13 signals tested, 7 kept, NDCG@10 0.595 to 0.684. An LLM as judge of search results: kappa 0.63, used for all ranking tests. The prompt that selects the best clip: 9 versions, good clips among those chosen 88% to 97% on 32 Spanish words. Splitting captions into sentences: 17% of clips cut well with rules, 88% with SaT and pauses. Finding words in languages without spaces: 1.9% to 100% in Chinese. Forced alignment for Chinese: not needed, 82.5% against 84.5%. Linking words to their translation with an LLM: F1 0.88. Which captions to use: automatic ones, except in Chinese. How often captions disagree with Whisper: no result, because some audio was a dubbed version, and reported as invalid.](assets/pictures/experiments.png)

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
