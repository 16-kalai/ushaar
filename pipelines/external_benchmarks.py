"""Independent test sets nobody on this project wrote.

    python -m pipelines.external_benchmarks   # downloads pinned files, writes data/benchmark/

  real_val.jsonl / real_test.jsonl
      Real English SMS from rasheq/scam-shield-sms (CC BY 4.0): public smishing reports
      (IMC 2025), NCSU releases and Mishra & Soni. Worldwide, not India-specific. `val` may
      guide decisions; `test` is scored once, at the end.
  indic_external.jsonl
      Ridham115/indian-scam-sms-synthetic-audited (CC BY 4.0): Indian scams and genuine
      look-alikes in en, hi, Hinglish and Tamil-English, by writers we never used. Synthetic.

Only scam and safe rows are scored. `spam` (real adverts) is neither, so it is reported
separately by callers that want it. None of these files is a training input unless a
dataset card says so, and test rows never are.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, List

from shield.model_input import build_model_input
from shield.schema import Verdict

OUT = Path("data/benchmark")
CACHE = Path("data/raw/external")
HF = "https://huggingface.co/datasets/{repo}/resolve/{rev}/{path}"
REAL = "rasheq/scam-shield-sms"
INDIC = "Ridham115/indian-scam-sms-synthetic-audited"
# Commits are pinned so the benchmark cannot change under us.
REVISIONS = {
    REAL: "596ea9aab799041e8629e77b22e43909c008bc36",
    INDIC: "45e92c38ba20e973ef3ff5d1893a0a710f622018",
}
INDIC_LANGS = {"en": "en", "hi": "hi", "hinglish": "hi-Latn", "ta_en": "ta-Latn"}
SCAM_TYPES = {
    "fake_kyc": "fake_kyc",
    "lottery": "lottery_prize",
    "courier_customs": "parcel_delivery",
    "job_offer": "job_task",
    "electricity_bill": "utility_disconnect",
    "loan_offer": "loan_offer",
    "fake_bank_otp": "otp_account_takeover",
}
INDIA_RE = re.compile(
    r"\brs\.?\s?\d|\binr\b|₹|\bsbi\b|hdfc|icici|paytm|\bkyc\b|aadhaar|airtel|\bjio\b|\bupi\b"
    r"|\blakh|\bindia\b",
    re.I,
)


def fetch(repo: str, path: str) -> List[Dict[str, str]]:
    target = CACHE / repo.replace("/", "__") / path.replace("/", "__")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        url = HF.format(repo=repo, rev=REVISIONS[repo], path=path)
        with urllib.request.urlopen(url, timeout=120) as r:  # noqa: S310 - fixed https host
            target.write_bytes(r.read())
    csv.field_size_limit(10_000_000)
    with target.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(line.replace("\0", "") for line in f))


def unmask(text: str) -> str:
    """Map the source's placeholders to the ones our app produces."""
    text = text.replace("<PHONE_NUMBER>", "[PHONE]")
    return re.sub(r"<(URL|EMAIL_ADDRESS|NUMBER)>", lambda m: f"[{m.group(1).split('_')[0]}]", text)


def row(text: str, label: str, lang: str, category: str, **extra: Any) -> Dict[str, Any]:
    prompt = build_model_input(unmask(text), None)  # these sources carry no sender
    gold = (
        Verdict(v="scam", t=category, f=[], c=0.9)
        if label == "scam"
        else Verdict(v="safe", t="other_safe", f=[], c=0.95)
    )
    rid = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
    return {"id": rid, "prompt": prompt, "completion": gold.to_compact_json(), "lang": lang,
            "category": gold.t, "verdict": gold.v, "group": rid, **extra}  # fmt: skip


def real(split: str) -> List[Dict[str, Any]]:
    out = []
    for r in fetch(REAL, f"{split}.csv"):
        if r["channel"] != "sms" or r["origin"] != "real" or r["label"] not in ("scam", "safe"):
            continue
        region = "india" if INDIA_RE.search(r["text"]) else "other"
        out.append(row(r["text"], r["label"], "en", "other_scam", source=r["source"], slice=region))
    return out


def indic() -> List[Dict[str, Any]]:
    out = []
    for r in fetch(INDIC, "data/synthetic_audited.csv"):
        if r["language"] in INDIC_LANGS:
            cat = SCAM_TYPES.get(r["scam_type"], "other_scam")
            out.append(row(r["text"], r["label"], INDIC_LANGS[r["language"]], cat, source=INDIC))
    return out


def save(name: str, rows: Iterable[Dict[str, Any]]) -> None:
    unique = list({r["id"]: r for r in rows}.values())
    (OUT / name).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in unique), "utf-8"
    )
    scams = sum(r["verdict"] == "scam" for r in unique)
    print(f"{name}: {len(unique)} ({scams} scam, {len(unique) - scams} safe)")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    save("real_val.jsonl", real("val"))
    save("real_test.jsonl", real("test"))
    save("indic_external.jsonl", indic())
    return 0


if __name__ == "__main__":
    sys.exit(main())
