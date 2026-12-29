"""One clip through every step, for the picture `assets/pictures/alignment.png`.

Reads the raw captions of one German video, finds the sentence ends as if the captions had no
punctuation, indexes the sentence, and translates and aligns it with the product's own prompts and
validation. Writes worked-example.json. Makes two provider calls.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import statistics
from pathlib import Path
from typing import Any

from speech_retrieval.analysis import get_analyzer
from speech_retrieval.models import TimedUnit
from speech_retrieval.prompt_registry import ALIGNMENT_PROMPT, TRANSLATION_PROMPT
from speech_retrieval.sentence_cuts import fused_scores, model_text, pause_strength, tuning_for
from speech_retrieval.sentence_model import IDENTITY, _Model
from speech_retrieval.translations import (
    GeminiTranslationProvider,
    ProviderAlignmentRequest,
    ProviderTranslationRequest,
    alignment_tokens,
    validate_alignment_output,
    validate_translation_output,
)

ROOT = Path(__file__).parents[2]
TRACK = "trk_57f4908a38e56e1377c4"
SENTENCE = "Er ist so müde, dass er nur ganz langsam Deutsch sprechen kann."
SHOWN = (797.0, 812.0)
SAT = ROOT / "data/experiments/better-cuts/model"


def words() -> list[tuple[float, str]]:
    path = next((ROOT / "data/raw/corpora/de").glob(f"*/{TRACK}/subtitles.raw.json3"))
    events = json.loads(path.read_text(encoding="utf-8"))["events"]
    return sorted(
        ((event["tStartMs"] + part.get("tOffsetMs", 0)) / 1000, part["utf8"].strip())
        for event in events
        for part in event.get("segs", [])
        if part["utf8"].strip()
    )


def sentence_ends(raw: list[tuple[float, str]]) -> dict[str, Any]:
    starts = [start for start, _ in raw] + [raw[-1][0] + 1]
    units = [
        TimedUnit(text=re.sub(r"[.,!?]", "", text) or text, start=start, end=starts[i + 1])
        for i, (start, text) in enumerate(raw)
    ]
    text, ends = model_text(units, lower=True)
    tuning = tuning_for("de")
    model = _Model(SAT, 4)
    found = model(text, tuning.step)
    model.close()
    probabilities = [float(found[end]) for end in ends]
    scores = fused_scores(
        probabilities, pause_strength(units, "automatic"), tuning.offset, tuning.sat, tuning.pause
    )
    steps = [b - a for a, b in zip(starts, starts[1:], strict=False)]
    return {
        "model": IDENTITY,
        "words_in_video": len(raw),
        "usual_step_seconds": round(statistics.median(steps), 2),
        "words": [
            {
                "word": raw[i][1],
                "start": round(raw[i][0], 2),
                "step_to_next": round(steps[i], 2),
                "sentence_end_probability": round(probabilities[i], 4),
                "score": round(scores[i], 2),
            }
            for i in range(len(raw))
            if SHOWN[0] < raw[i][0] < SHOWN[1]
        ],
    }


async def translate_and_align() -> dict[str, Any]:
    source = get_analyzer("de").analyze(SENTENCE)
    model = os.environ["SPEECH_RETRIEVAL_TRANSLATION_MODEL"]
    provider = GeminiTranslationProvider(os.environ["GEMINI_API_KEY"], model)
    try:
        translated = await provider.translate(ProviderTranslationRequest(SENTENCE, "de", "en"))
        target_text = validate_translation_output(translated).target_text
        target = get_analyzer("en").analyze(target_text)
        request = ProviderAlignmentRequest(
            source_text=SENTENCE,
            target_text=target_text,
            source_language="de",
            target_language="en",
            source_tokens=alignment_tokens(SENTENCE, "S", analyzed=list(source.tokens)),
            target_tokens=alignment_tokens(target_text, "T", analyzed=list(target.tokens)),
        )
        aligned = await provider.align(request)
        validate_alignment_output(aligned, request)  # raises when a rule is broken
    finally:
        await provider.aclose()
    return {
        "model": model,
        "prompts": {p.version: p.sha256 for p in (TRANSLATION_PROMPT, ALIGNMENT_PROMPT)},
        "source": SENTENCE,
        "dictionary_forms": [
            {"word": SENTENCE[token.start : token.end], "lemma": token.lemma}
            for token in source.tokens
        ],
        "translation": target_text,
        "source_tokens": {token.id: token.text for token in request.source_tokens},
        "target_tokens": {token.id: token.text for token in request.target_tokens},
        "alignment_reply": aligned.payload,
    }


def main() -> None:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
    result = {
        "track_id": TRACK,
        "segmentation_without_punctuation": sentence_ends(words()),
        "translation_and_alignment": asyncio.run(translate_and_align()),
    }
    path = Path(__file__).with_name("worked-example.json")
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
