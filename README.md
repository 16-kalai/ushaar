# [NAME]: on-device SMS scam detection for India

A small open model that runs offline on budget Android phones. It checks every incoming SMS and warns the user before they tap, in English, Hindi, Hinglish, Tamil and Tanglish. Built for the Adaptive Intelligence Challenge (Adaption × HackCulture).

The full plan is in [BUILD_PLAN.md](BUILD_PLAN.md).

## Layout

| Path | What it holds |
|---|---|
| `shield/resources/taxonomy.yaml` | Label contract: verdicts, 17 scam types, 11 safe types, 16 red flags |
| `shield/resources/brands.yaml` | Official domains of commonly imitated brands |
| `shield/link_features.py` | Offline link and sender features (lookalike domains, shorteners, DLT headers) |
| `shield/model_input.py` | The exact text the model sees, shared by training, evaluation and the app |
| `shield/schema.py` | The model's JSON output contract and its strict parser |
| `shield/adaption_ops.py` | Credit-safe Adaption calls: estimate first, budget per stage, idempotent runs, ledger |
| `data/label_guide.md` | How messages are labelled and masked |
| `tests/golden/` | Cross-language test vectors the Android port must reproduce |

## Develop

```bash
make setup   # virtualenv and dependencies
make check   # lint, type-check, tests
```

Adaption calls need `ADAPTION_API_KEY` in your environment. Set it yourself; the code never prints it.

```bash
.venv/bin/python -m shield.adaption_ops models   # base models AutoScientist can train
.venv/bin/python -m shield.adaption_ops budget   # credits committed per stage
```

## Data and privacy

Real messages are personal data. They live in `data/raw/`, which git ignores, and are masked before entering any shared file (see the label guide).
