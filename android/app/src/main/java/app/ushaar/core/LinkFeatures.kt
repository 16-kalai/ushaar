package app.ushaar.core

import java.net.IDN

/** Port of shield/link_features.py. Output strings must match Python byte for byte. */
data class LinkFeatures(
    val url: String,
    val host: String,
    val registeredDomain: String,
    val suffix: String,
    val isShortener: Boolean = false,
    val isIp: Boolean = false,
    val isPunycode: Boolean = false,
    val isFreeHosting: Boolean = false,
    val oddTld: Boolean = false,
    val isApk: Boolean = false,
    val officialBrand: String? = null,
    val trustedRegistry: String? = null,
    val lookalikeOf: String? = null,
) {
    val oddDomain: Boolean get() = oddTld || isFreeHosting || isIp

    fun toPrompt(): String {
        val shown = if (isFreeHosting) host else registeredDomain.ifEmpty { host }
        val parts = mutableListOf("domain=$shown")
        officialBrand?.let { parts += "official=$it" }
        trustedRegistry?.let { parts += "registry=$it" }
        lookalikeOf?.let { parts += "lookalike=$it" }
        if (isShortener) parts += "shortener"
        if (oddDomain) parts += "odd_domain"
        if (isApk) parts += "apk"
        if (isPunycode) parts += "punycode"
        return parts.joinToString("; ")
    }
}

class LinkAnalyzer(private val res: ShieldResources) {
    private val urlRe = Regex(
        "(?<scheme>(?:https?|hxxps?)://$NOT_URL_END+)" +
            "|(?<www>(?<!${PyText.W})www\\.$NOT_URL_END+)" +
            "|(?<bare>(?<![@\\p{L}\\p{N}_.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z][a-z0-9-]{1,62}" +
            "(?::${PyText.D}{2,5})?(?:/$NOT_URL_END*)?)",
        setOf(RegexOption.IGNORE_CASE),
    )
    private val ipv4 = Regex("^\\d{1,3}(?:\\.\\d{1,3}){3}$")
    private val splitRe = Regex("[^a-z]+")

    fun extractUrls(text: String): List<String> {
        val found = mutableListOf<String>()
        for (m in urlRe.findAll(text)) {
            val raw = PyText.rstripChars(m.value, TRAILING_PUNCT)
            if (m.groups["bare"] != null) {
                val host = raw.substringBefore("/").substringBefore(":")
                val hasPath = raw.contains("/")
                val lastLabelStart = m.range.first + host.lastIndexOf('.') + 1
                // "account.Click" with no path is almost always two sentences.
                if (!hasPath && text[lastLabelStart].isUpperCase() && text[lastLabelStart - 2].isLowerCase()) continue
                val ext = res.suffixes.extract(PyText.lower(host))
                if (ext.suffix.isEmpty() || ext.domain.isEmpty()) continue
            }
            if (raw.isNotEmpty() && raw !in found) found += raw
        }
        return found
    }

    fun analyzeUrl(url: String): LinkFeatures {
        val raw = PyText.strip(url)
        var lowered = PyText.lower(raw)
        if (lowered.startsWith("hxxp://") || lowered.startsWith("hxxps://")) lowered = "http" + lowered.substring(4)
        val withoutScheme = if ("://" in lowered) lowered.substringAfter("://") else lowered
        val hostport = withoutScheme.substringBefore("/")
        val path = if ("/" in withoutScheme) withoutScheme.substringAfter("/") else ""
        val host = PyText.stripChars(hostport.split("@").last().split(":")[0], ".")

        val isPunycode = host.split(".").any { it.startsWith("xn--") }
        val displayHost = if (isPunycode) decodeIdna(host) else host

        if (ipv4.matches(host)) return LinkFeatures(raw, host, host, "", isIp = true, isApk = isApk(path))

        val ext = res.suffixes.extract(host)
        var registered = if (ext.suffix.isNotEmpty()) "${ext.domain}.${ext.suffix}" else ext.domain
        val official = officialBrand(host)
        val registry = res.trustedRegistries.firstOrNull { host == it || host.endsWith(".$it") }
        if (registry != null && "." in registry && registered == registry) {
            val labels = host.split(".")
            registered = labels.takeLast(registry.count { it == '.' } + 2).joinToString(".")
        }
        return LinkFeatures(
            url = raw,
            host = host,
            registeredDomain = registered,
            suffix = ext.suffix,
            isShortener = registered in res.shorteners || host in res.shorteners,
            isPunycode = isPunycode,
            isFreeHosting = res.freeHosting.any { host == it || host.endsWith(".$it") },
            oddTld = ext.suffix.split(".").last() in res.oddTlds,
            isApk = isApk(path),
            officialBrand = official,
            trustedRegistry = registry,
            lookalikeOf = if (official != null || registry != null) null else lookalike(displayHost, ext.suffix),
        )
    }

    fun analyzeText(text: String): List<LinkFeatures> = extractUrls(text).map { analyzeUrl(it) }

    private fun isApk(path: String): Boolean = path.substringBefore("?").substringBefore("#").endsWith(".apk")

    private fun decodeIdna(host: String): String = host.split(".").joinToString(".") { lbl ->
        if (!lbl.startsWith("xn--")) {
            lbl
        } else {
            try {
                IDN.toUnicode(lbl, IDN.ALLOW_UNASSIGNED)
            } catch (e: IllegalArgumentException) {
                lbl
            }
        }
    }

    private fun officialBrand(host: String): String? =
        res.brands.firstOrNull { b -> b.domains.any { host == it || host.endsWith(".$it") } }?.name

    private fun translate(text: String, table: Map<Int, String>): String {
        val sb = StringBuilder()
        text.codePoints().forEach { cp -> sb.append(table[cp] ?: String(Character.toChars(cp))) }
        return sb.toString()
    }

    private fun lookalike(displayHost: String, suffix: String): String? {
        val namePart = if (suffix.isNotEmpty()) {
            PyText.dropLastCodePoints(displayHost, PyText.codePointLength(suffix) + 1)
        } else {
            displayHost
        }
        val asciiPart = translate(namePart, res.confusables)
        val labels = asciiPart.split(".").filter { it.isNotEmpty() }
        val pieces = labels.flatMap { lbl -> lbl.split(splitRe).filter { it.isNotEmpty() } }
        val joined = labels.map { it.replace("-", "") }

        for (b in res.brands) {
            for (tok in b.tokens) {
                val t = tok.replace("-", "")
                if (t.length >= 4) {
                    if (joined.any { t in it }) return b.primary
                } else if (pieces.any { p -> p == t || p.startsWith(t) || p.endsWith(t) }) {
                    return b.primary
                }
            }
        }
        // Typos and homoglyphs: hdfcbamk, paytrn, 1cicibank.
        for (lbl in joined) {
            val norm = translate(lbl, res.digitHomoglyphs).replace("rn", "m").replace("vv", "w")
            if (PyText.codePointLength(norm) < 5) continue
            for (b in res.brands) {
                for (target in b.labels) {
                    val limit = if (target.length <= 7) 1 else 2
                    if (levenshtein(norm, target, limit) <= limit) return b.primary
                }
            }
        }
        return null
    }

    companion object {
        private const val TRAILING_PUNCT = ".,;:!?)]}'\"…"
        private const val NOT_URL_END = "[^<>\"'${PyText.SPACE_CHARS}]"

        /** Levenshtein distance between code-point sequences, capped at limit + 1. */
        fun levenshtein(a: String, b: String, limit: Int): Int {
            val x = a.codePoints().toArray()
            val y = b.codePoints().toArray()
            if (kotlin.math.abs(x.size - y.size) > limit) return limit + 1
            var prev = IntArray(y.size + 1) { it }
            var cur = IntArray(y.size + 1)
            for (i in 1..x.size) {
                cur[0] = i
                var rowMin = cur[0]
                for (j in 1..y.size) {
                    val cost = if (x[i - 1] == y[j - 1]) 0 else 1
                    cur[j] = minOf(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
                    rowMin = minOf(rowMin, cur[j])
                }
                if (rowMin > limit) return limit + 1
                val t = prev
                prev = cur
                cur = t
            }
            return minOf(prev[y.size], limit + 1)
        }
    }
}
