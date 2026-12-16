from __future__ import annotations

import pytest

from shield.schema import Verdict, parse_verdict
from shield.taxonomy import load_taxonomy


def test_taxonomy_loads_and_partitions() -> None:
    tax = load_taxonomy()
    assert tax.scam_types and tax.legit_types
    assert not tax.scam_types & tax.legit_types
    assert "other_scam" in tax.scam_types and "bank_transaction" in tax.legit_types


def test_valid_round_trip() -> None:
    raw = '{"v":"scam","t":"fake_kyc","f":["urgency","lookalike_link"],"c":0.94}'
    v = parse_verdict(raw)
    assert v is not None
    assert v.to_compact_json() == raw


@pytest.mark.parametrize(
    "raw",
    [
        '{"v":"safe","t":"fake_kyc","f":[],"c":0.9}',  # type inconsistent with verdict
        '{"v":"scam","t":"bank_transaction","f":[],"c":0.9}',
        '{"v":"scam","t":"fake_kyc","f":["made_up_flag"],"c":0.9}',
        '{"v":"scam","t":"fake_kyc","f":["urgency","urgency"],"c":0.9}',
        '{"v":"safe","t":"otp_genuine","f":["urgency"],"c":0.9}',  # safe has no flags
        '{"v":"scam","t":"fake_kyc","f":[],"c":1.5}',
        '{"v":"genuine","t":"otp_genuine","f":[],"c":0.9}',  # we never say "genuine"
        '{"v":"scam","t":"fake_kyc","f":[],"c":0.9,"x":1}',  # no extra keys
        'Sure! {"v":"scam","t":"fake_kyc","f":[],"c":0.9}',  # chatter is a failure
        "",
        "{",
    ],
)
def test_invalid_outputs_are_rejected(raw: str) -> None:
    assert parse_verdict(raw) is None


def test_compact_json_rounds_confidence() -> None:
    v = Verdict(v="suspicious", t="parcel_delivery", f=["shortened_link"], c=0.66666)
    assert v.to_compact_json().endswith('"c":0.67}')


def test_app_decoding_keeps_a_valid_verdict_with_an_invented_type() -> None:
    from shield.schema import parse_for_app

    raw = '{"v":"scam","t":"fake_kyc_block","f":["urgency","made_up","urgency"],"c":0.97}'
    assert parse_verdict(raw) is None  # strict schema rejects it
    v = parse_for_app(raw)
    assert v is not None and v.v == "scam" and v.t == "other_scam" and v.f == ["urgency"]


def test_app_decoding_maps_legit_type_on_scam_and_clears_safe_flags() -> None:
    from shield.schema import parse_for_app

    v = parse_for_app('{"v":"scam","t":"telecom_service","f":[],"c":0.9}')
    assert v is not None and v.t == "other_scam"
    s = parse_for_app('{"v":"safe","t":"fake_kyc","f":["urgency"],"c":2}')
    assert s is not None and s.t == "other_safe" and s.f == [] and s.c == 0.5


def test_app_decoding_still_rejects_no_verdict_or_chatter() -> None:
    from shield.schema import parse_for_app

    assert parse_for_app('{"v":"maybe","t":"x"}') is None
    assert parse_for_app('Answer: {"v":"scam"}') is None
    assert parse_for_app("[1, 2]") is None
