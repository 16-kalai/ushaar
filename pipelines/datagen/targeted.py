"""Training data v2: targeted rows that remove three shortcuts found in v1.

    python -m pipelines.datagen.targeted              # dry run: counts and cost
    python -m pipelines.datagen.targeted --confirm    # spend credits; appends to data/interim/gen/

What run A (trained on v1) got wrong, and why (1 Dec 2026, challenge set v1):
- 64% false alarms on genuine messages with short links. In v1, 0 of 3,839 genuine
  messages had a short link, so "short link => scam" was a perfect rule in training.
- Only 25% of scams caught when they showed the bank's REAL website. In v1, no scam
  had an official link, so "official link => safe" was a perfect rule.
- Missed polite scams. The v1 writer was told to write scams "abruptly", so calm
  wording became a "safe" signal.

Groups (labels fixed by the spec, as in v1):
  legit_shortlink     genuine brand messages from registered senders that use short links
  legit_personal      genuine personal messages that mention money, UPI or a phone number
  scam_official_link  scams that show the brand's real site, then route to a phone or OTP
  scam_calm           scams written calmly and politely; only the request gives them away

Verification: v1 kept a row only if a second model agreed on scam vs legit. That
checker itself calls most genuine short-link messages scams, so the same filter
would delete exactly the rows we need. v2 uses a rubric check instead: the checker
answers factual questions (does it ask for OTP/PIN/card details? does it threaten?
does it ask you to call or pay?), and the row is kept only if the facts match the
label. Rejected rows go to review.jsonl, never silently dropped.

The writer is the v1 training writer (qwen3.5-397b). The challenge-set writer
(glm-5.3-flash) is never used for training data.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pipelines.datagen.generate import (
    BATCH,
    OUT_DIR,
    VERIFIER,
    WRITER,
    _chunks,
    batch_prompt,
    confidence,
    derive_flags,
    parse_json_array,
    realize,
    writer_instructions,
)
from pipelines.datagen.langcheck import language_ok
from pipelines.datagen.llm import HostedLLM, cost
from pipelines.datagen.senders_links import OFFICIAL
from pipelines.datagen.specs import (
    BANKS,
    LEGIT_BRANDS,
    SCAM,
    SHOPS,
    TELCOS,
    WALLETS,
    Spec,
    _pick_lang,
    _spec_id,
)
from shield.model_input import build_model_input
from shield.schema import Verdict
from shield.taxonomy import load_taxonomy

SEED = 31
SOURCE = "synthetic-spec-v2-targeted"

CALM_STYLE = (
    "This overrides the general scam style: write it calmly and politely, like a real "
    "customer-service message. No urgency words, no capital letters for emphasis, no threats, "
    "no exclamation marks. The only giveaway is what it asks for."
)
OFFICIAL_STYLE = (
    "The {LINK} is the brand's REAL website, used to look trustworthy. The scam is that the "
    "message then asks the reader to call or WhatsApp {PHONE}, or to share an OTP, PIN or card "
    "details, to finish the process. Do not make the link itself the problem."
)
SHORTLINK_STYLE = (
    "This is a genuine message from the company. Companies really do use short links ({LINK}) "
    "for offers, tracking and bill details. Calm and factual; it asks for nothing sensitive."
)
PERSONAL_STYLE = (
    "An ordinary genuine message from a person: it mentions money, UPI, a bill split, a code or "
    "a phone number {PHONE}, but it is not a scam and asks for nothing sensitive."
)

OFFICIAL_BRANDS = tuple(b for b in BANKS + WALLETS if b in OFFICIAL)
CALM_CATEGORIES = ("fake_kyc", "parcel_delivery", "tax_refund", "reward_points", "upi_collect_refund",
                   "loan_offer", "otp_account_takeover", "job_task")  # fmt: skip
CALM_CUES = ("asks_personal_data", "asks_otp_or_pin", "asks_payment", "impersonates_authority",
             "receive_needs_pin", "too_good_to_be_true", "call_or_whatsapp_number")  # fmt: skip


def build_targeted(n_shortlink: int, n_personal: int, n_official: int, n_calm: int,
                   seed: int = SEED) -> List[Spec]:  # fmt: skip
    rng = random.Random(seed)  # reproducible data, not security
    specs: List[Spec] = []
    shortlink_cats = {
        "commercial_promo": tuple(SHOPS) + ("Zomato", "Swiggy", "Myntra"),
        "delivery_update": tuple(SHOPS),
        "bank_marketing": tuple(BANKS),
        "telecom_service": tuple(TELCOS),
        "utility_bill": LEGIT_BRANDS["utility_bill"],
    }
    for i in range(n_shortlink):
        cat = rng.choice(sorted(shortlink_cats))
        specs.append(Spec(_spec_id(seed, "shortlink", i), "legit", "safe", cat, _pick_lang(rng),
                          rng.choice(shortlink_cats[cat]), "dlt_header", "shortener", style=SHORTLINK_STYLE))  # fmt: skip
    for i in range(n_personal):
        cat = rng.choice(
            ("personal_chat", "personal_chat", "delivery_update", "appointment_reminder")
        )
        brand = {"personal_chat": "friend", "delivery_update": "delivery agent",
                 "appointment_reminder": "clinic"}[cat]  # fmt: skip
        specs.append(Spec(_spec_id(seed, "personal", i), "legit", "safe", cat, _pick_lang(rng), brand,
                          "in_mobile", "none", phone="mobile", style=PERSONAL_STYLE))  # fmt: skip
    for i in range(n_official):
        cat = rng.choice(
            ("fake_kyc", "reward_points", "otp_account_takeover", "upi_collect_refund")
        )
        cues = tuple(sorted(rng.sample(("asks_otp_or_pin", "call_or_whatsapp_number", "impersonates_authority",
                                        "asks_personal_data"), 2)))  # fmt: skip
        specs.append(Spec(_spec_id(seed, "official", i), "scam", "scam", cat, _pick_lang(rng),
                          rng.choice(OFFICIAL_BRANDS), rng.choice(("in_mobile", "header")), "official",
                          cues=cues, phone="mobile", style=OFFICIAL_STYLE))  # fmt: skip
    for i in range(n_calm):
        cat = rng.choice(CALM_CATEGORIES)
        recipe = SCAM[cat]
        allowed = [c for c in recipe.cues if c in CALM_CUES] or ["asks_personal_data"]
        extra = [c for c in ("asks_otp_or_pin", "asks_personal_data") if c not in allowed]
        cues = tuple(sorted(set(rng.sample(allowed, min(2, len(allowed))) + extra[:1])))
        specs.append(Spec(_spec_id(seed, "calm", i), "scam", "scam", cat, _pick_lang(rng),
                          rng.choice(recipe.brands), rng.choice(recipe.senders), rng.choice(recipe.links),
                          cues=cues, style=CALM_STYLE))  # fmt: skip
    return specs


def rubric_instructions() -> str:
    flags = "\n".join(f"- {k}: {v}" for k, v in load_taxonomy().flags.items())
    return f"""You check SMS messages received in India. Answer factual questions about each one.
Do not decide whether it is a scam; only report what the message literally does.

For each item:
- asks_sensitive: does it ask the reader to share or enter an OTP, PIN, password, CVV, card
  number or other personal/bank details (in a reply, a call, or on a page)?
- threat: does it threaten the reader with blocking an account/card/SIM, cutting a
  service, arrest, a legal case or a penalty? (An ordinary due date, a late fee mentioned
  on a bill, or an offer that ends soon is NOT a threat.)
- asks_call_or_pay: does it ask the reader to call/WhatsApp a number to complete something,
  or to pay a fee/amount?
- flags: red flags literally present, from this list:
{flags}

Answer with ONLY a JSON array:
[{{"id": "<id>", "asks_sensitive": true|false, "threat": true|false,
  "asks_call_or_pay": true|false, "flags": ["<flag id>", ...]}}]"""


def rubric_ok(spec: Spec, check: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
    """Do the facts in the message match its label?"""
    if check is None:
        return False, "checker_missing"
    sensitive = bool(check.get("asks_sensitive"))
    threat = bool(check.get("threat"))
    call_pay = bool(check.get("asks_call_or_pay"))
    if spec.kind == "legit":
        # Due dates, late fees and offer deadlines are normal in genuine messages;
        # rejecting them would teach "genuine never has a deadline".
        if sensitive:
            return False, "legit_asks_sensitive"
        if threat:
            return False, "legit_threatens"
        return True, "kept"
    # A calm scam that slipped into a threat is still a correctly labelled scam: keep it.
    if not (sensitive or call_pay):
        return False, "scam_without_request"
    return True, "kept"


def to_row(spec: Spec, real: Dict[str, str], check: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    flags = derive_flags(spec, spec.sender_kind, real["body"], check.get("flags", []))
    if spec.kind == "scam":
        request_flags = {"asks_sensitive": ("asks_otp_or_pin", "asks_personal_data"),
                         "asks_call_or_pay": ("call_or_whatsapp_number", "asks_payment")}  # fmt: skip
        for key, names in request_flags.items():  # the rubric confirmed the request; label it
            if check.get(key) and not any(n in flags for n in names):
                flags.append(next((n for n in names if n in spec.cues), names[0]))
        order = list(load_taxonomy().flags)
        flags = sorted(set(flags), key=order.index)[:6]
        if not flags:
            return None
    label = Verdict(
        v=spec.verdict, t=spec.category, f=flags, c=confidence(spec.verdict, len(flags))
    )
    return {
        "prompt": build_model_input(real["body"], real["sender"]),
        "completion": label.to_compact_json(),
        "meta": {"spec_id": spec.id, "twin_of": None, "lang": spec.lang, "category": spec.category,
                 "writer": WRITER, "verifier": VERIFIER, "verification": "rubric", "source": SOURCE},
    }  # fmt: skip


def estimate(specs: Sequence[Spec]) -> float:
    n = -(-len(specs) // BATCH)
    w_in = (len(writer_instructions()) + 3500) // 2
    c_in = (len(rubric_instructions()) + 4000) // 2
    return n * (cost(WRITER, w_in, 2500) + cost(VERIFIER, c_in, 1200))


def run(
    specs: Sequence[Spec], llm: HostedLLM, workers: int = 6
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, int]]:
    stats: Dict[str, int] = {}
    w_instr, r_instr = writer_instructions(), rubric_instructions()

    def bump(k: str) -> None:
        stats[k] = stats.get(k, 0) + 1

    def write(batch: Sequence[Spec]) -> List[Tuple[Spec, Dict[str, str]]]:
        try:
            res = llm.complete(
                WRITER, w_instr, batch_prompt(batch), temperature=0.9, max_output_tokens=4000
            )
        except Exception as e:  # one failed call must not sink the run; a re-run resumes from cache
            print(f"[writer] {type(e).__name__}", file=sys.stderr)
            return []
        texts = {d["id"]: str(d.get("text", "")) for d in parse_json_array(res.text)}
        out = []
        for s in batch:
            real = (
                realize(s, texts[s.id], random.Random(f"{SEED}:{s.id}")) if s.id in texts else None
            )
            if real is None:
                bump("writer_failed")
            elif not language_ok(s.lang, real["body"]):
                bump("wrong_language")
            else:
                out.append((s, real))
        return out

    with ThreadPoolExecutor(max_workers=workers) as pool:
        written = [x for part in pool.map(write, _chunks(specs, BATCH)) for x in part]

    def check(group: List[Tuple[Spec, Dict[str, str]]]) -> Dict[str, Dict[str, Any]]:
        items = [{"id": s.id, "input": build_model_input(r["body"], r["sender"])} for s, r in group]
        try:
            res = llm.complete(VERIFIER, r_instr, json.dumps(items, ensure_ascii=False),
                               temperature=0.0, max_output_tokens=2000)  # fmt: skip
        except Exception as e:
            print(f"[checker] {type(e).__name__}", file=sys.stderr)
            return {}
        return {str(d["id"]): d for d in parse_json_array(res.text)}

    checks: Dict[str, Dict[str, Any]] = {}
    groups = [written[i : i + BATCH] for i in range(0, len(written), BATCH)]
    for _attempt in range(3):  # checker calls that fail are retried, not dropped
        todo = [g for g in groups if any(s.id not in checks for s, _ in g)]
        if not todo:
            break
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for part in pool.map(check, todo):
                checks.update(part)

    kept: List[Dict[str, Any]] = []
    review: List[Dict[str, Any]] = []
    for s, real in written:
        ok, reason = rubric_ok(s, checks.get(s.id))
        row = to_row(s, real, checks[s.id]) if ok else None
        if row is None:
            reason = reason if not ok else "scam_without_flags"
            review.append(
                {"reason": reason, "spec": s.as_dict(), **real, "check": checks.get(s.id)}
            )
        else:
            kept.append(row)
        bump(reason)
    stats["specs"] = len(specs)
    return kept, review, stats


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.datagen.targeted")
    p.add_argument("--shortlink", type=int, default=500)
    p.add_argument("--personal", type=int, default=200)
    p.add_argument("--official", type=int, default=400)
    p.add_argument("--calm", type=int, default=500)
    p.add_argument("--langs", help="comma-separated subset, for a pilot")
    p.add_argument("--out-dir", type=Path, default=OUT_DIR)
    p.add_argument("--confirm", action="store_true")
    args = p.parse_args(argv)

    specs = build_targeted(args.shortlink, args.personal, args.official, args.calm)
    if args.langs:
        specs = [s for s in specs if s.lang in args.langs.split(",")]
    print(
        f"{len(specs)} specs; at most {estimate(specs):.3f} credits ({WRITER} + {VERIFIER} rubric)"
    )
    if not args.confirm:
        print("dry run: add --confirm to generate")
        return 0
    from shield.adaption_ops import get_client

    kept, review, stats = run(specs, HostedLLM(get_client(), stage="data"))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with (args.out_dir / "train.jsonl").open("a", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in kept)
    with (args.out_dir / "review.jsonl").open("a", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in review)
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
