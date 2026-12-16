"""Generate the training set: spec -> write -> verify blind -> label -> train row.

    python -m pipelines.datagen.generate --per-scam 2 --extra-legit 1            # dry run: cost only
    python -m pipelines.datagen.generate --per-scam 2 --extra-legit 1 --confirm  # spend credits

Quality gates, in order:
1. The writer (one model) writes each message to its spec. Links and phone
   numbers are inserted by us, never by the writer.
2. The verifier (a DIFFERENT model family) classifies each message blind. A
   message is kept only if the verifier agrees on scam vs legit. Disagreements
   are written to a review file, not silently dropped.
3. Labels come from the spec plus deterministic link and sender facts. Text red
   flags are kept only when both the spec and the verifier see them.
4. Every kept row is checked by the strict output schema before it is written.

Licence note: writer and verifier are Apache-2.0 (Qwen) and MIT (DeepSeek)
models, so the generated data can be released openly.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from pipelines.datagen.langcheck import language_ok
from pipelines.datagen.llm import PRICES, HostedLLM, cost
from pipelines.datagen.senders_links import make_link, make_sender
from pipelines.datagen.specs import Spec, build_phone_topup, build_specs, coverage
from shield.adaption_ops import BudgetExceededError
from shield.link_features import analyze_text
from shield.model_input import build_model_input
from shield.schema import MAX_FLAGS, Verdict
from shield.taxonomy import load_taxonomy

FAILED: Dict[str, Any] = {"_failed": True}  # sentinel: checker call did not complete
WRITER = "qwen3.5-397b"
VERIFIER = "deepseek-v4-flash"
BATCH = 10
OUT_DIR = Path("data/interim/gen")

LANG_RULES = {
    "en": "Indian English.",
    "hi-Latn": "Hinglish: Hindi words written in English (Latin) letters, mixed with English.",
    "hi": "Hindi in Devanagari script (brand names, amounts and links stay in English letters).",
    "ta": "Tamil in Tamil script (brand names, amounts and links stay in English letters).",
    "ta-Latn": "Tanglish: Tamil words written in English (Latin) letters, mixed with English.",
    "mixed": "Indian English with a few Hindi or Tamil words, as people really text.",
}


def writer_instructions() -> str:
    tax = load_taxonomy()
    cue_lines = "\n".join(f"- {k}: {v}" for k, v in tax.flags.items())
    lang_lines = "\n".join(f"- {k}: {v}" for k, v in LANG_RULES.items())
    return f"""You write realistic SMS text messages as received by people in India. They are
training data for an open-source model that warns people about scams on their phones.

You get a JSON list of specs. Write exactly ONE message per spec.

Language (`lang`):
{lang_lines}

Rules:
- If `has_link` is true, write the token {{LINK}} exactly once where the link goes.
  Never write a URL or domain yourself.
- If the message gives a number to call or WhatsApp, write the token {{PHONE}}. Never write
  digits of a phone number.
- kind "scam": write the way real scammers do (abrupt, odd capitals, small grammar slips are
  fine). Include EVERY cue listed in `cues`, and no other kind of trick.
- kind "legit": write exactly like a real {"{brand}"} SMS: calm and factual. It must NOT ask
  for OTP, PIN, passwords or personal details, must not threaten, and must not pressure.
  It may say "Never share your OTP".
- Use made-up amounts, dates, names and account endings like XX1234.
- Vary the length (60 to 300 characters) and the structure. Don't start them all the same way.
- Write only the message text, with no explanations.

Cue meanings:
{cue_lines}

Answer with ONLY a JSON array: [{{"id": "<spec id>", "text": "<message>"}}, ...]"""


# One neutral example per language. The pilot showed that rules alone are not enough:
# without an example the writer slid into English letters or plain English.
SCRIPT_HINT = {
    "hi": (
        " Write EVERY word in Devanagari, except brand names, amounts and {LINK}."
        " Example style: 'प्रिय ग्राहक, आपका बिजली बिल ₹1,240 बकाया है। कृपया 30 नवंबर तक भुगतान करें।'"
    ),
    "ta": (
        " Write EVERY word in Tamil script, except brand names, amounts and {LINK}."
        " Example style: 'அன்புள்ள வாடிக்கையாளரே, உங்கள் மின் கட்டணம் ₹1,240 நிலுவையில் உள்ளது.'"
    ),
    "ta-Latn": (
        " Each message must be mostly TAMIL words written in English letters, not English sentences."
        " Example style: 'Unga parcel deliver aagala, address update panna indha link la click pannunga.'"
    ),
    "hi-Latn": (
        " Each message must be mostly HINDI words written in English letters, not English sentences."
        " Example style: 'Aapka parcel deliver nahi ho paya, address update karne ke liye link par click karein.'"
    ),
    "mixed": (
        " Every message mixes English with several Hindi or Tamil words."
        " Example style: 'Dear customer, aapka OTP kisi ko share mat karna. Bank kabhi call karke nahi maangta.'"
    ),
}


PHONE_HINT = {
    "tollfree": "Include the official customer-care number as the token {PHONE}.",
    "mobile": "Include a phone number as the token {PHONE} (a delivery agent, clinic or the person).",
}


def batch_prompt(specs: Sequence[Spec]) -> str:
    langs = {s.lang for s in specs}
    if len(langs) != 1:
        raise ValueError("a batch must have exactly one language")
    lang = langs.pop()
    header = (
        f"LANGUAGE FOR EVERY MESSAGE IN THIS BATCH: {LANG_RULES[lang]}{SCRIPT_HINT.get(lang, '')}\n"
        "Messages in any other language will be discarded.\n\n"
    )
    items = [
        {
            "id": s.id,
            "kind": s.kind,
            "category": s.category,
            "category_meaning": load_taxonomy().categories[s.category].desc,
            "lang": s.lang,
            "brand": s.brand,
            "has_link": s.link_kind != "none",
            "cues": list(s.cues),
            # Added only when set, so prompts (and cached answers) for older specs are unchanged.
            **({"phone_instruction": PHONE_HINT[s.phone]} if s.phone else {}),
            **({"style_instruction": s.style} if s.style else {}),
        }
        for s in specs
    ]
    return header + json.dumps(items, ensure_ascii=False, indent=0)


def verifier_instructions() -> str:
    tax = load_taxonomy()
    cats = "\n".join(f"- {k} ({c.kind}): {c.desc}" for k, c in tax.categories.items())
    flags = "\n".join(f"- {k}: {v}" for k, v in tax.flags.items())
    return f"""You check SMS messages received in India for scams. For each item you get the
sender description, the message and facts about any link. Judge each one independently.

Categories:
{cats}

Red flags (list only those literally present):
{flags}

Answer with ONLY a JSON array:
[{{"id": "<id>", "kind": "scam" | "legit", "type": "<category id>", "flags": ["<flag id>", ...]}}]"""


_ARRAY_RE = re.compile(r"\[.*\]", re.DOTALL)


def parse_json_array(text: str) -> List[Dict[str, Any]]:
    """Extract the first JSON array from model output (tolerates code fences)."""
    m = _ARRAY_RE.search(text)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    return [d for d in data if isinstance(d, dict) and "id" in d]


def realize(spec: Spec, text: str, rng: random.Random) -> Optional[Dict[str, str]]:
    """Fill placeholders. Returns None if the writer broke the link/phone rules."""
    has_link = spec.link_kind != "none"
    if has_link != ("{LINK}" in text) or text.count("{LINK}") > 1:
        return None
    if re.search(r"https?://|www\.|\.com\b|\.in\b", text.replace("{LINK}", "")):
        return None  # the writer invented its own link
    link = make_link(spec.link_kind, spec.brand, rng, spec.category)
    if spec.phone and "{PHONE}" not in text:
        return None  # the top-up exists to put a number in the message
    phone = (
        f"1800 {rng.randrange(100, 999)} {rng.randrange(1000, 9999)}"
        if spec.phone == "tollfree"
        else f"{rng.choice('6789')}{rng.randrange(10**8, 10**9)}"
    )
    body = text.replace("{LINK}", link).replace("{PHONE}", phone).strip()
    sender = make_sender(spec.sender_kind, spec.brand, spec.category, rng)
    return {"sender": sender, "body": body, "link": link}


def derive_flags(
    spec: Spec, sender_kind: str, body: str, verifier_flags: Iterable[str]
) -> List[str]:
    tax = load_taxonomy()
    if spec.kind == "legit":
        return []
    seen = set(verifier_flags)
    flags = {c for c in spec.cues if c in seen}
    for lf in analyze_text(body):
        if lf.lookalike_of:
            flags.add("lookalike_link")
        if lf.is_shortener:
            flags.add("shortened_link")
        if lf.odd_domain:
            flags.add("odd_domain")
        if lf.is_apk:
            flags.add("apk_download")
    if sender_kind in ("in_mobile", "intl_number") and spec.category != "impersonation_personal":
        flags.add("personal_number_sender")
    ordered = [f for f in tax.flags if f in flags]  # taxonomy order = stable targets
    return ordered[:MAX_FLAGS]


def confidence(verdict: str, n_flags: int) -> float:
    """Heuristic training target (documented in the dataset card), not a calibration."""
    if verdict == "safe":
        return 0.95
    if verdict == "suspicious":
        return 0.65
    return 0.97 if n_flags >= 3 else 0.9


def assemble(
    spec: Spec, realized: Dict[str, str], verdict: Optional[Dict[str, Any]]
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Return (train_row, reason). train_row is None when the row is rejected."""
    if verdict is None:
        return None, "verifier_missing"
    v_kind = verdict.get("kind")
    if v_kind != spec.kind:
        return None, f"verifier_disagrees:{spec.kind}->{v_kind}"
    flags = derive_flags(spec, spec.sender_kind, realized["body"], verdict.get("flags", []))
    if spec.kind == "scam" and not flags:
        return None, "scam_without_visible_flags"
    # A "suspicious" spec that ends up with many concrete red flags is simply a scam.
    verdict_label = "scam" if spec.verdict == "suspicious" and len(flags) >= 3 else spec.verdict
    label = Verdict(
        v=verdict_label, t=spec.category, f=flags, c=confidence(verdict_label, len(flags))
    )
    row = {
        "prompt": build_model_input(realized["body"], realized["sender"]),
        "completion": label.to_compact_json(),
        "meta": {
            "spec_id": spec.id,
            "twin_of": spec.twin_of,
            "lang": spec.lang,
            "category": spec.category,
            "verifier_type_agrees": verdict.get("type") == spec.category,
            "writer": WRITER,
            "verifier": VERIFIER,
            "source": "synthetic-spec-v1",
        },
    }
    return row, "kept"


def estimate(specs: Sequence[Spec]) -> float:
    """Upper-bound credits for writing + verifying, from measured prompt sizes."""
    n_batches = -(-len(specs) // BATCH)
    w_in = (len(writer_instructions()) + 3000) // 2  # chars -> tokens, generous
    v_in = (len(verifier_instructions()) + 4000) // 2
    per_batch = cost(WRITER, w_in, 2500) + cost(VERIFIER, v_in, 800)
    return n_batches * per_batch


def _chunks(seq: Sequence[Spec], n: int) -> List[Sequence[Spec]]:
    """Batches of one language each: mixed-language batches drift into English."""
    out: List[Sequence[Spec]] = []
    for lang in sorted({s.lang for s in seq}):
        same = [s for s in seq if s.lang == lang]
        out.extend(same[i : i + n] for i in range(0, len(same), n))
    return out


def run(specs: Sequence[Spec], llm: HostedLLM, seed: int = 11, workers: int = 6) -> Dict[str, int]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    w_instr, v_instr = writer_instructions(), verifier_instructions()
    stats: Dict[str, int] = {}
    rejected: List[Dict[str, Any]] = []

    lock = threading.Lock()
    progress = {"write": 0, "verify": 0}

    def bump(key: str, n: int = 1) -> None:
        with lock:
            stats[key] = stats.get(key, 0) + n

    def tick(phase: str, total: int) -> None:
        with lock:
            progress[phase] += 1
            done = progress[phase]
        if done % 25 == 0 or done == total:
            print(f"[{phase}] {done}/{total} batches", file=sys.stderr, flush=True)

    def write(batch: Sequence[Spec]) -> List[Tuple[Spec, Dict[str, str]]]:
        try:
            res = llm.complete(
                WRITER, w_instr, batch_prompt(batch), temperature=0.9, max_output_tokens=4000
            )
        except BudgetExceededError:
            raise
        except Exception as e:  # one failed call must not sink the run; re-run resumes from cache
            bump("writer_call_failed", len(batch))
            print(f"writer call failed: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
            return []
        finally:
            tick("write", n_write)
        texts = {d["id"]: str(d.get("text", "")) for d in parse_json_array(res.text)}
        out = []
        for s in batch:
            # Per-spec RNG: the same spec always gets the same link and sender, so a
            # re-run sends identical checker inputs and reuses every cached check.
            spec_rng = random.Random(f"{seed}:{s.id}")
            r = realize(s, texts[s.id], spec_rng) if s.id in texts else None
            if r is None:
                stats["writer_failed"] = stats.get("writer_failed", 0) + 1
            elif not language_ok(s.lang, r["body"]):
                stats["wrong_language"] = stats.get("wrong_language", 0) + 1
                rejected.append({"reason": "wrong_language", "spec": s.as_dict(), **r})
            else:
                out.append((s, r))
        return out

    write_batches = _chunks(specs, BATCH)
    n_write = len(write_batches)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        written = [x for part in pool.map(write, write_batches) for x in part]

    def verify(
        group: List[Tuple[Spec, Dict[str, str]]],
    ) -> List[Tuple[Spec, Dict[str, str], Optional[Dict[str, Any]]]]:
        items = [{"id": s.id, "input": build_model_input(r["body"], r["sender"])} for s, r in group]
        try:
            res = llm.complete(
                VERIFIER,
                v_instr,
                json.dumps(items, ensure_ascii=False),
                temperature=0.0,
                max_output_tokens=1500,
            )
        except BudgetExceededError:
            raise
        except Exception as e:
            print(f"verifier call failed: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
            return [(s, r, FAILED) for s, r in group]
        finally:
            tick("verify", n_verify)
        verdicts = {d["id"]: d for d in parse_json_array(res.text)}
        return [(s, r, verdicts.get(s.id)) for s, r in group]

    groups = [written[i : i + BATCH] for i in range(0, len(written), BATCH)]
    n_verify = len(groups)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        checked = [x for part in pool.map(verify, groups) for x in part]
    # Failed checks (rate limits, dropped connections) are retried in slower passes
    # instead of being thrown away.
    for attempt in range(1, 4):
        failed = [(s, r) for s, r, v in checked if v is FAILED]
        if not failed:
            break
        print(f"retry pass {attempt}: {len(failed)} rows", file=sys.stderr, flush=True)
        time.sleep(10 * attempt)
        retry_groups = [failed[i : i + BATCH] for i in range(0, len(failed), BATCH)]
        n_verify = len(retry_groups)
        progress["verify"] = 0
        with ThreadPoolExecutor(max_workers=max(2, workers // (2 * attempt))) as pool:
            redone = {
                s.id: (s, r, v) for part in pool.map(verify, retry_groups) for s, r, v in part
            }
        checked = [redone.get(s.id, (s, r, v)) for s, r, v in checked]
    checked = [(s, r, None if v is FAILED else v) for s, r, v in checked]

    kept_f = (OUT_DIR / "train.jsonl").open("a", encoding="utf-8")
    review_f = (OUT_DIR / "review.jsonl").open("a", encoding="utf-8")
    try:
        for spec, realized, verdict in checked:
            row, reason = assemble(spec, realized, verdict)
            key = "kept" if row else reason.split(":")[0]
            stats[key] = stats.get(key, 0) + 1
            if row:
                kept_f.write(json.dumps(row, ensure_ascii=False) + "\n")
            else:
                review = {"reason": reason, "spec": spec.as_dict(), **realized, "verifier": verdict}
                review_f.write(json.dumps(review, ensure_ascii=False) + "\n")
        for rej in rejected:
            review_f.write(json.dumps(rej, ensure_ascii=False) + "\n")
    finally:
        kept_f.close()
        review_f.close()
    return stats


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.datagen.generate")
    p.add_argument("--per-scam", type=int, required=True, help="specs per scam category")
    p.add_argument("--extra-legit", type=int, default=0, help="extra specs per legit category")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--workers", type=int, default=6, help="parallel API calls")
    p.add_argument("--topup-phones", type=int, default=0,
                   help="instead of the main set, generate N legit specs per category that contain a phone number")  # fmt: skip
    p.add_argument("--langs", default="", help="comma-separated subset of languages, for debugging")
    p.add_argument("--confirm", action="store_true", help="actually spend credits")
    args = p.parse_args(argv)

    specs = (
        build_phone_topup(args.topup_phones)
        if args.topup_phones
        else build_specs(args.per_scam, args.extra_legit, seed=args.seed)
    )
    if args.langs:
        wanted = set(args.langs.split(","))
        specs = [s for s in specs if s.lang in wanted]
    cov = coverage(specs)
    langs: Dict[str, int] = {}
    for (_, lang), n in cov.items():
        langs[lang] = langs.get(lang, 0) + n
    print(f"specs: {len(specs)}  (scam {sum(s.kind == 'scam' for s in specs)}, "
          f"legit {sum(s.kind == 'legit' for s in specs)})  languages: {langs}")  # fmt: skip
    print(f"worst-case cost: {estimate(specs):.3f} credits  (writer {WRITER}, verifier {VERIFIER})")
    if not args.confirm:
        print("dry run: nothing was sent. Add --confirm to generate.")
        return 0

    from shield.adaption_ops import get_client

    if WRITER not in PRICES or VERIFIER not in PRICES:
        raise SystemExit("writer/verifier price missing from PRICES")
    client = get_client().with_options(max_retries=6, timeout=180)
    stats = run(specs, HostedLLM(client), workers=args.workers)
    print("result:", json.dumps(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
