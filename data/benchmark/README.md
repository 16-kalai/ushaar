# Benchmarks (evaluation only, never training)

Nothing in this folder may be used for training, data selection or choosing hyperparameters
on the training side. The `.jsonl` files are kept out of git: the real benchmark contains
messages people received, which is personal data even after masking.

## 1. Challenge set v1 (`challenge_v1.jsonl`), synthetic and hard

Why it exists: on the synthetic dev split, a character n-gram TF-IDF model scores about 99%
warn F1 from message wording alone. That split checks the plumbing but cannot tell good
models apart. This set holds messages where surface patterns point the wrong way.

| Slice | Gold | What makes it hard |
|---|---|---|
| `calm_scam` | scam | Polite, no urgency or threats; only the request (OTP, card, fee) gives it away |
| `no_link_scam` | scam | No link at all: call, WhatsApp, reply with OTP, pay by UPI |
| `official_link_scam` | scam | Shows the bank's real domain, then routes you to a phone number or OTP |
| `alarming_genuine` | safe | Real fraud alerts, card blocks, KYC reminders, overdue notices |
| `shortlink_genuine` | safe | Real brand messages that use short links |
| `personal_genuine` | safe | Ordinary messages from mobiles that mention money, codes or a phone number |
| `forwarded_genuine` | safe | Genuine advisories with no sender (forwarded) |

6 messages per slice per language (en, hi, hi-Latn, ta, ta-Latn, mixed), 252 specs.

How it is made (`python -m pipelines.datagen.challenge`):
- Labels come from the spec, decided before any text is written.
- Writer: `glm-5.3-flash`, a model family not used anywhere else. Training data was written
  by `qwen3.5-397b` and checked by `deepseek-v4-flash`; the hosted baseline is `gemma-4-31b-it`.
- Links, phone numbers and senders are inserted by code, never by the writer.
- A blind checker (`deepseek-v4-flash`) labels every message. **Disagreements are kept and
  marked `needs_review`**, never dropped, because dropping them would remove the hard cases.
- `challenge_v1_review.md` is the human review sheet, disagreements first.
- Review status (1 Dec 2026): 249 rows. 203 `auto_ok` (spec label and blind checker agree),
  46 `human_ok` (checker disagreed; the project owner confirmed all 46 spec labels, none
  corrected or dropped). Review answers are applied with `python -m pipelines.review`.
- Only verdicts and types are labelled. Text red flags are not, so ignore flag metrics here.

Score a model on it:

```bash
python -m pipelines.evaluate run --predictor tfidf --split challenge --data data/benchmark/challenge_v1.jsonl
python -m pipelines.evaluate table --split challenge
```

## 1b. Challenge set v2 (`challenge_v2.jsonl`), the untouched synthetic test

Built on 1 Dec 2026 after challenge v1 had been used to diagnose run A (so v1 counts as
"seen"). Same seven slices, new seed (2027), new messages, and writers used nowhere else:
`nemotron-SEA-LION-v4.8-120b-a12b` for en, hi, hi-Latn, ta-Latn and mixed, and
`glm-5.3-flash` for Tamil script (Nemotron's Tamil was garbled in the pilot). 227 messages;
no overlap with challenge v1 or with training data. 33 rows `needs_review`.

Honest limit: training set v2 added rows of the same slice *types* (short-link genuine,
official-link scams, calm scams), written by the training writer. So both challenge sets
now test generalisation across writers and wording, not to unseen kinds of message.
TF-IDF retrained on v2 data scores 94% warn F1 on challenge v2. The deciding test is the
real benchmark below, which no model or design decision has touched.

## 2. Real benchmark (`real_v1.jsonl`), collecting now

Scam and genuine SMS that people actually received, shared as screenshots with names and
numbers hidden. Masked again before use. Never generated, never used for training.
