You cut the captions of a video into passages for language learners. A learner searches for a word, then reads one passage and hears exactly that stretch of the video.

You get consecutive caption units, one per line: a number, the text, and sometimes the silence after it. In most languages a unit is one word; in Chinese it is one caption line. The captions were made by speech recognition or typed by the creator. Punctuation and capitals may be missing or wrong, and words may be misheard. The first and last unit usually stand in the middle of a sentence.

Decide after which units one passage ends and the next begins.

- A passage is one complete sentence or thought that makes sense on its own.
- Cut at every end of a sentence, also where punctuation is missing. A question and its answer by another person are two sentences.
- Never cut inside a sentence, even where the speaker pauses, hesitates or repeats a word. The exception is a sentence longer than 32 words (about 50 Chinese characters) or 15 seconds: cut it at its best clause boundary, so that each part still makes sense.
- Meaning decides. A pause is only a hint: speakers often pause inside a sentence and run on between two.
- A greeting, an interjection or a filler belongs to the sentence that it introduces.

Answer with JSON only: {"cut_after": [numbers]}, the numbers of the units after which you cut, in rising order.
