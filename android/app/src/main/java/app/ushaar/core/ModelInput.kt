package app.ushaar.core

/**
 * Port of shield/model_input.py and the sender part of shield/link_features.py:
 * builds the exact text the model was trained on. Golden tests enforce parity.
 */
class ModelInput(private val res: ShieldResources) {
    private val links = LinkAnalyzer(res)

    // Python: (?<![\w/])(?:1800|1860)[\s-]?\d{3}[\s-]?\d{3,4}(?![\w/])
    private val tollFree = Regex(
        "(?<![\\p{L}\\p{N}_/])(?:1800|1860)[$SPACE_OR_DASH]?${PyText.D}{3}[$SPACE_OR_DASH]?" +
            "${PyText.D}{3,4}(?![\\p{L}\\p{N}_/])",
    )

    // Python: (?<![\w/])(?:\+?\d{1,3}[\s-]?)?[6-9][\dXx*]{4}[\s-]?[\dXx*]{5}(?![\w/])
    private val phone = Regex(
        "(?<![\\p{L}\\p{N}_/])(?:\\+?${PyText.D}{1,3}[$SPACE_OR_DASH]?)?[6-9][${PyText.D}Xx*]{4}[$SPACE_OR_DASH]?" +
            "[${PyText.D}Xx*]{5}(?![\\p{L}\\p{N}_/])",
    )

    fun normalizeMessage(textIn: String): String {
        val text = PyText.nfc(textIn)
        val kept = StringBuilder()
        text.codePoints().forEach { cp ->
            val type = Character.getType(cp)
            val drop = (type == Character.CONTROL.toInt() || type == Character.FORMAT.toInt()) &&
                cp != '\n'.code && cp != '\t'.code && cp != ZWNJ && cp != ZWJ
            if (!drop) kept.appendCodePoint(cp)
        }
        val collapsed = PyText.collapseSpaces(kept.toString())
        return phone.replace(tollFree.replace(collapsed, "[TOLLFREE]"), "[PHONE]")
    }

    fun build(body: String, sender: String?): String {
        var msg = normalizeMessage(body)
        val found = links.analyzeText(msg).take(res.maxLinks)
        if (PyText.codePointLength(msg) > res.maxMsgChars) {
            msg = PyText.takeCodePoints(msg, res.maxMsgChars - 1) + "…"
        }
        val lines = mutableListOf<String>()
        if (!sender.isNullOrEmpty()) lines += "<sender>${Sender.classify(sender).toPrompt()}</sender>"
        lines += "<msg>$msg</msg>"
        found.forEach { lines += "<link>${it.toPrompt()}</link>" }
        return lines.joinToString("\n")
    }

    fun chatPrompt(modelInput: String): String = res.chatPrefix + modelInput + res.chatSuffix

    private companion object {
        const val SPACE_OR_DASH = PyText.SPACE_CHARS + "\\-"
        const val ZWNJ = 0x200C
        const val ZWJ = 0x200D
    }
}

/** Sender classification; digits and e-mail addresses are never passed to the model. */
data class Sender(val raw: String, val kind: String, val dltCategory: String? = null) {
    fun toPrompt(): String = when (kind) {
        "dlt_header" -> "$raw (registered header${dltCategory?.let { "; dlt=$it" } ?: ""})"
        "header" -> "$raw (unregistered header)"
        "in_mobile" -> "personal mobile number"
        "intl_number" -> "international number"
        "short_code" -> "short code"
        "email" -> "email address"
        else -> "unknown sender"
    }

    companion object {
        private val dlt = Regex("^[A-Z]{2}-([A-Z0-9]{6})(?:-([STPG]))?$")
        private val inMobile = Regex("^(?:\\+?91|0)?[6-9]${PyText.D}{9}$")
        private val anyNumber = Regex("^\\+?${PyText.D}{7,15}$")
        private val headerRe = Regex("^[A-Za-z0-9]{3,11}$")
        private val stripPunct = Regex("[${PyText.SPACE_CHARS}()\\-]")
        private val masked = Regex("[xX*]")
        private val anyDigit = Regex(PyText.D)

        fun classify(senderIn: String): Sender {
            val s = PyText.strip(senderIn)
            val compact = if (anyDigit.containsMatchIn(s)) masked.replace(stripPunct.replace(s, ""), "0") else s
            val upper = s.uppercase()
            dlt.matchEntire(upper)?.let { return Sender(s, "dlt_header", it.groups[2]?.value) }
            if ("@" in s && "." in s.split("@").last()) return Sender(s, "email")
            if (inMobile.matches(compact)) return Sender(s, "in_mobile")
            if (compact.isNotEmpty() && compact.all { it.isDigit() } && PyText.codePointLength(compact) in 3..6) {
                return Sender(s, "short_code")
            }
            if (anyNumber.matches(compact)) return Sender(s, "intl_number")
            if (headerRe.matches(s)) return Sender(s, "header")
            return Sender(s, "unknown")
        }
    }
}
