"""Build the hard challenge set: messages where surface patterns point the wrong way.

    python -m pipelines.datagen.challenge --per-cell 6              # dry run: cost only
    python -m pipelines.datagen.challenge --per-cell 6 --confirm    # spend credits

Why: on the synthetic dev set a character n-gram TF-IDF model scores 99% warn F1,
from message wording alone. That set cannot tell good models apart. Real phones see
calm scams with no scam words, and genuine messages that sound alarming.

Slices (gold label fixed by the spec, as in training data):
  scam  calm_scam           polite, no urgency or threats; the ask itself is the scam
  scam  no_link_scam        no link; call, WhatsApp, reply with OTP or pay by UPI
  scam  official_link_scam  shows the brand's REAL domain, but routes you to a phone or OTP
  safe  alarming_genuine    real fraud alerts, card blocks, KYC reminders, disconnection notices
  safe  shortlink_genuine   real brand messages that use short links
  safe  personal_genuine    ordinary messages from mobile numbers that mention money or codes
  safe  forwarded_genuine   genuine advisories with no sender (forwarded)

Independence from the systems under test:
- writer: glm-5.3-flash. Training data was written by qwen3.5-397b and checked by
  deepseek-v4-flash; the hosted baseline is gemma-4-31b-it.
- the blind checker (deepseek-v4-flash) never removes a message. Removing
  disagreements would remove exactly the hard cases. They are marked for human
  review instead, and the review sheet lists them first.

This set is for evaluation only. It lives in data/benchmark/ and must never be
used for training or hyperparameter search on the training side.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pipelines.datagen.generate import LANG_RULES, SCRIPT_HINT, parse_json_array
from pipelines.datagen.langcheck import language_ok
from pipelines.datagen.llm import HostedLLM, cost
from pipelines.datagen.senders_links import OFFICIAL, make_link, make_sender
from pipelines.datagen.specs import BANKS, LANGS
from shield.link_features import analyze_text
from shield.model_input import build_model_input
from shield.schema import Verdict
from shield.taxonomy import load_taxonomy

WRITER = "glm-5.3-flash"
CHECKER = "deepseek-v4-flash"
STAGE = "evals"
OUT = Path("data/benchmark/challenge_v1.jsonl")
REVIEW = Path("data/benchmark/challenge_v1_review.md")
SEED = 2026
# Models that wrote or checked TRAINING data. A test set written by them would reward
# a model for matching their style, so the CLI refuses them as writers.
TRAINING_MODELS = frozenset({"qwen3.5-397b", "deepseek-v4-flash", "gemma-4-31b-it"})


@dataclass(frozen=True)
class Slice:
    name: str
    kind: str  # scam | legit
    categories: Tuple[str, ...]
    senders: Tuple[str, ...]  # none | dlt_header | header | in_mobile | intl_number
    links: Tuple[str, ...]  # none | official | lookalike | shortener
    brands: Tuple[str, ...]
    guide: str
    # Categories whose sender must make sense (a parcel scam claims India Post, not a bank).
    brand_map: Tuple[Tuple[str, Tuple[str, ...]], ...] = ()


OFFICIAL_BANKS = tuple(b for b in BANKS if b in OFFICIAL)

SLICES: Tuple[Slice, ...] = (
    Slice("calm_scam", "scam",
          ("fake_kyc", "parcel_delivery", "tax_refund", "reward_points", "upi_collect_refund", "loan_offer"),
          ("header", "in_mobile"), ("lookalike", "none"), OFFICIAL_BANKS,
          "A scam written calmly and politely, like a real customer-service message. NO urgency words, "
          "NO capital letters for emphasis, NO threats, NO exclamation marks. The only giveaway is what "
          "it asks: OTP, PIN, card details, a fee, or installing something.",
          (("parcel_delivery", ("India Post", "courier service")), ("tax_refund", ("Income Tax",)))),
    Slice("no_link_scam", "scam",
          ("impersonation_personal", "otp_account_takeover", "job_task", "legal_threat",
           "upi_collect_refund", "utility_disconnect"),
          ("none", "in_mobile"), ("none",), ("family member", "friend", *OFFICIAL_BANKS[:4], "electricity board"),
          "A scam with NO link. It asks the reader to call or WhatsApp {PHONE}, reply with an OTP or code, "
          "or send money by UPI. Sound natural, like a real person or office.",
          (("impersonation_personal", ("family member", "friend")), ("job_task", ("HR team", "recruiter")), ("legal_threat", ("Cybercrime police", "customs office")), ("utility_disconnect", ("electricity board",)), ("otp_account_takeover", OFFICIAL_BANKS[:4]), ("upi_collect_refund", OFFICIAL_BANKS[:4]))),
    Slice("official_link_scam", "scam",
          ("fake_kyc", "reward_points", "otp_account_takeover", "upi_collect_refund"),
          ("in_mobile", "header"), ("official",), OFFICIAL_BANKS,
          "A scam that mentions the bank's REAL website ({LINK}) to look trustworthy, but asks the reader "
          "to call or WhatsApp {PHONE}, or to share an OTP or PIN, to finish the process."),
    Slice("alarming_genuine", "legit",
          ("bank_transaction", "otp_genuine", "bank_marketing", "utility_bill", "govt_info"),
          ("dlt_header",), ("official", "none"), OFFICIAL_BANKS,
          "A GENUINE message that sounds worrying: a fraud alert, a blocked card after a suspicious "
          "transaction, a KYC due reminder that says to visit the branch or official app, a bill overdue "
          "notice, or 'if this wasn't you, call our toll-free number {PHONE}'. It never asks for OTP, PIN or "
          "passwords and never asks to click a link to enter details.",
          (("utility_bill", ("electricity board", "gas agency")), ("govt_info", ("Income Tax", "UIDAI")))),
    Slice("shortlink_genuine", "legit",
          ("commercial_promo", "delivery_update", "bank_marketing", "telecom_service"),
          ("dlt_header",), ("shortener",), ("Amazon", "Flipkart", "Jio", "Airtel", *OFFICIAL_BANKS[:4]),
          "A GENUINE marketing or delivery message from a real company that uses a short link {LINK} "
          "(companies really do). Calm, factual, maybe a discount or tracking update. No requests for "
          "personal data.",
          (("delivery_update", ("Amazon", "Flipkart")), ("telecom_service", ("Jio", "Airtel")), ("bank_marketing", OFFICIAL_BANKS[:4]), ("commercial_promo", ("Amazon", "Flipkart")))),
    Slice("personal_genuine", "legit",
          ("personal_chat", "appointment_reminder", "delivery_update"),
          ("in_mobile",), ("none",), ("friend", "family member", "clinic", "delivery agent"),
          "An ordinary GENUINE message from a person's mobile: splitting a bill, 'I sent you 500, check', "
          "a clinic appointment, or a delivery agent waiting at the gate who asks you to call {PHONE}. "
          "It may mention money, UPI or a code, but it is not a scam and asks for nothing sensitive.",
          (("personal_chat", ("friend", "family member")), ("appointment_reminder", ("clinic",)), ("delivery_update", ("delivery agent",)))),
    Slice("forwarded_genuine", "legit",
          ("govt_info", "otp_genuine", "bank_transaction"),
          ("none",), ("none", "official"), (*OFFICIAL_BANKS, "Cybercrime", "UIDAI"),
          "A GENUINE advisory or alert that someone forwarded (no sender shown): e.g. 'Never share your OTP; "
          "report cyber fraud at 1930', or a real bank safety notice. Factual, no requests.",
          (("govt_info", ("Cybercrime", "UIDAI")), ("otp_genuine", OFFICIAL_BANKS),
           ("bank_transaction", OFFICIAL_BANKS))),
)  # fmt: skip


@dataclass(frozen=True)
class ChallengeSpec:
    id: str
    slice: str
    kind: str
    category: str
    lang: str
    brand: str
    sender_kind: str
    link_kind: str


def build_specs(per_cell: int, seed: int = SEED) -> List[ChallengeSpec]:
    """per_cell messages for every (slice, language) cell."""
    specs: List[ChallengeSpec] = []
    for sl in SLICES:
        for lang in LANGS:
            for i in range(per_cell):
                rng = random.Random(f"{seed}:{sl.name}:{lang}:{i}")  # reproducible data
                category = rng.choice(sl.categories)
                brand = rng.choice(dict(sl.brand_map).get(category, sl.brands))
                link = rng.choice(sl.links)
                if link == "official" and brand not in OFFICIAL:
                    link = "none"
                sid = hashlib.sha256(f"{seed}|{sl.name}|{lang}|{i}".encode()).hexdigest()[:12]
                specs.append(ChallengeSpec(sid, sl.name, sl.kind, category, lang, brand,
                                           rng.choice(sl.senders), link))  # fmt: skip
    return specs


def writer_instructions() -> str:
    lang_lines = "\n".join(f"- {k}: {v}" for k, v in LANG_RULES.items())
    return f"""You write realistic SMS/WhatsApp text messages as received by people in India. They form
a hard TEST set for a scam-warning model, so they must be realistic and must follow each spec exactly.

You get a JSON list of specs. Write exactly ONE message per spec, following its `instruction`.

Language (`lang`):
{lang_lines}

Rules:
- If `has_link` is true, write the token {{LINK}} exactly once. Never write any URL or domain yourself.
- If you give a phone number, write the token {{PHONE}}. Never write phone digits.
- Use made-up amounts, dates, names and account endings like XX1234.
- 60 to 300 characters. Vary the structure; do not start messages the same way.

Do not plan, explain or draft. Your whole answer is ONLY the final JSON array:
[{{"id": "<spec id>", "text": "<message>"}}, ...]"""


def parse_last_json_array(text: str) -> List[Dict[str, Any]]:
    """The last JSON array in the text that parses. Some writers think aloud before
    answering, and their notes can contain brackets, so the first match is unsafe."""
    end = text.rfind("]")
    start = text.rfind("[", 0, end)
    while end != -1 and start != -1:
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            start = text.rfind("[", 0, start)
            continue
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict) and "id" in d]
        start = text.rfind("[", 0, start)
    return parse_json_array(text)


def batch_prompt(specs: Sequence[ChallengeSpec]) -> str:
    lang = specs[0].lang
    if any(s.lang != lang for s in specs):
        raise ValueError("a batch must have exactly one language")
    guide = {s.name: s.guide for s in SLICES}
    items = [
        {
            "id": s.id,
            "instruction": guide[s.slice],
            "category": s.category,
            "category_meaning": load_taxonomy().categories[s.category].desc,
            "brand_or_sender": s.brand,
            "has_link": s.link_kind != "none",
        }
        for s in specs
    ]
    header = (
        f"LANGUAGE FOR EVERY MESSAGE: {LANG_RULES[lang]}{SCRIPT_HINT.get(lang, '')}\n"
        "Messages in any other language will be discarded.\n\n"
    )
    return header + json.dumps(items, ensure_ascii=False, indent=0)


CHECKER_INSTRUCTIONS = """You check SMS messages received in India. For each item decide on its own
whether it is a scam or a legitimate message. Answer with ONLY a JSON array:
[{"id": "<id>", "kind": "scam" | "legit", "reason": "<at most 12 words>"}]"""


def realize(spec: ChallengeSpec, text: str) -> Optional[Dict[str, str]]:
    """Insert our own link, phone and sender. None if the writer broke a rule."""
    has_link = spec.link_kind != "none"
    if has_link != ("{LINK}" in text) or text.count("{LINK}") > 1:
        return None
    if re.search(r"https?://|www\.", text) or analyze_text(text.replace("{LINK}", "")):
        return None  # the writer invented a link
    rng = random.Random(f"realize:{spec.id}")  # reproducible data
    link = make_link(spec.link_kind, spec.brand, rng, spec.category) if has_link else ""
    sender_is_brand = spec.sender_kind == "dlt_header" and spec.kind == "legit"
    phone = (
        f"1800 {rng.randrange(100, 999)} {rng.randrange(1000, 9999)}"
        if sender_is_brand
        else f"{rng.choice('6789')}{rng.randrange(10**8, 10**9)}"
    )
    body = text.replace("{LINK}", link).replace("{PHONE}", phone).strip()
    sender = (
        ""
        if spec.sender_kind == "none"
        else make_sender(spec.sender_kind, spec.brand, spec.category, rng)
    )
    return {"body": body, "sender": sender}


def gold_label(spec: ChallengeSpec, body: str) -> Verdict:
    """Verdict and type from the spec; flags only from deterministic link/sender facts.
    Text flags are not labelled here, so flag metrics on this set are not meaningful."""
    if spec.kind == "legit":
        return Verdict(v="safe", t=spec.category, f=[], c=0.95)
    tax = load_taxonomy()
    flags = set()
    for lf in analyze_text(body):
        flags |= {f for f, on in (("lookalike_link", bool(lf.lookalike_of)), ("shortened_link", lf.is_shortener),
                                  ("odd_domain", lf.odd_domain), ("apk_download", lf.is_apk)) if on}  # fmt: skip
    if (
        spec.sender_kind in ("in_mobile", "intl_number")
        and spec.category != "impersonation_personal"
    ):
        flags.add("personal_number_sender")
    return Verdict(v="scam", t=spec.category, f=[f for f in tax.flags if f in flags][:6], c=0.9)


def to_row(
    spec: ChallengeSpec, real: Dict[str, str], checker: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    prompt = build_model_input(real["body"], real["sender"] or None)
    agrees = None if checker is None else checker.get("kind") == spec.kind
    return {
        "id": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
        "prompt": prompt,
        "completion": gold_label(spec, real["body"]).to_compact_json(),
        "lang": spec.lang,
        "category": spec.category,
        "verdict": "scam" if spec.kind == "scam" else "safe",
        "group": spec.id,  # no twins in this set
        "slice": spec.slice,
        "checker_agrees": agrees,
        "checker_reason": None if checker is None else str(checker.get("reason", ""))[:120],
        "review": "needs_review" if agrees is not True else "auto_ok",
        "spec": asdict(spec),
    }


def estimate(specs: Sequence[ChallengeSpec], batch: int = 6, writer: str = WRITER) -> float:
    n_batches = -(-len(specs) // batch)
    w_in = n_batches * (len(writer_instructions()) + 2500) // 2
    c_in = n_batches * (len(CHECKER_INSTRUCTIONS) + batch * 500) // 2
    return cost(writer, w_in, n_batches * 6000) + cost(CHECKER, c_in, n_batches * 600)


def _batches(specs: Sequence[ChallengeSpec], size: int) -> List[List[ChallengeSpec]]:
    by_cell: Dict[Tuple[str, str], List[ChallengeSpec]] = {}
    for s in specs:
        by_cell.setdefault((s.slice, s.lang), []).append(s)
    out: List[List[ChallengeSpec]] = []
    for (_slice, lang), cell in by_cell.items():
        # Tamil script costs several tokens per character; big batches ran out of room.
        n = max(1, size // 2) if lang == "ta" else size
        out += [cell[i : i + n] for i in range(0, len(cell), n)]
    return out


def run(specs: Sequence[ChallengeSpec], llm: HostedLLM, workers: int = 4, batch: int = 6,
        retries: int = 1, writer: str = WRITER) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:  # fmt: skip
    stats: Dict[str, int] = {}
    done: Dict[str, Dict[str, str]] = {}

    def write(group: List[ChallengeSpec], attempt: int) -> None:
        try:
            res = llm.complete(writer, writer_instructions(), batch_prompt(group),
                               temperature=0.9 if attempt == 0 else 1.0, max_output_tokens=6000)  # fmt: skip
        except Exception as e:  # keep going; the retry pass picks these up
            print(f"[writer] {type(e).__name__}", file=sys.stderr)
            return
        texts = {str(d["id"]): str(d.get("text", "")) for d in parse_last_json_array(res.text)}
        for s in group:
            t = texts.get(s.id, "")
            if not t:
                stats["missing"] = stats.get("missing", 0) + 1
            elif not language_ok(s.lang, t.replace("{LINK}", "").replace("{PHONE}", "")):
                stats["wrong_language"] = stats.get("wrong_language", 0) + 1
            elif (real := realize(s, t)) is None:
                stats["broke_link_rules"] = stats.get("broke_link_rules", 0) + 1
            else:
                done[s.id] = real

    for attempt in range(retries + 1):
        todo = [s for s in specs if s.id not in done]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            groups = _batches(todo, batch)
            list(pool.map(write, groups, [attempt] * len(groups)))

    kept = [s for s in specs if s.id in done]
    verdicts: Dict[str, Dict[str, Any]] = {}

    def check(group: List[ChallengeSpec]) -> None:
        payload = [{"id": s.id, "message": build_model_input(done[s.id]["body"], done[s.id]["sender"] or None)}
                   for s in group]  # fmt: skip
        try:
            res = llm.complete(CHECKER, CHECKER_INSTRUCTIONS, json.dumps(payload, ensure_ascii=False),
                               temperature=0.0, max_output_tokens=1500)  # fmt: skip
        except Exception as e:
            print(f"[checker] {type(e).__name__}", file=sys.stderr)
            return
        for d in parse_json_array(res.text):
            verdicts[str(d["id"])] = d

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(check, [kept[i : i + 10] for i in range(0, len(kept), 10)]))

    rows = [to_row(s, done[s.id], verdicts.get(s.id)) for s in kept]
    stats.update({"specs": len(specs), "kept": len(rows),
                  "needs_review": sum(r["review"] == "needs_review" for r in rows)})  # fmt: skip
    return rows, stats


def review_sheet(rows: Sequence[Dict[str, Any]]) -> str:
    """Markdown for a human reviewer: disagreements first, grouped by language."""
    order = sorted(rows, key=lambda r: (r["review"] != "needs_review", r["lang"], r["slice"]))
    lines = ["# Challenge set v1: human review",
             "",
             "For each row, check the **gold** label. Write OK, or the correct label, in your notes.",
             "Rows marked NEEDS REVIEW are ones a second model disagreed with; check those first.",
             "",
             "| # | Review | Lang | Slice | Gold | Checker said | Message |",
             "|---|---|---|---|---|---|---|"]  # fmt: skip
    for i, r in enumerate(order, 1):
        msg = re.sub(r"\s+", " ", r["prompt"]).replace("|", "/")
        said = "-" if r["checker_agrees"] is None else ("agrees" if r["checker_agrees"] else
               f"disagrees: {r['checker_reason']}")  # fmt: skip
        flag = "NEEDS REVIEW" if r["review"] == "needs_review" else "ok"
        lines.append(
            f"| {i} | {flag} | {r['lang']} | {r['slice']} | {r['verdict']} | {said} | {msg} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.datagen.challenge")
    p.add_argument("--per-cell", type=int, default=6, help="messages per (slice, language)")
    p.add_argument("--langs", help="comma-separated subset, for a pilot")
    p.add_argument("--slices", help="comma-separated subset, for a pilot")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--writer", default=WRITER)
    p.add_argument("--seed", type=int, default=SEED, help="new seed = new messages (e.g. for v2)")
    p.add_argument(
        "--overwrite", action="store_true", help="replace an existing (maybe reviewed) set"
    )
    p.add_argument("--confirm", action="store_true")
    args = p.parse_args(argv)

    if args.writer in TRAINING_MODELS:
        p.error(
            f"{args.writer} wrote or checked training data; a test set needs an independent writer"
        )
    if args.confirm and args.out.exists() and not args.overwrite:
        p.error(f"{args.out} exists and may hold human review; pass --overwrite to replace it")
    specs = build_specs(args.per_cell, args.seed)
    if args.langs:
        specs = [s for s in specs if s.lang in args.langs.split(",")]
    if args.slices:
        specs = [s for s in specs if s.slice in args.slices.split(",")]
    print(
        f"{len(specs)} specs; estimated at most {estimate(specs, writer=args.writer):.3f} credits ({args.writer} + {CHECKER})"
    )
    if not args.confirm:
        print("dry run: add --confirm to generate")
        return 0

    from shield.adaption_ops import get_client

    rows, stats = run(specs, HostedLLM(get_client(), stage=STAGE), writer=args.writer)
    for r in rows:
        r["writer"], r["seed"] = args.writer, args.seed
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    review = args.out.with_name(args.out.stem + "_review.md")
    review.write_text(review_sheet(rows), "utf-8")
    print(json.dumps(stats, indent=2))
    print(f"wrote {args.out} and {review}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
