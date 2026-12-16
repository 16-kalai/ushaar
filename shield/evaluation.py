"""Scoring for scam-detector outputs: one function used for every model we compare.

What the numbers mean for a user:
- "warn" = the app shows a warning (verdict scam or suspicious). This is the decision
  that matters on the phone, so the headline metrics are about warn vs no-warn.
- recall: share of scam messages the app warns about (missed scams cost money).
- false_alarm_rate: share of genuine messages it wrongly warns about (too many and
  people turn the app off).
- Predictions are decoded with the app's rule (shield.schema.parse_for_app): a valid
  verdict is acted on even if the type or a flag is not in the taxonomy. Output with no
  valid verdict counts as "no warning", the worst case for the user.
- valid_rate: share of outputs that are exactly one valid verdict under the STRICT
  schema (format compliance). usable_rate: share the app can act on.

Twins: a scam and its genuine "safe twin" (same brand, same language) share a group.
`pair_accuracy` counts groups where every message in the group is handled right, so
a model that flags a brand name instead of the actual scam signs scores badly.

Confidence intervals resample whole groups (twins together), because twins are not
independent examples. Bootstrap is seeded, so reports are reproducible.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from shield.schema import Verdict, parse_for_app, parse_verdict

INVALID = "invalid"
WARN_VERDICTS = frozenset({"scam", "suspicious"})
VERDICT_ORDER = ("scam", "suspicious", "safe", INVALID)


@dataclass(frozen=True)
class Example:
    id: str
    prompt: str
    gold: Verdict
    lang: str
    category: str
    group: str
    slice: str = ""  # challenge-set slice, e.g. "calm_scam"; empty for ordinary splits

    @property
    def gold_warn(self) -> bool:
        return self.gold.v in WARN_VERDICTS

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Example:
        gold = parse_verdict(str(row["completion"]))
        if gold is None:
            raise ValueError(f"row {row.get('id')!r} has an invalid gold completion")
        return cls(
            id=str(row["id"]),
            prompt=str(row["prompt"]),
            gold=gold,
            lang=str(row["lang"]),
            category=str(row["category"]),
            group=str(row["group"]),
            slice=str(row.get("slice") or ""),
        )


@dataclass(frozen=True)
class Scored:
    """One example with its parsed prediction (None when the output was invalid)."""

    ex: Example
    pred: Optional[Verdict]  # decoded with the app rule
    strict_ok: bool = True  # output passed the strict schema as written

    @property
    def pred_label(self) -> str:
        return self.pred.v if self.pred else INVALID

    @property
    def pred_warn(self) -> bool:
        return self.pred is not None and self.pred.v in WARN_VERDICTS

    @property
    def warn_correct(self) -> bool:
        return self.pred_warn == self.ex.gold_warn


def _ratio(num: float, den: float) -> Optional[float]:
    return num / den if den else None


def _f1(p: Optional[float], r: Optional[float]) -> Optional[float]:
    if p is None or r is None or p + r == 0:
        return None if p is None or r is None else 0.0
    return 2 * p * r / (p + r)


@dataclass(frozen=True)
class Counts:
    """Additive counts, so group-level counts can be summed during bootstrap."""

    n: int = 0
    valid: int = 0  # strict schema
    usable: int = 0  # app rule found a valid verdict
    verdict_correct: int = 0
    tp: int = 0  # scam warned
    fn: int = 0  # scam missed
    fp: int = 0  # genuine warned (false alarm)
    tn: int = 0  # genuine passed

    def __add__(self, o: Counts) -> Counts:
        return Counts(*(a + b for a, b in zip(self.astuple(), o.astuple())))

    def astuple(self) -> Tuple[int, ...]:
        return (
            self.n,
            self.valid,
            self.usable,
            self.verdict_correct,
            self.tp,
            self.fn,
            self.fp,
            self.tn,
        )

    @classmethod
    def of(cls, s: Scored) -> Counts:
        g, p = s.ex.gold_warn, s.pred_warn
        return cls(
            n=1,
            valid=int(s.strict_ok and s.pred is not None),
            usable=int(s.pred is not None),
            verdict_correct=int(s.pred_label == s.ex.gold.v),
            tp=int(g and p),
            fn=int(g and not p),
            fp=int(not g and p),
            tn=int(not g and not p),
        )

    def metrics(self) -> Dict[str, Optional[float]]:
        precision = _ratio(self.tp, self.tp + self.fp)
        recall = _ratio(self.tp, self.tp + self.fn)
        return {
            "valid_rate": _ratio(self.valid, self.n),
            "usable_rate": _ratio(self.usable, self.n),
            "verdict_accuracy": _ratio(self.verdict_correct, self.n),
            "warn_accuracy": _ratio(self.tp + self.tn, self.n),
            "precision": precision,
            "recall": recall,
            "warn_f1": _f1(precision, recall),
            "false_alarm_rate": _ratio(self.fp, self.fp + self.tn),
        }


def score_outputs(examples: Sequence[Example], outputs: Mapping[str, str]) -> List[Scored]:
    """Pair each example with its decoded output. A missing output counts as invalid."""
    out = []
    for ex in examples:
        raw = outputs.get(ex.id, "")
        out.append(Scored(ex, parse_for_app(raw), strict_ok=parse_verdict(raw) is not None))
    return out


def _total(scored: Iterable[Scored]) -> Counts:
    total = Counts()
    for s in scored:
        total = total + Counts.of(s)
    return total


def _by(scored: Sequence[Scored], key: str) -> Dict[str, Dict[str, Any]]:
    buckets: Dict[str, List[Scored]] = defaultdict(list)
    for s in scored:
        buckets[str(getattr(s.ex, key))].append(s)
    out: Dict[str, Dict[str, Any]] = {}
    for k in sorted(buckets):
        c = _total(buckets[k])
        out[k] = {"n": c.n, **c.metrics()}
    return out


def _confusion(scored: Sequence[Scored]) -> Dict[str, Dict[str, int]]:
    m: Dict[str, Dict[str, int]] = {g: {p: 0 for p in VERDICT_ORDER} for g in VERDICT_ORDER[:3]}
    for s in scored:
        m[s.ex.gold.v][s.pred_label] += 1
    return m


def _type_accuracy(scored: Sequence[Scored]) -> Optional[float]:
    """Of scams the model warned about, how often it named the right scam type."""
    hits = [s for s in scored if s.ex.gold_warn and s.pred_warn]
    return _ratio(sum(s.pred is not None and s.pred.t == s.ex.gold.t for s in hits), len(hits))


def _flag_scores(scored: Sequence[Scored]) -> Dict[str, Optional[float]]:
    """Micro P/R/F1 of red flags on scams the model warned about (the 'why' shown to users)."""
    tp = fp = fn = 0
    for s in scored:
        if not (s.ex.gold_warn and s.pred_warn and s.pred is not None):
            continue
        gold, pred = set(s.ex.gold.f), set(s.pred.f)
        tp, fp, fn = tp + len(gold & pred), fp + len(pred - gold), fn + len(gold - pred)
    p, r = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    return {"precision": p, "recall": r, "f1": _f1(p, r)}


def _pair_accuracy(scored: Sequence[Scored]) -> Dict[str, Any]:
    groups: Dict[str, List[Scored]] = defaultdict(list)
    for s in scored:
        groups[s.ex.group].append(s)
    twins = [g for g in groups.values() if {s.ex.gold_warn for s in g} == {True, False}]
    right = sum(all(s.warn_correct for s in g) for g in twins)
    return {"pairs": len(twins), "pair_accuracy": _ratio(right, len(twins))}


def _group_counts(scored: Sequence[Scored]) -> List[Counts]:
    groups: Dict[str, Counts] = defaultdict(Counts)
    for s in scored:
        groups[s.ex.group] = groups[s.ex.group] + Counts.of(s)
    return [groups[k] for k in sorted(groups)]


def bootstrap_ci(
    scored: Sequence[Scored],
    metrics: Sequence[str] = ("warn_f1", "recall", "false_alarm_rate", "verdict_accuracy"),
    n_boot: int = 1000,
    seed: int = 13,
    alpha: float = 0.05,
) -> Dict[str, Tuple[Optional[float], Optional[float]]]:
    """Percentile CI from resampling groups with replacement."""
    groups = _group_counts(scored)
    if not groups:
        return {m: (None, None) for m in metrics}
    rng = random.Random(seed)  # noqa: S311 - seeded resampling for reproducible stats, not security
    samples: Dict[str, List[float]] = {m: [] for m in metrics}
    for _ in range(n_boot):
        total = Counts()
        for _g in range(len(groups)):
            total = total + groups[rng.randrange(len(groups))]
        values = total.metrics()
        for m in metrics:
            v = values[m]
            if v is not None:
                samples[m].append(v)
    return {m: _percentiles(sorted(samples[m]), alpha) for m in metrics}


def _percentiles(values: List[float], alpha: float) -> Tuple[Optional[float], Optional[float]]:
    if not values:
        return (None, None)
    lo = values[int((alpha / 2) * (len(values) - 1))]
    hi = values[int((1 - alpha / 2) * (len(values) - 1))]
    return (lo, hi)


def report(scored: Sequence[Scored], n_boot: int = 1000) -> Dict[str, Any]:
    """Full evaluation report as plain JSON-serialisable data."""
    total = _total(scored)
    return {
        "n": total.n,
        "overall": total.metrics(),
        "ci95": {k: list(v) for k, v in bootstrap_ci(scored, n_boot=n_boot).items()},
        "scam_type_accuracy": _type_accuracy(scored),
        "flags": _flag_scores(scored),
        "twins": _pair_accuracy(scored),
        "confusion": _confusion(scored),
        "by_lang": _by(scored, "lang"),
        "by_category": _by(scored, "category"),
        **({"by_slice": _by(scored, "slice")} if any(s.ex.slice for s in scored) else {}),
    }


def paired_compare(
    a: Sequence[Scored],
    b: Sequence[Scored],
    metrics: Sequence[str] = ("warn_f1", "recall", "false_alarm_rate", "verdict_accuracy"),
    n_boot: int = 2000,
    seed: int = 17,
) -> Dict[str, Dict[str, Any]]:
    """Difference B minus A on the same examples, with a paired group bootstrap.

    `p_b_better` is the share of resamples where B beats A (for false_alarm_rate,
    lower is better). Above ~0.95 or below ~0.05 is a difference worth acting on.
    """
    if [s.ex.id for s in a] != [s.ex.id for s in b]:
        raise ValueError("both runs must be scored on the same examples in the same order")
    ga, gb = _group_counts(a), _group_counts(b)
    rng = random.Random(seed)  # noqa: S311 - seeded resampling for reproducible stats, not security
    deltas: Dict[str, List[float]] = {m: [] for m in metrics}
    for _ in range(n_boot):
        ta, tb = Counts(), Counts()
        for _g in range(len(ga)):
            i = rng.randrange(len(ga))
            ta, tb = ta + ga[i], tb + gb[i]
        ma, mb = ta.metrics(), tb.metrics()
        for m in metrics:
            va, vb = ma[m], mb[m]
            if va is not None and vb is not None:
                deltas[m].append(vb - va)
    base_a, base_b = _total(a).metrics(), _total(b).metrics()
    out: Dict[str, Dict[str, Any]] = {}
    for m in metrics:
        ds = sorted(deltas[m])
        lower_is_better = m == "false_alarm_rate"
        better = sum((d < 0) if lower_is_better else (d > 0) for d in ds)
        va, vb = base_a[m], base_b[m]
        out[m] = {
            "a": va,
            "b": vb,
            "delta": None if va is None or vb is None else vb - va,
            "ci95": list(_percentiles(ds, 0.05)),
            "p_b_better": _ratio(better, len(ds)),
        }
    return out
