from __future__ import annotations

import json
import random
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List

import pytest

from pipelines.datagen.generate import assemble, derive_flags, parse_json_array, realize
from pipelines.datagen.llm import HostedLLM, cost
from pipelines.datagen.senders_links import make_link, make_sender
from pipelines.datagen.specs import SCAM, Spec, build_specs, coverage
from shield.adaption_ops import BudgetExceededError, CreditLedger
from shield.link_features import analyze_url, classify_sender
from shield.schema import parse_verdict
from shield.taxonomy import load_taxonomy


def test_specs_are_balanced_deterministic_and_twinned() -> None:
    a = build_specs(3, 2, seed=1)
    assert a == build_specs(3, 2, seed=1)
    scams = [s for s in a if s.kind == "scam"]
    assert len(scams) == 3 * len(SCAM)
    twins = {s.twin_of for s in a if s.twin_of}
    assert twins == {s.id for s in scams}  # every scam has a legit twin
    assert len({s.id for s in a}) == len(a)  # ids unique
    tax = load_taxonomy()
    assert {s.category for s in a if s.kind == "legit"} == tax.legit_types
    assert sum(coverage(a).values()) == len(a)


def test_twins_share_language() -> None:
    specs = build_specs(5, 0, seed=3)
    by_id = {s.id: s for s in specs}
    for s in specs:
        if s.twin_of:
            assert s.lang == by_id[s.twin_of].lang


@pytest.mark.parametrize("kind", ["lookalike", "free_hosting", "apk"])
def test_generated_scam_links_are_mostly_detectable(kind: str) -> None:
    rng = random.Random(0)
    links = [make_link(kind, "HDFC Bank", rng) for _ in range(200)]
    hit = sum(1 for u in links if analyze_url(u).lookalike_of == "hdfcbank.com")
    # Most are caught, but not all: the model must also learn from text cues.
    assert 0.6 <= hit / len(links) <= 1.0


def test_official_links_and_headers_look_legit() -> None:
    rng = random.Random(0)
    f = analyze_url(make_link("official", "SBI", rng))
    assert f.official_brand == "SBI" and f.lookalike_of is None
    assert (
        classify_sender(make_sender("dlt_header", "SBI", "otp_genuine", rng)).kind == "dlt_header"
    )
    assert classify_sender(make_sender("in_mobile", "SBI", "fake_kyc", rng)).kind == "in_mobile"


def _spec(**kw: Any) -> Spec:
    base = dict(id="s1", kind="scam", verdict="scam", category="fake_kyc", lang="en",
                brand="SBI", sender_kind="in_mobile", link_kind="lookalike",
                cues=("urgency", "asks_personal_data"))  # fmt: skip
    base.update(kw)
    return Spec(**base)  # type: ignore[arg-type]


def test_realize_rejects_writer_invented_links_and_fills_placeholders() -> None:
    rng = random.Random(0)
    assert realize(_spec(), "Update KYC at www.fake.com now", rng) is None
    assert realize(_spec(), "Update KYC now", rng) is None  # missing {LINK}
    r = realize(_spec(), "Update KYC now {LINK} or call {PHONE}", rng)
    assert r is not None and "{" not in r["body"]


def test_flags_combine_spec_verifier_and_deterministic_facts() -> None:
    body = "Your SBI a/c blocked. Update PAN sbi-kyc.top/x"
    flags = derive_flags(
        _spec(), "in_mobile", body, ["urgency"]
    )  # verifier missed asks_personal_data
    assert flags == ["urgency", "lookalike_link", "odd_domain", "personal_number_sender"]
    assert derive_flags(_spec(kind="legit", verdict="safe", category="bank_marketing", cues=()),
                        "dlt_header", body, ["urgency"]) == []  # fmt: skip


def test_assemble_keeps_agreement_and_rejects_disagreement() -> None:
    rng = random.Random(0)
    r = realize(_spec(), "Dear customer SBI KYC expired today, update {LINK}", rng)
    assert r is not None
    row, why = assemble(
        _spec(), r, {"id": "s1", "kind": "scam", "type": "fake_kyc", "flags": ["urgency"]}
    )
    assert why == "kept" and row is not None
    assert parse_verdict(row["completion"]) is not None
    assert "<msg>" in row["prompt"] and "[PHONE]" not in row["prompt"]
    _, why2 = assemble(_spec(), r, {"id": "s1", "kind": "legit", "type": "bank_marketing"})
    assert why2.startswith("verifier_disagrees")
    _, why3 = assemble(_spec(), r, None)
    assert why3 == "verifier_missing"


def test_parse_json_array_tolerates_fences_and_junk() -> None:
    assert parse_json_array('```json\n[{"id": "a", "text": "x"}]\n```') == [
        {"id": "a", "text": "x"}
    ]
    assert parse_json_array("no json here") == []
    assert parse_json_array('[1, 2, {"no_id": 1}]') == []


class FakeResponses:
    def __init__(self) -> None:
        self.calls: List[dict[str, Any]] = []

    def create(self, **kw: Any) -> SimpleNamespace:
        self.calls.append(kw)
        return SimpleNamespace(
            output_text="[]", usage=SimpleNamespace(input_tokens=1000, output_tokens=500)
        )


def test_hosted_llm_caches_records_and_enforces_budget(tmp_path: Path) -> None:
    fake = FakeResponses()
    ledger = CreditLedger(tmp_path / "l.jsonl")
    llm = HostedLLM(SimpleNamespace(responses=fake), ledger=ledger, cache_dir=tmp_path / "c")
    r1 = llm.complete("deepseek-v4-flash", "sys", "hello")
    r2 = llm.complete("deepseek-v4-flash", "sys", "hello")
    assert len(fake.calls) == 1 and r2.cached and r2.credits == 0.0
    assert fake.calls[0]["store"] is False
    assert r1.credits == pytest.approx(cost("deepseek-v4-flash", 1000, 500))
    entries = [json.loads(x) for x in (tmp_path / "l.jsonl").read_text().splitlines()]
    assert entries[0]["kind"] == "llm"

    # A stage with almost no budget left refuses the call before sending it.
    ledger.append({"kind": "run", "stage": "data", "credits": 299.99999})
    with pytest.raises(BudgetExceededError):
        llm.complete("qwen3.5-397b", "sys", "new prompt", max_output_tokens=4000)
    assert len(fake.calls) == 1


from pipelines.datagen.langcheck import language_ok  # noqa: E402


@pytest.mark.parametrize(
    ("lang", "text", "ok"),
    [
        ("ta", "TRAI அறிவிப்பு: உங்கள் SIM எண் 2 மணிநேரத்தில் துண்டிக்கப்படும்.", True),
        ("ta", "Amma, naan than un magan. En phone lost aagiduchu.", False),
        ("hi", "ICICI Bank सूचना: आपका खाता ब्लॉक होने वाला है।", True),
        ("hi", "SBI Bank: Aapka OTP 123456 hai.", False),
        (
            "ta-Latn",
            "Anna, naan bus-la irukken. Innum 30 mins aagum, lunch ready panni vechiruka?",
            True,
        ),
        ("ta-Latn", "Hi, this is my new number. Boss here. Need urgent payment now.", False),
        ("hi-Latn", "Aapka refund pending hai. Turant verify karein warna cancel hoga.", True),
        ("hi-Latn", "Your refund is pending. Verify now or it will be cancelled.", False),
        ("mixed", "Dear customer, your KYC is pending, turant update karein.", True),
        ("en", "Your parcel is out for delivery today.", True),
        ("en", "आपका पार्सल आज आएगा", False),
    ],
)
def test_language_check(lang: str, text: str, ok: bool) -> None:
    assert language_ok(lang, text) is ok


def test_batches_are_single_language() -> None:
    from pipelines.datagen.generate import _chunks, batch_prompt

    specs = build_specs(3, 1, seed=5)
    for batch in _chunks(specs, 10):
        assert len({s.lang for s in batch}) == 1
        assert batch_prompt(batch).startswith("LANGUAGE FOR EVERY MESSAGE IN THIS BATCH")


def test_suspicious_with_many_flags_becomes_scam() -> None:
    rng = random.Random(0)
    spec = _spec(verdict="suspicious", cues=("urgency",))
    r = realize(spec, "SBI KYC pending, update {LINK}", rng)
    assert r is not None
    row, _ = assemble(
        spec, r, {"id": "s1", "kind": "scam", "type": "fake_kyc", "flags": ["urgency"]}
    )
    assert row is not None and json.loads(row["completion"])["v"] == "scam"


@pytest.mark.parametrize(
    "text",
    [
        "India Post: Unga parcel (AWB: XX9988) delivery agent kaidula iruku. Inrukku maalai 6 manikullae deliver aagidum.",
        "Jio: Unga Rs.299 plan active aagiduchu. 1.5GB/day data kidaikudum. Nandri.",
    ],
)
def test_real_tanglish_from_pilot_is_accepted(text: str) -> None:
    assert language_ok("ta-Latn", text)


def test_plain_english_with_one_indian_word_is_not_tanglish() -> None:
    assert not language_ok("ta-Latn", "Your parcel is out for delivery today, thank you amma.")


def test_apk_names_match_the_scam_type() -> None:
    rng = random.Random(0)
    for _ in range(30):
        url = make_link("apk", "finance company", rng, "loan_offer")
        assert url.endswith(".apk") and "Challan" not in url


def test_phone_topup_specs_and_realization() -> None:
    from pipelines.datagen.generate import batch_prompt
    from pipelines.datagen.specs import PHONE_TOPUP, build_phone_topup
    from shield.model_input import build_model_input

    specs = build_phone_topup(2)
    assert len(specs) == 2 * len(PHONE_TOPUP)
    assert all(s.kind == "legit" and s.phone for s in specs)
    toll = next(s for s in specs if s.phone == "tollfree")
    assert "phone_instruction" in batch_prompt([toll])
    rng = random.Random(0)
    body = "Lost your card? Call customer care {PHONE}." + (
        " {LINK}" if toll.link_kind != "none" else ""
    )
    r = realize(toll, body, rng)
    assert r is not None and "[TOLLFREE]" in build_model_input(r["body"])
    assert (
        realize(toll, "No number here." + (" {LINK}" if toll.link_kind != "none" else ""), rng)
        is None
    )


def test_old_spec_prompts_are_unchanged_by_phone_field() -> None:
    from pipelines.datagen.generate import batch_prompt

    s = build_specs(1, 0, seed=7)[0]
    assert "phone_instruction" not in batch_prompt([s])


def test_language_check_rejects_letters_from_foreign_scripts() -> None:
    from pipelines.datagen.langcheck import foreign_script, language_ok

    garbled = "வாடிக்கையாளரே, உங்கள் கணக்கு மறைமுகப்படுத்தப்பட்டுள்ளது. 인ிய? אם... ما"
    assert foreign_script(garbled) and not language_ok("ta", garbled)
    assert not foreign_script("आपका बिल ₹1,240 है। Pay at sbi.co.in 🙂")
    assert not foreign_script("உங்கள் கட்டணம் ₹1,240 நிலுவையில் உள்ளது.")
