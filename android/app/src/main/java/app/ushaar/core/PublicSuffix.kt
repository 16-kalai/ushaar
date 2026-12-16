package app.ushaar.core

import java.net.IDN

/**
 * Registrable-domain extraction, ported from tldextract 5.3 (public section of the
 * Public Suffix List only, as the Python pipeline uses it). Offline and deterministic.
 */
class PublicSuffix(rules: List<String>) {
    private class Node {
        val matches = HashMap<String, Node>()
        var end = false
    }

    data class Result(val domain: String, val suffix: String)

    private val root = Node().also { r ->
        for (rule in rules) {
            var node = r
            for (label in rule.split(".").asReversed()) node = node.matches.getOrPut(label) { Node() }
            node.end = true
        }
    }

    /** Equivalent of `tldextract.TLDExtract(...)(host)` for a bare host name. */
    fun extract(hostIn: String): Result {
        val host = PyText.rstripChars(PyText.strip(hostIn), ".。．｡")
            .replace('。', '.').replace('．', '.').replace('｡', '.')
        val labels = host.split(".")
        val idx = suffixIndex(labels)
        if (idx == null) {
            if (labels.size == 4 && looksLikeIp(host)) return Result(host, "")
            return Result(labels.last(), "")
        }
        val domain = if (idx > 0) labels[idx - 1] else ""
        return Result(domain, labels.subList(idx, labels.size).joinToString("."))
    }

    private fun suffixIndex(labels: List<String>): Int? {
        var node = root
        var suffixIdx = labels.size
        var labelIdx = labels.size
        for (label in labels.asReversed()) {
            val decoded = decodePunycode(label)
            val next = node.matches[decoded]
            if (next != null) {
                labelIdx -= 1
                node = next
                if (node.end) suffixIdx = labelIdx
                continue
            }
            if (node.matches.containsKey("*")) {
                return if (node.matches.containsKey("!$decoded")) labelIdx else labelIdx - 1
            }
            break
        }
        return if (suffixIdx == labels.size) null else suffixIdx
    }

    private fun decodePunycode(label: String): String {
        val lowered = PyText.lower(label)
        if (!lowered.startsWith("xn--")) return lowered
        return try {
            IDN.toUnicode(lowered, IDN.ALLOW_UNASSIGNED)
        } catch (e: IllegalArgumentException) {
            lowered
        }
    }

    private fun looksLikeIp(s: String): Boolean =
        s.isNotEmpty() && s[0].isDigit() && IP_RE.matches(s)

    private companion object {
        val IP_RE = Regex("^(?:(?:25[0-5]|2[0-4]\\d|[01]?\\d\\d?)\\.){3}(?:25[0-5]|2[0-4]\\d|[01]?\\d\\d?)$")
    }
}
