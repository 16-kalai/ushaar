from __future__ import annotations

import json
from typing import Any, Dict, Optional

from pipelines.build_splits import build, dedup, split_of


def _row(spec_id: str, msg: str, twin_of: Optional[str] = None, v: str = "safe") -> Dict[str, Any]:
    t = "otp_genuine" if v == "safe" else "fake_kyc"
    return {
        "prompt": f"<msg>{msg}</msg>",
        "completion": json.dumps({"v": v, "t": t, "f": [], "c": 0.9}),
        "meta": {"spec_id": spec_id, "twin_of": twin_of, "lang": "en", "category": t},
    }


def test_dedup_removes_near_copies_but_keeps_different_messages() -> None:
    texts = [
        "Your SBI account will be blocked today, update KYC at sbi-kyc.top/a now",
        "Your SBI account will be blocked today, update KYC at sbi-kyc.top/b now",  # near copy
        "Rs 2000 debited from a/c XX1234 on 26-11. Not you? Call the bank.",
        "Hey, are we meeting for lunch tomorrow at the usual place?",
    ]
    assert dedup(texts) == [0, 2, 3]


def test_twins_always_share_a_split() -> None:
    import random

    rng = random.Random(1)
    vocab = [
        "alpha",
        "bravo",
        "charlie",
        "delta",
        "echo",
        "foxtrot",
        "golf",
        "hotel",
        "india",
        "juliet",
        "kilo",
        "lima",
        "mike",
    ]

    def words() -> str:  # digits are normalised away by dedup, so vary the words
        return " ".join(rng.choice(vocab) for _ in range(12))

    rows = []
    for i in range(300):
        rows.append(_row(f"s{i}", f"scam {words()}", v="scam"))
        rows.append(_row(f"l{i}", f"legit {words()}", twin_of=f"s{i}"))
    splits, stats = build(rows)
    for name, other in (("train", "dev"), ("dev", "train")):
        groups = {r["group"] for r in splits[name]}
        assert not groups & {r["group"] for r in splits[other]}
    assert 0 < stats["dev"] < stats["train"]


def test_split_is_stable() -> None:
    assert all(split_of(f"g{i}") == split_of(f"g{i}") for i in range(100))
    share = sum(split_of(f"g{i}") == "dev" for i in range(5000)) / 5000
    assert 0.07 < share < 0.13


def test_sender_dropout_is_stable_and_partial() -> None:
    from pipelines.build_splits import without_sender

    p = "<sender>personal mobile number</sender>\n<msg>hi</msg>"
    outs = [without_sender(p, f"g{i}") for i in range(2000)]
    dropped = sum(o == "<msg>hi</msg>" for o in outs) / len(outs)
    assert 0.2 < dropped < 0.3
    assert outs == [without_sender(p, f"g{i}") for i in range(2000)]
    assert without_sender("<msg>no sender</msg>", "g1") == "<msg>no sender</msg>"


def test_dropping_the_sender_also_drops_sender_flags() -> None:
    from pipelines.build_splits import drop_sender_flags

    c = '{"v":"scam","t":"fake_kyc","f":["urgency","personal_number_sender"],"c":0.97}'
    assert drop_sender_flags(c) == '{"v":"scam","t":"fake_kyc","f":["urgency"],"c":0.97}'
    untouched = '{"v":"safe","t":"otp_genuine","f":[],"c":0.95}'
    assert drop_sender_flags(untouched) is untouched


def test_build_strips_sender_flags_only_where_sender_was_dropped() -> None:
    rows = []
    for i in range(400):
        r = _row(f"s{i}", f"msg {i} " + "abcdefghij"[i % 10] * (i % 7 + 3), v="scam")
        r["prompt"] = "<sender>personal mobile number</sender>\n" + r["prompt"]
        r["completion"] = json.dumps(
            {"v": "scam", "t": "fake_kyc", "f": ["personal_number_sender"], "c": 0.9},
            separators=(",", ":"),
        )
        rows.append(r)
    splits, _ = build(rows)
    for r in splits["train"] + splits["dev"]:
        has_sender = r["prompt"].startswith("<sender>")
        assert ("personal_number_sender" in r["completion"]) == has_sender
        assert len(r["id"]) == 16
