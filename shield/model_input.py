"""Build the exact text the model sees. Training, evaluation and the app share it.

Format (kept short so budget phones prefill it fast):

    <sender>VM-HDFCBK-S (registered header; dlt=S)</sender>
    <msg>...</msg>
    <link>domain=hdfc-kyc.top; lookalike=hdfcbank.com; odd_domain</link>

A message with several links gets one <link> line per link, up to MAX_LINKS.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

from shield.link_features import analyze_text, classify_sender

MAX_MSG_CHARS = 480  # roughly 128 tokens for Latin script; Indic is trimmed by tokens later
MAX_LINKS = 3

# Phone numbers inside the text, including privacy-masked ones (98XXXXXX10), become
# [PHONE] (mobile) or [TOLLFREE] (1800/1860) in training and on the phone alike: the
# model needs to know what kind of number is there, never which number.
_TOLLFREE_RE = re.compile(r"(?<![\w/])(?:1800|1860)[\s-]?\d{3}[\s-]?\d{3,4}(?![\w/])")
_PHONE_RE = re.compile(r"(?<![\w/])(?:\+?\d{1,3}[\s-]?)?[6-9][\dXx*]{4}[\s-]?[\dXx*]{5}(?![\w/])")


def normalize_message(text: str) -> str:
    """NFC-normalise, drop zero-width and control characters, collapse whitespace."""
    text = unicodedata.normalize("NFC", text)
    text = "".join(
        ch
        for ch in text
        if ch in "\n\t"
        or unicodedata.category(ch) not in ("Cc", "Cf")
        # ZWNJ/ZWJ change how Indic scripts render, so they are kept.
        or ch in ("\N{ZERO WIDTH NON-JOINER}", "\N{ZERO WIDTH JOINER}")
    )
    text = " ".join(text.split())
    # Toll-free helplines are what real organisations publish; a personal mobile number
    # in an "official" message is a scam signal. The two are masked differently.
    text = _TOLLFREE_RE.sub("[TOLLFREE]", text)
    return _PHONE_RE.sub("[PHONE]", text)


def build_model_input(body: str, sender: Optional[str] = None) -> str:
    msg = normalize_message(body)
    links = analyze_text(msg)[:MAX_LINKS]
    if len(msg) > MAX_MSG_CHARS:
        msg = msg[: MAX_MSG_CHARS - 1] + "…"
    lines = []
    if sender:
        lines.append(f"<sender>{classify_sender(sender).to_prompt()}</sender>")
    lines.append(f"<msg>{msg}</msg>")
    lines.extend(f"<link>{lf.to_prompt()}</link>" for lf in links)
    return "\n".join(lines)


# The chat turn the model was fine-tuned on (Qwen 3.5 template, thinking turned off).
# Verified on 7 Dec 2026 against both the Hugging Face template and llama-server's
# /apply-template for the shipped GGUF. The app builds the same string.
CHAT_PREFIX = "<|im_start|>user\n"
CHAT_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def chat_prompt(model_input: str) -> str:
    return CHAT_PREFIX + model_input + CHAT_SUFFIX
