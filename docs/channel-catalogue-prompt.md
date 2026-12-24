# Channel-catalogue prompt (manual, chat-assistant route)

The prompt below produced the first draft of [`config/channels/zh.json`](../config/channels/zh.json)
in September 2026. It was pasted into a chat assistant with web search, with `es.json` attached, and
the resulting file was then edited by hand. It is kept as a record and as a starting point for a
language a coding session cannot cover well. The default route is now
the one the starter catalogues used in December 2026: one coding agent per language, following
[`experiments/channel-catalogues/BRIEF.md`](../experiments/channel-catalogues/BRIEF.md) and checking
each channel with `scripts/check_channels.py`; see [`channel-catalogues.md`](channel-catalogues.md).

To reuse it for another language, replace the Chinese-specific parts: the language name and code,
the "Regional coverage" list and its `varieties` labels, and the list of platforms that host content
outside YouTube. Note that the loader rejects a section with no channels, so remove empty sections
from whatever comes back.

---

I am building a research-oriented information retrieval system for language learning. It indexes subtitles from YouTube channels so that, given a Chinese word or phrase, I can retrieve and rank authentic examples of that expression being used in native speech, together with the video and timestamp.

I already have a Spanish channel configuration file attached (`es.json`). I now want you to research and create the equivalent corpus configuration for **Chinese (Mandarin)**.

## Goal

Find a strong, diverse set of established YouTube channels containing substantial amounts of **native Mandarin Chinese speech** that would make a useful corpus for retrieving authentic examples of words and phrases.

This is not simply a list of channels for learning Chinese. I want a corpus representing different kinds of real native speech. And different level: very beginner to mid-advanced.

Please search the web and YouTube and verify the channels rather than relying only on your existing knowledge.

## What kinds of channels to include

Aim for diversity across categories such as:

- street interviews and conversations with ordinary people;
- podcasts and long-form conversations;
- interviews;
- travel and real-world interaction;
- vlogs and everyday life;
- documentaries;
- journalism and institutional media;
- science and educational content;
- culture and entertainment;
- scripted dialogue/comedy where linguistically useful;
- Chinese-language-learning channels **only when they contain substantial useful native speech**.

Prefer channels with:

- native Mandarin speakers;
- natural/authentic speech;
- substantial archives;
- reasonably stable/established channels;
- good audio;
- videos likely to have Chinese subtitles/captions;
- material that remains useful independently of current news;
- enough linguistic variety to contain colloquial words and phrases.

Include both more formal and highly conversational sources.

I am particularly interested in **natural contemporary vocabulary, colloquial expressions, discourse markers, grammatical constructions and phrases**, so unscripted conversation is especially valuable.

## Regional coverage

Mandarin is not homogeneous, so identify the relevant variety where possible.

In particular consider useful sources from:

- Mainland China;
- Taiwan;
- Singapore;
- Malaysia;
- other Mandarin-speaking communities where appropriate.

Do not artificially force equal representation. Corpus usefulness and quality are more important.

Use meaningful labels in the `varieties` field, such as:

- `Mainland China`
- `Taiwan`
- `Singapore`
- `Malaysia`
- `Mandarin`
- or more specific regional descriptions when genuinely useful.

If a channel regularly contains speakers from several regions, represent that appropriately.

## Important practical constraint

YouTube accessibility matters.

A channel may be excellent linguistically but useless for this project if most of its useful content exists only on Bilibili, Youku, iQIYI, Tencent Video, etc.

The primary list should therefore contain channels with a meaningful accessible **YouTube archive**.

## Subtitle suitability

Because my pipeline indexes subtitles, pay particular attention to subtitle availability.

For each candidate, investigate whether videos commonly appear to have:

- Chinese subtitles;
- burned-in subtitles only;
- or inconsistent/no subtitles.

Do not claim subtitle availability unless you can reasonably verify it.

The JSON schema currently does not have a subtitle field, so **do not change the schema just to represent this**. Instead, discuss important subtitle observations in your analysis before producing the final JSON.

## Selection quality

Do not produce a huge low-quality directory.

I would rather have approximately **20–40 genuinely useful channels** than 100 marginal ones.

A useful mental test is:

> If I index several hundred or several thousand videos from these sources, will searching for an ordinary Mandarin word or expression give me several natural, contextually useful examples?

Avoid channels dominated by:

- music;
- trailers;
- extremely short clips without meaningful speech;
- dubbed/non-native Mandarin;
- mostly English speech;
- highly repetitive content;
- content with unusable subtitle availability.

## Research first

Before producing the JSON:

1. Research candidate channels.
2. Verify that they currently exist and that the URL is correct.
3. Examine what type of speech/content they contain.
4. Check their likely usefulness for subtitle indexing.
5. Remove weak or redundant candidates.
6. Organize the remaining channels into sensible corpus sections.

For each major category, explain briefly why those sources are valuable for this retrieval project.

Also identify approximately **5–10 channels that you would enable first** for an initial experiment of perhaps 300–1,000 videos.

## Output in chat

First give me a readable analysis of the recommended corpus.

Organize it by category and explain the strongest recommendations.

For the best channels, discuss:

- Mandarin variety;
- speech style;
- how natural/spontaneous the speech is;
- likely subtitle quality/availability;
- why it is particularly valuable for lexical/phrase retrieval.

Then give me a short section called **"Initial corpus recommendation"** containing the channels you would index first.

## JSON file

Then create a **downloadable `zh.json` file**.

I have attached my existing `es.json`.

**Inspect the attached file and reproduce its structure exactly.**

Do not invent a new schema.

Preserve:

- `schema_version`
- `language`
- `description`
- `sections`
- section `id`
- section `name`
- section `description`
- `channels`
- channel `id`
- channel `name`
- channel `url`
- channel `enabled`
- channel `varieties`
- channel `regions` (ISO 3166 country codes of the main speakers, such as `["CN"]`; `[]` when mixed)
- channel `speech_style`
- channel `description`

For Chinese:

- set `"language": "zh"`;
- write an appropriate Chinese-corpus description;
- create sensible Chinese-specific sections;
- use lowercase kebab-case stable IDs;
- use canonical YouTube channel URLs, preferably `/videos` URLs where appropriate;
- set `"enabled": true` only for the small initial corpus you most strongly recommend;
- set the remaining useful channels to `"enabled": false`;
- keep descriptions concise but informative and specifically explain the channel's value as a native-speech retrieval corpus.

The output must be valid JSON.

Do not add comments to the JSON.

Do not add fields that aren't present in `es.json`.

Finally, provide the generated `zh.json` as a downloadable file.

## Context about the project

This is not primarily a language-learning content recommendation exercise. I am an ML/IR engineer and this corpus will support experiments in:

- lexical retrieval;
- phrase retrieval;
- morphological and semantic matching;
- sentence/utterance segmentation;
- speech-text alignment;
- example-quality ranking;
- diversity-aware reranking;
- dialect-aware retrieval;
- and eventually learned ranking of the most pedagogically useful examples.

Optimize the channel selection for **corpus and retrieval quality**, not simply popularity.
