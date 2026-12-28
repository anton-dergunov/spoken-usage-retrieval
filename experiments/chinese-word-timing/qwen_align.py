#!/usr/bin/env python3
"""Time the frozen items with Qwen3-ForcedAligner, in an environment of its own.

In the first round it needed a version of transformers that was not released, so it imports nothing
of this project. With transformers 5.16.1 it also runs in the project's own environment. Otherwise:

    uv venv data/experiments/chinese-word-timing/qwen-env --python 3.12
    uv pip install --python data/experiments/chinese-word-timing/qwen-env/bin/python \
        torch accelerate soundfile librosa "git+https://github.com/huggingface/transformers"
    nice -n 15 data/experiments/chinese-word-timing/qwen-env/bin/python \
        experiments/chinese-word-timing/qwen_align.py

For the second round (config-v2.json) add `--folder data/experiments/chinese-word-timing/v2`.
"""

from __future__ import annotations

import argparse
import json
import resource
import time
import wave
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).parent
FIRST_ROUND = HERE.parents[1] / "data/experiments/chinese-word-timing"
MEMORY_LIMIT_GB = 5


def main() -> None:
    import numpy as np
    import torch
    from transformers import AutoModelForTokenClassification, AutoProcessor

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    parser.add_argument("--folder", type=Path, default=FIRST_ROUND, help="where items.json is")
    args = parser.parse_args()
    name = json.loads((HERE / "config-v1.json").read_text(encoding="utf-8"))["qwen_model"]
    items = json.loads((args.folder / "items.json").read_text(encoding="utf-8"))["items"]
    journal = args.folder / "aligned-qwen.jsonl"
    done = set()
    if journal.exists():
        lines = journal.read_text(encoding="utf-8").splitlines()
        done = {json.loads(line)["key"] for line in lines}
    pending = [item for item in items if item["id"] not in done][: args.limit]

    def memory() -> float:
        used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if args.device == "mps":
            used += torch.mps.driver_allocated_memory()
        return used / 1024**3

    processor = AutoProcessor.from_pretrained(name)
    model = AutoModelForTokenClassification.from_pretrained(name, dtype=torch.bfloat16)
    model = model.eval().to(args.device)
    print(f"loaded, {memory():.1f} GB", flush=True)
    for number, item in enumerate(pending, 1):
        started = time.monotonic()
        with wave.open(str(args.folder / item["wav"]), "rb") as recording:
            frames = recording.readframes(recording.getnframes())
        samples = np.frombuffer(frames, dtype="<i2").astype("float32") / 32768
        inputs, word_lists = processor.prepare_forced_aligner_inputs(
            audio=samples, transcript=item["text"], language="Chinese"
        )
        inputs = inputs.to(model.device, model.dtype)
        with torch.inference_mode():
            logits = model(**inputs).logits
        units = processor.decode_forced_alignment(
            logits=logits,
            input_ids=inputs["input_ids"],
            word_lists=word_lists,
            timestamp_token_id=model.config.timestamp_token_id,
        )[0]
        row = {
            "key": item["id"],
            "status": "complete",
            "seconds": round(time.monotonic() - started, 3),
            "units": [
                [
                    unit["text"],
                    round(float(unit["start_time"]), 3),
                    round(float(unit["end_time"]), 3),
                ]
                for unit in units
            ],
        }
        with journal.open("a", encoding="utf-8") as output:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
        if args.device == "mps":
            torch.mps.empty_cache()
        if number % 25 == 0 or number in (1, 5, len(pending)):
            print(f"{number}/{len(pending)}, {memory():.1f} GB", flush=True)
        if memory() > MEMORY_LIMIT_GB:
            raise SystemExit("stopped because of its memory; run again to continue")
    path = args.folder / "runs.json"
    runs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    runs["qwen"] = {
        "model_id": name,
        "revision": getattr(model.config, "_commit_hash", None),
        "device": args.device,
        "versions": {package: version(package) for package in ("torch", "transformers")},
        "peak_gb": round(memory(), 2),
    }
    path.write_text(json.dumps(runs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
