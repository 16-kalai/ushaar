package app.ushaar.core

import java.text.Normalizer

/**
 * Python `str` semantics the model-input builder depends on.
 *
 * The model was trained on text prepared by Python, so the app must prepare text the
 * same way: Python counts code points (not UTF-16 units), its whitespace set includes
 * NBSP, and its regex `\w`/`\d` are Unicode-aware but exclude combining marks.
 */
object PyText {
    /** Exactly the characters for which Python's str.isspace() is true. */
    const val SPACE_CHARS =
        "\\t\\n\\u000B\\f\\r\\u001C-\\u001F \\u0085\\u00A0\\u1680\\u2000-\\u200A" +
            "\\u2028\\u2029\\u202F\\u205F\\u3000"

    /** Python regex `\s`, `\w`, `\d` for str patterns, as Java regex classes. */
    const val S = "[$SPACE_CHARS]"
    const val W = "[\\p{L}\\p{N}_]"
    const val D = "\\p{Nd}"

    private val spaceRun = Regex("$S+")

    fun isSpace(cp: Int): Boolean = when (cp) {
        0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0x85, 0xA0, 0x1680, 0x2028, 0x2029,
        0x202F, 0x205F, 0x3000 -> true
        in 0x1C..0x1F, in 0x2000..0x200A -> true
        else -> false
    }

    /** `" ".join(text.split())` */
    fun collapseSpaces(text: String): String = text.split(spaceRun).filter { it.isNotEmpty() }.joinToString(" ")

    /** `str.strip()` */
    fun strip(text: String): String {
        var start = 0
        var end = text.length
        while (start < end && isSpace(text.codePointAt(start))) start += Character.charCount(text.codePointAt(start))
        while (end > start && isSpace(text.codePointBefore(end))) end -= Character.charCount(text.codePointBefore(end))
        return text.substring(start, end)
    }

    fun nfc(text: String): String = Normalizer.normalize(text, Normalizer.Form.NFC)

    fun codePointLength(text: String): Int = text.codePointCount(0, text.length)

    /** `text[:n]` in code points. */
    fun takeCodePoints(text: String, n: Int): String =
        if (n >= codePointLength(text)) text else text.substring(0, text.offsetByCodePoints(0, n))

    /** `text[:-n]` in code points (n > 0). */
    fun dropLastCodePoints(text: String, n: Int): String {
        val len = codePointLength(text)
        return if (n >= len) "" else text.substring(0, text.offsetByCodePoints(0, len - n))
    }

    /** `text.rstrip(chars)` */
    fun rstripChars(text: String, chars: String): String {
        var end = text.length
        while (end > 0 && chars.indexOf(text[end - 1]) >= 0) end--
        return text.substring(0, end)
    }

    /** `text.strip(chars)` */
    fun stripChars(text: String, chars: String): String {
        var start = 0
        var end = text.length
        while (start < end && chars.indexOf(text[start]) >= 0) start++
        while (end > start && chars.indexOf(text[end - 1]) >= 0) end--
        return text.substring(start, end)
    }

    /** Python's lower() for the ASCII-dominated strings used here (Locale-independent). */
    fun lower(text: String): String = text.lowercase()
}
