from __future__ import annotations

from shield.model_input import MAX_MSG_CHARS, build_model_input, normalize_message


def test_full_input_format() -> None:
    out = build_model_input("Your SBI a/c will be blocked. Update: sbi-kyc.top/u", "+91 9876543210")
    assert out == (
        "<sender>personal mobile number</sender>\n"
        "<msg>Your SBI a/c will be blocked. Update: sbi-kyc.top/u</msg>\n"
        "<link>domain=sbi-kyc.top; lookalike=sbi.co.in; odd_domain</link>"
    )


def test_long_messages_are_truncated_but_links_still_found() -> None:
    body = "x " * 400 + "pay at evil.top/p"
    out = build_model_input(body)
    assert "<link>domain=evil.top; odd_domain</link>" in out
    msg = out.split("<msg>")[1].split("</msg>")[0]
    assert len(msg) == MAX_MSG_CHARS


def test_normalize_keeps_indic_joiners_and_drops_invisible_chars() -> None:
    assert normalize_message("a​b  \n c") == "ab c"
    assert "‍" in normalize_message("க்‍ஷ")


def test_phone_numbers_in_text_are_masked_but_amounts_and_accounts_are_kept() -> None:
    out = normalize_message(
        "Call 9876543210 or +91 98765 43210 or 98XXXXXX10 now. Rs 15000 debited a/c XX1234 "
        "on 26-11-2026. Helpline 1800 425 3800"
    )
    assert out.count("[PHONE]") == 3
    assert out.count("[TOLLFREE]") == 1
    assert "Rs 15000" in out and "XX1234" in out and "26-11-2026" in out


def test_links_with_digits_are_not_masked() -> None:
    assert "bit.ly/9876543210" in normalize_message("open bit.ly/9876543210")
