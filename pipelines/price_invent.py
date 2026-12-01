"""Price candidate Invent jobs. Uses estimate=True only, so nothing is charged."""

from __future__ import annotations

from typing import Any, Dict

from shield.adaption_ops import PricedOp, get_client

PROMPT = (
    "Realistic SMS messages received by people in India, each paired with a fraud analysis. "
    "Prompt: the raw SMS text with its sender (a registered header like VM-HDFCBK-S, or a "
    "10-digit mobile number). Completion: whether it is a scam, suspicious or safe, the scam "
    "type and the concrete red flags. Scam types: fake KYC / account block, electricity "
    "disconnection, India Post parcel fee, fake e-challan, bank reward points APK, fake "
    "government scheme or free recharge, lottery prize, part-time job tasks, instant loan "
    "apps, stock or crypto investment groups, income-tax refund, SIM block, police/CBI "
    "'digital arrest', OTP sharing, family member on a new number, UPI refund that needs a "
    "PIN. Include many legitimate messages that look similar: bank debit alerts, real OTPs, "
    "delivery updates, utility bills, telecom recharges and pushy but legal marketing. "
    "Messages in English and Hinglish."
)
SUBDOMAINS = [
    "technology.cybersecurity",
    "personal_finance.banking_lending",
    "technology.digital_privacy",
]

if __name__ == "__main__":
    client = get_client()
    op = PricedOp()
    variants: Dict[str, Dict[str, Any]] = {
        "100 rows": dict(rows=100),
        "1,000 rows": dict(rows=1000),
        "1,000 rows + localize hi-IN, ta-IN at 50%": dict(
            rows=1000,
            localize={
                "pairs": [{"country": "IN", "language": "hi"}, {"country": "IN", "language": "ta"}],
                "sample_rate": 0.5,
            },
        ),
    }
    for label, extra in variants.items():
        q = op.quote(
            "invent",
            "data",
            client.datasets.invent,
            name="sms-scam-seed-v1",
            training_type="instruction_dataset",
            subdomains=SUBDOMAINS,
            dataset_prompt=PROMPT,
            **extra,
        )
        print(f"{label:45s} ~{q.credits:8.2f} credits   (account balance {q.available})")
