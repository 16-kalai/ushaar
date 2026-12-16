"""Cheap, deterministic checks that a message is really in the requested language.

The pilot showed writers drifting into English when asked for Tamil or Hindi
script, and into plain English when asked for Tanglish or Hinglish. A blind
scam checker does not notice that, so language is checked here instead.
"""

from __future__ import annotations

import re
import unicodedata

_TAMIL = re.compile("[\u0b80-\u0bff]")
_DEVANAGARI = re.compile("[\u0900-\u097f]")
_LATIN = re.compile(r"[A-Za-z]")
_WORD = re.compile(r"[a-z]+")

# Frequent function words and verb endings in romanised Tamil and Hindi.
TANGLISH = frozenset(
    [
        "naan",
        "nee",
        "neenga",
        "unga",
        "ungal",
        "ungaluku",
        "ungalukku",
        "ungalukk",
        "enna",
        "epdi",
        "enga",
        "inga",
        "anga",
        "illa",
        "illai",
        "irukku",
        "irukken",
        "iruku",
        "irukkum",
        "aagum",
        "aagiduchu",
        "aachu",
        "panni",
        "pannunga",
        "pannu",
        "panna",
        "pannalam",
        "pannikonga",
        "sollunga",
        "sonna",
        "vaanga",
        "ponga",
        "kudunga",
        "anupu",
        "anuppu",
        "inniku",
        "naalaiku",
        "ippo",
        "appo",
        "udane",
        "seekiram",
        "romba",
        "konjam",
        "venum",
        "vendam",
        "paarunga",
        "kitta",
        "la",
        "oda",
        "thaan",
        "dhaan",
        "da",
        "di",
        "pa",
        "ma",
        "amma",
        "appa",
        "anna",
        "akka",
        "thambi",
        "magan",
        "magal",
        "saar",
        "va",
        "vaa",
        "po",
        "poga",
        "pogalama",
        "illana",
        "illaina",
        "mudiyunga",
        "mudinjuthu",
        "kidaikum",
        "kidaikudum",
        "kidaikuthu",
        "nandri",
        "aagidum",
        "aagidu",
        "manikullae",
        "manikku",
        "maalai",
        "kaila",
        "kaidula",
        "inrukku",
        "innaiku",
        "unoda",
        "ungaloda",
        "enoda",
        "pannala",
        "aagala",
        "varuven",
        "iruken",
        "indha",
        "andha",
        "edhuku",
        "sollu",
        "theriyum",
        "theriyala",
    ]
)
HINGLISH = frozenset(
    [
        "aap",
        "aapka",
        "aapki",
        "aapke",
        "aapko",
        "hai",
        "hain",
        "ho",
        "hoga",
        "hogi",
        "karein",
        "kare",
        "karo",
        "kar",
        "kiya",
        "nahi",
        "nahin",
        "kya",
        "kyun",
        "ka",
        "ki",
        "ke",
        "ko",
        "mein",
        "se",
        "abhi",
        "turant",
        "jaldi",
        "warna",
        "yeh",
        "ye",
        "woh",
        "wo",
        "sirf",
        "aaj",
        "kal",
        "raat",
        "bhai",
        "yaar",
        "mera",
        "meri",
        "mere",
        "hum",
        "humara",
        "apna",
        "apne",
        "ji",
        "haan",
        "bhi",
        "diya",
        "liye",
        "gaya",
        "gayi",
        "raha",
        "rahi",
    ]
)

NATIVE = {"ta": _TAMIL, "hi": _DEVANAGARI}
ROMAN = {"ta-Latn": TANGLISH, "hi-Latn": HINGLISH}


def _ratio(pattern: re.Pattern[str], text: str) -> float:
    letters = len(_TAMIL.findall(text)) + len(_DEVANAGARI.findall(text)) + len(_LATIN.findall(text))
    return len(pattern.findall(text)) / letters if letters else 0.0


def _roman_hits(text: str, lexicon: frozenset[str]) -> int:
    return sum(1 for w in _WORD.findall(text.lower()) if w in lexicon)


_ALLOWED_SCRIPTS = ("LATIN", "DEVANAGARI", "TAMIL")


def foreign_script(text: str) -> bool:
    """True if any letter belongs to a script none of our languages uses.

    Caught in the challenge-v2 pilot: a writer produced Tamil with Korean, Hebrew and
    Arabic letters mixed in, which still passed the "mostly Tamil" share test.
    """
    for ch in text:
        if ch.isalpha() and not unicodedata.name(ch, "").startswith(_ALLOWED_SCRIPTS):
            return True
    return False


def language_ok(lang: str, text: str) -> bool:
    if foreign_script(text):
        return False
    if lang in NATIVE:
        # Brand names, amounts and links stay in Latin, so require a clear majority, not 100%.
        return _ratio(NATIVE[lang], text) >= 0.5
    native_share = _ratio(_TAMIL, text) + _ratio(_DEVANAGARI, text)
    if lang in ROMAN:
        return native_share < 0.05 and _roman_hits(text, ROMAN[lang]) >= 2
    if lang == "mixed":
        hits = _roman_hits(text, TANGLISH | HINGLISH)
        return native_share < 0.3 and hits >= 1
    if lang == "en":
        return native_share < 0.05
    raise ValueError(f"unknown lang {lang!r}")
