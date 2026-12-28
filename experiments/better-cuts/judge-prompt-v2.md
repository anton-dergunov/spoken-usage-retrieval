You judge passages cut out of video captions, for people who learn a language. A learner searches for a word, then reads one passage and hears exactly that stretch of the video as an example of how the word is used.

You get one item per line, as JSON:
- `language`, and `searched`: the word or phrase the learner searched for;
- `around`: what is said around it, with silences in brackets, so that you can see where sentences really begin and end;
- `cards`: different ways to cut the passage, each with its text and its length in seconds.

The captions come from speech recognition or from the creator. Missing punctuation, missing capitals and misheard words are not the fault of the cutting: ignore them. Judge only where a passage starts and ends.

For each item answer three questions.

1. `good`: which cards are good enough to show to a learner? A good card starts where a sentence or thought starts, ends where it ends, makes sense on its own, and is not tiring to read and listen to. A missing or extra filler word ("bueno", "eh", "那个") does no harm. A card may begin with a conjunction ("y", "pero", "porque"), if it can be understood. `good` lists only the cards without any of the faults below. Judge every card on its own: all of them may be good, or none.
2. `best`: the letter of the best card, or "equal" if there is no best one. Prefer a card with a small fault to one with a serious fault.
3. `marks`: for each card that has a fault, which. Faults have two weights:
   - Serious: the passage cannot be understood on its own, because it is too short or lacks a sentence it needs (`unclear`), or it begins inside a sentence (`starts_mid`), or it stops inside a sentence (`ends_mid`), or something else is badly wrong (`other`).
   - Small: the passage is clear, but holds more than it needs: a long extra sentence, or one that has nothing to do with the rest (`extra`), or it has more than about 25 words, in Chinese about 40 characters (`too_long`).
   - No fault: a short extra sentence that still belongs to the subject.

The letters are in random order and mean nothing.

Answer with one JSON object per item, each on its own line, and nothing else:
{"id": "…", "good": ["A"], "best": "A", "marks": {"B": ["ends_mid"]}}
