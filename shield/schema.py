"""The model's output contract and a strict parser for it.

The on-device model emits one compact JSON object, verdict first, e.g.::

    {"v":"scam","t":"fake_kyc","f":["urgency","lookalike_link"],"c":0.94}

Short keys keep generation to a few tokens on budget phones. Anything that does
not parse and validate is treated as a model failure (counted in evaluation as
"JSON validity"), never silently repaired into a verdict.
"""

from __future__ import annotations

import json
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from shield.taxonomy import load_taxonomy

VerdictLabel = Literal["scam", "suspicious", "safe"]
MAX_FLAGS = 6


class Verdict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    v: VerdictLabel
    t: str
    f: List[str] = Field(default_factory=list, max_length=MAX_FLAGS)
    c: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _consistent_with_taxonomy(self) -> Verdict:
        tax = load_taxonomy()
        if self.t not in tax.allowed_types(self.v):
            raise ValueError(f"type {self.t!r} is not allowed with verdict {self.v!r}")
        unknown = [x for x in self.f if x not in tax.flags]
        if unknown:
            raise ValueError(f"unknown flags {unknown}")
        if len(set(self.f)) != len(self.f):
            raise ValueError("duplicate flags")
        if self.v == "safe" and self.f:
            raise ValueError("a safe verdict carries no red flags")
        return self

    def to_compact_json(self) -> str:
        """Canonical training-target serialisation (stable key order, no spaces)."""
        return json.dumps(
            {"v": self.v, "t": self.t, "f": list(self.f), "c": round(self.c, 2)},
            ensure_ascii=False,
            separators=(",", ":"),
        )


def parse_verdict(text: str) -> Optional[Verdict]:
    """Parse raw model output. Returns None if it is not exactly one valid verdict."""
    stripped = text.strip()
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return None
    try:
        return Verdict.model_validate(json.loads(stripped))
    except (json.JSONDecodeError, ValidationError):
        return None


def parse_for_app(text: str) -> Optional[Verdict]:
    """The decoding rule the phone app uses (and evaluation scores).

    The verdict decides the warning, so a valid verdict is never thrown away because
    of a detail the user does not act on:
    - output must be one JSON object with a valid "v", else None (no warning);
    - a type that does not fit the verdict becomes other_scam / other_safe;
    - unknown or duplicate flags are dropped, safe verdicts carry none, at most 6;
    - a missing or out-of-range confidence becomes 0.5.
    Strict format compliance is reported separately via parse_verdict.
    """
    strict = parse_verdict(text)
    if strict is not None:
        return strict
    stripped = text.strip()
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return None
    try:
        raw = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict) or raw.get("v") not in ("scam", "suspicious", "safe"):
        return None
    tax = load_taxonomy()
    v = raw["v"]
    t = raw.get("t")
    if t not in tax.allowed_types(v):
        t = "other_safe" if v == "safe" else "other_scam"
    f_raw = raw.get("f")
    flags_in: List[Any] = f_raw if isinstance(f_raw, list) else []
    flags = (
        []
        if v == "safe"
        else list(dict.fromkeys(f for f in flags_in if f in tax.flags))[:MAX_FLAGS]
    )
    c = raw.get("c")
    conf = float(c) if isinstance(c, (int, float)) and 0.0 <= float(c) <= 1.0 else 0.5
    return Verdict(v=v, t=t, f=flags, c=conf)
