# Ushaar: an on-device SMS scam warning for India

Ushaar is a 2-billion-parameter open model and an Android app. The app reads every incoming SMS **on the phone** and warns you before you tap a scam link, share an OTP or call a fake helpline. It works offline, so no message ever leaves the phone, in English, Hindi, Hinglish, Tamil and Tanglish. You can also share any message (from WhatsApp, email or anywhere) to Ushaar to check it.

Built with Adaption (Adaptive Data + AutoScientist) for the Adaptive Intelligence Challenge.

| | Link |
|---|---|
| Model (Hugging Face) | https://huggingface.co/Kalv/ushaar-qwen3.5-2b |
| Model (Kaggle) | https://www.kaggle.com/models/quantumcrew/ushaar |
| Datasets and benchmarks (Hugging Face) | https://huggingface.co/datasets/Kalv/ushaar-sms-scam |
| Datasets and benchmarks (Kaggle) | https://www.kaggle.com/datasets/quantumcrew/ushaar-sms-scam |
| Android app | [`android/`](android/) (build instructions below) |

## Why this needs an adapted on-device model, not ChatGPT

People who are being scammed don't paste the message into a chatbot, because they don't know it is a scam. The protection has to run **automatically, on every message, before the click**. A cloud chatbot can't do that:

1. **Privacy.** Sending every SMS (OTPs, bank alerts, personal chats) to a cloud API is unacceptable. Ushaar runs fully on the phone; the app has **no internet permission**.
2. **Cost at scale.** India receives billions of SMS a day. On-device inference costs nothing per message.
3. **Works offline and on budget phones.** The phone model is a 1.3 GB Q4 GGUF that runs on CPU (about 4 s per message on an emulator, in the background).
4. **Local knowledge.** It knows Indian scam patterns (KYC, electricity cut-off, FedEx/customs, digital arrest, UPI refund, task jobs), registered sender headers like `VM-HDFCBK-S`, and lookalike domains of Indian brands.
5. **Strict, machine-readable output.** A grammar forces valid JSON: verdict, scam type, red flags and a one-line reason the app shows the user.

A general model given the same instructions is not good enough: the untrained Qwen3.5-2B with our full label guide raised **false alarms on 49% of genuine messages** on the hard test set. After adaptation: **0%**.

## Results

Warn F1 = F1 for "warn the user" (scam or suspicious). "Caught" = share of scams warned about. "False alarms" = share of genuine messages warned about. 95% bootstrap CIs are in the leaderboards under [`data/eval/`](data/eval/).

| Test set | Messages | Ushaar phone model (Q4) | TF-IDF baseline | Untrained Qwen3.5-2B + label guide | Keyword rules |
|---|---|---|---|---|---|
| Hard set v2: AI-written, untouched until the end, 6 languages | 227 | **99.5** (caught 99.0, false alarms 0.0) | 94.1 (93.2, 4.0) | 73.4 (92.2, 49.2) | 43.9 |
| Hard set v1: used while developing | 249 | **95.9** (97.2, 4.3) | 89.3 (85.2, 4.3) | 70.6 (88.9, 48.2) | 40.9 |
| Indian messages from a third-party dataset (en, hi, hi-Latn, ta-Latn) | 1,193 | **90.8** (87.0, 4.7) | 78.6 (71.0, 9.8) | not run | 24.1 |
| **Real SMS, validation** (reported by people, worldwide, English) | 1,436 | **62.6** (46.0, 2.1) | 44.5 (28.7, 0.2) | not run | 3.9 |
| **Real SMS, sealed test** (scored once, at the end) | 1,437 | **63.7** (47.4, 2.5) | 45.4 (29.4, 0.2) | not run | 2.7 |

**Honest reading of these numbers**
- On Indian-style messages, Ushaar is far better than the baselines and almost never raises a false alarm.
- **On real-world SMS it catches only about half of the scams.** Real scams are more varied than our training data (which was written by AI). Those real messages are mostly English and from outside India, and the source has some label noise and links hidden as `[URL]`. This is the main gap, and we say so up front.
- The hard sets share message categories with the training data (but no near-copies: the highest word overlap to any training message is 0.45).
- The next model, trained on 13,747 messages that add 7,166 real messages, is built and uploaded to Adaption (`data/processed/v3`) but was not trained before the deadline.

## How it was built with Adaption

| Step | Adaption feature | What we did |
|---|---|---|
| Training data | Adaptive Data (hosted models via the SDK) | Generated 8,250 labelled SMS from a written spec (17 scam types, 11 genuine types, 6 languages), then checked each with a second, different model. After cleaning: 7,314 train / 837 dev. |
| Hard test sets | Adaptive Data | Two adversarial sets written by model families never used for training (glm-5.3-flash, Nemotron SEA-LION), labelled from the spec and checked by a blind checker; disagreements reviewed by a person. |
| Training | AutoScientist | Three runs on Qwen3.5-2B. Run A and B: about 71 F1 on the hard set. Run C (bigger targeted dataset): 98.5. LoRA r=32, α=64 on all attention and MLP projections, 4 epochs. |
| Release | Export | Merged LoRA, converted to GGUF (Q4_K_M for phones, Q8_0, F16). |

Total Adaption spend: about 75 credits (71 of them training).

## Repository layout

| Path | What it holds |
|---|---|
| `shield/resources/taxonomy.yaml` | Label contract: verdicts, 17 scam types, 11 safe types, 16 red flags |
| `shield/link_features.py` | Offline link and sender features (lookalike domains, shorteners, DLT headers) |
| `shield/model_input.py` | The exact text the model sees, shared by training, evaluation and the app |
| `shield/schema.py` | The model's JSON output contract and its strict parser |
| `shield/grammar.py` | GBNF grammar generated from the taxonomy |
| `shield/adaption_ops.py` | Credit-safe Adaption calls: estimate first, budget per stage, idempotent runs, ledger |
| `pipelines/` | Data generation, splits, training (AutoScientist), evaluation, GGUF inference |
| `data/label_guide.md`, `data/benchmark/README.md` | How messages are labelled; how every test set was made |
| `data/eval/` | Leaderboards and per-model reports |
| `android/` | Kotlin/Compose app with llama.cpp through JNI |
| `tests/golden/` | Test vectors the Android port must reproduce exactly |

## Reproduce

```bash
make setup     # Python virtualenv and dependencies
make check     # lint, type-check, 140 tests
```

Score a model on a test set (the data files are on Hugging Face and Kaggle; put them in `data/benchmark/`):

```bash
python -m pipelines.infer_gguf --server http://127.0.0.1:8080 --data data/benchmark/challenge_v2.jsonl --out out.jsonl
python -m pipelines.evaluate run --predictor file --outputs out.jsonl --split challenge2 --data data/benchmark/challenge_v2.jsonl --name mymodel
python -m pipelines.evaluate table --split challenge2
```

`infer_gguf` talks to a `llama-server` (llama.cpp) running the GGUF with greedy decoding and the grammar. Adaption calls need `ADAPTION_API_KEY` in your environment; the code never prints it.

## Android app

Requirements: Android SDK, NDK 29 and a llama.cpp checkout at v1.1.1 (commit 1579b02). Put `sdk.dir=...` and `llama.cpp.dir=...` in `android/local.properties`.

```bash
cd android && ./gradlew assembleRelease
```

On first start the app asks you to pick the model file (`ushaar-qwen3.5-2b-Q4_K_M.gguf` from Hugging Face or Kaggle) and checks its SHA-256 before using it. It then checks every incoming SMS in the background and notifies you about scams. Share any text to Ushaar to check it.

## Data, privacy and credits

- Real messages are personal data. Raw files stay out of git, and benchmark messages are masked.
- Real-SMS benchmarks come from [`rasheq/scam-shield-sms`](https://huggingface.co/datasets/rasheq/scam-shield-sms) (CC BY 4.0; it compiles reported SMS from public research datasets, including the NCSU SMS dataset under MIT). The Indian third-party set comes from [`Ridham115/indian-scam-sms-synthetic-audited`](https://huggingface.co/datasets/Ridham115/indian-scam-sms-synthetic-audited) (CC BY 4.0). Both are pinned to exact revisions in `pipelines/external_benchmarks.py`.
- Base model: Qwen3.5-2B (Apache-2.0). Code: Apache-2.0 (see [LICENSE](LICENSE)).

## Limitations

- Catches about half of real-world scams in the real-SMS validation set; do not rely on it as the only protection.
- Trained mostly on AI-written messages; Tamil-script and mixed-language performance is measured only on AI-written test sets.
- Gives a warning, never blocks or deletes a message. When in doubt it says "suspicious".
