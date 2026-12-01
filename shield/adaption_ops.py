"""Credit-safe wrapper around the Adaption SDK.

We have 1,250 credits and no top-ups, so every paid dataset operation goes
through `PricedOp`:

1. It is priced first with `estimate=True`, which charges nothing.
2. The quote is checked against the stage budget in `STAGE_BUDGETS`.
3. It runs only when the caller passes `confirm=True`, with an idempotency key
   derived from the request. A retried or re-run script therefore returns the
   original dataset instead of paying twice.
4. Every quote and every run is appended to a local ledger (ledger/credits.jsonl).

The API key is read by the SDK from ADAPTION_API_KEY. This module never reads,
logs or prints it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

STAGE_BUDGETS: Mapping[str, float] = {
    "data": 300.0,
    "evals": 50.0,
    "baseline_judge": 50.0,
    "training": 700.0,
    "buffer": 150.0,
}
LEDGER_PATH = Path(os.environ.get("SHIELD_LEDGER", "ledger/credits.jsonl"))


class BudgetExceededError(RuntimeError):
    pass


class MissingApiKeyError(RuntimeError):
    pass


def get_client() -> Any:
    """Return an Adaption client. Fails fast, without echoing anything secret."""
    if not os.environ.get("ADAPTION_API_KEY"):
        raise MissingApiKeyError(
            "ADAPTION_API_KEY is not set in this shell. Set it yourself, e.g. "
            "`export ADAPTION_API_KEY=...` in your terminal, then re-run."
        )
    from adaption import Adaption  # imported lazily so tests need no network or key

    return Adaption()


def idempotency_key(op: str, params: Mapping[str, Any]) -> str:
    """Stable key for (operation, parameters): same request -> same key."""
    canonical = json.dumps({"op": op, "params": params}, sort_keys=True, default=str)
    return "shield-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:40]


class CreditLedger:
    def __init__(self, path: Path = LEDGER_PATH) -> None:
        self.path = path

    def append(self, entry: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), **entry}, default=str) + "\n")

    def committed_by_stage(self) -> Dict[str, float]:
        """Credits committed (quoted at run time) per stage, for runs actually launched."""
        totals: Dict[str, float] = {s: 0.0 for s in STAGE_BUDGETS}
        if not self.path.exists():
            return totals
        for line in self.path.read_text("utf-8").splitlines():
            e = json.loads(line)
            if e.get("kind") in ("run", "llm"):  # quotes are not spending
                totals[e["stage"]] = totals.get(e["stage"], 0.0) + float(e["credits"])
        return totals


@dataclass(frozen=True)
class Quote:
    op: str
    stage: str
    credits: float
    available: Optional[float]
    stage_remaining: float
    key: str


class PricedOp:
    """Estimate -> budget check -> (optional) idempotent run -> ledger."""

    def __init__(self, ledger: Optional[CreditLedger] = None) -> None:
        self.ledger = ledger or CreditLedger()

    def quote(self, op: str, stage: str, call: Callable[..., Any], **params: Any) -> Quote:
        if stage not in STAGE_BUDGETS:
            raise ValueError(f"unknown stage {stage!r}; expected one of {sorted(STAGE_BUDGETS)}")
        resp = call(**params, estimate=True)
        credits = float(getattr(resp, "estimated_credits", 0.0) or 0.0)
        available = getattr(resp, "available_credits", None)
        remaining = STAGE_BUDGETS[stage] - self.ledger.committed_by_stage().get(stage, 0.0)
        q = Quote(op, stage, credits, available, remaining, idempotency_key(op, params))
        self.ledger.append({"kind": "quote", "op": op, "stage": stage, "credits": credits,
                            "available": available, "key": q.key})  # fmt: skip
        return q

    def run(
        self, op: str, stage: str, call: Callable[..., Any], *, confirm: bool, **params: Any
    ) -> Any:
        q = self.quote(op, stage, call, **params)
        if q.credits > q.stage_remaining:
            raise BudgetExceededError(
                f"{op} costs ~{q.credits:.1f} credits but stage {stage!r} has "
                f"{q.stage_remaining:.1f} left. Lower the size or move budget explicitly."
            )
        if q.available is not None and q.credits > float(q.available):
            raise BudgetExceededError(f"{op} costs ~{q.credits:.1f}, only {q.available} available")
        if not confirm:
            return q
        resp = call(**params, idempotency_key=q.key)
        self.ledger.append({"kind": "run", "op": op, "stage": stage, "credits": q.credits,
                            "key": q.key, "id": getattr(resp, "id", None)})  # fmt: skip
        return resp


# --- CLI: read-only helpers for day 1 --------------------------------------------


def _cmd_models(_: argparse.Namespace) -> None:
    print(get_client().autoscientist.list_models().model_dump_json(indent=2))


def _cmd_domains(_: argparse.Namespace) -> None:
    print(get_client().datasets.invent_domains().model_dump_json(indent=2))


def _cmd_budget(_: argparse.Namespace) -> None:
    used = CreditLedger().committed_by_stage()
    for stage, cap in STAGE_BUDGETS.items():
        print(f"{stage:15s} {used.get(stage, 0.0):8.1f} / {cap:6.0f}")


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m shield.adaption_ops")
    sub = p.add_subparsers(required=True)
    sub.add_parser("models", help="list AutoScientist base models").set_defaults(fn=_cmd_models)
    sub.add_parser("domains", help="list Invent domain codes").set_defaults(fn=_cmd_domains)
    sub.add_parser("budget", help="credits committed per stage").set_defaults(fn=_cmd_budget)
    args = p.parse_args(argv)
    try:
        args.fn(args)
    except MissingApiKeyError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
