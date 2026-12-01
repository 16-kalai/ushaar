from __future__ import annotations

from collections import Counter

from pipelines.datagen import challenge as ch
from pipelines.datagen.senders_links import OFFICIAL
from shield.evaluation import Example, report, score_outputs
from shield.schema import parse_verdict


def test_specs_cover_every_slice_and_language_evenly() -> None:
    specs = ch.build_specs(3)
    cells = Counter((s.slice, s.lang) for s in specs)
    assert len(cells) == len(ch.SLICES) * 6
    assert set(cells.values()) == {3}
    assert len({s.id for s in specs}) == len(specs)


def test_specs_are_reproducible() -> None:
    assert ch.build_specs(2) == ch.build_specs(2)


def test_brands_fit_the_category() -> None:
    bank_cats = {
        "fake_kyc",
        "reward_points",
        "upi_collect_refund",
        "bank_transaction",
        "otp_genuine",
    }
    for s in ch.build_specs(6):
        if s.category in bank_cats and s.slice != "no_link_scam":
            assert s.brand in OFFICIAL, s
        if s.link_kind == "official":
            assert s.brand in OFFICIAL, s
        if s.category == "parcel_delivery":
            assert s.brand in ("India Post", "courier service")


def _spec(slice_name: str, link: str = "none", sender: str = "in_mobile") -> ch.ChallengeSpec:
    sl = next(x for x in ch.SLICES if x.name == slice_name)
    cat = sl.categories[0]
    brand = "SBI"
    return ch.ChallengeSpec("abc", slice_name, sl.kind, cat, "en", brand, sender, link)


def test_realize_inserts_our_link_and_rejects_writer_links() -> None:
    spec = _spec("official_link_scam", link="official")
    real = ch.realize(spec, "SBI notice: see {LINK} and call {PHONE} with your OTP")
    assert real is not None and "{LINK}" not in real["body"]
    assert any(d in real["body"] for d in ("sbi.co.in", "onlinesbi.sbi", ".sbi/"))
    assert ch.realize(spec, "SBI notice: call {PHONE}") is None  # link missing
    assert ch.realize(spec, "see {LINK} or sbi-help.top") is None  # writer invented a domain
    assert ch.realize(_spec("no_link_scam"), "visit www.x.com now") is None


def test_forwarded_messages_have_no_sender() -> None:
    real = ch.realize(
        _spec("forwarded_genuine", sender="none"), "Never share your OTP. Report at 1930."
    )
    assert real is not None and real["sender"] == ""
    row = ch.to_row(_spec("forwarded_genuine", sender="none"), real, {"kind": "legit"})
    assert not row["prompt"].startswith("<sender>")


def test_gold_labels_are_valid_and_follow_the_spec() -> None:
    scam = _spec("official_link_scam", link="official")
    real = ch.realize(scam, "SBI: open {LINK} then WhatsApp {PHONE} your OTP")
    assert real is not None
    gold = ch.gold_label(scam, real["body"])
    assert gold.v == "scam" and "personal_number_sender" in gold.f
    safe = ch.gold_label(_spec("personal_genuine"), "Hi, dinner at 8?")
    assert safe.v == "safe" and safe.f == []


def test_disagreement_is_kept_for_review_not_dropped() -> None:
    spec = _spec("shortlink_genuine", link="none", sender="dlt_header")
    real = {"body": "Your order ships today.", "sender": "VM-AMAZON-S"}
    agree = ch.to_row(spec, real, {"kind": "legit"})
    disagree = ch.to_row(spec, real, {"kind": "scam", "reason": "short link"})
    missing = ch.to_row(spec, real, None)
    assert agree["review"] == "auto_ok"
    assert disagree["review"] == "needs_review" and disagree["verdict"] == "safe"
    assert missing["review"] == "needs_review"
    sheet = ch.review_sheet([agree, disagree])
    assert sheet.index("NEEDS REVIEW") < sheet.index("| ok |")


def test_parse_last_json_array_skips_thinking_aloud() -> None:
    text = 'Plan: use [brackets] here.\nDraft [1]...\n[{"id": "a", "text": "hi"}]'
    assert ch.parse_last_json_array(text) == [{"id": "a", "text": "hi"}]
    assert ch.parse_last_json_array("no array") == []


def test_report_breaks_down_by_slice() -> None:
    scam = parse_verdict('{"v":"scam","t":"fake_kyc","f":[],"c":0.9}')
    safe = parse_verdict('{"v":"safe","t":"bank_marketing","f":[],"c":0.9}')
    assert scam is not None and safe is not None
    exs = [
        Example("a", "<msg>a</msg>", scam, "en", "fake_kyc", "g1", "calm_scam"),
        Example("b", "<msg>b</msg>", safe, "en", "bank_marketing", "g2", "shortlink_genuine"),
    ]
    outs = {"a": scam.to_compact_json(), "b": scam.to_compact_json()}  # false alarm on b
    rep = report(score_outputs(exs, outs), n_boot=10)
    assert rep["by_slice"]["calm_scam"]["recall"] == 1.0
    assert rep["by_slice"]["shortlink_genuine"]["false_alarm_rate"] == 1.0
