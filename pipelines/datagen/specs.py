"""Spec-first data design: decide the label BEFORE any text is written.

Each `Spec` fixes the category, language, sender, brand, link and cues. An LLM
then writes a message that matches it. The label therefore comes from the spec,
not from a model's opinion: it is correct by construction, and coverage of every
(category x language) cell is controlled exactly.

Contrastive twins: every scam spec gets a legitimate twin about the same brand
and topic (a real HDFC message next to a fake HDFC one). The model can then only
separate them by the true signals (sender, link, what is being asked), not by
topic words such as "KYC" or "reward", which also appear in real messages. This
targets the false-alarm rate, the metric that decides whether people keep the app.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from pipelines.datagen.senders_links import OFFICIAL
from shield.taxonomy import load_taxonomy

# Languages and target share of the dataset.
LANGS: Dict[str, float] = {
    "en": 0.24,
    "hi-Latn": 0.20,  # Hinglish
    "hi": 0.14,
    "ta": 0.14,
    "ta-Latn": 0.16,  # Tanglish
    "mixed": 0.12,  # English sentences with Hindi/Tamil words
}

BANKS = ["SBI", "HDFC Bank", "ICICI Bank", "Axis Bank", "Kotak", "PNB", "Canara Bank",
         "Bank of Baroda", "Indian Bank", "IOB", "Union Bank"]  # fmt: skip
WALLETS = ["Paytm", "PhonePe"]
GOVT = ["Income Tax", "UIDAI", "Parivahan", "EPFO", "Cybercrime"]
TELCOS = ["Jio", "Airtel", "Vi", "BSNL"]
SHOPS = ["Amazon", "Flipkart"]


@dataclass(frozen=True)
class CategoryRecipe:
    brands: Tuple[str, ...]
    senders: Tuple[str, ...]  # dlt_header | header | in_mobile | intl_number
    links: Tuple[str, ...]  # none | official | lookalike | shortener | free_hosting | odd_tld | apk
    cues: Tuple[str, ...]  # text red flags the writer must include (scam) or avoid (legit)
    twin: Optional[str] = None  # legit category used for the contrastive twin


SCAM: Dict[str, CategoryRecipe] = {
    "fake_kyc": CategoryRecipe(tuple(BANKS + WALLETS), ("in_mobile", "header", "intl_number"),
        ("lookalike", "shortener", "free_hosting", "odd_tld"),
        ("urgency", "block_or_cut_threat", "asks_personal_data", "impersonates_authority"),
        "bank_marketing"),
    "utility_disconnect": CategoryRecipe(("TNEB/TANGEDCO", "electricity board", "gas agency"),
        ("in_mobile", "header"), ("none", "shortener", "apk"),
        ("urgency", "block_or_cut_threat", "call_or_whatsapp_number", "impersonates_authority"),
        "utility_bill"),
    "parcel_delivery": CategoryRecipe(("India Post", "courier service"), ("in_mobile", "intl_number", "header"),
        ("lookalike", "free_hosting", "odd_tld", "shortener"),
        ("urgency", "asks_payment", "impersonates_authority"), "delivery_update"),
    "traffic_challan": CategoryRecipe(("Parivahan", "RTO", "traffic police"), ("in_mobile", "header"),
        ("apk", "lookalike", "shortener"),
        ("urgency", "asks_payment", "impersonates_authority"), "govt_info"),
    "reward_points": CategoryRecipe(tuple(BANKS[:6]), ("in_mobile", "header"),
        ("apk", "lookalike", "shortener"),
        ("urgency", "too_good_to_be_true", "asks_personal_data"), "bank_marketing"),
    "fake_govt_scheme": CategoryRecipe(("PM scheme", "Government of India", "state government"),
        ("in_mobile", "header"), ("shortener", "odd_tld", "free_hosting"),
        ("too_good_to_be_true", "urgency", "impersonates_authority"), "govt_info"),
    "lottery_prize": CategoryRecipe(("KBC", "lucky draw", "Jio", "Amazon"), ("in_mobile", "intl_number"),
        ("none", "shortener", "odd_tld"),
        ("too_good_to_be_true", "asks_payment", "call_or_whatsapp_number"), "commercial_promo"),
    "job_task": CategoryRecipe(("HR team", "YouTube tasks", "Amazon"), ("in_mobile", "intl_number"),
        ("none", "shortener"), ("unsolicited_income", "too_good_to_be_true", "call_or_whatsapp_number"),
        "personal_chat"),
    "loan_offer": CategoryRecipe(("instant loan app", "finance company"), ("in_mobile", "header"),
        ("apk", "shortener", "odd_tld"), ("too_good_to_be_true", "urgency", "asks_personal_data"),
        "bank_marketing"),
    "investment_trading": CategoryRecipe(("stock tips group", "crypto platform", "IPO advisor"),
        ("in_mobile", "intl_number"), ("shortener", "odd_tld", "none"),
        ("too_good_to_be_true", "call_or_whatsapp_number", "urgency"), "commercial_promo"),
    "tax_refund": CategoryRecipe(("Income Tax",), ("in_mobile", "header"),
        ("lookalike", "shortener", "odd_tld"),
        ("asks_personal_data", "impersonates_authority", "urgency"), "govt_info"),
    "sim_telecom_block": CategoryRecipe(tuple(TELCOS) + ("TRAI", "DoT"), ("in_mobile", "intl_number"),
        ("none", "shortener"),
        ("block_or_cut_threat", "urgency", "call_or_whatsapp_number", "impersonates_authority"),
        "telecom_service"),
    "legal_threat": CategoryRecipe(("CBI", "Mumbai Police", "customs", "court"), ("in_mobile", "intl_number"),
        ("none",), ("block_or_cut_threat", "impersonates_authority", "call_or_whatsapp_number", "urgency"),
        "govt_info"),
    "otp_account_takeover": CategoryRecipe(tuple(BANKS[:4] + WALLETS), ("in_mobile",), ("none",),
        ("asks_otp_or_pin", "urgency", "impersonates_authority"), "otp_genuine"),
    "impersonation_personal": CategoryRecipe(("son", "daughter", "friend", "boss"), ("in_mobile",), ("none",),
        ("urgency", "asks_payment"), "personal_chat"),
    "upi_collect_refund": CategoryRecipe(tuple(WALLETS) + ("Amazon", "Flipkart"), ("in_mobile",),
        ("none", "shortener"), ("receive_needs_pin", "asks_otp_or_pin", "too_good_to_be_true"),
        "bank_transaction"),
}  # fmt: skip

# Legit categories need no recipe for cues: they must contain none.
LEGIT_BRANDS: Dict[str, Tuple[str, ...]] = {
    "bank_transaction": tuple(BANKS + WALLETS),
    "otp_genuine": tuple(BANKS + WALLETS + SHOPS),
    "bank_marketing": tuple(BANKS),
    "delivery_update": tuple(SHOPS) + ("India Post",),
    "utility_bill": ("TNEB/TANGEDCO", "BESCOM", "Tata Power"),
    "govt_info": tuple(GOVT),
    "telecom_service": tuple(TELCOS),
    "commercial_promo": tuple(SHOPS) + ("Zomato", "Swiggy", "Myntra"),
    "personal_chat": ("friend", "family member"),
    "appointment_reminder": ("hospital", "school", "service centre"),
    "other_safe": ("various",),
}


@dataclass(frozen=True)
class Spec:
    id: str
    kind: str  # scam | legit
    verdict: str  # scam | suspicious | safe
    category: str
    lang: str
    brand: str
    sender_kind: str
    link_kind: str
    cues: Tuple[str, ...] = field(default_factory=tuple)
    twin_of: Optional[str] = None
    phone: str = ""  # "" | "tollfree" | "mobile": a number the message legitimately gives
    style: str = ""  # extra writing instruction for targeted specs (v2); "" for v1 specs

    def as_dict(self) -> Dict[str, object]:
        return asdict(self)


def _spec_id(*parts: object) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:16]


def _pick_lang(rng: random.Random) -> str:
    return rng.choices(list(LANGS), weights=list(LANGS.values()))[0]


def _scam_spec(cat: str, i: int, rng: random.Random, seed: int) -> Spec:
    r = SCAM[cat]
    # About one in five scam specs is a weaker, "suspicious" case with fewer cues.
    suspicious = rng.random() < 0.2
    n_cues = 1 if suspicious else rng.randint(2, len(r.cues))
    cues = tuple(sorted(rng.sample(r.cues, n_cues)))
    return Spec(
        id=_spec_id(seed, cat, i),
        kind="scam",
        verdict="suspicious" if suspicious else "scam",
        category=cat,
        lang=_pick_lang(rng),
        brand=rng.choice(r.brands),
        sender_kind=rng.choice(r.senders),
        # Suspicious cases carry weak evidence: no link, or only a shortened one.
        link_kind=rng.choice([k for k in r.links if k in ("none", "shortener")] or ["none"])
        if suspicious
        else rng.choice(r.links),
        cues=cues,
    )


def _legit_spec(cat: str, i: int, rng: random.Random, seed: int, *, brand: Optional[str] = None,
                lang: Optional[str] = None, twin_of: Optional[str] = None) -> Spec:  # fmt: skip
    personal = cat in ("personal_chat",)
    # Draw order (lang, brand, link) must stay fixed: changing it changes every spec
    # and therefore every cached writer call.
    lang_value = lang or _pick_lang(rng)
    brand_name = brand or rng.choice(LEGIT_BRANDS[cat])
    return Spec(
        id=_spec_id(seed, cat, i, twin_of),
        kind="legit",
        verdict="safe",
        category=cat,
        lang=lang_value,
        brand=brand_name,
        sender_kind="in_mobile" if personal else "dlt_header",
        link_kind=_legit_link(personal, brand_name, rng),
        twin_of=twin_of,
    )


def _legit_link(personal: bool, brand: str, rng: random.Random) -> str:
    if personal:
        return "none"
    kind = rng.choice(("none", "none", "official"))
    # Only brands with a known official site get a link; inventing one for a hospital
    # or service centre produced unrealistic messages in v1 (75 rows were removed).
    return kind if kind == "none" or brand in OFFICIAL else "none"


def build_specs(per_scam_category: int, extra_legit_per_category: int, seed: int = 7) -> List[Spec]:
    """Balanced specs: N per scam category, each with a same-brand legit twin,
    plus extra legit specs per legit category (real traffic is mostly legit)."""
    tax = load_taxonomy()
    missing = set(SCAM) ^ (tax.scam_types - {"other_scam"})
    if missing:
        raise ValueError(f"recipes and taxonomy disagree on scam types: {sorted(missing)}")
    if set(LEGIT_BRANDS) != tax.legit_types:
        raise ValueError("legit recipe table and taxonomy disagree")

    rng = random.Random(seed)
    specs: List[Spec] = []
    for cat in sorted(SCAM):
        for i in range(per_scam_category):
            s = _scam_spec(cat, i, rng, seed)
            specs.append(s)
            twin_cat = SCAM[cat].twin or "other_safe"
            twin_brand = s.brand if s.brand in LEGIT_BRANDS[twin_cat] else None
            specs.append(_legit_spec(twin_cat, i, rng, seed, brand=twin_brand, lang=s.lang,
                                     twin_of=s.id))  # fmt: skip
    for cat in sorted(LEGIT_BRANDS):
        for i in range(extra_legit_per_category):
            specs.append(_legit_spec(cat, 10_000 + i, rng, seed))
    return specs


# Top-up after v1 analysis: every phone number was in a scam, a shortcut real SMS
# would punish (banks print 1800 helplines; delivery agents give mobile numbers).
PHONE_TOPUP: Dict[str, str] = {
    "bank_transaction": "tollfree",
    "bank_marketing": "tollfree",
    "otp_genuine": "tollfree",
    "utility_bill": "tollfree",
    "telecom_service": "tollfree",
    "govt_info": "tollfree",
    "delivery_update": "mobile",
    "appointment_reminder": "mobile",
    "personal_chat": "mobile",
}


def build_phone_topup(per_category: int, seed: int = 99) -> List[Spec]:
    rng = random.Random(seed)
    out: List[Spec] = []
    for cat in sorted(PHONE_TOPUP):
        for i in range(per_category):
            base = _legit_spec(cat, 20_000 + i, rng, seed)
            out.append(
                Spec(**{**base.as_dict(), "id": _spec_id(seed, "phone", cat, i),
                        "phone": PHONE_TOPUP[cat], "cues": ()})  # type: ignore[arg-type]
            )  # fmt: skip
    return out


def coverage(specs: Sequence[Spec]) -> Dict[Tuple[str, str], int]:
    out: Dict[Tuple[str, str], int] = {}
    for s in specs:
        out[(s.category, s.lang)] = out.get((s.category, s.lang), 0) + 1
    return out
