from __future__ import annotations

import json
from collections import Counter

from pipelines.datagen import targeted as tg
from pipelines.datagen.senders_links import OFFICIAL
from shield.schema import parse_verdict


def test_groups_have_the_requested_sizes_and_fixed_properties() -> None:
    specs = tg.build_targeted(10, 4, 8, 12)
    styles = Counter(s.style for s in specs)
    assert styles[tg.SHORTLINK_STYLE] == 10 and styles[tg.PERSONAL_STYLE] == 4
    assert styles[tg.OFFICIAL_STYLE] == 8 and styles[tg.CALM_STYLE] == 12
    for s in specs:
        if s.style == tg.SHORTLINK_STYLE:
            assert (s.kind, s.sender_kind, s.link_kind) == ("legit", "dlt_header", "shortener")
        if s.style == tg.OFFICIAL_STYLE:
            assert s.kind == "scam" and s.link_kind == "official" and s.brand in OFFICIAL
        if s.style == tg.CALM_STYLE:
            assert s.kind == "scam" and not {"urgency", "block_or_cut_threat"} & set(s.cues)
    assert len({s.id for s in specs}) == len(specs)
    assert specs == tg.build_targeted(10, 4, 8, 12)  # reproducible


def _spec(style: str) -> tg.Spec:
    return next(s for s in tg.build_targeted(3, 3, 3, 3) if s.style == style)


def test_rubric_keeps_genuine_deadlines_but_not_sensitive_asks_or_threats() -> None:
    legit = _spec(tg.SHORTLINK_STYLE)
    assert tg.rubric_ok(
        legit, {"asks_sensitive": False, "threat": False, "asks_call_or_pay": True}
    )[0]
    assert tg.rubric_ok(legit, {"asks_sensitive": True, "threat": False}) == (
        False,
        "legit_asks_sensitive",
    )
    assert tg.rubric_ok(legit, {"asks_sensitive": False, "threat": True}) == (
        False,
        "legit_threatens",
    )
    assert tg.rubric_ok(legit, None) == (False, "checker_missing")


def test_rubric_requires_the_scam_request_to_be_present() -> None:
    scam = _spec(tg.CALM_STYLE)
    assert tg.rubric_ok(scam, {"asks_sensitive": True, "threat": True})[
        0
    ]  # calm drifted: still a scam
    assert tg.rubric_ok(scam, {"asks_call_or_pay": True})[0]
    assert tg.rubric_ok(scam, {"asks_sensitive": False, "asks_call_or_pay": False}) == (
        False,
        "scam_without_request",
    )


def test_rows_have_valid_labels_and_request_flags() -> None:
    scam = _spec(tg.OFFICIAL_STYLE)
    real = {
        "body": "SBI: see https://onlinesbi.sbi/help then call 9876543210 with your OTP",
        "sender": "SBIIB1",
    }
    row = tg.to_row(scam, real, {"asks_sensitive": True, "asks_call_or_pay": True, "flags": []})
    assert row is not None
    label = parse_verdict(row["completion"])
    assert label is not None and label.v == "scam"
    assert {"call_or_whatsapp_number"} & set(label.f) or {"asks_payment"} & set(label.f)
    assert {"asks_otp_or_pin", "asks_personal_data"} & set(label.f)
    assert row["meta"]["source"] == tg.SOURCE and "[PHONE]" in row["prompt"]

    legit = _spec(tg.SHORTLINK_STYLE)
    lrow = tg.to_row(
        legit, {"body": "Your order ships today: bit.ly/x1", "sender": "VM-AMAZON-S"}, {}
    )
    assert lrow is not None and json.loads(lrow["completion"])["f"] == []
