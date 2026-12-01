"""Make realistic senders and links for a spec, deterministically from a seed.

The link is inserted by us, never written by the LLM, so its features (and the
label flags that depend on them) are exact. Phone numbers are fake and never
reach the model input (see SenderInfo.to_prompt).
"""

from __future__ import annotations

import random
import string
from typing import Dict

HEADER_CODES: Dict[str, str] = {
    "SBI": "SBIINB", "HDFC Bank": "HDFCBK", "ICICI Bank": "ICICIT", "Axis Bank": "AXISBK",
    "Kotak": "KOTAKB", "PNB": "PNBSMS", "Canara Bank": "CANBNK", "Bank of Baroda": "BOBTXN",
    "Indian Bank": "INDBNK", "IOB": "IOBCHN", "Union Bank": "UNIONB", "Paytm": "PAYTMB",
    "PhonePe": "PHONPE", "Amazon": "AMAZON", "Flipkart": "FLPKRT", "India Post": "INPOST",
    "Income Tax": "ITDEFL", "UIDAI": "UIDAIG", "Parivahan": "PARIVN", "EPFO": "EPFOHO",
    "Cybercrime": "CYBRDT", "Jio": "JIOINF", "Airtel": "AIRTEL", "Vi": "VIINFO", "BSNL": "BSNLIN",
    "TNEB/TANGEDCO": "TNEBIL", "BESCOM": "BESCOM", "Tata Power": "TPDDLT", "Zomato": "ZOMATO",
    "Swiggy": "SWIGGY", "Myntra": "MYNTRA", "hospital": "APOLLO", "school": "SCHOOL",
    "service centre": "SRVCEN",
}  # fmt: skip

OFFICIAL: Dict[str, str] = {
    "SBI": "onlinesbi.sbi", "HDFC Bank": "hdfcbank.com", "ICICI Bank": "icicibank.com",
    "Axis Bank": "axisbank.com", "Kotak": "kotak.com", "PNB": "pnbindia.in",
    "Canara Bank": "canarabank.com", "Bank of Baroda": "bankofbaroda.in",
    "Indian Bank": "indianbank.in", "IOB": "iob.in", "Union Bank": "unionbankofindia.co.in",
    "Paytm": "paytm.com", "PhonePe": "phonepe.com", "Amazon": "amazon.in", "Flipkart": "flipkart.com",
    "India Post": "indiapost.gov.in", "Income Tax": "incometax.gov.in", "UIDAI": "uidai.gov.in",
    "Parivahan": "parivahan.gov.in", "EPFO": "epfindia.gov.in", "Cybercrime": "cybercrime.gov.in",
    "Jio": "jio.com", "Airtel": "airtel.in", "Vi": "myvi.in", "BSNL": "bsnl.co.in",
    "TNEB/TANGEDCO": "tnebltd.gov.in", "BESCOM": "bescom.co.in", "Tata Power": "tatapower-ddl.com",
    "Zomato": "zomato.com", "Swiggy": "swiggy.com", "Myntra": "myntra.com",
}  # fmt: skip

# Realistic paths per message type (government sites don't have "/offers").
OFFICIAL_PATHS: Dict[str, list[str]] = {
    "bank_marketing": ["offers", "personal-loans", "cards"],
    "commercial_promo": ["offers", "sale", "deals"],
    "govt_info": ["services", "status", "track"],
    "delivery_update": ["track", "orders"],
    "utility_bill": ["billing", "pay-bill"],
    "telecom_service": ["recharge", "plans"],
    "bank_transaction": ["help", "support"],
    "otp_genuine": ["help", "security"],
}

SCAM_WORDS = ["kyc", "update", "verify", "reward", "help", "secure", "login", "refund", "care",
              "points", "pay", "online", "service", "support", "alert", "portal"]  # fmt: skip
ODD_TLDS = ["top", "xyz", "live", "icu", "click", "shop", "online", "site", "vip", "info", "cc"]
FREE_HOSTS = ["vercel.app", "netlify.app", "web.app", "pages.dev", "github.io", "weebly.com"]
SHORTENERS = ["bit.ly", "tinyurl.com", "cutt.ly", "rb.gy", "is.gd", "shorturl.at"]
GENERIC_WORDS = ["rewards", "offer", "claim", "win", "jobs", "earn", "loan", "invest", "scheme"]


def _slug(rng: random.Random, n: int = 5) -> str:
    return "".join(rng.choices(string.ascii_letters + string.digits, k=n))


def _brand_token(brand: str) -> str:
    official = OFFICIAL.get(brand)
    if official:
        return official.split(".")[0].replace("online", "")
    return "".join(ch for ch in brand.lower() if ch.isalpha())[:10] or "secure"


def _typo(word: str, rng: random.Random) -> str:
    if len(word) < 5:
        return word + rng.choice(["s", "-in", "1"])
    i = rng.randrange(1, len(word) - 1)
    op = rng.choice(["swap", "drop", "double", "homoglyph"])
    if op == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2 :]
    if op == "drop":
        return word[:i] + word[i + 1 :]
    if op == "double":
        return word[:i] + word[i] + word[i:]
    return word.replace("o", "0", 1) if "o" in word else word.replace("i", "1", 1)


APK_NAMES = {
    "traffic_challan": ["eChallan", "RTO_Challan", "Parivahan"],
    "reward_points": ["Reward", "Points_Redeem", "YONO_Reward"],
    "loan_offer": ["InstantLoan", "Loan_Apply", "CashNow"],
    "utility_disconnect": ["Bill_Update", "Electricity_Pay", "Bijli"],
}


def make_link(kind: str, brand: str, rng: random.Random, category: str = "") -> str:
    tok = _brand_token(brand)
    word = rng.choice(SCAM_WORDS)
    if kind == "none":
        return ""
    if kind == "official":
        domain = OFFICIAL.get(brand)
        if domain is None:
            raise ValueError(f"no official domain for {brand!r}; specs must not ask for one")
        path = rng.choice(OFFICIAL_PATHS.get(category, ["help", "app"]))
        return f"https://{domain}/{path}"
    if kind == "lookalike":
        style = rng.choice(["hyphen", "concat", "typo"])
        host = {"hyphen": f"{tok}-{word}", "concat": f"{tok}{word}", "typo": _typo(tok, rng)}[style]
        tld = rng.choice(["in", "com", "co.in", *ODD_TLDS])
        return f"{rng.choice(['', 'https://', 'http://'])}{host}.{tld}/{_slug(rng, 4)}"
    if kind == "shortener":
        return f"{rng.choice(['', 'https://'])}{rng.choice(SHORTENERS)}/{_slug(rng)}"
    if kind == "free_hosting":
        return f"https://{tok}-{word}.{rng.choice(FREE_HOSTS)}/{_slug(rng, 4)}"
    if kind == "odd_tld":
        return f"{rng.choice(GENERIC_WORDS)}-{word}.{rng.choice(ODD_TLDS)}/{_slug(rng, 4)}"
    if kind == "apk":
        host = f"{tok}-{word}.{rng.choice(ODD_TLDS)}"
        name = rng.choice(APK_NAMES.get(category, ["Update", "Support", "Verify"]))
        return f"http://{host}/{name}.apk"
    raise ValueError(f"unknown link kind {kind!r}")


def make_sender(kind: str, brand: str, category: str, rng: random.Random) -> str:
    if kind == "dlt_header":
        suffix = {"otp_genuine": "T", "bank_transaction": "T", "govt_info": "G",
                  "commercial_promo": "P", "bank_marketing": "P"}.get(category, "S")  # fmt: skip
        prefix = rng.choice(["VM", "VK", "AD", "JD", "BP", "JM", "AX", "TX"])
        return f"{prefix}-{HEADER_CODES.get(brand, 'INFOSM')}-{suffix}"
    if kind == "header":  # unregistered look-alike header, as scammers use
        return (HEADER_CODES.get(brand, "ALERTS")[:4] + _slug(rng, 2)).upper()
    if kind == "in_mobile":
        return f"+91 {rng.choice('6789')}{''.join(rng.choices(string.digits, k=9))}"
    if kind == "intl_number":
        return f"+{rng.choice(['63', '84', '855', '92', '977'])}{''.join(rng.choices(string.digits, k=9))}"
    raise ValueError(f"unknown sender kind {kind!r}")
