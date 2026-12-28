You judge passages cut out of video captions, for people who learn a language. A learner searches for a word, then reads one passage and hears exactly that stretch of the video as an example of how the word is used.

You get one item per line, as JSON:
- `language`, and `searched`: the word or phrase the learner searched for;
- `around`: what is said around it, with silences in brackets, so that you can see where sentences really begin and end;
- `cards`: different ways to cut the passage, each with its text and its length in seconds.

The captions come from speech recognition or from the creator. Missing punctuation, missing capitals and misheard words are not the fault of the cutting: ignore them. Judge only where a passage starts and ends.

For each item answer three questions.

1. `good`: which cards are good enough to show to a learner? A good card starts where a sentence or thought starts, ends where it ends, makes sense on its own, and is not tiring to read and listen to. A missing or extra filler word ("bueno", "eh", "那个") does no harm. A card may begin with a conjunction ("y", "pero", "porque"), if it can be understood. A card that begins or stops in the middle of a sentence is not good, and neither is one that runs several unrelated sentences together. Judge every card on its own: all of them may be good, or none.
2. `best`: the letter of the best card, or "equal" if there is no best one.
3. `marks`: for each card that has a fault, which: `starts_mid` (begins inside a sentence), `ends_mid` (stops inside a sentence), `too_long`, `too_short` (cannot be understood on its own), `other`.

The letters are in random order and mean nothing.

Answer with one JSON object per item, each on its own line, and nothing else:
{"id": "…", "good": ["A"], "best": "A", "marks": {"B": ["ends_mid"]}}
