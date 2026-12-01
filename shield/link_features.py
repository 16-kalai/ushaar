"""Deterministic link and sender features.

These run before the model, both in training-data preparation and on the phone.
They hand the small model facts it cannot reliably work out itself, such as
"this domain imitates hdfcbank.com", and they never touch the network: the
public-suffix list is the snapshot bundled with tldextract, so results are
reproducible and private.

The Android app must produce byte-identical `to_prompt()` strings. The golden
vectors in tests/golden/ are the cross-language contract.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import Dict, FrozenSet, List, Optional, Tuple

import idna
import tldextract
import yaml
from rapidfuzz.distance import Levenshtein

# --- static lists (reviewed quarterly; changes need a model re-export) --------

SHORTENERS: FrozenSet[str] = frozenset(
    """bit.ly bitly.com tinyurl.com goo.gl cutt.ly rb.gy is.gd v.gd shorturl.at
    shorturl.asia tiny.cc ow.ly rebrand.ly s.id t.ly surl.li qrco.de t.co
    shrtco.de urlz.fr u.to clck.ru short.gy bl.ink lnkd.in tinu.be""".split()
)

ODD_TLDS: FrozenSet[str] = frozenset(
    """top xyz live icu click shop online site buzz cyou vip sbs cfd bond cc ws tk
    ml ga cf gq rest lol quest monster autos boats mom uno work support win loan
    review country kim men date party racing stream download link info pw su
    life store fun space today""".split()
)

FREE_HOSTING: Tuple[str, ...] = tuple(
    """vercel.app netlify.app web.app firebaseapp.com pages.dev github.io glitch.me
    ngrok-free.app ngrok.io ngrok.app herokuapp.com onrender.com weebly.com
    wixsite.com blogspot.com 000webhostapp.com azurewebsites.net workers.dev
    replit.app repl.co surge.sh square.site godaddysites.com mystrikingly.com
    webflow.io framer.app framer.website carrd.co jimdosite.com tiiny.site
    sites.google.com forms.gle""".split()
)

# Registries that only verified owners can register under.
TRUSTED_REGISTRIES: Tuple[str, ...] = ("gov.in", "nic.in", "bank.in", "sbi", "mil.in")

# Common Unicode confusables mapped to ASCII (Cyrillic, Greek, Latin variants).
_CONFUSABLES = str.maketrans(
    {
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
        "і": "i", "ј": "j", "ԁ": "d", "ɡ": "g", "ο": "o", "α": "a", "ν": "v",
        "ı": "i", "ӏ": "l", "ѕ": "s", "һ": "h", "κ": "k", "τ": "t", "ʋ": "u",
    }
)  # fmt: skip
_DIGIT_HOMOGLYPHS = str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "4": "a", "7": "t"})

_URL_RE = re.compile(
    r"""
    (?P<scheme>(?:https?|hxxps?)://[^\s<>"']+)
    | (?P<www>\bwww\.[^\s<>"']+)
    | (?P<bare>(?<![@\w.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}
        (?::\d{2,5})?(?:/[^\s<>"']*)?)
    """,
    re.IGNORECASE | re.VERBOSE,
)
_TRAILING_PUNCT = ".,;:!?)]}'\"…"
_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
_SPLIT_RE = re.compile(r"[^a-z]+")

_EXTRACT = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)


# --- brand index ---------------------------------------------------------------


@dataclass(frozen=True)
class _Brand:
    name: str
    primary: str
    domains: Tuple[str, ...]
    tokens: Tuple[str, ...]
    labels: Tuple[str, ...]  # registrable labels of official domains, e.g. "hdfcbank"


@lru_cache(maxsize=1)
def _brands() -> Tuple[_Brand, ...]:
    raw = yaml.safe_load(
        resources.files("shield.resources").joinpath("brands.yaml").read_text("utf-8")
    )
    out: List[_Brand] = []
    for b in raw["brands"]:
        domains = tuple(d.lower() for d in b["domains"])
        labels = tuple(sorted({lbl for d in domains if len(lbl := d.split(".")[0]) >= 5}))
        tokens = tuple(t.lower() for t in b["tokens"])
        if any(len(t) < 3 for t in tokens):
            raise ValueError(f"brand {b['name']}: tokens must be >= 3 chars")
        out.append(_Brand(b["name"], domains[0], domains, tokens, labels))
    return tuple(out)


# --- public API ----------------------------------------------------------------


@dataclass(frozen=True)
class LinkFeatures:
    url: str
    host: str
    registered_domain: str
    suffix: str
    is_shortener: bool = False
    is_ip: bool = False
    is_punycode: bool = False
    is_free_hosting: bool = False
    odd_tld: bool = False
    is_apk: bool = False
    official_brand: Optional[str] = None
    trusted_registry: Optional[str] = None
    lookalike_of: Optional[str] = None

    @property
    def odd_domain(self) -> bool:
        return self.odd_tld or self.is_free_hosting or self.is_ip

    def to_prompt(self) -> str:
        """Compact, stable text for the model. Only true facts are listed."""
        # On shared hosting the registrable domain (vercel.app) hides the telling part.
        shown = self.host if self.is_free_hosting else (self.registered_domain or self.host)
        parts = [f"domain={shown}"]
        if self.official_brand:
            parts.append(f"official={self.official_brand}")
        if self.trusted_registry:
            parts.append(f"registry={self.trusted_registry}")
        if self.lookalike_of:
            parts.append(f"lookalike={self.lookalike_of}")
        for name, flag in (
            ("shortener", self.is_shortener),
            ("odd_domain", self.odd_domain),
            ("apk", self.is_apk),
            ("punycode", self.is_punycode),
        ):
            if flag:
                parts.append(name)
        return "; ".join(parts)


def extract_urls(text: str) -> List[str]:
    """Find links in SMS text, including bare domains like `sbi-kyc.top/u`.

    Bare candidates are kept only when their suffix is a real public suffix, and
    sentence joins such as "blocked.Click here" are rejected.
    """
    found: List[str] = []
    for m in _URL_RE.finditer(text):
        raw = m.group(0).rstrip(_TRAILING_PUNCT)
        if m.lastgroup == "bare":
            host = raw.split("/", 1)[0].split(":", 1)[0]
            has_path = "/" in raw
            last_label_start = m.start() + host.rfind(".") + 1
            # "account.Click" with no path is almost always two sentences.
            if (
                not has_path
                and text[last_label_start].isupper()
                and text[last_label_start - 2].islower()
            ):
                continue
            ext = _EXTRACT(host.lower())
            if not ext.suffix or not ext.domain:
                continue
        if raw and raw not in found:
            found.append(raw)
    return found


def analyze_url(url: str) -> LinkFeatures:
    raw = url.strip()
    lowered = raw.lower()
    if lowered.startswith(("hxxp://", "hxxps://")):
        lowered = "http" + lowered[4:]
    without_scheme = lowered.split("://", 1)[1] if "://" in lowered else lowered
    hostport, _, path = without_scheme.partition("/")
    host = hostport.split("@")[-1].split(":")[0].strip(".")

    is_punycode = any(lbl.startswith("xn--") for lbl in host.split("."))
    display_host = _decode_idna(host) if is_punycode else host

    if _IPV4_RE.match(host):
        return LinkFeatures(raw, host, host, "", is_ip=True, is_apk=_is_apk(path))

    ext = _EXTRACT(host)
    registered = f"{ext.domain}.{ext.suffix}" if ext.suffix else ext.domain
    official = _official_brand(host)
    registry = next((r for r in TRUSTED_REGISTRIES if host == r or host.endswith("." + r)), None)
    if registry and "." in registry and registered == registry:
        # Newer restricted zones (e.g. bank.in) may be missing from the bundled
        # suffix snapshot; keep the owner's label so "x.bank.in" is not "bank.in".
        labels = host.split(".")
        registered = ".".join(labels[-(registry.count(".") + 2) :])
    return LinkFeatures(
        url=raw,
        host=host,
        registered_domain=registered,
        suffix=ext.suffix,
        is_shortener=registered in SHORTENERS or host in SHORTENERS,
        is_punycode=is_punycode,
        is_free_hosting=any(host == d or host.endswith("." + d) for d in FREE_HOSTING),
        odd_tld=ext.suffix.split(".")[-1] in ODD_TLDS,
        is_apk=_is_apk(path),
        official_brand=official,
        trusted_registry=registry,
        lookalike_of=None if (official or registry) else _lookalike(display_host, ext.suffix),
    )


def analyze_text(text: str) -> List[LinkFeatures]:
    return [analyze_url(u) for u in extract_urls(text)]


# --- sender --------------------------------------------------------------------

_DLT_RE = re.compile(r"^[A-Z]{2}-([A-Z0-9]{6})(?:-([STPG]))?$")
_IN_MOBILE_RE = re.compile(r"^(?:\+?91|0)?[6-9]\d{9}$")
_ANY_NUMBER_RE = re.compile(r"^\+?\d{7,15}$")


@dataclass(frozen=True)
class SenderInfo:
    raw: str
    kind: str  # dlt_header | header | in_mobile | intl_number | short_code | email | unknown
    entity: Optional[str] = None
    dlt_category: Optional[str] = None  # S service, T transactional, P promo, G govt
    extra: Dict[str, str] = field(default_factory=dict)

    def to_prompt(self) -> str:
        if self.kind == "dlt_header":
            cat = f"; dlt={self.dlt_category}" if self.dlt_category else ""
            return f"{self.raw} (registered header{cat})"
        if self.kind == "header":
            return f"{self.raw} (unregistered header)"
        # Numbers and emails are never shown raw: the model needs the kind, not the
        # digits. This keeps personal data out of training files and removes any
        # difference between masked training data and real numbers on the phone.
        labels = {
            "in_mobile": "personal mobile number",
            "intl_number": "international number",
            "short_code": "short code",
            "email": "email address",
            "unknown": "unknown sender",
        }
        return labels[self.kind]


def classify_sender(sender: str) -> SenderInfo:
    s = sender.strip()
    # Masked digits (98XXXXXX10, 98******10) count as digits, so privacy-masked
    # training data gets the same features as the real numbers seen on phones.
    compact = re.sub(r"[xX*]", "0", re.sub(r"[\s()-]", "", s)) if re.search(r"\d", s) else s
    upper = s.upper()
    if m := _DLT_RE.match(upper):
        return SenderInfo(s, "dlt_header", entity=m.group(1), dlt_category=m.group(2))
    if "@" in s and "." in s.split("@")[-1]:
        return SenderInfo(s, "email")
    if _IN_MOBILE_RE.match(compact):
        return SenderInfo(s, "in_mobile")
    if compact.isdigit() and 3 <= len(compact) <= 6:
        return SenderInfo(s, "short_code")
    if _ANY_NUMBER_RE.match(compact):
        return SenderInfo(s, "intl_number")
    if re.fullmatch(r"[A-Za-z0-9]{3,11}", s):
        return SenderInfo(s, "header", entity=upper)
    return SenderInfo(s, "unknown")


# --- internals -----------------------------------------------------------------


def _is_apk(path: str) -> bool:
    return path.split("?", 1)[0].split("#", 1)[0].endswith(".apk")


def _decode_idna(host: str) -> str:
    labels = []
    for lbl in host.split("."):
        if lbl.startswith("xn--"):
            try:
                labels.append(idna.decode(lbl))
            except idna.IDNAError:
                labels.append(lbl)
        else:
            labels.append(lbl)
    return ".".join(labels)


def _official_brand(host: str) -> Optional[str]:
    for b in _brands():
        if any(host == d or host.endswith("." + d) for d in b.domains):
            return b.name
    return None


def _lookalike(display_host: str, suffix: str) -> Optional[str]:
    """Return the primary domain of the brand this host imitates, if any."""
    name_part = display_host[: -(len(suffix) + 1)] if suffix else display_host
    ascii_part = name_part.translate(_CONFUSABLES)
    labels = [lbl for lbl in ascii_part.split(".") if lbl]
    pieces = [p for lbl in labels for p in _SPLIT_RE.split(lbl) if p]
    joined = [lbl.replace("-", "") for lbl in labels]

    for b in _brands():
        for tok in b.tokens:
            t = tok.replace("-", "")
            if len(t) >= 4:
                if any(t in j for j in joined):
                    return b.primary
            elif any(p == t or p.startswith(t) or p.endswith(t) for p in pieces):
                return b.primary

    # Typos and homoglyphs: hdfcbamk, paytrn, 1cicibank, flipkаrt.
    for lbl in joined:
        norm = lbl.translate(_DIGIT_HOMOGLYPHS).replace("rn", "m").replace("vv", "w")
        if len(norm) < 5:
            continue
        for b in _brands():
            for target in b.labels:
                limit = 1 if len(target) <= 7 else 2
                if Levenshtein.distance(norm, target, score_cutoff=limit) <= limit:
                    return b.primary
    return None
