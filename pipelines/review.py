"""Human review of benchmark labels, with a record of who decided what.

    python -m pipelines.review todo  --data data/benchmark/challenge_v1.jsonl
    # fill the "Your answer" column in data/benchmark/challenge_v1_todo.md, then:
    python -m pipelines.review apply --data data/benchmark/challenge_v1.jsonl

Answers (case-insensitive) in the "Your answer" column:
    ok / y / yes      the gold label is right
    scam / safe / suspicious   the gold label is wrong; this is the right verdict
    drop              ambiguous or unrealistic; leave it out of scoring
    (blank)           not reviewed yet; the row stays "needs_review"

Every decision is written back into the row ("review", "reviewed_on", and the old
label when it changed), so a score can always say how many labels a human checked.
Rows marked drop stay in the file for the record but are skipped by evaluation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from shield.schema import Verdict, parse_verdict
from shield.taxonomy import load_taxonomy

OK = {"ok", "y", "yes", "correct"}
VERDICTS = {"scam", "safe", "suspicious"}
_ROW_RE = re.compile(r"^\|\s*`?([0-9a-f]{16})`?\s*\|")


def todo_path(data: Path) -> Path:
    return data.with_name(data.stem + "_todo.md")


def load(data: Path) -> List[Dict[str, Any]]:
    return [json.loads(x) for x in data.read_text("utf-8").splitlines() if x.strip()]


def save(data: Path, rows: List[Dict[str, Any]]) -> None:
    tmp = data.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    tmp.replace(data)  # atomic: a crash never leaves a half-written benchmark


def todo_sheet(rows: List[Dict[str, Any]]) -> str:
    pending = [r for r in rows if r.get("review") == "needs_review"]
    pending.sort(key=lambda r: (r["lang"], r["slice"]))
    lines = [
        f"# Label review: {len(pending)} messages",
        "",
        "Fill the last column for each row: **ok** if the gold label is right, or the right",
        "label (**scam** / **safe** / **suspicious**), or **drop** if the message is ambiguous or",
        "unrealistic. Leave it blank if you have not checked it. Then tell Claude to apply it.",
        "",
        "| ID | Lang | Slice | Gold | Second model said | Message | Your answer |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in pending:
        msg = re.sub(r"\s+", " ", r["prompt"]).replace("|", "/")
        said = (r.get("checker_reason") or "-").replace("|", "/")
        lines.append(
            f"| `{r['id']}` | {r['lang']} | {r['slice']} | **{r['verdict']}** | {said} | {msg} |  |"
        )
    return "\n".join(lines) + "\n"


def parse_answers(sheet: str) -> Dict[str, str]:
    """{row id: answer} for every row with a non-empty answer."""
    out: Dict[str, str] = {}
    for line in sheet.splitlines():
        m = _ROW_RE.match(line.strip())
        if not m:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        answer = cells[-1].strip("* ").lower() if cells else ""
        if answer:
            out[m.group(1)] = answer
    return out


def relabel(row: Dict[str, Any], verdict: str) -> Verdict:
    """New gold label for a corrected row. Keeps the type when it fits the new verdict."""
    tax = load_taxonomy()
    old = parse_verdict(row["completion"])
    t = row["category"] if row["category"] in tax.allowed_types(verdict) else (
        "other_safe" if verdict == "safe" else "other_scam")  # fmt: skip
    flags = [] if verdict == "safe" or old is None else list(old.f)
    return Verdict(v=verdict, t=t, f=flags, c=0.95 if verdict == "safe" else 0.9)


def apply(rows: List[Dict[str, Any]], answers: Dict[str, str], today: Optional[str] = None
          ) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:  # fmt: skip
    today = today or dt.date.today().isoformat()
    by_id = {r["id"]: r for r in rows}
    unknown = sorted(set(answers) - set(by_id))
    if unknown:
        raise ValueError(f"answers for unknown ids: {unknown[:5]}")
    bad = sorted({a for a in answers.values() if a not in OK | VERDICTS | {"drop"}})
    if bad:
        raise ValueError(f"unrecognised answers {bad}; use ok, scam, safe, suspicious or drop")
    stats = {"confirmed": 0, "corrected": 0, "dropped": 0}
    for rid, ans in answers.items():
        r = by_id[rid]
        r["reviewed_on"] = today
        if ans in OK or ans == r["verdict"]:
            r["review"] = "human_ok"
            stats["confirmed"] += 1
        elif ans == "drop":
            r["review"] = "human_drop"
            stats["dropped"] += 1
        else:
            r["previous_completion"] = r["completion"]
            r["completion"] = relabel(r, ans).to_compact_json()
            r["verdict"] = ans
            r["review"] = "human_fixed"
            stats["corrected"] += 1
    stats["still_needs_review"] = sum(r.get("review") == "needs_review" for r in rows)
    return rows, stats


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.review")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("todo", "apply"):
        s = sub.add_parser(name)
        s.add_argument("--data", type=Path, required=True)
    args = p.parse_args(argv)
    rows = load(args.data)
    sheet = todo_path(args.data)
    if args.cmd == "todo":
        sheet.write_text(todo_sheet(rows), "utf-8")
        print(f"wrote {sheet} ({sum(r.get('review') == 'needs_review' for r in rows)} rows)")
        return 0
    answers = parse_answers(sheet.read_text("utf-8"))
    rows, stats = apply(rows, answers)
    save(args.data, rows)
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
