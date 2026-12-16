package app.ushaar.sms

import android.content.Context
import app.ushaar.core.Verdict
import org.json.JSONArray
import org.json.JSONObject

/** The last few warnings, kept only in this app's private storage on the phone. */
object WarningLog {
    private const val PREFS = "warnings"
    private const val KEY = "entries"
    private const val MAX = 50

    data class Entry(val at: Long, val sender: String?, val body: String, val verdict: Verdict)

    @Synchronized
    fun add(context: Context, e: Entry) {
        val arr = JSONArray().put(
            JSONObject().put("at", e.at).put("sender", e.sender ?: JSONObject.NULL).put("body", e.body)
                .put("v", e.verdict.v).put("t", e.verdict.t).put("f", JSONArray(e.verdict.f)).put("c", e.verdict.c),
        )
        val old = JSONArray(prefs(context).getString(KEY, "[]"))
        for (i in 0 until minOf(old.length(), MAX - 1)) arr.put(old.get(i))
        prefs(context).edit().putString(KEY, arr.toString()).apply()
    }

    @Synchronized
    fun all(context: Context): List<Entry> {
        val arr = JSONArray(prefs(context).getString(KEY, "[]"))
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            val f = o.getJSONArray("f")
            Entry(
                o.getLong("at"), if (o.isNull("sender")) null else o.getString("sender"), o.getString("body"),
                Verdict(o.getString("v"), o.getString("t"), (0 until f.length()).map { f.getString(it) }, o.getDouble("c")),
            )
        }
    }

    fun clear(context: Context) = prefs(context).edit().remove(KEY).apply()

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
