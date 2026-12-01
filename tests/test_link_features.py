from __future__ import annotations

import json
from pathlib import Path

import pytest

from shield.link_features import analyze_url, classify_sender, extract_urls

GOLDEN = Path(__file__).parent / "golden" / "link_features.jsonl"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Update PAN now: sbi-kyc.top/u", ["sbi-kyc.top/u"]),
        ("visit https://example.com/a?b=c.", ["https://example.com/a?b=c"]),
        ("go to www.amazon.in/deals!", ["www.amazon.in/deals"]),
        ("hxxps://evil.xyz/login", ["hxxps://evil.xyz/login"]),
        # sentence joins, amounts, abbreviations and emails are not links
        ("Your account.Click here", []),
        ("Thanks.Regards", []),
        ("Rs.500 cashback on 1.5GB e.g. today", []),
        ("mail abc@gmail.com", []),
        ("Download RTO.apk now", []),
        # duplicates are reported once
        ("bit.ly/x and bit.ly/x", ["bit.ly/x"]),
    ],
)
def test_extract_urls(text: str, expected: list[str]) -> None:
    assert extract_urls(text) == expected


@pytest.mark.parametrize(
    ("url", "lookalike"),
    [
        ("sbi-kyc.top/u", "sbi.co.in"),
        ("onlinesbi-reward.in", "sbi.co.in"),
        ("hdfcbamk.com", "hdfcbank.com"),  # typo
        ("1cicibank.com", "icicibank.com"),  # digit homoglyph
        ("paytrn.in", "paytm.com"),  # rn -> m
        ("https://xn--hdfcbnk-4nf.com/x", "hdfcbank.com"),  # punycode
        ("indiapost-in.vercel.app/track", "indiapost.gov.in"),
        ("echallan-parivahan.live", "parivahan.gov.in"),
        ("example.com", None),
        ("google.com", None),
    ],
)
def test_lookalike(url: str, lookalike: str | None) -> None:
    assert analyze_url(url).lookalike_of == lookalike


@pytest.mark.parametrize(
    ("url", "brand", "registry"),
    [
        ("https://www.hdfcbank.com/personal", "HDFC Bank", None),
        ("onlinesbi.sbi", "SBI", "sbi"),
        ("https://www.incometax.gov.in/iec", "Income Tax", "gov.in"),
        ("https://anybank.bank.in/x", None, "bank.in"),
        ("https://amzn.in/d/abc", "Amazon", None),
    ],
)
def test_official_domains_are_never_lookalikes(
    url: str, brand: str | None, registry: str | None
) -> None:
    f = analyze_url(url)
    assert f.official_brand == brand
    assert f.trusted_registry == registry
    assert f.lookalike_of is None


def test_risk_signals() -> None:
    assert analyze_url("http://bit.ly/3abc").is_shortener
    assert analyze_url("http://192.168.0.1/a.apk").is_ip
    assert analyze_url("http://192.168.0.1/a.apk").is_apk
    assert analyze_url("https://x.top/rto.apk?v=2").is_apk
    assert analyze_url("abc.xyz").odd_tld
    assert analyze_url("my-site.netlify.app").is_free_hosting
    assert not analyze_url("https://www.amazon.in").odd_domain


def test_prompt_is_compact_and_stable() -> None:
    assert (
        analyze_url("sbi-kyc.top/u").to_prompt()
        == "domain=sbi-kyc.top; lookalike=sbi.co.in; odd_domain"
    )
    assert (
        analyze_url("indiapost-in.vercel.app/t").to_prompt()
        == "domain=indiapost-in.vercel.app; lookalike=indiapost.gov.in; odd_domain"
    )


@pytest.mark.parametrize(
    ("sender", "kind", "category"),
    [
        ("VM-HDFCBK-S", "dlt_header", "S"),
        ("jd-sbiinb-t", "dlt_header", "T"),
        ("AD-TNEBIL", "dlt_header", None),
        ("+91 98765 43210", "in_mobile", None),
        ("9876543210", "in_mobile", None),
        ("+639171234567", "intl_number", None),
        ("+91 98XXXXXX10", "in_mobile", None),  # privacy-masked training data
        ("98******10", "in_mobile", None),
        ("56161", "short_code", None),
        ("HDFCBK", "header", None),
        ("noreply@bank.com", "email", None),
    ],
)
def test_classify_sender(sender: str, kind: str, category: str | None) -> None:
    info = classify_sender(sender)
    assert info.kind == kind
    assert info.dlt_category == category


def test_golden_vectors() -> None:
    """Cross-language contract: the Kotlin port must reproduce these exactly."""
    for line in GOLDEN.read_text("utf-8").splitlines():
        case = json.loads(line)
        assert analyze_url(case["url"]).to_prompt() == case["prompt"], case["url"]


def test_sender_prompt_never_contains_digits_or_emails() -> None:
    for raw in ["+91 9876543210", "+91 98XXXXXX10", "+639171234567", "56161", "a@b.com"]:
        prompt = classify_sender(raw).to_prompt()
        assert not any(ch.isdigit() for ch in prompt), prompt
        assert "@" not in prompt
    assert (
        classify_sender("+91 9876543210").to_prompt() == classify_sender("98XXXXXX10").to_prompt()
    )
