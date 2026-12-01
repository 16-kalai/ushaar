# LinkedIn post: draft (you post it)

> Replace [NAME] with the chosen name. Post from your own account and tag Adaption and HackCulture.
> Good screenshots: (1) a scam/safe twin pair from docs/samples/pilot_samples.md (a Tamil one stands out),
> (2) the split report numbers, (3) the test run passing.

---

The people who lose money to SMS scams never paste the message into ChatGPT first. They don't know it's a scam yet.

Indians reported ₹19,812 crore lost to cyber fraud in 2025 (I4C). In one LocalCircles survey, 40% of UPI-fraud victims said they lost money through a link in an SMS, WhatsApp or social media message.

So for the #AdaptiveIntelligenceChallenge by Adaption, I'm building [NAME]: a small AI model that lives **on your phone**, checks every incoming SMS by itself, and warns you **before** you tap, in English, Hindi, Hinglish, Tamil and Tanglish. No internet needed. Nothing leaves your phone.

This week's progress:

📊 **6,209 training messages in 6 languages** (5,504 train, 622 test), covering 16 scam types (fake KYC, electricity cut-off, India Post parcel, e-challan, fake govt schemes, "digital arrest"…) and 11 kinds of real messages it must NOT flag.

💡 **Cost: 2.6 credits, where per-row generation would have cost ~620.** The trick: decide each label first, then pay an AI only to write the words. Adaption's hosted models charge per token, so a message costs a fraction of a cent.

👯 **Every scam has a "safe twin":** a real-looking message from the same bank in the same language. The model can't learn "the word KYC means scam"; it has to learn what actually matters: who sent it, where the link really goes, and what it asks you to do.

🔍 **Two AIs from different families check each other blind**, and checking our own data caught real problems before training:
• Every phone number in the data appeared in a scam. A lazy model would flag your bank's helpline, so we're adding genuine messages with 1800 numbers.
• Messages shared from WhatsApp have no sender, so 25% of training examples hide it.

🔒 The model never sees actual phone numbers, only "[PHONE]" or "[TOLLFREE]". That keeps people's data out of the dataset.

Next: training on Qwen 3.5 2B with Adaption's AutoScientist, then testing on **real** scam messages, which are never used for training.

🙏 You can help: forward me any scam SMS you've received as a screenshot, **with your number and name hidden**. Real messages are the honest test.

The model, data and benchmark will all be released openly on Hugging Face and Kaggle.

#Adaption #AI #CyberSafety #India #OnDeviceAI #OpenSource #Tamil #Hindi
