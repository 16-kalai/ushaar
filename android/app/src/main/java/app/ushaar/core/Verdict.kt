package app.ushaar.core

import org.json.JSONException
import org.json.JSONObject

/** The model's answer, decoded with the same rule as shield.schema.parse_for_app. */
data class Verdict(val v: String, val t: String, val f: List<String>, val c: Double) {
    val warns: Boolean get() = v == "scam" || v == "suspicious"

    companion object {
        private const val MAX_FLAGS = 6

        fun parseForApp(text: String, res: ShieldResources): Verdict? {
            val s = PyText.strip(text)
            if (!(s.startsWith("{") && s.endsWith("}"))) return null
            val o = try {
                JSONObject(s)
            } catch (e: JSONException) {
                return null
            }
            val v = o.optString("v")
            if (v !in setOf("scam", "suspicious", "safe")) return null
            val kind = if (v == "safe") "legit" else "scam"
            val t = o.optString("t").takeIf { res.categories[it]?.kind == kind }
                ?: if (v == "safe") "other_safe" else "other_scam"
            val flags = if (v == "safe") {
                emptyList()
            } else {
                val arr = o.optJSONArray("f")
                (0 until (arr?.length() ?: 0)).map { arr!!.optString(it) }
                    .filter { it in res.flags }.distinct().take(MAX_FLAGS)
            }
            val c = o.opt("c")
            val conf = if (c is Number && c.toDouble() in 0.0..1.0) c.toDouble() else 0.5
            return Verdict(v, t, flags, conf)
        }
    }
}

/** User-facing wording. Never claims a message is genuine: "safe" means no scam signs found. */
object Explain {
    fun headline(v: Verdict): String = when (v.v) {
        "scam" -> "Likely scam: do not click, call or pay"
        "suspicious" -> "Suspicious: verify through the official app or number"
        else -> "No scam signs found"
    }

    fun type(v: Verdict, res: ShieldResources): String = res.categories[v.t]?.desc ?: v.t

    fun reasons(v: Verdict, res: ShieldResources): List<String> = v.f.map { res.flags[it] ?: it }
}
