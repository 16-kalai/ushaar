from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest

from pipelines import review as rv


def _rows() -> List[Dict[str, Any]]:
    base = {"lang": "ta", "slice": "shortlink_genuine", "checker_reason": "short link"}
    return [
        {**base, "id": "a" * 16, "prompt": "<msg>Order shipped bit.ly/x</msg>", "verdict": "safe",
         "category": "delivery_update", "review": "needs_review",
         "completion": '{"v":"safe","t":"delivery_update","f":[],"c":0.95}'},
        {**base, "id": "b" * 16, "prompt": "<msg>Pay fee | now</msg>", "verdict": "safe",
         "category": "delivery_update", "review": "needs_review",
         "completion": '{"v":"safe","t":"delivery_update","f":[],"c":0.95}'},
        {**base, "id": "c" * 16, "prompt": "<msg>Odd one</msg>", "verdict": "scam",
         "category": "fake_kyc", "review": "needs_review",
         "completion": '{"v":"scam","t":"fake_kyc","f":["urgency"],"c":0.9}'},
        {**base, "id": "d" * 16, "prompt": "<msg>Fine</msg>", "verdict": "safe",
         "category": "delivery_update", "review": "auto_ok",
         "completion": '{"v":"safe","t":"delivery_update","f":[],"c":0.95}'},
    ]  # fmt: skip


def test_todo_lists_only_rows_needing_review() -> None:
    sheet = rv.todo_sheet(_rows())
    assert "Label review: 3 messages" in sheet
    assert "d" * 16 not in sheet
    assert "Pay fee / now" in sheet  # pipes in messages cannot break the table


def test_round_trip_confirm_fix_drop_and_blank() -> None:
    rows = _rows()
    sheet = rv.todo_sheet(rows)
    lines = sheet.splitlines()
    filled = []
    for line in lines:
        if line.startswith(f"| `{'a' * 16}`"):
            line = line.rstrip()[:-3] + "| OK |"
        elif line.startswith(f"| `{'b' * 16}`"):
            line = line.rstrip()[:-3] + "| scam |"
        filled.append(line)
    answers = rv.parse_answers("\n".join(filled))
    assert answers == {"a" * 16: "ok", "b" * 16: "scam"}
    rows, stats = rv.apply(rows, {**answers, "c" * 16: "drop"}, today="2026-12-01")
    assert stats == {"confirmed": 1, "corrected": 1, "dropped": 1, "still_needs_review": 0}
    fixed = rows[1]
    assert fixed["review"] == "human_fixed" and fixed["verdict"] == "scam"
    assert json.loads(fixed["completion"])["t"] == "other_scam"
    assert "previous_completion" in fixed and fixed["reviewed_on"] == "2026-12-01"
    assert rows[2]["review"] == "human_drop"


def test_scam_to_safe_clears_flags() -> None:
    rows = _rows()
    rows, _ = rv.apply(rows, {"c" * 16: "safe"})
    target = json.loads(rows[2]["completion"])
    assert target == {"v": "safe", "t": "other_safe", "f": [], "c": 0.95}


def test_bad_answers_and_unknown_ids_are_rejected() -> None:
    with pytest.raises(ValueError):
        rv.apply(_rows(), {"a" * 16: "maybe"})
    with pytest.raises(ValueError):
        rv.apply(_rows(), {"e" * 16: "ok"})


def test_dropped_rows_are_not_scored(tmp_path: Any) -> None:
    from pipelines.evaluate import load_examples

    rows, _ = rv.apply(_rows(), {"c" * 16: "drop"})
    for r in rows:
        r["group"] = r["id"]
    path = tmp_path / "x.jsonl"
    rv.save(path, rows)
    assert {e.id for e in load_examples(path)} == {"a" * 16, "b" * 16, "d" * 16}
