"""Score any model on a split with the same metrics, and compare runs.

    python -m pipelines.evaluate run --predictor majority
    python -m pipelines.evaluate run --predictor rules
    python -m pipelines.evaluate run --predictor tfidf
    python -m pipelines.evaluate run --predictor hosted --model gemma-4-31b-it  # dry run
    python -m pipelines.evaluate run --predictor hosted --model gemma-4-31b-it --confirm
    python -m pipelines.evaluate run --predictor file --outputs preds.jsonl --name runA
    python -m pipelines.evaluate compare --a tfidf --b runA
    python -m pipelines.evaluate table

Every run writes data/eval/<split>/<name>/{predictions.jsonl,report.json}. Predictions
are kept out of git (they will include real messages once the benchmark exists).

Predictors:
- majority: always "safe". The floor; shows what accuracy alone hides.
- rules: warns from link and sender features only, like a link-checker app.
- tfidf: character n-gram TF-IDF + logistic regression trained on the train split.
  A strong cheap baseline; the fine-tuned model has to beat it to justify itself.
- hosted: a large hosted model, zero-shot, through Adaption's Responses API. Default
  gemma-4-31b-it, which neither wrote nor checked our data (qwen3.5-397b wrote it,
  deepseek-v4-flash verified it), so it is not grading its own homework.
- file: outputs produced elsewhere (llama.cpp on the phone build, an Adaption
  deployment), as JSONL lines {"id": ..., "output": "<raw model text>"}.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from shield.adaption_ops import STAGE_BUDGETS, CreditLedger
from shield.evaluation import Example, paired_compare, report, score_outputs
from shield.taxonomy import load_taxonomy

DATA_DIR = Path("data/processed")
EVAL_DIR = Path("data/eval")
DEFAULT_HOSTED = "gemma-4-31b-it"
HOSTED_STAGE = "baseline_judge"

Predictor = Callable[[Sequence[Example]], Dict[str, str]]


def load_rows(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]


def load_examples(path: Path) -> List[Example]:
    """Rows a human reviewer dropped (ambiguous or unrealistic) are not scored."""
    return [Example.from_row(r) for r in load_rows(path) if r.get("review") != "human_drop"]


def _verdict_json(v: str, t: str, f: Sequence[str] = (), c: float = 0.5) -> str:
    return json.dumps({"v": v, "t": t, "f": list(f), "c": round(c, 2)}, separators=(",", ":"))


# --------------------------------------------------------------------- baselines


def predict_majority(examples: Sequence[Example]) -> Dict[str, str]:
    out = _verdict_json("safe", "other_safe", c=0.5)
    return {ex.id: out for ex in examples}


_LINK_FLAGS = {
    "lookalike": "lookalike_link",
    "shortener": "shortened_link",
    "odd_domain": "odd_domain",
    "apk": "apk_download",
}


def _lines(prompt: str, tag: str) -> List[str]:
    return re.findall(rf"<{tag}>(.*?)</{tag}>", prompt, flags=re.S)


def predict_rules(examples: Sequence[Example]) -> Dict[str, str]:
    """Warn only on link and sender signals, never on wording."""
    out: Dict[str, str] = {}
    for ex in examples:
        flags: List[str] = []
        for link in _lines(ex.prompt, "link"):
            parts = [p.strip().split("=")[0] for p in link.split(";")]
            flags += [flag for key, flag in _LINK_FLAGS.items() if key in parts]
        senders = _lines(ex.prompt, "sender")
        personal = any(s in ("personal mobile number", "international number") for s in senders)
        has_link = bool(_lines(ex.prompt, "link"))
        if personal and has_link:
            flags.append("personal_number_sender")
        flags = list(dict.fromkeys(flags))[:6]
        if any(f != "personal_number_sender" for f in flags):
            out[ex.id] = _verdict_json("scam", "other_scam", flags, 0.8)
        elif flags:
            out[ex.id] = _verdict_json("suspicious", "other_scam", flags, 0.6)
        else:
            out[ex.id] = _verdict_json("safe", "other_safe", c=0.6)
    return out


def make_tfidf(train_path: Path) -> Predictor:
    """Fit on the train split; predicts the joint (verdict, type) label."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    rows = load_rows(train_path)
    labels = []
    for r in rows:
        target = json.loads(r["completion"])
        labels.append(f"{target['v']}|{target['t']}")
    model = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True),
        LogisticRegression(max_iter=2000, C=4.0),
    )
    model.fit([r["prompt"] for r in rows], labels)

    def predict(examples: Sequence[Example]) -> Dict[str, str]:
        probs = model.predict_proba([ex.prompt for ex in examples])
        classes = list(model.classes_)
        out: Dict[str, str] = {}
        for ex, p in zip(examples, probs):
            best = max(range(len(classes)), key=lambda i: p[i])
            v, t = classes[best].split("|", 1)
            out[ex.id] = _verdict_json(v, t, c=float(p[best]))
        return out

    return predict


# --------------------------------------------------------------------- hosted model


def hosted_instructions() -> str:
    tax = load_taxonomy()
    types = "\n".join(f"- {k} ({c.kind}): {c.desc}" for k, c in tax.categories.items())
    flags = "\n".join(f"- {k}: {d}" for k, d in tax.flags.items())
    verdicts = "\n".join(f"- {k}: {d}" for k, d in tax.verdicts.items())
    return (
        "You check SMS messages received in India for scams. The input has the message in "
        "<msg>, and may have the sender kind in <sender> and facts about each link in <link> "
        "(domain, official=<brand> if it is that brand's real domain, lookalike=<brand>, "
        "shortener, odd_domain, apk). Phone numbers are masked as [PHONE] or [TOLLFREE].\n\n"
        f"Verdicts:\n{verdicts}\n\nTypes (scam types go with scam/suspicious, legit types "
        f"only with safe):\n{types}\n\nRed flags (none for safe):\n{flags}\n\n"
        'Reply with exactly one JSON object and nothing else: {"v":"<verdict>","t":"<type>",'
        '"f":["<flag>",...],"c":<confidence 0-1>}. At most 6 flags.'
    )


def _first_json_object(text: str) -> str:
    """Hosted baselines get one leniency the phone model does not: code fences or
    chatter around the JSON are stripped. Documented in the report."""
    m = re.search(r"\{.*\}", text, flags=re.S)
    return m.group(0) if m else text


def estimate_hosted(model: str, examples: Sequence[Example], max_out: int = 120) -> float:
    from pipelines.datagen.llm import cost

    instr = len(hosted_instructions())
    tokens_in = sum((instr + len(ex.prompt)) // 2 for ex in examples)  # worst case ~2 chars/token
    return cost(model, tokens_in, max_out * len(examples))


def make_hosted(model: str, workers: int = 6) -> Predictor:
    from pipelines.datagen.llm import HostedLLM
    from shield.adaption_ops import get_client

    llm = HostedLLM(get_client(), stage=HOSTED_STAGE)
    instructions = hosted_instructions()

    def one(ex: Example) -> str:
        try:
            res = llm.complete(model, instructions, ex.prompt, temperature=0.0,
                               max_output_tokens=120)  # fmt: skip
            return _first_json_object(res.text)
        except Exception as e:  # one failed call must not sink the run; it scores as invalid
            print(f"[hosted] {ex.id}: {type(e).__name__}", file=sys.stderr)
            return ""

    def predict(examples: Sequence[Example]) -> Dict[str, str]:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            outs = list(pool.map(one, examples))
        return {ex.id: o for ex, o in zip(examples, outs)}

    return predict


def load_file_outputs(path: Path) -> Dict[str, str]:
    return {str(r["id"]): str(r.get("output", "")) for r in load_rows(path)}


# --------------------------------------------------------------------- run / compare


def run_dir(split: str, name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise ValueError(f"run name {name!r} must be letters, digits, dot, dash or underscore")
    return EVAL_DIR / split / name


def save_run(split: str, name: str, examples: Sequence[Example], outputs: Dict[str, str],
             meta: Dict[str, Any]) -> Dict[str, Any]:  # fmt: skip
    scored = score_outputs(examples, outputs)
    rep = {"name": name, "split": split, **meta, **report(scored)}
    d = run_dir(split, name)
    d.mkdir(parents=True, exist_ok=True)
    with (d / "predictions.jsonl").open("w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps({"id": ex.id, "output": outputs.get(ex.id, "")},
                               ensure_ascii=False) + "\n")  # fmt: skip
    (d / "report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), "utf-8")
    return rep


def _pct(x: Optional[float]) -> str:
    return "-" if x is None else f"{100 * x:.1f}"


def summary_line(rep: Dict[str, Any]) -> str:
    o = rep["overall"]
    ci = rep["ci95"]["warn_f1"]
    return (
        f"{rep['name']}: warn F1 {_pct(o['warn_f1'])} [{_pct(ci[0])}-{_pct(ci[1])}], "
        f"recall {_pct(o['recall'])}, false alarms {_pct(o['false_alarm_rate'])}, "
        f"verdict acc {_pct(o['verdict_accuracy'])}, valid {_pct(o['valid_rate'])} "
        f"(usable {_pct(o.get('usable_rate'))}), "
        f"twin pairs {_pct(rep['twins']['pair_accuracy'])}"
    )


def table(split: str) -> str:
    reps = [
        json.loads(p.read_text("utf-8")) for p in sorted((EVAL_DIR / split).glob("*/report.json"))
    ]
    reps.sort(key=lambda r: -(r["overall"]["warn_f1"] or 0))
    langs = sorted({lang for r in reps for lang in r["by_lang"]})
    head = ["Model", "Warn F1 (95% CI)", "Scams caught", "False alarms", "Verdict acc",
            "Valid JSON (strict)",
        "Usable by app", "Twin pairs", *[f"F1 {lang}" for lang in langs]]  # fmt: skip
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in reps:
        o, ci = r["overall"], r["ci95"]["warn_f1"]
        cells = [
            r["name"],
            f"{_pct(o['warn_f1'])} ({_pct(ci[0])}-{_pct(ci[1])})",
            _pct(o["recall"]),
            _pct(o["false_alarm_rate"]),
            _pct(o["verdict_accuracy"]),
            _pct(o["valid_rate"]),
            _pct(o.get("usable_rate")),
            _pct(r["twins"]["pair_accuracy"]),
            *[_pct(r["by_lang"].get(lang, {}).get("warn_f1")) for lang in langs],
        ]
        lines.append("| " + " | ".join(cells) + " |")
    n = reps[0]["n"] if reps else 0
    return f"Split `{split}`, {n} messages. Percentages.\n\n" + "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.evaluate")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument(
        "--predictor", required=True, choices=["majority", "rules", "tfidf", "hosted", "file"]
    )
    r.add_argument("--split", default="dev")
    r.add_argument("--data", type=Path, help="override the split file (e.g. the real benchmark)")
    r.add_argument("--name", help="run name (default: predictor name, or hosted model id)")
    r.add_argument("--model", default=DEFAULT_HOSTED)
    r.add_argument("--outputs", type=Path, help="JSONL of {id, output} for --predictor file")
    r.add_argument("--confirm", action="store_true", help="allow paid hosted calls")
    r.add_argument("--limit", type=int, help="score only the first N examples (smoke test)")
    c = sub.add_parser("compare")
    c.add_argument("--a", required=True)
    c.add_argument("--b", required=True)
    c.add_argument("--split", default="dev")
    c.add_argument("--data", type=Path, help="override the split file")
    t = sub.add_parser("table")
    t.add_argument("--split", default="dev")
    args = p.parse_args(argv)

    if args.cmd == "table":
        text = table(args.split)
        (EVAL_DIR / args.split).mkdir(parents=True, exist_ok=True)
        (EVAL_DIR / args.split / "LEADERBOARD.md").write_text(text, "utf-8")
        print(text)
        return 0

    if args.cmd == "compare":
        data = args.data or DATA_DIR / f"{args.split}.jsonl"
        examples = load_examples(data)
        a = score_outputs(
            examples, load_file_outputs(run_dir(args.split, args.a) / "predictions.jsonl")
        )
        b = score_outputs(
            examples, load_file_outputs(run_dir(args.split, args.b) / "predictions.jsonl")
        )
        print(json.dumps({"a": args.a, "b": args.b, **paired_compare(a, b)}, indent=2))
        return 0

    data = args.data or DATA_DIR / f"{args.split}.jsonl"
    examples = load_examples(data)[: args.limit] if args.limit else load_examples(data)
    meta: Dict[str, Any] = {"predictor": args.predictor, "data": str(data)}
    if args.predictor == "majority":
        outputs = predict_majority(examples)
    elif args.predictor == "rules":
        outputs = predict_rules(examples)
    elif args.predictor == "tfidf":
        train = DATA_DIR / "train.jsonl"
        outputs = make_tfidf(train)(examples)
        meta["train"] = str(train)
    elif args.predictor == "file":
        if not args.outputs:
            p.error("--predictor file needs --outputs")
        outputs = load_file_outputs(args.outputs)
        meta["outputs"] = str(args.outputs)
    else:
        est = estimate_hosted(args.model, examples)
        left = STAGE_BUDGETS[HOSTED_STAGE] - CreditLedger().committed_by_stage().get(
            HOSTED_STAGE, 0.0
        )
        print(f"{args.model} on {len(examples)} messages: at most {est:.3f} credits "
              f"(stage {HOSTED_STAGE!r} has {left:.2f} left)")  # fmt: skip
        if not args.confirm:
            print("dry run: add --confirm to run it")
            return 0
        outputs = make_hosted(args.model)(examples)
        meta.update(
            {"model": args.model, "note": "zero-shot; JSON extracted from surrounding text"}
        )
    name = args.name or (args.model if args.predictor == "hosted" else args.predictor)
    rep = save_run(args.split, name, examples, outputs, meta)
    print(summary_line(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
