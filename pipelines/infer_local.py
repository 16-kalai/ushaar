"""Run a fine-tuned adapter locally and write raw outputs for `pipelines.evaluate`.

Needs the inference environment (Python 3.10+, torch, transformers>=5, peft):

    .venv-infer/bin/python -m pipelines.infer_local \\
        --adapter release/runs/A/adapter --data data/processed/dev.jsonl \\
        --out data/eval/dev/runA/raw_outputs.jsonl
    .venv/bin/python -m pipelines.evaluate run --predictor file \\
        --outputs data/eval/dev/runA/raw_outputs.jsonl --name runA

Design notes:
- The prompt is formatted with the adapter's own chat template, with thinking turned
  off, exactly as AutoScientist trained it (user turn = model input, assistant turn =
  the JSON verdict). A different template would test something we never trained.
- Greedy decoding: the phone app must give the same answer every time.
- Outputs are appended per batch and existing ids are skipped, so an interrupted run
  resumes where it stopped instead of starting over.
- Raw text is written as generated (minus surrounding whitespace). It is never
  repaired; the evaluator decides whether it is a valid verdict.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

DEFAULT_BASE = "Qwen/Qwen3.5-2B"
STOP_STRINGS = ("<|im_end|>", "<|endoftext|>")


def clean_output(text: str) -> str:
    """Cut at the first end-of-turn marker and trim whitespace. No other repair."""
    for stop in STOP_STRINGS:
        text = text.split(stop, 1)[0]
    return text.strip()


def load_done(out: Path) -> Dict[str, str]:
    if not out.exists():
        return {}
    done: Dict[str, str] = {}
    for line in out.read_text("utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            done[str(row["id"])] = str(row["output"])
    return done


def batched(items: Sequence[Any], size: int) -> Iterable[List[Any]]:
    for i in range(0, len(items), size):
        yield list(items[i : i + size])


def run(
    rows: Sequence[Dict[str, Any]],
    generate: Callable[[List[str]], List[str]],
    out: Path,
    batch_size: int = 8,
    log: Callable[[str], None] = lambda s: print(s, file=sys.stderr),
) -> Dict[str, str]:
    """Generate for every row not already in `out`, appending results as they finish."""
    done = load_done(out)
    todo = [r for r in rows if str(r["id"]) not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    started, n = time.time(), 0
    with out.open("a", encoding="utf-8") as f:
        for batch in batched(todo, batch_size):
            outputs = generate([str(r["prompt"]) for r in batch])
            for r, o in zip(batch, outputs):
                done[str(r["id"])] = clean_output(o)
                f.write(json.dumps({"id": r["id"], "output": done[str(r["id"])]},
                                   ensure_ascii=False) + "\n")  # fmt: skip
            f.flush()
            n += len(batch)
            rate = n / max(time.time() - started, 1e-6)
            log(f"{len(done)}/{len(rows)} done, {rate:.2f} msg/s")
    return done


def make_generator(
    adapter: Path, base: str, device: str, max_new_tokens: int
) -> Callable[[List[str]], List[str]]:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoTokenizer

    if device == "auto":
        device = (
            "cuda"
            if torch.cuda.is_available()
            else "mps"
            if torch.backends.mps.is_available()
            else "cpu"
        )
    dtype = torch.bfloat16 if device in ("cuda", "mps") else torch.float32
    tok = AutoTokenizer.from_pretrained(str(adapter))  # the template the adapter was trained with
    tok.padding_side = "left"  # decoder-only batching
    model = AutoModelForImageTextToText.from_pretrained(base, dtype=dtype)
    model = PeftModel.from_pretrained(model, str(adapter))
    model = model.merge_and_unload()  # faster, and the same weights the phone build will use
    model.to(device).eval()

    def generate(prompts: List[str]) -> List[str]:
        texts = [
            tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False,
                                    add_generation_prompt=True, enable_thinking=False)
            for p in prompts
        ]  # fmt: skip
        enc = tok(texts, return_tensors="pt", padding=True).to(device)
        with torch.inference_mode():
            gen = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                 pad_token_id=tok.pad_token_id)  # fmt: skip
        new = gen[:, enc["input_ids"].shape[1] :]
        return [str(t) for t in tok.batch_decode(new, skip_special_tokens=False)]

    return generate


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.infer_local")
    p.add_argument("--adapter", type=Path, required=True)
    p.add_argument("--base", default=DEFAULT_BASE)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--max-new-tokens", type=int, default=64)
    p.add_argument("--device", default="auto")
    p.add_argument("--limit", type=int)
    args = p.parse_args(argv)

    rows = [json.loads(x) for x in args.data.read_text("utf-8").splitlines() if x.strip()]
    rows = [r for r in rows if r.get("review") != "human_drop"]
    if args.limit:
        rows = rows[: args.limit]
    gen = make_generator(args.adapter, args.base, args.device, args.max_new_tokens)
    done = run(rows, gen, args.out, args.batch_size)
    print(f"wrote {len(done)} outputs to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
