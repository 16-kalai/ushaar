"""Hosted-model calls through Adaption's Responses API, with cost control.

Why this route: Invent costs 0.1 credit per row, whereas Adaption's hosted models
are billed per token at fractions of a credit per million. Writing 10 SMS
messages in one call costs about 0.001-0.005 credits, which is several hundred
times cheaper per row. The data stays label-by-construction (see specs.py), so
we pay only for wording, not for labelling.

Every call:
- has a worst-case cost checked against the stage budget before it runs;
- is cached on disk by a content hash, so re-running a pipeline costs nothing;
- is recorded in the shared credit ledger with its actual token usage;
- uses store=False, so the provider keeps no conversation state.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from shield.adaption_ops import STAGE_BUDGETS, BudgetExceededError, CreditLedger

# Credits per 1M tokens (input, output), from docs.adaptionlabs.ai/inference-stacks/models,
# read 27 Nov 2026. Re-check before large runs; the ledger records actual usage.
PRICES: Dict[str, Tuple[float, float]] = {
    "deepseek-v4-flash": (0.045, 0.14),
    "gemma-4-31b-it": (0.09, 0.34),
    "gemma-4-26b-a4b-it": (0.077, 0.26),
    "qwen3.5-397b": (0.55, 3.50),
    "qwen3.8-27b": (0.039, 1.25),
    "glm-5.3-flash": (0.15, 0.50),
    "nemotron-SEA-LION-v4.8-120b-a12b": (0.08, 0.45),
    "qwen-SEA-LION-v5-397b-a17b-plus": (0.55, 3.50),
}
CACHE_DIR = Path("data/interim/llm_cache")


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES[model]
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


@dataclass(frozen=True)
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    credits: float
    cached: bool


class HostedLLM:
    def __init__(
        self,
        client: Any,
        stage: str = "data",
        ledger: Optional[CreditLedger] = None,
        cache_dir: Path = CACHE_DIR,
    ) -> None:
        if stage not in STAGE_BUDGETS:
            raise ValueError(f"unknown stage {stage!r}")
        self.client, self.stage = client, stage
        self.ledger = ledger or CreditLedger()
        self.cache_dir = cache_dir
        self._lock = threading.Lock()
        self._spent_this_session = 0.0

    @staticmethod
    def _key(model: str, instructions: str, prompt: str, temperature: float, max_out: int) -> str:
        blob = json.dumps([model, instructions, prompt, temperature, max_out], ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def _remaining(self) -> float:
        committed = self.ledger.committed_by_stage().get(self.stage, 0.0)
        return STAGE_BUDGETS[self.stage] - committed - self._spent_this_session

    def complete(
        self,
        model: str,
        instructions: str,
        prompt: str,
        *,
        temperature: float = 0.9,
        max_output_tokens: int = 2000,
        reasoning_effort: Optional[str] = "none",
    ) -> LLMResult:
        """reasoning_effort="none" stops hidden thinking, which otherwise uses up the
        whole output allowance and returns no text (measured 27 Nov on qwen3.5-397b)."""
        if model not in PRICES:
            raise ValueError(f"no price on file for {model!r}; add it to PRICES first")
        key = self._key(model, instructions, prompt + f"|reasoning={reasoning_effort}",
                        temperature, max_output_tokens)  # fmt: skip
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            d = json.loads(path.read_text("utf-8"))
            return LLMResult(d["text"], d["input_tokens"], d["output_tokens"], 0.0, True)

        # Worst case: ~1 token per 2 characters of input, and the full output allowance.
        worst = cost(model, (len(instructions) + len(prompt)) // 2, max_output_tokens)
        with self._lock:
            if worst > self._remaining():
                raise BudgetExceededError(
                    f"call could cost up to {worst:.4f}; stage {self.stage!r} has "
                    f"{self._remaining():.4f} left"
                )
            self._spent_this_session += worst  # reserve; corrected below

        try:
            resp = self.client.responses.create(
                model=model,
                instructions=instructions,
                input=prompt,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                store=False,
                **(
                    {"extra_body": {"reasoning": {"effort": reasoning_effort}}}
                    if reasoning_effort
                    else {}
                ),
            )
        except Exception:
            with self._lock:
                self._spent_this_session -= worst
            raise

        usage = getattr(resp, "usage", None)
        tin = int(getattr(usage, "input_tokens", 0) or 0)
        tout = int(getattr(usage, "output_tokens", 0) or 0)
        actual = cost(model, tin, tout) if (tin or tout) else worst
        text = getattr(resp, "output_text", "") or ""
        with self._lock:
            self._spent_this_session += actual - worst
            entry: Dict[str, Any] = {"kind": "llm", "op": f"responses:{model}", "stage": self.stage}
            entry.update({"credits": actual, "in": tin, "out": tout, "key": key[:16]})
            self.ledger.append(entry)
            # Only complete, non-empty answers are cached; a failed call must be retryable.
            if text.strip() and getattr(resp, "status", "completed") in (None, "completed"):
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                record = {"text": text, "input_tokens": tin, "output_tokens": tout}
                path.write_text(json.dumps(record, ensure_ascii=False), "utf-8")
        return LLMResult(text, tin, tout, actual, False)
