#!/usr/bin/env python3
"""How long SaT takes for one block of text on this computer, and how much memory it needs.

Needs only `wtpsplit-lite`, so it can be copied alone to a server. Run it once per setting: the peak
memory belongs to the whole process.

    python measure_speed.py text.txt --model sat-12l-sm --batch 4 --blocks 24 --threads 2

A block is 512 tokens, and the time of a block does not depend on the length of a video. How many
blocks the captions have is counted by `run_cuts.py blocks`.
"""

from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path

BLOCK, INNER = 512, 510


def peak_mb() -> float:
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return used / (1024**2 if sys.platform == "darwin" else 1024)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    parser.add_argument("text", type=Path)
    parser.add_argument("--model", default="sat-12l-sm")
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--blocks", type=int, default=24)
    parser.add_argument("--stride", type=int, default=256)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()

    import onnxruntime
    from wtpsplit_lite import SaT

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = args.threads
    options.inter_op_num_threads = 1
    started = time.monotonic()
    model = SaT(
        args.model, ort_providers=["CPUExecutionProvider"], ort_kwargs={"sess_options": options}
    )
    load = time.monotonic() - started
    loaded = peak_mb()

    text = args.text.read_text(encoding="utf-8")
    offsets = model.tokenizer([text], add_special_tokens=False)["offset_mapping"][0]
    size = INNER + (args.blocks - 1) * args.stride
    if len(offsets) < size:
        raise SystemExit(f"the text has {len(offsets)} tokens, {size} are needed")
    part = text[: offsets[size - 1][1]]
    model.predict_proba(text[: offsets[60][1]], stride=args.stride, block_size=BLOCK)
    started, cpu = time.monotonic(), time.process_time()
    model.predict_proba(part, stride=args.stride, block_size=BLOCK, batch_size=args.batch)
    seconds = time.monotonic() - started
    row = {
        "model": args.model,
        "threads": args.threads,
        "batch": args.batch,
        "blocks": args.blocks,
        "seconds_per_block": round(seconds / args.blocks, 3),
        "cpu_seconds_per_block": round((time.process_time() - cpu) / args.blocks, 3),
        "load_seconds": round(load, 1),
        "memory_after_load_mb": round(loaded),
        "peak_memory_mb": round(peak_mb()),
        "onnxruntime": onnxruntime.__version__,
    }
    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
