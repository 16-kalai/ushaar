"""Upload the dataset to Adaption and train with AutoScientist.

    python -m pipelines.train upload --file data/processed/train.jsonl --name sms-scam-train-v1
    python -m pipelines.train hyperparams --dataset <id>             # free
    python -m pipelines.train launch --dataset <id> --confirm-cost <credits shown in the app>
    python -m pipelines.train status --run <id>
    python -m pipelines.train download --run <id> --out release/model

The AutoScientist API has no estimate mode, but the web app's order summary shows
the exact training cost before you confirm. So `launch` refuses to run unless you
pass the cost you saw there with --confirm-cost. That figure is checked against the
training budget and recorded in the ledger.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from shield.adaption_ops import (
    STAGE_BUDGETS,
    BudgetExceededError,
    CreditLedger,
    get_client,
    idempotency_key,
)

BASE_MODEL = "Qwen/Qwen3.5-2B"
REGISTRY = Path("ledger/datasets.json")


def _remember(kind: str, key: str, value: Any) -> None:
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(REGISTRY.read_text("utf-8")) if REGISTRY.exists() else {}
    data.setdefault(kind, {})[key] = value
    REGISTRY.write_text(json.dumps(data, indent=2, default=str), "utf-8")


def upload(client: Any, file: Path, name: str) -> str:
    resp = client.datasets.upload_file(
        file,
        name=name,
        processing_mode="raw",
        column_mapping={"prompt": "prompt", "completion": "completion"},
    )
    dataset_id = str(getattr(resp, "dataset_id", None) or getattr(resp, "id", ""))
    _remember("datasets", name, {"id": dataset_id, "file": str(file)})
    return dataset_id


def launch(client: Any, dataset_id: str, confirm_cost: float, max_iterations: int) -> Any:
    ledger = CreditLedger()
    used = ledger.committed_by_stage().get("training", 0.0)
    left = STAGE_BUDGETS["training"] - used
    if confirm_cost > left:
        raise BudgetExceededError(f"training costs {confirm_cost}, training budget has {left:.1f}")
    params = {
        "dataset_id": dataset_id,
        "model": BASE_MODEL,
        "training_method": "instruction",
        "data_format": "chat",
        "column_mapping": {"prompt": "prompt", "completion": "completion"},
        "max_iterations": max_iterations,
    }
    key = idempotency_key("autoscientist", params)
    run = client.autoscientist.create(**params, idempotency_key=key)
    run_id = getattr(run, "id", None) or getattr(run, "experiment_id", None)
    ledger.append({"kind": "run", "op": "autoscientist", "stage": "training",
                   "credits": confirm_cost, "key": key, "id": run_id})  # fmt: skip
    _remember("runs", str(run_id), {"dataset": dataset_id, "model": BASE_MODEL})
    return run


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipelines.train")
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload")
    u.add_argument("--file", type=Path, required=True)
    u.add_argument("--name", required=True)
    h = sub.add_parser("hyperparams")
    h.add_argument("--dataset", required=True)
    la = sub.add_parser("launch")
    la.add_argument("--dataset", required=True)
    la.add_argument("--confirm-cost", type=float, required=True,
                    help="credits shown on the app's order summary")  # fmt: skip
    la.add_argument("--max-iterations", type=int, default=2)
    s = sub.add_parser("status")
    s.add_argument("--run", required=True)
    d = sub.add_parser("download")
    d.add_argument("--run", required=True)
    d.add_argument("--out", type=Path, default=Path("release/model"))
    args = p.parse_args(argv)

    client = get_client()
    if args.cmd == "upload":
        print(upload(client, args.file, args.name))
    elif args.cmd == "hyperparams":
        r = client.autoscientist.recommend_hyperparams(dataset_id=args.dataset, model=BASE_MODEL)
        print(r.model_dump_json(indent=2))
    elif args.cmd == "launch":
        print(
            launch(client, args.dataset, args.confirm_cost, args.max_iterations).model_dump_json(
                indent=2
            )
        )
    elif args.cmd == "status":
        print(client.autoscientist.get(args.run).model_dump_json(indent=2))
    elif args.cmd == "download":
        args.out.mkdir(parents=True, exist_ok=True)
        target = args.out / f"{args.run}.tgz"
        with client.autoscientist.with_streaming_response.download(args.run) as resp:
            resp.stream_to_file(target)
        print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
