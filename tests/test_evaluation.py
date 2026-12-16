from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import pytest

from pipelines import evaluate as ev
from shield.evaluation import (
    Example,
    bootstrap_ci,
    paired_compare,
    report,
    score_outputs,
)
from shield.schema import parse_verdict

SCAM = '{"v":"scam","t":"fake_kyc","f":["urgency","lookalike_link"],"c":0.97}'
SAFE = '{"v":"safe","t":"bank_transaction","f":[],"c":0.95}'


def _ex(i: int, gold: str, group: str, lang: str = "en", prompt: str = "<msg>x</msg>") -> Example:
    v = parse_verdict(gold)
    assert v is not None
    cat = v.t
    return Example(id=f"e{i}", prompt=prompt, gold=v, lang=lang, category=cat, group=group)


def _twins(n: int) -> List[Example]:
    """n scam/safe twin pairs, alternating languages."""
    out = []
    for i in range(n):
        lang = "en" if i % 2 else "ta"
        out.append(_ex(2 * i, SCAM, f"g{i}", lang))
        out.append(_ex(2 * i + 1, SAFE, f"g{i}", lang))
    return out


def _gold_outputs(examples: List[Example]) -> Dict[str, str]:
    return {e.id: e.gold.to_compact_json() for e in examples}


def test_perfect_model_scores_perfectly() -> None:
    exs = _twins(10)
    rep = report(score_outputs(exs, _gold_outputs(exs)), n_boot=50)
    o = rep["overall"]
    assert o["warn_f1"] == 1.0 and o["recall"] == 1.0 and o["false_alarm_rate"] == 0.0
    assert o["valid_rate"] == 1.0 and o["verdict_accuracy"] == 1.0
    assert rep["twins"] == {"pairs": 10, "pair_accuracy": 1.0}
    assert rep["scam_type_accuracy"] == 1.0
    assert rep["flags"]["f1"] == 1.0
    assert set(rep["by_lang"]) == {"en", "ta"}


def test_invalid_or_missing_output_counts_as_no_warning() -> None:
    exs = _twins(2)
    outs = _gold_outputs(exs)
    outs["e0"] = "Sure! Here is the JSON: " + SCAM  # chatter = invalid for the phone model
    del outs["e2"]  # missing
    rep = report(score_outputs(exs, outs), n_boot=20)
    assert rep["overall"]["valid_rate"] == 0.5
    assert rep["overall"]["recall"] == 0.0
    assert rep["confusion"]["scam"]["invalid"] == 2


def test_warn_on_everything_fails_twin_pairs() -> None:
    """A model that flags the brand, not the scam signs, warns on both twins."""
    exs = _twins(10)
    rep = report(score_outputs(exs, {e.id: SCAM for e in exs}), n_boot=20)
    assert rep["overall"]["recall"] == 1.0
    assert rep["overall"]["false_alarm_rate"] == 1.0
    assert rep["twins"]["pair_accuracy"] == 0.0


def test_bootstrap_is_reproducible_and_brackets_the_estimate() -> None:
    exs = _twins(40)
    outs = _gold_outputs(exs)
    for i in range(0, 80, 8):  # miss some scams
        outs[f"e{i}"] = SAFE
    scored = score_outputs(exs, outs)
    a = bootstrap_ci(scored, n_boot=200)
    assert a == bootstrap_ci(scored, n_boot=200)
    point = report(scored, n_boot=10)["overall"]["recall"]
    lo, hi = a["recall"]
    assert lo is not None and hi is not None and lo <= point <= hi


def test_paired_compare_detects_the_better_run() -> None:
    exs = _twins(40)
    good = _gold_outputs(exs)
    bad = dict(good)
    for i in range(0, 80, 4):
        bad[f"e{i}"] = SAFE  # misses half the scams
    res = paired_compare(score_outputs(exs, bad), score_outputs(exs, good), n_boot=300)
    assert res["recall"]["delta"] == pytest.approx(0.5)
    assert res["recall"]["p_b_better"] is not None and res["recall"]["p_b_better"] > 0.95


def test_paired_compare_rejects_different_examples() -> None:
    a = score_outputs(_twins(2), {})
    b = score_outputs(list(reversed(_twins(2))), {})
    with pytest.raises(ValueError):
        paired_compare(a, b)


def test_rules_baseline_uses_links_and_sender_only() -> None:
    gold = parse_verdict(SAFE)
    assert gold is not None

    def mk(i: int, prompt: str) -> Example:
        return Example(f"r{i}", prompt, gold, "en", "bank_transaction", f"g{i}")

    exs = [
        mk(
            0,
            "<msg>Update KYC sbi-kyc.top/a</msg>\n<link>domain=sbi-kyc.top; lookalike=sbi; odd_domain</link>",
        ),
        mk(
            1,
            "<sender>personal mobile number</sender>\n<msg>see x.com</msg>\n<link>domain=x.com</link>",
        ),
        mk(2, "<msg>Pay at sbi.co.in</msg>\n<link>domain=sbi.co.in; official=sbi</link>"),
        mk(3, "<msg>URGENT your account is blocked, share OTP</msg>"),
    ]
    out = {k: parse_verdict(v) for k, v in ev.predict_rules(exs).items()}
    assert all(v is not None for v in out.values())  # every rule output is a valid verdict
    assert out["r0"] and out["r0"].v == "scam" and "lookalike_link" in out["r0"].f
    assert out["r1"] and out["r1"].v == "suspicious"
    assert out["r2"] and out["r2"].v == "safe"
    assert out["r3"] and out["r3"].v == "safe"  # wording alone is invisible to rules


def test_majority_outputs_are_valid() -> None:
    exs = _twins(3)
    assert all(parse_verdict(v) for v in ev.predict_majority(exs).values())


def test_hosted_json_extraction() -> None:
    assert ev._first_json_object("```json\n" + SCAM + "\n```") == SCAM
    assert parse_verdict(ev._first_json_object("no json here")) is None


def test_hosted_instructions_cover_the_whole_taxonomy() -> None:
    from shield.taxonomy import load_taxonomy

    text = ev.hosted_instructions()
    tax = load_taxonomy()
    assert all(k in text for k in tax.categories) and all(k in text for k in tax.flags)


def test_run_dir_rejects_path_tricks() -> None:
    with pytest.raises(ValueError):
        ev.run_dir("dev", "../../etc")


def _write_split(path: Path, exs: List[Example]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for e in exs:
            row = {"id": e.id, "prompt": e.prompt, "completion": e.gold.to_compact_json(),
                   "lang": e.lang, "category": e.category, "group": e.group}  # fmt: skip
            f.write(json.dumps(row) + "\n")


def test_cli_run_compare_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ev, "DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(ev, "EVAL_DIR", tmp_path / "eval")
    (tmp_path / "processed").mkdir()
    exs = _twins(5)
    _write_split(tmp_path / "processed" / "dev.jsonl", exs)
    preds = tmp_path / "preds.jsonl"
    preds.write_text(
        "".join(json.dumps({"id": e.id, "output": e.gold.to_compact_json()}) + "\n" for e in exs)
    )

    assert ev.main(["run", "--predictor", "majority"]) == 0
    assert ev.main(["run", "--predictor", "file", "--outputs", str(preds), "--name", "runA"]) == 0
    assert ev.main(["compare", "--a", "majority", "--b", "runA"]) == 0
    assert ev.main(["table"]) == 0
    out = capsys.readouterr().out
    assert "runA: warn F1 100.0" in out
    board = (tmp_path / "eval" / "dev" / "LEADERBOARD.md").read_text()
    assert board.index("runA") < board.index("majority")  # sorted best first


def test_hosted_dry_run_spends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ev, "DATA_DIR", tmp_path)
    _write_split(tmp_path / "dev.jsonl", _twins(3))

    def boom(*_a: object, **_k: object) -> None:
        raise AssertionError("must not create a client on a dry run")

    monkeypatch.setattr(ev, "make_hosted", boom)
    assert ev.main(["run", "--predictor", "hosted"]) == 0
    assert "dry run" in capsys.readouterr().out


def test_tfidf_baseline_learns(tmp_path: Path) -> None:
    pytest.importorskip("sklearn")
    train = []
    for i in range(30):
        train.append(
            _ex(1000 + i, SCAM, f"t{i}", prompt=f"<msg>KYC blocked update now link{i}.top</msg>")
        )
        train.append(
            _ex(2000 + i, SAFE, f"t{i}", prompt=f"<msg>Rs {i}00 debited from your account</msg>")
        )
    _write_split(tmp_path / "train.jsonl", train)
    test = [_ex(1, SCAM, "x", prompt="<msg>KYC blocked update now link99.top</msg>"),
            _ex(2, SAFE, "y", prompt="<msg>Rs 4500 debited from your account</msg>")]  # fmt: skip
    outs = ev.make_tfidf(tmp_path / "train.jsonl")(test)
    rep = report(score_outputs(test, outs), n_boot=10)
    assert rep["overall"]["warn_accuracy"] == 1.0


def test_invented_type_counts_as_warning_but_not_strictly_valid() -> None:
    exs = _twins(1)
    outs = _gold_outputs(exs)
    outs["e0"] = '{"v":"scam","t":"fake_kyc_block","f":["urgency"],"c":0.97}'
    o = report(score_outputs(exs, outs), n_boot=10)["overall"]
    assert o["recall"] == 1.0
    assert o["valid_rate"] == 0.5 and o["usable_rate"] == 1.0
