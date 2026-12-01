from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, List

import pytest

from shield.adaption_ops import (
    BudgetExceededError,
    CreditLedger,
    MissingApiKeyError,
    PricedOp,
    Quote,
    get_client,
    idempotency_key,
)


class FakeInvent:
    """Stands in for client.datasets.invent; records every call."""

    def __init__(self, credits: float, available: float = 1250.0) -> None:
        self.credits, self.available = credits, available
        self.calls: List[dict[str, Any]] = []

    def __call__(self, **kw: Any) -> SimpleNamespace:
        self.calls.append(kw)
        if kw.get("estimate"):
            return SimpleNamespace(estimated_credits=self.credits, available_credits=self.available)
        return SimpleNamespace(id="ds_123", estimated_credits=self.credits)


def test_idempotency_key_is_stable_and_order_independent() -> None:
    assert idempotency_key("invent", {"rows": 10, "a": 1}) == idempotency_key(
        "invent", {"a": 1, "rows": 10}
    )
    assert idempotency_key("invent", {"rows": 10}) != idempotency_key("invent", {"rows": 11})


def test_dry_run_never_spends(tmp_path: Path) -> None:
    fake = FakeInvent(credits=12.0)
    q = PricedOp(CreditLedger(tmp_path / "l.jsonl")).run(
        "invent", "data", fake, confirm=False, rows=100
    )
    assert isinstance(q, Quote) and q.credits == 12.0
    assert all(c.get("estimate") for c in fake.calls)


def test_confirmed_run_uses_idempotency_key_and_is_recorded(tmp_path: Path) -> None:
    ledger = CreditLedger(tmp_path / "l.jsonl")
    fake = FakeInvent(credits=40.0)
    resp = PricedOp(ledger).run("invent", "data", fake, confirm=True, rows=100)
    assert resp.id == "ds_123"
    assert fake.calls[-1]["idempotency_key"] == idempotency_key("invent", {"rows": 100})
    assert ledger.committed_by_stage()["data"] == 40.0


def test_stage_budget_is_enforced(tmp_path: Path) -> None:
    ledger = CreditLedger(tmp_path / "l.jsonl")
    op = PricedOp(ledger)
    op.run("invent", "data", FakeInvent(credits=250.0), confirm=True, rows=1)
    fake = FakeInvent(credits=60.0)  # 250 + 60 > 300
    with pytest.raises(BudgetExceededError):
        op.run("invent", "data", fake, confirm=True, rows=2)
    assert all(c.get("estimate") for c in fake.calls)


def test_account_balance_is_enforced(tmp_path: Path) -> None:
    with pytest.raises(BudgetExceededError):
        PricedOp(CreditLedger(tmp_path / "l.jsonl")).run(
            "invent", "training", FakeInvent(credits=100.0, available=50.0), confirm=True, rows=1
        )


def test_missing_key_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError):
        get_client()
