# Scam Shield: Build Plan

*Adaptive Intelligence Challenge (Adaption × HackCulture). Written 26 Nov 2026. Submission deadline: 17 Dec 2026, 11:59 PM. Our own target is the night of 16 Dec.*

> **Working name.** A Hugging Face dataset called "ScamShield" (`sidzzz07/scamshield-dataset`) already exists, so we need a distinct name before release (e.g. *Satark*, *Sachet* is taken, *Jaagrook*). Search Hugging Face, Kaggle and the Play Store before deciding.

> **Scope locked 27 Nov 2026 (v1): text messages only.** No calls.
> 1. **Automatic:** every incoming SMS is checked on the phone. If it is suspicious, the app alerts the user right away.
> 2. **Share to check:** the user shares any message (SMS, WhatsApp, anything) to the app and gets a verdict with the reason in their language.
>
> Everything else in this plan is **stretch, only if time allows**: the Safe Link Opener, the notification listener (kept only as the fallback if Play refuses SMS access), and the Gemma 4B tier.
>
> **Day-1 facts from the live account (27 Nov). These override older numbers below.**
> - **Models:** the live list differs from the docs. **Qwen 3.5 0.8B, Llama 3.2 3B and Gemma 3 4B-it are not offered.** The smallest trainable model is **`Qwen/Qwen3.5-2B`** (SFT and DPO, LoRA or full), which becomes our budget-phone model: about 1.3 GB at 4-bit, fine for 4 GB phones. Background SMS alerts can take a few seconds, so the "under 2 s" target applies to known-safe fast paths only. The quality tier is `Qwen/Qwen3.5-4B` (or `google/gemma-3-4b-pt` if Tamil tokenisation matters more).
> - **Invent pricing:** **0.1 credit per row**, counted after expansion. 1,000 rows cost 100 credits, and adding Hindi and Tamil localisation at 50% doubles that to 200. **A 20k-row invented dataset (2,000 credits) is impossible.** Most rows must come from free sources: licensed public datasets, our own templates with deterministic labels, and real messages. Adaption credits go to small, high-value steps (a pilot, localisation into hi/ta, augmentation of weak types) and to training.
> - Always run a small pilot and inspect it before any bigger job.
>
> **Data strategy v2 (27 Nov): "decide the label first, then pay only for the wording"** (code: `pipelines/datagen/`)
> 1. **Spec first.** A seeded sampler fixes each row's category, language, brand, sender type, link type and red-flag cues *before* any text exists. The label comes from the spec, so it is correct by construction and every category × language cell is filled exactly as planned.
> 2. **Contrastive twins.** Every scam gets a real-looking legitimate twin from the same brand in the same language (a fake HDFC KYC message next to a real HDFC offer). The model can't use topic words like "KYC" or "reward" as shortcuts; it has to learn the real signals (sender, link, what is being asked). This directly targets the false-alarm rate.
> 3. **We insert the facts.** Links and phone numbers are inserted by our code, never by the writer, so link features are exact. Phone numbers are masked as `[PHONE]` in the model input, both in training and on the phone.
> 4. **Writer and blind checker from different model families.** Adaption-hosted `qwen3.5-397b` writes and `deepseek-v4-flash` classifies blind. A message is kept only if the checker agrees on scam vs legit, and disagreements go to a review file. Text flags are kept only when both models see them. Both models have permissive licences (Apache-2.0 and MIT), so the data can be released openly.
> 5. **Cost:** hosted models charge per token, so **6,450 rows cost at most ~7 credits** (Invent: ~645). Every call is priced before sending, cached on disk (a re-run costs 0) and recorded in the ledger.
> 6. **Adaption-native steps stay where they add the most value:**
>    - Adaptive Data quality evaluation and Visualize on the final set;
>    - **AutoScientist training**, which now gets about 1,100 credits;
>    - an error-driven top-up loop: after v1, generate more data only for the categories and languages where the model fails.
>
> **Pilot results (27 Nov, 75 specs):** 74 of 75 kept, every language in the right script, the blind checker agreed on type 73/74, and the pilot run cost about 0.03 credits. All experiments together cost 0.20 credits. Fixes the pilot forced:
> - turn off hidden reasoning (`reasoning: {effort: none}`), which had used up the whole output allowance and returned empty text;
> - never cache empty answers;
> - **write each batch in one language, with an example of the style** (without this, Hindi script came back as Hinglish and Tanglish as English);
> - an automatic language check (script share for Tamil and Hindi; a word list for Tanglish and Hinglish);
> - a "suspicious" verdict with 3 or more concrete flags becomes "scam";
> - APK file names now match the scam type.
>
> Samples for native review: `docs/samples/pilot_samples.md`.
>
> Real messages are **never** generated. They form the held-out benchmark that measures all of the above honestly.
>
> Wording rule: the app says **"Scam" / "Suspicious" / "Looks safe"**, never "Genuine", because it cannot prove who sent a message.

---

## 1. What we are building

**One sentence:** a small open model that runs **offline on a ₹10,000 Android phone**. It takes any message the user receives (SMS, WhatsApp, email, a link), says whether it is a scam and what kind, and explains **why** in the user's language: English, Hindi, Hinglish, Tamil or Tanglish. It also tells them what to do (don't click, call 1930, report on cybercrime.gov.in).

**Why it matters (numbers safe to quote, see the research notes):**
- Indians lost **₹19,812 crore** to cyber fraud in 2025, across **21.77 lakh** complaints (I4C).
- **40% of UPI-fraud victims** lost money by clicking a link sent by SMS, WhatsApp or social media, and **51% never reported it** (LocalCircles 2025, 32k respondents).
- A typical Indian receives about **13 scam messages a day** (McAfee 2026, a vendor survey).

**The gap.** No existing product combines all three of these:
1. on-device, private, and works on **budget phones**;
2. **warns automatically** the moment a scam SMS arrives, and covers any other source (WhatsApp, Telegram, links) through sharing and link checks;
3. **explains in Indian languages**.

How competitors fall short:

| Competitor | What it does | What it lacks |
|---|---|---|
| Google | Scam detection | Limited to Pixel and flagship phones |
| Truecaller | Labels messages | No explanation in Indian languages |
| Airtel | Blocks scam links at the network level | Doesn't teach the user anything, and only covers Airtel's network |
| Explaining chatbots (Scamio, McAfee) | Explain scams | Cloud-based, English-first, not launched in India |
| Google on-device scam detection in India (Nov 2025) | Detects scams on the phone | Pixel 9 and newer only, English only |
| ScamMukt (2026) | Link, QR and website checker | Paid (about ₹50/month); listed languages are English and Spanish; no on-device claim |
| Bachao.AI | Says it detects scam calls, SMS and WhatsApp on the device | Closed product, no published accuracy and no open model or data; check its languages |

**What we offer that none of them do:** an **open-weights** model and an **open real-message benchmark** in 5 Indian languages, built to run on **budget phones**, with measured accuracy and false-alarm rates. Anyone, including the products above, can use and verify it. We don't claim to be the only scam app; we claim to be the open, measured one that works on every phone.

**Our original contribution:** **no public Indic scam-message benchmark exists** (verified during research). We will build and release one from **real messages** in 5 languages, checked by native speakers.

### 1.1 Why this needs a small adapted model, not ChatGPT (lead the pitch with this)

**Victims don't ask ChatGPT, because they don't know they are being scammed.** Asking a chatbot only helps people who are already suspicious, and they are the ones who were safe anyway. Scam Shield acts **before the click**, without the user doing anything. A cloud chatbot cannot do that, for six reasons:

| # | Need | Why a cloud LLM (ChatGPT) fails | Why our adapted small model works |
|---|---|---|---|
| 1 | **Acts automatically, at the moment of the click** | The user has to think of asking, copy the message, open the app and wait | The Safe Link Opener checks every tapped link before the browser opens |
| 2 | **Fast enough to sit in the tap path** | A network round trip plus a big model takes seconds, worse on 2G/3G or a weak signal | On-device, no network: an instant pass for known-safe domains, under 2 s for unknown ones |
| 3 | **Private** | Every link and message you open would be sent to a cloud server, which is surveillance by design (DPDP Act concerns) | Nothing leaves the phone |
| 4 | **Affordable at India scale** | Hundreds of millions of link taps a day × per-call cloud cost is unaffordable for a free safety app | Zero marginal cost per check. The phone does the work |
| 5 | **Speaks the scam's language** | Generic models are not tuned to Indian scam templates (KYC, electricity cut-off, India Post, fake govt schemes) or to code-mixed Tanglish and Hinglish | Trained on an Indian scam taxonomy in 5 languages and measured on a real-message benchmark |
| 6 | **Keeps up with new scams** | You wait for the vendor's next model | A new scam type is retrained with AutoScientist in hours and shipped as a small LoRA update (the 10-example demo, §5) |

This is also the **Adaption story**: a small model built for one job runs where a frontier model can't (inside the tap, offline, on a ₹10k phone) and matches or beats it on that job.

**Honest limit to design around:** when a link is tapped, Android passes the app **only the URL**, not the message around it.
- **URL only (default):** deterministic link features (lookalike, TLD, shortener, punycode) plus the source app from `EXTRA_REFERRER` (e.g. WhatsApp), with the model judging the URL and explaining in the user's language.
- **Full context:** for SMS this comes automatically from SMS reading (§6, route 0). For WhatsApp and other apps, if the user enables notification access, the app keeps a short local cache of recent message previews that contain links. When a link is tapped, it finds the message the link came from, so the model sees the full text ("Your electricity will be cut tonight…") plus the link. This is where the fine-tuned model clearly beats a URL blocklist. Show both modes in the demo.

---

## 2. Key decisions (with reasons)

| Decision | Choice | Why |
|---|---|---|
| Budget-phone model | **Qwen 3.5 0.8B** (Apache-2.0, ~0.53 GB at 4-bit) | The only model Adaption can train that fits a 4 GB phone. It is weak at Tamil, so it outputs a **structured verdict only** and the explanation comes from checked templates (see §3) |
| Quality model | **Gemma 3 4B IT** (~2.5 GB at 4-bit) | Best Tamil tokenizer of the Adaption models (~2.5 tokens per word, against 4–6.6 for Qwen and ~12 for Llama). Has a published Indic benchmark score. Writes free-text explanations. For phones with 6 GB+ RAM and for partner APIs |
| Dropped | Llama 3.2 3B | No official Tamil support, ~12 tokens per Tamil word, naming restrictions in its licence |
| Training | AutoScientist, SFT, LoRA | DPO needs 12k preference pairs and costs more credits. SFT is enough for a structured task |
| Runtime on the phone | **llama.cpp** (GGUF, Q4_K_M) through JNI | Most mature option, runs Qwen 3.5's hybrid architecture (needs a recent build), supports LoRA adapters |
| App platform | **Android, Kotlin + Jetpack Compose** | Most Indian users are on Android. All three no-permission delivery routes work there |
| Delivery routes | ① **automatic SMS scanning** (alert when a scam SMS arrives, plus a first-run inbox scan) ② share sheet ③ **Safe Link Opener** ④ paste and check ⑤ opt-in notification reading for WhatsApp | SMS reading is allowed on Play under the "spam detection" exception, which needs Google's approval (see §6) |
| Not doing | Call screening, iOS SMS filter | Android doesn't allow the first to third-party apps; the iOS filter can't hold an LLM or show an explanation |

**Decision gate on Day 2.** If the training cost estimates show only **one** model fits the credits, train **Qwen 3.5 0.8B** first, because it matches the "works on a ₹10k phone" impact story. Add Gemma 4B only with leftover credits.

---

## 3. Model design

### Input (kept short, under ~128 tokens, for speed)
```
<sender>VM-HDFCBK-S</sender>
<msg>Dear customer your account will be blocked today. Update PAN: http://hdfc-kyc.top/u</msg>
<link>domain=hdfc-kyc.top; lookalike=hdfcbank.com; tld=.top; shortener=no</link>
```
- `<link>`: features computed by a **deterministic link checker** before the model runs: lookalike-domain distance, risky top-level domain, punycode, URL shortener, links to install an app (APK), and whether the domain is on an official allowlist. The small model gets these facts for free and doesn't have to learn them from raw URLs.
- `<sender>`: Indian SMS sender IDs (e.g. `VM-HDFCBK-S`) versus 10-digit personal numbers are a strong signal. *(Check the latest rules on TRAI's -P/-S/-T/-G sender-ID suffixes before relying on them.)*

### Output: verdict first, short JSON (1–3 tokens before the first useful signal)
```json
{"v":"scam","t":"fake_kyc","f":["urgency","account_block_threat","lookalike_link","asks_personal_data"],"c":0.94}
```
- `v`: `scam` | `suspicious` | `safe`. **Marketing spam is `safe`** (spam is not a scam). This avoids the false alarms that make people uninstall.
- `t`: scam type (taxonomy below).
- `f`: list of red-flag codes.
- `c`: confidence.

### Explanation layer
- **0.8B model:** the explanation is built from **templates written and checked by native speakers**, one per `(type, flag, language)`. Advantages: no made-up advice, the same quality in every language, instant output, and it can be read aloud with Android's built-in voice (TTS).
- **4B model:** a second, streamed part of the output gives a free-text explanation in the user's language. Safety actions (1930, never share OTP) still come from templates.

### Taxonomy v1
| Scam types (`t`) | Legitimate categories (hard negatives) |
|---|---|
| fake_kyc / account_block, parcel_courier (India Post etc.), electricity_disconnection, traffic_echallan, job_task (like/review tasks), investment_trading (WhatsApp groups), loan_app, lottery_prize_gift, digital_arrest / police_impersonation, upi_collect_refund, fake_customer_care, credit_card_reward_points, govt_scheme_tax_refund, family_emergency ("hi mom, new number"), sextortion_threat | bank transaction alert, genuine OTP, real courier update, real utility bill, government alert (e.g. disaster), marketing/promo, personal chat |

### Red-flag codes (`f`)
`urgency`, `threat`, `account_block_threat`, `asks_otp_pin`, `asks_personal_data`, `asks_upfront_fee`, `too_good_to_be_true`, `lookalike_link`, `shortened_link`, `apk_or_app_install`, `remote_access_app`, `personal_number_sender`, `authority_impersonation`, `grammar_anomaly`, `move_to_whatsapp_telegram`, `collect_request`.

---

## 4. Data plan

### 4.1 Gold benchmark: real messages only, never used for training ⭐
- **Target size:** 400–600 real messages, balanced across 5 languages, scam types and hard negatives.
- **Sources:**
  - Mishra & Soni smishing set (CC BY 4.0)
  - the Dravidian spam SMS set (IEEE DataPort, CC BY 4.0, login needed; the best source of real Tamil and Tanglish)
  - screenshots from PIB Fact Check, I4C/Cyber Dost and state cyber police, typed out with the source cited
  - **messages donated by family and friends with their consent**, anonymised (phone numbers and names masked)
- **Labelling:** a written label guide (`data/label_guide.md`). Two people label each message, and a native speaker checks Tamil, Tanglish and Hindi. We measure how often the two labellers agree (Cohen's κ).
- **Freeze:** the benchmark gets a content hash and a version (v1). It is **never uploaded into a training dataset**. A near-duplicate check (MinHash) runs between the training data and the benchmark to rule out leakage.

### 4.2 Training seed (~1,500 rows)
- Hand-written seed messages for each taxonomy cell.
- Cleaned rows from permissively licensed sets: Mishra & Soni (CC BY), `Ridham115/indian-scam-sms-synthetic-audited` (CC BY), `anmolshrivastav/scam_ham_india_14_languages` (MIT), `sidzzz07/scamshield-dataset` (MIT).
  - Remove near-duplicates and template copies.
  - Drop any UCI-derived rows that overlap the benchmark.
  - Fix the "marketing counted as scam" mislabels.
- **Known shortcut to break:** in some public sets, hard negatives use real domains and scams use fake ones. We add **scams that use real-looking domains** and **legitimate messages with odd links**, so the model can't learn this shortcut.

### 4.3 Adaption Adaptive Data pipeline (every step is priced first with `estimate=True` and made retry-safe with an `idempotency_key`)
1. **Invent:** generate rows for each `(scam type × language × channel)` from the taxonomy, with a Blueprint (below).
2. **Expand (`augment similar_rows`):** grow the seed set in its own style.
3. **Localize:** add `(IN, hi)` and `(IN, ta)` versions. **Code-mix (Hinglish and Tanglish)** comes from Blueprint instructions ("write in romanised Tamil as typed on phones"). Check on Day 2 that Adaption actually produces natural code-mixed text.
4. **Blueprint (brand_controls):**
   - output must be the exact JSON schema;
   - never tell the user to click a link;
   - marketing is `safe`;
   - use `suspicious` (not `scam`) when the evidence is weak;
   - keep length minimal.
5. **Quality:**
   - `get_evaluation`, which gives before and after scores;
   - `custom_evals` with our rubric (label correctness, realism, natural language and code-mix);
   - **Visualize** to check coverage for every type × language cell;
   - a manual spot check of 100 rows.
6. **Target:** about 20k domain rows, which is AutoScientist's recommended size. Use general rows only if the 4B model loses its general ability.

---

## 5. Evaluation (the "measurable gain" judging criterion)

| Metric | Why |
|---|---|
| **Scam recall** (share of scams caught) | The main safety metric |
| **False-alarm rate on hard negatives** (real bank alerts, OTPs, courier updates) | The trust metric. Too many false alarms and users uninstall |
| Macro-F1 across scam types | Shows we name the scam correctly |
| Breakdown for each of the 5 languages | The Indic story. Report weaknesses honestly |
| Share of valid JSON outputs | Production readiness |
| Explanation quality (4B model) | Scored by an LLM judge through Adaption's hosted big model, with native-speaker spot checks |
| On-device latency and RAM on a real budget phone | The "₹10k phone" claim must be measured, not assumed |

**Baselines (all run on the same frozen benchmark):**
1. A simple TF-IDF + logistic-regression classifier, as an honest floor.
2. **The base Qwen 3.5 0.8B and Gemma 3 4B, prompted.** These run free on the Mac with llama.cpp, using no credits.
3. **A big hosted model** (e.g. `qwen3.5-397b` or `gemma-4-31b-it`) through Adaption's Responses API. It costs about 0.5 credits per 1M input tokens, so this is cheap.
4. Any public Indic scam model found on Hugging Face.

**Statistics:** the benchmark is small, so we report 95% bootstrap confidence intervals. We claim "matches or beats" only where the interval supports it.

**The "Adaptive" wow demo:**
- Hold out one scam type completely (e.g. *digital arrest*) and show how the model handles it.
- Then give **10 real examples → Expand → retrain** and show the improvement: *"a new scam appears, and in hours, not months, every phone gets an updated model."*
- This needs one extra small training run, so we do it only if credits allow.

---

## 6. App (Android) and how messages reach the model

| # | Route | How it works | Permissions | Status |
|---|---|---|---|---|
| 0 | **Automatic SMS scan** ⭐ | A receiver for every incoming SMS runs the fast checks (sender ID, link features) and then the model on anything not clearly safe. If it's a scam, it posts a high-priority alert: "⚠ Scam SMS: fake KYC. Don't tap the link." The first run scans the existing inbox ("We found 7 scam messages in your inbox"), which is the demo's opening wow | `RECEIVE_SMS`, `READ_SMS`. Allowed on Play only with an approved declaration (see below) | Must have (hero feature) |
| 1 | Paste and check | Text box with a big verdict card | None | Must have |
| 2 | Share sheet | "Share → Scam Shield" from WhatsApp, SMS or Gmail (ACTION_SEND text/plain) | None | Must have |
| 3 | **Safe Link Opener** | The user sets Scam Shield as the default link handler. Every link they tap is checked first, then forwarded to their real browser (the browser is named explicitly to avoid a loop). This catches the moment of the click, where the "40% of victims" lose money | None. Approach confirmed by LinkSheet and URLCheck | Must have (hero feature) |
| 4 | Notification reading | Opt-in. Reads SMS and WhatsApp previews and warns before the user even opens the message. It also keeps a short local cache of messages with links, so the Safe Link Opener can see the full message behind a tapped link (§1.1) | User grants it in Settings. Android 15+ hides OTP notifications (fine, we don't need them) | Should have (gives the model full context) |
| 5 | Read aloud | Android TextToSpeech in Tamil, Hindi and English | None | Should have (for elderly users) |
| 6 | One-tap report | Dial 1930, open cybercrime.gov.in, Chakshu deep link | None | Must have |

**Link-tap fast path (no friction on normal browsing):** most taps go to well-known domains (measure the real share in testing; don't quote a number before then). A signed allowlist of top domains (bundled, delta-updated) passes those through to the browser in **under 50 ms** without loading the model. Only unknown or suspicious domains show the check screen and run the model.

**Speed design (target: verdict in under 2 s on a budget phone):**
- no long system prompt, because the model is fine-tuned to the format;
- the fixed prompt prefix is cached;
- input is capped at about 128 tokens;
- the verdict comes first in the output;
- the model is loaded only while the app is in the foreground;
- the link checker answers instantly while the model runs.

**Reading SMS: what Play allows (checked 26 Nov 2026).** Apps that are not the default SMS app can get `READ_SMS` and `RECEIVE_SMS` only through a Play exception approved by Google. Two exceptions fit us:
- **"Caller ID, spam detection, and/or spam blocking":** this is our application route.
- **"Anti-SMS phishing":** this needs an existing track record (analyst reports, benchmarks), so it is out of reach for a new app.

Approval is case by case and temporary, so production keeps a fallback. If the exception is refused, the **notification listener** (route 4, no declaration needed) still catches incoming SMS previews. Spyware policy: SMS text never leaves the phone, except the user's opt-in reports (§7). This must be stated in the privacy policy and in an in-app disclosure.

**Background design for the SMS receiver:**
- The `SMS_RECEIVED` broadcast hands the work to an expedited WorkManager job, because a receiver only gets a few seconds.
- A cheap pre-filter runs first: DLT-registered sender headers with no link are passed without the model. Only candidates load the model, so battery use stays near zero for normal SMS.
- When an SMS contains a link, the link is cached together with the SMS text. A later tap through the Safe Link Opener then gives the model **full context**, not just the URL.

**Demo installs:** in India, Play Protect blocks APKs installed from browsers or chat apps that ask for SMS or notification access. That covers internet-sideloaded installs only. Install through **adb** or a **Play internal-testing track**: both work with SMS reading, so the automatic SMS alert **is** in the main demo.

---

## 7. Production architecture (millions of users, org rule)

**Principle: inference happens on the phone.** Server cost per check is zero whether we have 10 users or 10 crore. No message leaves the phone unless the user chooses to report it (privacy by design, in line with the DPDP Act).

```
          ┌──────────────── Phone ─────────────────┐
 message →│ link checker → small model (GGUF) → verdict + template explanation (TTS)
          │ local blocklist (bloom filter, delta updates)                         │
          └──────┬───────────────────────────────▲───────────────────────────────┘
       opt-in report │                           │ signed model / LoRA / blocklist deltas
                     ▼                           │
  API gateway (rate limits, Play Integrity) → stateless ingest (autoscaled)
        → durable queue (Kafka / PubSub) → PII-redaction workers → data lake
        → labelling queue → Adaption dataset → AutoScientist retrain
        → eval gate (must beat current model on the frozen benchmark, false-alarm rate ≤ limit)
        → staged rollout 1% → 10% → 100% with automatic rollback
        → artifacts on object storage + CDN / Play Asset Delivery
```

- **Model delivery:** the full 530 MB model downloads once, through **Play Asset Delivery** (Google's CDN). Later updates are **LoRA adapters only** (tens of MB). Each update is versioned, signed and rolled out in stages with rollback.
- **Load estimate:** 10 crore installs × 0.5% reporting per day ≈ 5 lakh reports a day ≈ 6 requests per second on average, ~100 at peak. A stateless, horizontally scaled ingest service handles this easily. Blocklist deltas are static files on the CDN, which scale without limit.
- **B2B route:** banks, fintechs and telecoms can embed the same model as an SDK (Qwen is Apache-2.0; Gemma follows its own terms).
- **What we build for the hackathon:**
  - the on-device app, model, link checker, release and benchmark: **fully built**;
  - the server pieces: **production design doc + interface stubs** in `docs/architecture.md`, stated honestly.

---

## 8. Credit budget (1,250 credits, no top-ups)

*Provisional: the cost of a training run isn't published, so the Day-1 estimates replace these numbers.*

| Item | Credits | Notes |
|---|---|---|
| Adaptive Data (invent, expand, localize) | ~300 | Price every call with `estimate=True` |
| Quality evals and custom rubric evals | ~50 | |
| Hosted big-model baseline and LLM judge | ~50 | Cheap per token |
| AutoScientist training (2–3 runs) | ~700 | The 0.8B model first |
| Buffer | ~150 | **Never go below this** |

Weekly HackCulture challenges reward credit usage and LinkedIn posts. Post progress, but don't burn credits just to rank.

---

## 9. Day-by-day timeline

### Week 1: setup, data and baselines (Nov 26 – Dec 2)
| Date | Work |
|---|---|
| **Nov 26–27** | You: register on HackCulture, sign up on Adaption, set `ADAPTION_API_KEY` yourself. Me: repo setup, `pip install adaption`, `list_models()`, price every planned step with `estimate=True`, taxonomy and schema v1. **Choose the name** |
| Nov 27–29 | Collect the real benchmark (400–600 messages), write the label guide, label twice, native-speaker review, **freeze v1** |
| Nov 28–29 | Download and clean the licensed datasets, remove duplicates and leakage, write the ~1,500-row seed |
| Nov 29–30 | **Baselines:** TF-IDF, base 0.8B and 4B (local, free), big hosted model. The first table showing the gap |
| Dec 1–2 | Adaptive Data: Invent, Expand, Localize, Blueprint. Quality evals, Visualize, spot check. **Decision gate:** one model or two |

### Week 2: training and app (Dec 3 – Dec 9)
| Date | Work |
|---|---|
| Dec 3 | **AutoScientist run 1** (0.8B, plus 4B if the budget allows) |
| Dec 3–5 | Meanwhile: Android app skeleton (paste, share sheet) with llama.cpp, using the base GGUF |
| Dec 5–6 | Evaluate run 1. Error analysis by language and type. Targeted data fixes. **Run 2** |
| Dec 7–9 | Merge LoRA, quantise to GGUF Q4_K_M, benchmark on a real budget phone. Safe Link Opener. Templates in 5 languages. Read-aloud |

### Week 3: proof and release (Dec 10 – Dec 17)
| Date | Work |
|---|---|
| Dec 10–11 | Held-out scam type → 10 examples → adapt demo (if credits allow). Final evaluation with confidence intervals |
| Dec 12–13 | **Release on Hugging Face and Kaggle:** model (safetensors and GGUF), training dataset, **benchmark**, eval code, one-command reproduction script |
| Dec 14–15 | Model card, dataset card, README, architecture doc, **demo video** (story of an elderly Tamil-speaking user), LinkedIn post |
| Dec 16 | AMA at 6 PM (ask any last questions), final polish, **submit tonight** |
| Dec 17 | Buffer only. The submission can't be edited after this |

---

## 10. Repository layout
```
scam-shield/
├── data/
│   ├── taxonomy.yaml            # scam types, legit categories, flag codes
│   ├── label_guide.md
│   ├── raw/  interim/  processed/
│   └── benchmark/               # frozen gold set (hash-locked, never trained on)
├── pipelines/
│   ├── link_features.py         # deterministic link checker (shared with the app via a spec + tests)
│   ├── build_seed.py            # clean, deduplicate, leakage check
│   ├── adaption_data.py         # invent / augment / localize / blueprint, all with estimate + idempotency
│   ├── train.py                 # AutoScientist launch, monitor, download
│   └── export.py                # merge LoRA → safetensors → GGUF Q4_K_M
├── eval/
│   ├── run_eval.py  metrics.py  bootstrap.py  judge.py
│   └── baselines/  (tfidf.py, prompted_local.py, hosted_big.py)
├── app/android/                 # Kotlin + Compose + llama.cpp JNI
├── release/  (model_card.md, dataset_card.md, benchmark_card.md)
├── docs/architecture.md
├── tests/                       # unit tests for link features, schema validation, metrics
└── Makefile / pyproject.toml    # `make reproduce` runs the whole thing from start to finish
```
Engineering standards:
- typed Python with config files, not hard-coded values;
- structured logging and retries with backoff;
- every Adaption call made retry-safe with `idempotency_key`;
- CI runs the tests;
- no secrets in the repo (the API key comes only from the environment).

---

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Training costs more credits than expected | Price everything on Day 1. Train the 0.8B model first. Keep the 150-credit buffer |
| The 0.8B model is weak in Tamil | Structured output plus link features plus templates. Report results per language honestly. The 4B model is the fallback for quality |
| Adaption's code-mix (Tanglish/Hinglish) output isn't natural | Check on Day 2. Hand-write more code-mix seeds and use `similar_rows` expansion |
| Benchmark too small or biased | Real messages only, two labellers, κ reported, confidence intervals, limits written into the card |
| Synthetic shortcuts (real vs fake domains) | Deliberately add counter-examples. Test separately on hard negatives |
| Too slow on a budget phone | Short input, verdict first, cached prefix, link checker answers first. Measure on a real phone |
| False alarms on real bank SMS | Hard negatives make up ≥30% of training data. The false-alarm rate is a headline metric |
| Can't edit after the deadline | Submit on the night of Dec 16 |
| Name clash | Rename before release |

---

## 12. Day-1 checklist (you)
1. Register for the hackathon on HackCulture.
2. Sign up on Adaption (through the hackathon link), confirm the 1,000 + 250 credits.
3. Create an API key in Adaption → Settings → API keys and run this **yourself** in your terminal (I never see the key):
   ```bash
   export ADAPTION_API_KEY="..."   # better: add to ~/.zshrc
   ```
4. Start collecting real scam messages from family and friends now (screenshots are fine). Mask phone numbers. The benchmark is our most original asset.
5. Line up 1–2 native-speaker reviewers each for Tamil and Hindi.
6. Find a budget Android phone (4 GB RAM) for real speed testing.

---

## Sources (research notes)
- Adaption docs: https://docs.adaptionlabs.ai (supported models, AutoScientist, Adaptive Data, custom evals, hosted model pricing)
- Losses: I4C via The420 (https://the420.in/india-cybercrime-2025-losses-i4c-cpt-policy-reform/); LocalCircles UPI survey (https://www.business-standard.com/finance/news/upi-transaction-fraud-india-survey-one-in-five-users-hit-localcircles-125062601141_1.html); McAfee 2026 (https://www.mcafee.com/en-in/consumer-corporate/newsroom/press-releases/2026/20260204.html)
- Datasets: Mishra & Soni (https://data.mendeley.com/datasets/f45bkkt8pr/1); Dravidian spam SMS (https://ieee-dataport.org/documents/spam-sms-dravidian-languages); https://huggingface.co/datasets/Ridham115/indian-scam-sms-synthetic-audited; https://huggingface.co/datasets/anmolshrivastav/scam_ham_india_14_languages; https://huggingface.co/datasets/sidzzz07/scamshield-dataset; ICFD-31k call transcripts (https://ijcai.org/proceedings/2026/786)
- Models: https://huggingface.co/Qwen/Qwen3.5-0.8B; https://huggingface.co/google/gemma-3-4b-it; Qwen 3.5 0.8B GGUF (https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF); Tamil tokenizer comparison (https://www.gnani.ai/resources/research/indic-tokenizer-nemotron)
- Android: default-browser link handling (https://developer.android.com/about/versions/12/web-intent-resolution); LinkSheet (https://github.com/1fexd/LinkSheet/); URLCheck (https://www.github.com/TrianguloY/UrlChecker); Play SMS policy (https://support.google.com/googleplay/android-developer/answer/10208820); Android 15 sensitive notifications (https://www.androidauthority.com/android-15-sensitive-notifications-3416414); Play Protect India pilot (https://blog.google/intl/en-in/products/launching-enhanced-fraud-protection-pilot-in-india/)
- Runtimes: llama.cpp LoRA (https://huggingface.co/blog/ngxson/gguf-my-lora); LiteRT-LM (https://github.com/google-ai-edge/LiteRT-LM); ExecuTorch 1.0 (https://pytorch.org/blog/introducing-executorch-1-0/)
- Competitors: Google India scam protection (https://techcrunch.com/2025/11/20/google-steps-up-ai-scam-protection-in-india-but-gaps-remain); Google Messages Enhanced protection (https://9to5google.com/2026/10/14/google-messages-enhanced-protection-mode/); Truecaller Scam Checker (https://www.techrepublic.com/article/news-truecaller-scam-checker-apac-india/); Airtel (https://www.gsma.com/solutions-and-impact/technologies/security/scams/gsma_study/airtel-fraud-detection-solution/)
