"""Score the phone build: query a running llama-server with the shipped GGUF.

    ~/kalai-personal/tools/llama.cpp/build/bin/llama-server \\
        -m release/gguf/runC-qwen3.5-2b-Q4_K_M.gguf --port 8091 -np 4 -c 8192
    .venv-infer/bin/python -m pipelines.infer_gguf --server http://127.0.0.1:8091 \\
        --data data/benchmark/challenge_v2.jsonl --out data/eval/raw/challenge2_runC-q4.jsonl

Decoding matches the Android app: chat template with thinking off, greedy, at most
64 new tokens, constrained by the grammar from shield.grammar (unless --no-grammar).
Results go through the same resumable writer as pipelines.infer_local.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pipelines.evaluate import hosted_instructions
from pipelines.infer_local import run
from shield.grammar import verdict_grammar


def make_generator(
    server: str,
    grammar: Optional[str],
    max_tokens: int = 64,
    workers: int = 4,
    timeout: float = 120.0,
    system: Optional[str] = None,
) -> Callable[[List[str]], List[str]]:
    if not server.startswith(("http://127.0.0.1", "http://localhost")):
        raise ValueError("only a local llama-server is supported (messages may be personal data)")
    url = server.rstrip("/") + "/v1/chat/completions"

    def one(prompt: str) -> str:
        body: Dict[str, Any] = {
            "messages": ([{"role": "system", "content": system}] if system else [])
            + [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if grammar:
            body["grammar"] = grammar
        req = urllib.request.Request(  # noqa: S310 - local server only
            url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - local server only
            data = json.loads(resp.read())
        return str(data["choices"][0]["message"].get("content") or "")

    def generate(prompts: List[str]) -> List[str]:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(one, prompts))

    return generate


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.infer_gguf")
    p.add_argument("--server", default="http://127.0.0.1:8091")
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-grammar", action="store_true")
    p.add_argument("--zero-shot", action="store_true", help="system prompt = full label guide")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--limit", type=int)
    args = p.parse_args(argv)
    rows = [json.loads(x) for x in args.data.read_text("utf-8").splitlines() if x.strip()]
    rows = [r for r in rows if r.get("review") != "human_drop"][: args.limit]
    gen = make_generator(
        args.server,
        None if args.no_grammar else verdict_grammar(),
        workers=args.workers,
        system=hosted_instructions() if args.zero_shot else None,
    )
    done = run(rows, gen, args.out, batch_size=args.workers * 4)
    print(f"wrote {len(done)} outputs to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
