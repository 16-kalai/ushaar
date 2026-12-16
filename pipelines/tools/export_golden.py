"""Export golden cases so the Android app builds exactly the model input Python builds.

    python -m pipelines.tools.export_golden \
        --out android/app/src/test/resources/golden_model_input.jsonl

Each line: {"body": raw SMS text, "sender": raw sender or null, "expected": build_model_input()}.
The app's unit tests feed body+sender through the Kotlin port and require byte-identical
output. Any change to shield/model_input.py or shield/link_features.py must re-export
this file, and the Kotlin tests then show exactly where the port has to follow.

Sources: hand-written edge cases, plus raw (sender, body) pairs logged by the data
generators in data/interim (synthetic messages; their phone numbers are random).
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from shield.model_input import build_model_input, chat_prompt

EDGE_CASES: List[Tuple[str, Optional[str]]] = [
    ("Your SBI a/c will be blocked. Update KYC: sbi-kyc.top/u", "+91 9876543210"),
    ("Rs 1,500 debited from a/c XX1234. Not you? Call 1800 123 4567", "VM-SBIINB-T"),
    ("Call 9876543210 or +91 98765 43210 or 98XXXXXX10 now", "98******10"),
    ("Pay at https://xn--sbi-xyz.com/pay now", "SBIUPD"),
    ("Login http://192.168.10.4/login to claim refund", "+639171234567"),
    ("Track: https://bit.ly/abc123 and amzn.in/d/xyz", "AX-AMAZON-S"),
    ("blocked.Click here to verify your account.Thanks", None),
    ("उपहार पाने के लिए http://paytm-gift.xyz/a पर जाएं", "PAYTMG"),
    ("உங்கள் மின் கட்டணம் ₹1,240 நிலுவையில் உள்ளது. tneb-pay.in/x", "TNEB12"),
    ("Download app: http://rto-challan.top/eChallan.apk", "+91 7012345678"),
    ("Visit www.onlinesbi.sbi or hdfcbank.com for help", "JD-HDFCBK-S"),
    ("Hi\u200bthere\u00a0friend,  dinner at 8?\n\nok", "+91 9123456789"),
    ("Mail me at someone@example.com", "someone@example.com"),
    ("Your OTP is 482913. Do not share it with anyone.", "56161"),
    ("x" * 600 + " see verify-kyc.click/a", "ALERTS"),
    ("Visit sbi.co.in, icicibank.com, kotak.com and axisbank.com today", "VM-SBIINB-P"),
]


def logged_pairs(paths: List[Path]) -> Iterator[Tuple[str, Optional[str]]]:
    for path in paths:
        if not path.exists():
            continue
        for line in path.read_text("utf-8").splitlines():
            row = json.loads(line)
            body = row.get("body")
            if isinstance(body, str) and body.strip():
                sender = row.get("sender")
                yield body, sender if isinstance(sender, str) and sender else None


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.tools.export_golden")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--sample", type=int, default=300)
    p.add_argument("--seed", type=int, default=5)
    args = p.parse_args()
    logs = sorted(Path("data/interim").glob("**/review*.jsonl"))
    pairs = list(dict.fromkeys(logged_pairs(logs)))
    rng = random.Random(args.seed)  # noqa: S311 - reproducible sample, not security
    sample = rng.sample(pairs, min(args.sample, len(pairs)))
    # Shared and forwarded messages have no sender, so a quarter also appear without one.
    no_sender = [(body, None) for body, _ in sample[: len(sample) // 4]]
    cases = EDGE_CASES + sample + no_sender
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for body, sender in cases:
            expected = build_model_input(body, sender)
            case = {"body": body, "sender": sender, "expected": expected,
                    "chat_prompt": chat_prompt(expected)}  # fmt: skip
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"wrote {len(cases)} golden cases ({len(EDGE_CASES)} edge cases) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
