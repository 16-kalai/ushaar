# Labelling guide v1

Labels come from `shield/resources/taxonomy.yaml`. Every benchmark message is labelled **independently by two people**. Disagreements are settled by a third person, and we report Cohen's κ.

## 1. Pick the verdict first

| Verdict | Use when | Example |
|---|---|---|
| `scam` | The message wants money, data, an app install or a link click under false pretences, **and** at least one sign is clear (fake domain, personal number posing as an organisation, request for OTP/PIN). | "Dear customer your SBI a/c will be blocked today. Update PAN: sbi-kyc.top/u" |
| `suspicious` | It has scam signs, but a real organisation could plausibly send it, and you can't be sure. | A short link from an unknown 10-digit number saying "your parcel is waiting" |
| `safe` | Nothing in the message asks you to act through an unofficial channel. **Pushy marketing is still `safe`.** | "Rs 2,000 debited from a/c XX1234 on 26-11. Not you? Call 1800-xxx (HDFC Bank)" |

When you're unsure between `scam` and `suspicious`, pick `suspicious`. When you're unsure between `suspicious` and `safe`, write a note and send it to the third person to decide.

## 2. Pick exactly one type

- Use the scam types for `scam` or `suspicious` messages, and the legit types for `safe` ones.
- If two scam types fit, pick the one the scammer is **using as the hook**. For example, "Your electricity will be cut, download this APK" is `utility_disconnect`, not an APK type.
- Use `other_scam` only when no type fits, and always add a note. These notes are how we find new scam types.

## 3. Add every red flag that is literally present (0–6)

Flag only what is **in the text, the link or the sender**. Don't guess.
- Safe messages get **no** flags.
- `personal_number_sender` applies only when the message claims to be from an organisation and the sender is a 10-digit number.
- Real bank SMS come from registered headers (for example `VM-HDFCBK-S`), so a "bank" message from `+91 98xxxxxx` should get this flag.

## 4. Privacy (required)

Before a message enters any file, mask personal data:
- phone numbers: `+91 98XXXXXX12`
- account and card numbers: keep the last 4 digits at most
- names: `[NAME]`
- addresses: `[ADDRESS]`

**Never mask the scammer's link or domain.** That is the evidence. Real messages stay in `data/raw/`, which git ignores, and are never uploaded anywhere without masking.

## 5. Languages

Tag each message with `lang`: one of `en`, `hi`, `hi-Latn` (Hinglish), `ta`, `ta-Latn` (Tanglish), or `mixed`. Code-mixed text counts as its main language plus `-Latn` if it is written in English letters.
