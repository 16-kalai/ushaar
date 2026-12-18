# HackCulture submission text (Ushaar)

## Project name
Ushaar: an on-device SMS scam warning for India

## One-line summary
An open 2B model, adapted with Adaption, that runs offline on Android phones and warns about scam SMS automatically, before the user taps, in English, Hindi, Hinglish, Tamil and Tanglish.

## Idea description

**Problem.** Every day, people in India receive scam SMS: fake KYC updates, electricity cut-off threats, parcel and customs fees, UPI refunds, task jobs and "digital arrest". The people who fall for them are the ones who don't realise it's a scam, so they never think to ask ChatGPT. Protection has to run by itself, on every message, before the click.

**Why this needs an adapted on-device model, not a chatbot.** Sending every SMS (OTPs, bank alerts, personal chats) to a cloud API is a privacy problem and costs money per message at the scale of billions of SMS a day. Ushaar runs entirely on the phone: the app has no internet permission. A general model is not good enough either: the untrained Qwen3.5-2B, given our full label guide, warned about 49% of genuine messages on our hard test set. After adaptation with Adaption: 0%.

**What we built.**
1. *Data with Adaption Adaptive Data:* 8,250 labelled SMS across 17 scam types, 11 genuine types and 6 language variants, each written and then checked by two different hosted models. Links, numbers and sender ids were inserted by code so labels can be trusted.
2. *Hard test sets:* two adversarial sets (polite scams, scams with no link or a real bank link, alarming but genuine bank alerts) written by model families never used for training and checked by a blind checker and a person.
3. *Training with AutoScientist:* three runs on Qwen3.5-2B; the third (run C) is the release.
4. *Release:* open weights (GGUF Q4 for phones, Q8, LoRA adapter), a grammar that forces valid JSON, and all datasets and benchmarks on Hugging Face and Kaggle.
5. *Android app:* checks every incoming SMS in the background with llama.cpp, shows a notification for scams with the reason, and lets the user share any message to check it.

**Results (warn F1; caught / false alarms).**
- Hard set v2, untouched until the end (227): **99.5** (99.0% / 0.0%) vs TF-IDF 94.1, untrained base model 73.4, keyword rules 43.9.
- Indian messages from a third-party dataset (1,193): **90.8** (87.0% / 4.7%) vs TF-IDF 78.6.
- Real reported SMS, worldwide, mostly English (1,436): **62.6** (46.0% / 2.1%) vs TF-IDF 44.5.
- Real reported SMS, sealed test scored once (1,437): **63.7** (47.4% / 2.5%) vs TF-IDF 45.4.

**Honest limitation.** On real-world SMS the model catches about half of the scams, because its training data was AI-written. We have already built the fix: a 13,747-message training set that adds 7,166 real messages, uploaded to Adaption for the next AutoScientist run.

**Impact.** Anyone can install the app, or build the model into their own SMS app, bank app or telecom filter, for free and without sending messages to a server.

## Links
- GitHub: https://github.com/16-kalai/ushaar
- Hugging Face model: https://huggingface.co/Kalv/ushaar-qwen3.5-2b
- Hugging Face datasets: https://huggingface.co/datasets/Kalv/ushaar-sms-scam
- Kaggle model: https://www.kaggle.com/models/quantumcrew/ushaar
- Kaggle dataset: https://www.kaggle.com/datasets/quantumcrew/ushaar-sms-scam
