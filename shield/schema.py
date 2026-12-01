"""The model's output contract and a strict parser for it.

The on-device model emits one compact JSON object, verdict first, e.g.::

    {"v":"scam","t":"fake_kyc","f":["urgency","lookalike_link"],"c":0.94}

Short keys keep generation to a few tokens on budget phones. Anything that does
not parse and validate is treated as a model failure (counted in evaluation as
"JSON validity"), never silently repaired into a verdict.
"""

from __future__ import annotations

import json
from typing import List, Literal, Optional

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
