"""Load and validate the label taxonomy (shield/resources/taxonomy.yaml).

The taxonomy is the contract shared by data generation, training, evaluation and
the Android app, so it is validated strictly at load time and cached.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import Dict, FrozenSet, Literal, Mapping

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

Kind = Literal["scam", "legit"]
VERDICTS: FrozenSet[str] = frozenset({"scam", "suspicious", "safe"})


class Category(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    kind: Kind
    desc: str


class Taxonomy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int
    verdicts: Dict[str, str]
    categories: Dict[str, Category]
    flags: Dict[str, str]

    @field_validator("verdicts")
    @classmethod
    def _verdicts_exact(cls, v: Dict[str, str]) -> Dict[str, str]:
        if set(v) != VERDICTS:
            raise ValueError(f"verdicts must be exactly {sorted(VERDICTS)}")
        return v

    @field_validator("categories", "flags")
    @classmethod
    def _ids_are_snake_case(cls, v: Mapping[str, object]) -> Mapping[str, object]:
        for key in v:
            if not key.replace("_", "").isalnum() or not key.islower():
                raise ValueError(f"id {key!r} must be lower snake_case")
        return v

    @property
    def scam_types(self) -> FrozenSet[str]:
        return frozenset(k for k, c in self.categories.items() if c.kind == "scam")

    @property
    def legit_types(self) -> FrozenSet[str]:
        return frozenset(k for k, c in self.categories.items() if c.kind == "legit")

    def allowed_types(self, verdict: str) -> FrozenSet[str]:
        """Category ids that are consistent with a verdict."""
        if verdict == "safe":
            return self.legit_types
        if verdict in ("scam", "suspicious"):
            return self.scam_types
        raise ValueError(f"unknown verdict {verdict!r}")


@lru_cache(maxsize=1)
def load_taxonomy() -> Taxonomy:
    text = resources.files("shield.resources").joinpath("taxonomy.yaml").read_text("utf-8")
    return Taxonomy.model_validate(yaml.safe_load(text))
