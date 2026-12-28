#!/usr/bin/env python3
"""Does the product cut captions as it was tested, and what changes against the version before?

    uv run --no-sync python experiments/better-cuts/compare_product.py            # every 12th track, 1 minute
    uv run --no-sync python experiments/better-cuts/compare_product.py --every 1  # all, 5 minutes
    uv run --no-sync python experiments/better-cuts/compare_product.py --read es 20

The code as it was tested, and the product before it, come from the Git commit `TESTED`, so nothing
here can compare the new code with itself. One thing was changed on purpose after the tests: a
sound label no longer leads speech that comes a silence later. The model does not run. Where an experiment left its
scores for a video they are used, elsewhere made-up ones: for the same scores both sides must cut
in the same places, whatever the scores are.
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import random
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from multiprocessing import get_context
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
TESTED = "67adcc5"
PILOT_SCORES = ROOT / "data/experiments/passage-extraction/sat"
STEP_SCORES = ROOT / "data/experiments/better-cuts/step2/steps/scores.json"
BEFORE = ROOT / f"data/experiments/better-cuts/before-{TESTED}-step5.json.gz"
WORKERS = 6

Passages = list[dict[str, Any]]


def _use(source: str) -> None:
    for folder in ("experiments/passage-extraction", "experiments/better-cuts", "src"):
        sys.path.insert(0, f"{source}/{folder}")


@cache
def _stored() -> dict[str, list[float]]:
    found: dict[str, list[float]] = {}
    for path in sorted(PILOT_SCORES.glob("*-plain.json")):
        found |= json.loads(path.read_text(encoding="utf-8"))
    if STEP_SCORES.exists():
        for video, steps in json.loads(STEP_SCORES.read_text(encoding="utf-8")).items():
            found[video] = steps["384"]
    return found


def scores_for(video: str, count: int) -> list[float]:
    known = _stored().get(video)
    if known is not None and len(known) == count:
        return known
    rng = random.Random(video)
    return [round(rng.random() ** 6, 6) for _ in range(count)]


def silences_after_labels(segment: Any) -> dict[int, float]:
    """Labels with a silence after them, by place. After place 0 the clip starts with nothing."""
    from speech_retrieval.text import spoken_word_count

    parts = segment.segments
    silences = {
        i: round(following.start - part.end, 3)
        for i, (part, following) in enumerate(zip(parts, parts[1:], strict=False))
        if not spoken_word_count(part.text)
    }
    return {i: seconds for i, seconds in silences.items() if seconds >= 0.9}


def plain(segments: Sequence[Any]) -> Passages:
    return [
        {
            "id": item.id,
            "text": item.text,
            "start": item.start,
            "reason": item.boundary_reason,
            "words": item.token_count,
            "label_before_silence": bool(silences := silences_after_labels(item)),
            # The times are rounded, so exactly 0.9 s says nothing.
            "silent_start": silences.get(0, 0) > 0.901,
        }
        for item in segments
    ]


def cut_before(task: tuple[str, str]) -> dict[str, Any]:
    """Runs on the tested commit: its product, and the way that steps 2 and 5 settled."""
    import passages as P  # type: ignore[import-not-found]
    import run_tests as T  # type: ignore[import-not-found]

    from speech_retrieval import captions as C

    language, metadata_path = task
    metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8"))
    path = Path(metadata_path).with_name("subtitles.raw.json3")
    payload = json.loads(path.read_text(encoding="utf-8"))
    kind = metadata["caption_kind"]
    units = C.manual_units(payload) if kind == "manual" else C.automatic_units(payload)
    punctuated = P.is_punctuated(units, language, kind)
    needed = language == "zh" or not punctuated
    settled = {"join_below": 8, "joined_words": 25, "join_torn": False}
    if needed:
        step = 256 if language in ("ar", "th") else 384
        split = T.fused_split(
            units, scores_for(metadata["video_id"], len(units)), language, kind, step
        )
    else:
        split = P.pause_split(None)

    def cut(**options: Any) -> Passages:
        return plain(
            C.segment_payload(
                payload,
                video_id=metadata["video_id"],
                video_key=metadata["video_key"],
                source_language=language,
                track_id=metadata["track_id"],
                caption_kind=kind,
                video_duration=metadata.get("duration"),
                **options,
            )
        )

    return {
        "needs_model": needed,
        "before": cut(),
        # Step 5: no joining where the model cuts captions without punctuation.
        "tested": cut(split=split, **({} if needed and language != "zh" else settled)),
        "tested without the model": cut(**({} if needed else {"split": split}), **settled),
    }


def cut_now(task: tuple[str, str]) -> dict[str, Any]:
    from speech_retrieval.captions import segments_from_files
    from speech_retrieval.sentence_cuts import Cutter

    metadata_path = Path(task[1])
    captions = metadata_path.with_name("subtitles.raw.json3")
    video = json.loads(metadata_path.read_text(encoding="utf-8"))["video_id"]
    cutter = Cutter(lambda text, ends, step: scores_for(video, len(ends)))
    return {
        "product": plain(segments_from_files(metadata_path, captions, cutter)),
        "cut_by": cutter.cut_by,
        "product without the model": plain(segments_from_files(metadata_path, captions, Cutter())),
        "default": plain(segments_from_files(metadata_path, captions)),
    }


def run(source: Path, work: Any, tasks: list[tuple[str, str]]) -> list[dict[str, Any]]:
    with ProcessPoolExecutor(
        WORKERS, mp_context=get_context("spawn"), initializer=_use, initargs=(str(source),)
    ) as pool:
        return list(pool.map(work, tasks, chunksize=4))


def before(tasks: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """What the tested commit makes of the tracks. It never changes, so it is cut only once."""
    known = json.loads(gzip.decompress(BEFORE.read_bytes())) if BEFORE.exists() else {}
    missing = [task for task in tasks if task[1] not in known]
    if missing:
        folders = ("src", "experiments/passage-extraction", "experiments/better-cuts")
        archive = subprocess.run(
            ["git", "archive", TESTED, *folders], cwd=ROOT, capture_output=True, check=True
        ).stdout
        with tempfile.TemporaryDirectory() as folder:
            with tarfile.open(fileobj=io.BytesIO(archive)) as files:
                files.extractall(folder, filter="data")
            for task, result in zip(missing, run(Path(folder), cut_before, missing), strict=True):
                known[task[1]] = result
        BEFORE.write_bytes(gzip.compress(json.dumps(known).encode("utf-8"), 3))
    return [known[path] for _, path in tasks]


def words_of(passages: Passages) -> str:
    """Only the letters: signs and labels may go at the start of a passage, and spaces differ."""
    text = " ".join(p["text"] for p in passages)
    return "".join(re.findall(r"\w+", re.sub(r"\[[^\]]*\]", " ", text)))


def not_as_tested(tested: Passages, product: Passages) -> tuple[int, int]:
    """How many tested stretches lost a label before a silence, and how many differ otherwise."""
    if tested == product:
        return 0, 0
    found = [one for kind, one, _ in changes(tested, product) if kind != "same"]
    labels = sum(any(p["label_before_silence"] for p in one) for one in found)
    return labels, len(found) - labels


def changes(before: Passages, after: Passages) -> list[tuple[str, Passages, Passages]]:
    """The stretches between two cuts that both have, and why each of them differs."""
    common = {p["start"] for p in before} & {p["start"] for p in after}

    def stretches(passages: Passages) -> dict[float, Passages]:
        found: dict[float, Passages] = {}
        start = -1.0  # Before the first common cut, a label may start the track differently.
        for passage in passages:
            start = passage["start"] if passage["start"] in common else start
            found.setdefault(start, []).append(passage)
        return found

    old, new = stretches(before), stretches(after)
    result = []
    for start in sorted(old.keys() | new.keys()):
        one, other = old.get(start, []), new.get(start, [])
        if [p["text"] for p in one] == [p["text"] for p in other]:
            kind = "same"
        elif any(p["reason"] == "pause" for p in one[:-1]):
            kind = "a pause cut here"
        elif len(other) == 1 and any(p["words"] < 8 for p in one):
            kind = "a short sentence was joined"
        else:
            kind = "other"
        result.append((kind, one, other))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("--every", type=int, default=12, help="of all tracks, take only every Nth")
    parser.add_argument("--read", nargs=2, metavar=("LANGUAGE", "COUNT"))
    args = parser.parse_args()
    _use(str(ROOT))
    import run_passages as pilot
    import run_tests as T

    languages = sorted({p.name for root in T.CAPTIONS if root.exists() for p in root.iterdir()})
    tasks = [
        (language, track.metadata)
        for language in languages
        for track in pilot.tracks(language, None, T.CAPTIONS)
    ][:: args.every]
    old = before(tasks)
    now = run(ROOT, cut_now, tasks)

    table: dict[str, Counter[str]] = defaultdict(Counter)
    kinds: dict[str, Counter[str]] = defaultdict(Counter)
    examples: list[tuple[str, Passages, Passages]] = []
    different: Counter[str] = Counter()
    gone: Counter[str] = Counter()
    for (language, path), one, other in zip(tasks, old, now, strict=True):
        way = "model" if one["needs_model"] else "punctuation"
        different["another way was chosen"] += other["cut_by"] != way
        without = other["product without the model"]
        for name, passages in (("tested", other["product"]), ("tested without the model", without)):
            labels, others = not_as_tested(one[name], passages)
            gone[name] += labels
            different[f"other than {name}"] += others
            different["a clip starts with a label and a silence"] += sum(
                p["silent_start"] for p in passages
            )
        different["the default is not the way without the model"] += other["default"] != without
        if words_of(one["before"]) != words_of(other["product"]):
            different["words lost or moved"] += 1
            print("words differ:", language, path, file=sys.stderr)
        row = table[language]
        row["tracks"] += 1
        row[way] += 1
        kept = {p["id"] for p in one["before"]}
        for name, passages in (("before", one["before"]), ("after", other["product"])):
            row[name] += len(passages)
            row[f"{name}, under 6 words"] += sum(p["words"] < 6 for p in passages)
        row["same ID"] += sum(p["id"] in kept for p in other["product"])
        for kind, was, becomes in changes(one["before"], other["product"]):
            kinds[way][kind] += 1
            wanted = args.read and args.read[0] == language
            if kind == "other" and way == "punctuation" or (wanted and kind != "same"):
                examples.append(
                    (f"{language} {way}: {kind} ({Path(path).parts[-3]})", was, becomes)
                )
    result = {
        "tested_commit": TESTED,
        "tracks": len(tasks),
        "must_be_zero": dict(different),
        "a_label_before_a_silence_went": dict(gone),
        "stretches": {way: dict(found) for way, found in kinds.items()},
        "languages": {language: dict(row) for language, row in table.items()},
    }
    if args.every == 1:
        pilot.save(ROOT / "data/experiments/better-cuts/product.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if args.read:
        random.Random(38).shuffle(examples)
        for title, was, becomes in examples[: int(args.read[1])]:
            print(f"\n{title}")
            for mark, passages in (("-", was), ("+", becomes)):
                for passage in passages:
                    print(f"  {mark} [{passage['reason']}] {passage['text']}")


if __name__ == "__main__":
    main()
