"""Tiny paid probes (max 200 output tokens each) to learn how hosted models behave.

Each probe is recorded in the credit ledger. Prints only structure and token counts.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from pipelines.datagen.llm import cost
from shield.adaption_ops import CreditLedger, get_client

PROMPT = 'Return only this JSON array: [{"id": "a", "text": "hello"}]'
PROBES: List[Tuple[str, str, Dict[str, Any]]] = [
    ("qwen3.5-397b", "plain", {}),
    ("qwen3.5-397b", "/no_think", {}),
    ("qwen3.5-397b", "reasoning=none", {"extra_body": {"reasoning": {"effort": "none"}}}),
    ("qwen3.5-397b", "enable_thinking=false",
     {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}}),
    ("deepseek-v4-flash", "plain", {}),
    ("gemma-4-31b-it", "plain", {}),
]  # fmt: skip

if __name__ == "__main__":
    client, ledger = get_client(), CreditLedger()
    for model, label, extra in PROBES:
        prompt = PROMPT + (" /no_think" if label == "/no_think" else "")
        try:
            r = client.responses.create(model=model, input=prompt, max_output_tokens=200,
                                        store=False, temperature=0.2, **extra)  # fmt: skip
        except Exception as e:
            print(f"{model:20s} {label:22s} ERROR {type(e).__name__}: {str(e)[:160]}")
            continue
        u = r.usage
        tin, tout = int(u.input_tokens or 0), int(u.output_tokens or 0)
        details = getattr(u, "output_tokens_details", None)
        reasoning = getattr(details, "reasoning_tokens", None) if details else None
        kinds = [getattr(o, "type", "?") for o in (r.output or [])]
        c = cost(model, tin, tout)
        ledger.append({"kind": "llm", "op": f"probe:{model}:{label}", "stage": "data",
                       "credits": c, "in": tin, "out": tout})  # fmt: skip
        print(f"{model:20s} {label:22s} status={r.status} out={tout} reasoning={reasoning} "
              f"items={kinds} text={r.output_text[:60]!r}")  # fmt: skip
