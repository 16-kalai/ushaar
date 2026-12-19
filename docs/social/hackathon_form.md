# HackCulture submission: copy-paste answers

Fill in the form in this order. Post on LinkedIn first, because the form needs the post's link.

---

**Theme\***
Build, Customize & Release Your Model

**Problem Statement\***
Build, Customize & Release Your Model

**Project Title\***
Ushaar: on-device AI that warns about scam SMS before you tap

**Briefly describe your idea\***

> In 2024, Indians lost ₹22,845 crore to cyber fraud, about ₹62 crore every day (Ministry of Home Affairs, reply in Lok Sabha, July 2025). Many of these scams start with a single message: a fake KYC update, an electricity cut-off threat, a parcel fee, a "part-time job". One tap on the link or one call to the number is enough, and the money is gone.
>
> The people who fall for these messages don't know they're scams, so they never think to check. A chatbot like ChatGPT only helps someone who is already suspicious. Protection has to act by itself, on every message, before the tap. It also can't send everyone's SMS (OTPs, bank alerts, personal chats) to a cloud server: that is a privacy problem, and at billions of messages a day it costs too much.
>
> That is why I built Ushaar: an open 2B model, adapted with Adaption, that runs entirely on an Android phone and warns people about scam SMS automatically, before they tap, in English, Hindi, Hinglish, Tamil and Tanglish. The app has no internet permission, so messages never leave the phone. It explains why a message is a scam and offers a one-tap call to the 1930 cyber fraud helpline.
>
> How I built it with Adaption: Adaptive Data generated 8,250 labelled SMS from a written spec (17 scam types, 11 genuine types, 6 language variants), each checked by a second model. AutoScientist trained Qwen3.5-2B in three runs; the third is the release. I quantised it to a 1.3 GB GGUF that runs with llama.cpp on the phone's CPU in about 4 seconds, with a grammar that forces valid answers.
>
> Results (warn F1): 99.5 on a hard held-out set (untrained model with the same instructions: 73.4, with false alarms on 49% of genuine messages; Ushaar: 0%), 90.8 on 1,193 Indian SMS from a third-party dataset, and 63.7 on a sealed set of 1,437 real reported SMS, against 45.4 for a TF-IDF baseline. On real-world SMS it still misses about half the scams; the next training set adds 7,166 real messages.
>
> Everything is open: model, datasets, benchmarks and the Android app.

**Project GitHub repository**
https://github.com/16-kalai/ushaar

**Social Media post link (LinkedIn)\***
*(paste your post's link here after posting: on the post, ⋯ › Copy link to post)*

**Social Media post link (X)** (optional)
*(paste if you post on X too)*

**Kaggle Link\***
https://www.kaggle.com/models/quantumcrew/ushaar

**Hugging Face Link\***
https://huggingface.co/Kalv/ushaar-qwen3.5-2b

**Additional URL**
https://huggingface.co/datasets/Kalv/ushaar-sms-scam

*(This is the open dataset and benchmarks. Another option is the full write-up: https://github.com/16-kalai/ushaar/blob/main/docs/submission.md)*

---

## LinkedIn post

**How to post:** a LinkedIn post holds either a video or a document, not both. Use the video: it autoplays in the feed and shows the real app working.

1. Start a post › **Video** › upload `docs/social/linkedin/ushaar_demo.mp4` (60 s, 1080×1350, captions burned in, so it works on mute).
2. On the video's edit screen, set the thumbnail to `docs/social/linkedin/ushaar_demo_cover.png`.
3. Paste the text below and post.
4. Optional, a day later: a second post with the carousel. Start a post › **+** › **Add a document** › `ushaar_carousel.pdf`, titled **Ushaar: AI that warns you about scam SMS**.

```
Someone in your family will get this SMS today:

"Dear customer your SBI a/c will be blocked today. Update PAN now: sbi-kyc.top/u"

They won't ask ChatGPT whether it's a scam. They don't know it is one. They'll just tap.

So I built Ushaar 🛡️ an AI that checks every new SMS on your phone and warns you before you tap.

→ Runs 100% on the phone. No internet permission. Your messages never leave the device.
→ Understands English, हिंदी, Hinglish, தமிழ் and Tanglish.
→ Tells you why: the scam type, every red flag, and what to do next.
→ One tap to call 1930, India's cyber fraud helpline.

How I built it with Adaption:
1️⃣ Adaptive Data: 8,250 labelled SMS across 17 scam types and 6 language variants, written from a spec and checked by a second model.
2️⃣ AutoScientist: three training runs on Qwen3.5-2B.
3️⃣ Shipped a 1.3 GB model that answers in about 4 seconds on a phone CPU.

Results:
✅ 99.5 F1 on a hard held-out test set (the untrained model raised false alarms on 49% of genuine messages; Ushaar: 0%)
✅ 90.8 F1 on 1,193 real Indian SMS from a third-party dataset
⚠️ 63.7 F1 on real reported SMS from around the world. It still misses about half of those, so the next model trains on 7,166 real messages.

Everything is open: model, data, benchmarks and the Android app.

GitHub: github.com/16-kalai/ushaar
Hugging Face: huggingface.co/Kalv/ushaar-qwen3.5-2b
Kaggle: kaggle.com/models/quantumcrew/ushaar

Built for the Adaptive Intelligence Challenge by Adaption × HackCulture.

If you work on an SMS app, a bank app or a telecom filter, I'd love to talk.

#AI #OnDeviceAI #CyberSecurity #ScamAwareness #OpenSource #India #Adaption #HackCulture #LLM #Android
```

**Tag:** when pasting, type `@Adaption` and `@HackCulture` and pick their company pages from the list, so they see the post.

---

## X post (optional)

```
Scam SMS don't get caught by chatbots. People don't know to ask.

I built Ushaar: an AI that checks every SMS on your phone and warns you before you tap. 100% on-device, no internet, 5 Indian languages.

Adapted Qwen3.5-2B with Adaption
Open model + data + app 👇
github.com/16-kalai/ushaar
```

Attach `slides/slide_1.png`, `slide_4.png`, `slide_3.png` and `slide_6.png` (X allows 4 images). If you want to tag Adaption, look up their X account and add it yourself.
