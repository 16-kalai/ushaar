from __future__ import annotations

import json
from pathlib import Path
from typing import List

from pipelines.infer_local import clean_output, run


def test_clean_output_cuts_at_end_of_turn_without_repairing() -> None:
    assert clean_output(' {"v":"safe"}<|im_end|>\nextra') == '{"v":"safe"}'
    assert clean_output("not json at all") == "not json at all"


def test_run_writes_all_outputs_and_resumes(tmp_path: Path) -> None:
    rows = [{"id": f"r{i}", "prompt": f"<msg>{i}</msg>"} for i in range(5)]
    out = tmp_path / "o.jsonl"
    calls: List[List[str]] = []

    def fake(prompts: List[str]) -> List[str]:
        calls.append(prompts)
        return [p.replace("<msg>", "{").replace("</msg>", "}") + "<|im_end|>" for p in prompts]

    done = run(rows[:3], fake, out, batch_size=2, log=lambda s: None)
    assert len(done) == 3
    done = run(rows, fake, out, batch_size=2, log=lambda s: None)  # resume: only r3, r4 are new
    assert sum(len(c) for c in calls) == 5
    lines = [json.loads(x) for x in out.read_text().splitlines()]
    assert [x["id"] for x in lines] == ["r0", "r1", "r2", "r3", "r4"]
    assert lines[4]["output"] == "{4}"
