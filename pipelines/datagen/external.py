"""Training data v3: add REAL messages to the synthetic set.

    python -m pipelines.datagen.external            # dry run: counts and cost
    python -m pipelines.datagen.external --confirm  # label with the checker, write rows

Why: on real SMS (validation split of rasheq/scam-shield-sms) run C caught only half of
the scams. Our data was all written by language models. This adds the TRAIN split of the
same source (CC BY 4.0 / MIT); its validation and test splits are never trained on.

Safeguards:
- Scam rows are public reports, and some are genuine alerts people reported by mistake.
  A scam row is kept only if the blind checker also calls it a scam.
- Safe rows keep the source label (the checker over-warns, see targeted.py).
- Sources hide links as <URL>, mostly in scams. To stop "[URL] means scam", most scam
  placeholders become realistic links, leaving the same [URL] share as in safe rows.
- Conversation openers ("Hi, can I call you?") reported as scams are left out: training on
  them would flag ordinary chats.
- Rows similar to any validation/test message (Jaccard >= 0.7) are removed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set

from pipelines.build_splits import jaccard, message_text, shingles
from pipelines.datagen.generate import parse_json_array, verifier_instructions
from pipelines.datagen.llm import HostedLLM, cost
from pipelines.datagen.senders_links import make_link
from pipelines.external_benchmarks import INDIA_RE, OUT, REAL, fetch, unmask
from shield.link_features import analyze_text
from shield.model_input import build_model_input, normalize_message
from shield.schema import Verdict
from shield.taxonomy import load_taxonomy

TARGET = Path("data/interim/external/train_ext.jsonl")
SEED = 47
# deepseek-v4-flash (the v1/v2 checker) was retired by Adaption before 16 Dec 2026.
CHECKER = "gemma-4-31b-it"
BATCH = 25
SECONDS_PER_CALL = 2.6  # hosted limit: 25 calls per minute
# Safe rows need no checker: the source already says what kind of message each one is.
SAFE_TYPES = {
    "personal": "personal_chat", "otp_code": "otp_genuine", "delivery": "delivery_update",
    "delivery_update": "delivery_update", "bank_alert": "bank_transaction",
    "bank_notice": "bank_transaction", "bank_security": "bank_transaction",
    "bill_payment": "utility_bill", "appointment": "appointment_reminder",
    "bills_appointments": "appointment_reminder", "telecom": "telecom_service",
    "telecom_notice": "telecom_service", "government_service": "govt_info",
    "security_awareness": "govt_info", "marketing_promo": "commercial_promo",
    "orders_retail": "delivery_update", "shop_order": "delivery_update",
}  # fmt: skip
SKIP_FAMILIES = {"romance_wrong_number", "business_email"}
MAX_PER_FAMILY = 550  # bank messages dominate the reports; keep the mix broad
N_INDIA, N_OTHER_SCAM, N_REAL_SAFE, N_WRITTEN_SAFE, N_SPAM = 1340, 2200, 2100, 1700, 400


def select(seed: int = SEED) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    rows = [r for r in fetch(REAL, "train.csv") if r["channel"] == "sms" and len(r["text"]) >= 20]
    rng.shuffle(rows)
    scams = [r for r in rows if r["label"] == "scam" and r["origin"] != "written"
             and r["family"] not in SKIP_FAMILIES]  # fmt: skip
    india = [r for r in scams if INDIA_RE.search(r["text"])][:N_INDIA]
    used = {id(r) for r in india}
    per: Counter[str] = Counter()
    other: List[Dict[str, str]] = []
    for r in scams:
        if id(r) not in used and per[r["family"]] < MAX_PER_FAMILY and len(other) < N_OTHER_SCAM:
            per[r["family"]] += 1
            other.append(r)
    safe_real = [r for r in rows if r["label"] == "safe" and r["origin"] != "written"][:N_REAL_SAFE]
    written = [r for r in rows if r["label"] == "safe" and r["origin"] == "written"][
        :N_WRITTEN_SAFE
    ]
    spam = [r for r in rows if r["label"] == "spam" and r["origin"] != "written"][:N_SPAM]
    picked = [*india, *other, *safe_real, *written, *spam]

    safe_all = [*safe_real, *written, *spam]
    url_share = sum("<URL>" in r["text"] for r in safe_all) / len(safe_all)
    scam_all = [*india, *other]
    with_url = sum("<URL>" in r["text"] for r in scam_all)
    keep_p = min(1.0, url_share * len(scam_all) / max(with_url, 1))
    out = []
    for r in picked:
        text, kind = r["text"], "scam" if r["label"] == "scam" else "legit"
        if kind == "scam" and "<URL>" in text and rng.random() > keep_p:
            while "<URL>" in text:
                link = make_link(rng.choice(("odd_tld", "shortener", "odd_tld")), "SBI", rng)
                text = text.replace("<URL>", link, 1)
        body = unmask(text)
        rid = hashlib.sha256(normalize_message(body).encode("utf-8")).hexdigest()[:16]
        out.append({"id": rid, "body": body, "kind": kind, "spam": r["label"] == "spam",
                    "origin": r["origin"], "source": r["source"], "family": r["family"]})  # fmt: skip
    return list({r["id"]: r for r in out}.values())


def drop_similar_to_eval(
    rows: Sequence[Dict[str, Any]], limit: float = 0.7
) -> List[Dict[str, Any]]:
    index: Dict[int, List[int]] = defaultdict(list)
    held: List[Set[int]] = []
    for name in ("real_val.jsonl", "real_test.jsonl", "indic_external.jsonl"):
        for line in (OUT / name).read_text("utf-8").splitlines():
            s = shingles(message_text(json.loads(line)))
            for x in s:
                index[x].append(len(held))
            held.append(s)
    kept = []
    for r in rows:
        s = shingles(normalize_message(r["body"]))
        near = Counter(i for x in s for i in index.get(x, ())).most_common(5)
        if all(jaccard(s, held[i]) < limit for i, _ in near):
            kept.append(r)
    return kept


def to_row(r: Dict[str, Any], check: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    tax = load_taxonomy()
    if r["kind"] == "legit":
        t = "commercial_promo" if r["spam"] else SAFE_TYPES.get(r["family"], "other_safe")
        label = Verdict(v="safe", t=t, f=[], c=0.95)
    else:
        if check is None or check.get("kind") != "scam":
            return None
        t = check["type"] if check.get("type") in tax.scam_types else "other_scam"
        raw = check.get("flags")
        # Sender and link flags come from facts, never from the checker's guess.
        fixed = {
            "personal_number_sender",
            "lookalike_link",
            "shortened_link",
            "odd_domain",
            "apk_download",
        }
        flags = {f for f in (raw if isinstance(raw, list) else []) if f in tax.flags} - fixed
        for lf in analyze_text(normalize_message(r["body"])):
            flags |= {f for f, on in (("lookalike_link", bool(lf.lookalike_of)),
                                      ("shortened_link", lf.is_shortener),
                                      ("odd_domain", lf.odd_domain), ("apk_download", lf.is_apk)) if on}  # fmt: skip
        ordered = [f for f in tax.flags if f in flags][:6]
        label = Verdict(v="scam", t=t, f=ordered, c=0.97 if len(ordered) >= 3 else 0.9)
    return {"prompt": build_model_input(r["body"], None), "completion": label.to_compact_json(),
            "meta": {"spec_id": f"ext-{r['id']}", "twin_of": None, "lang": "en", "category": label.t,
                     "source": f"{REAL}:{r['source']}:{r['origin']}", "verifier": CHECKER}}  # fmt: skip


def label(rows: Sequence[Dict[str, Any]], llm: HostedLLM) -> Dict[str, Dict[str, Any]]:
    checks: Dict[str, Dict[str, Any]] = {}
    instr = verifier_instructions()

    def one(group: Sequence[Dict[str, Any]]) -> None:
        items = [{"id": r["id"], "input": build_model_input(r["body"], None)} for r in group]
        try:
            res = llm.complete(CHECKER, instr, json.dumps(items, ensure_ascii=False),
                               temperature=0.0, max_output_tokens=4000)  # fmt: skip
            checks.update({str(d["id"]): d for d in parse_json_array(res.text)})
        except Exception as e:  # retried below; a lost batch must not sink the run
            print(f"[checker] {type(e).__name__}", file=sys.stderr, flush=True)

    for size in (BATCH, BATCH, 8):
        todo = [r for r in rows if r["id"] not in checks]
        with ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0, len(todo), size):
                pool.submit(one, todo[i : i + size])
                time.sleep(SECONDS_PER_CALL)
        print(f"[checker] {len(checks)}/{len(rows)} labelled", file=sys.stderr, flush=True)
    return checks


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.datagen.external")
    p.add_argument("--confirm", action="store_true")
    args = p.parse_args()
    picked = select()
    rows = drop_similar_to_eval(picked)
    scams = [r for r in rows if r["kind"] == "scam"]
    n = -(-len(scams) // BATCH)
    worst = n * cost(CHECKER, (len(verifier_instructions()) + 7000) // 3, 2500)
    print(f"{len(rows)} rows ({len(picked) - len(rows)} dropped as similar to eval); ~{worst:.3f} credits",
          Counter(r["kind"] for r in rows))  # fmt: skip
    if not args.confirm:
        return 0
    from shield.adaption_ops import get_client

    checks = label(scams, HostedLLM(get_client(), stage="data"))
    made = [to_row(r, checks.get(r["id"])) for r in rows]
    kept = [m for m in made if m]
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in kept), "utf-8")
    verdicts = Counter(json.loads(m["completion"])["v"] for m in kept)
    share = {v: round(sum("[URL]" in m["prompt"] and json.loads(m["completion"])["v"] == v for m in kept)
                      / max(verdicts[v], 1), 3) for v in verdicts}  # fmt: skip
    print(json.dumps({"kept": len(kept), "verdicts": verdicts, "share_with_[URL]": share,
                      "scam_types": Counter(m["meta"]["category"] for m in kept).most_common(20)}, indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
