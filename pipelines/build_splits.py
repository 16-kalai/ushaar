"""Deduplicate generated rows and split them into train/dev without leakage.

    python -m pipelines.build_splits --in data/interim/gen/train.jsonl --out data/processed

Leakage rules:
- A scam and its legitimate twin always land in the same split (grouped by twin id).
  Otherwise the dev set would contain the near-copy of a training message.
- Near-duplicates (MinHash over character 5-grams, Jaccard >= 0.8) are removed
  before splitting, keeping the first occurrence.
- The split is a pure function of the group id (a hash), so it is stable when rows
  are added later: an existing row never moves between train and dev.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple

from pipelines.datagen.langcheck import foreign_script

NUM_PERM = 64
BANDS = 16  # 16 bands x 4 rows: pairs above ~0.8 Jaccard almost always share a band
SHINGLE = 5
_MASK = (1 << 64) - 1


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[0-9]", "0", text.lower())).strip()


def shingles(text: str, k: int = SHINGLE) -> Set[int]:
    t = _norm(text)
    if len(t) <= k:
        return {_h(t)}
    return {_h(t[i : i + k]) for i in range(len(t) - k + 1)}


def _h(s: str, seed: int = 0) -> int:
    return int.from_bytes(
        hashlib.blake2b(s.encode(), digest_size=8, salt=seed.to_bytes(8, "little")).digest(),
        "little",
    )


_PERMS = [(_h("a", i) | 1, _h("b", i)) for i in range(NUM_PERM)]


def minhash(sh: Set[int]) -> Tuple[int, ...]:
    return tuple(min(((a * x + b) & _MASK) for x in sh) for a, b in _PERMS)


def jaccard(a: Set[int], b: Set[int]) -> float:
    return len(a & b) / len(a | b) if a or b else 1.0


def dedup(texts: Sequence[str], threshold: float = 0.8) -> List[int]:
    """Indices of rows to keep (first occurrence of each near-duplicate cluster)."""
    rows = BANDS and NUM_PERM // BANDS
    sh = [shingles(t) for t in texts]
    buckets: Dict[Tuple[int, Tuple[int, ...]], List[int]] = {}
    kept: List[int] = []
    for i, s in enumerate(sh):
        sig = minhash(s)
        keys = [(b, sig[b * rows : (b + 1) * rows]) for b in range(BANDS)]
        candidates = {j for k in keys for j in buckets.get(k, [])}
        if any(jaccard(s, sh[j]) >= threshold for j in candidates):
            continue
        kept.append(i)
        for k in keys:
            buckets.setdefault(k, []).append(i)
    return kept


def is_known_bad(row: Dict[str, Any]) -> bool:
    """Rows hit by a generator bug fixed later (v1 used india.gov.in as a fallback link
    for non-government senders such as hospitals). Kept here so old data stays clean."""
    return "domain=india.gov.in" in str(row["prompt"]) and row["meta"]["category"] != "govt_info"


def group_id(row: Dict[str, Any]) -> str:
    meta = row["meta"]
    return str(meta.get("twin_of") or meta["spec_id"])


SENDER_DROPOUT_PCT = 25


def without_sender(prompt: str, group: str, pct: int = SENDER_DROPOUT_PCT) -> str:
    """Remove the <sender> line for a stable pct of groups (both twins together).

    Messages shared into the app (e.g. WhatsApp forwards) have no sender, so the model
    must also judge from text and links alone and must not lean on the sender only.
    """
    bucket = int(hashlib.sha256(f"sender:{group}".encode()).hexdigest(), 16) % 100
    if bucket >= pct or not prompt.startswith("<sender>"):
        return prompt
    return prompt.split("\n", 1)[1] if "\n" in prompt else prompt


# Flags the model can only know from the <sender> line. When dropout removes that
# line, these flags must leave the target too, or the model learns to invent them.
SENDER_FLAGS = frozenset({"personal_number_sender"})


def drop_sender_flags(completion: str) -> str:
    """Remove sender-derived flags from a target, keeping the canonical serialisation."""
    target = json.loads(completion)
    kept = [f for f in target["f"] if f not in SENDER_FLAGS]
    if kept == target["f"]:
        return completion
    target["f"] = kept
    return json.dumps(target, ensure_ascii=False, separators=(",", ":"))


def split_of(group: str, dev_pct: int = 10) -> str:
    return "dev" if int(hashlib.sha256(group.encode()).hexdigest(), 16) % 100 < dev_pct else "train"


def message_text(row: Dict[str, Any]) -> str:
    p = str(row["prompt"])
    return p.split("<msg>", 1)[1].split("</msg>", 1)[0] if "<msg>" in p else p


def build(
    rows: Iterable[Dict[str, Any]], dev_pct: int = 10
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, int]]:
    rows = list(rows)
    before = len(rows)
    rows = [r for r in rows if not is_known_bad(r)]
    after_bad = len(rows)
    # Writers occasionally leak letters from other scripts (Cyrillic, CJK) into Hindi or
    # Tamil text; such a message is not something a real phone would receive.
    rows = [r for r in rows if not foreign_script(message_text(r))]
    keep = dedup([message_text(r) for r in rows])
    stats = {
        "input": before,
        "known_bad_removed": before - after_bad,
        "foreign_script_removed": after_bad - len(rows),
        "near_duplicates_removed": len(rows) - len(keep),
    }
    out: Dict[str, List[Dict[str, Any]]] = {"train": [], "dev": []}
    for i in keep:
        r = rows[i]
        prompt = without_sender(r["prompt"], group_id(r))
        completion = r["completion"]
        if prompt != r["prompt"]:
            completion = drop_sender_flags(completion)
        flat = {
            "id": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16],
            "prompt": prompt,
            "completion": completion,
            "lang": r["meta"]["lang"],
            "category": r["meta"]["category"],
            "verdict": json.loads(r["completion"])["v"],
            "group": group_id(r),
        }
        out[split_of(flat["group"], dev_pct)].append(flat)
    stats.update({k: len(v) for k, v in out.items()})
    return out, stats


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.build_splits")
    p.add_argument("--in", dest="inp", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--dev-pct", type=int, default=10)
    args = p.parse_args()
    rows = [json.loads(x) for x in Path(args.inp).read_text("utf-8").splitlines() if x.strip()]
    splits, stats = build(rows, args.dev_pct)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, items in splits.items():
        with (out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
    stats_by = {
        name: {
            "verdict": dict(Counter(r["verdict"] for r in items)),
            "lang": dict(Counter(r["lang"] for r in items)),
        }
        for name, items in splits.items()
    }
    report = {"stats": stats, "by_split": stats_by}
    (out / "split_report.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
