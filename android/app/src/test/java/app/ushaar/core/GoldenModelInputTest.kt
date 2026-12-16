package app.ushaar.core

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Cross-language contract: for every golden case exported by
 * pipelines/tools/export_golden.py, the Kotlin port must build exactly the model
 * input (and chat prompt) that Python built for training and evaluation.
 */
class GoldenModelInputTest {
    private val res = ShieldResources(
        File("src/main/assets/shield_resources.json").readText(),
        File("src/main/assets/public_suffixes.txt").readText(),
    )
    private val input = ModelInput(res)

    @Test
    fun everyGoldenCaseMatchesPythonExactly() {
        val cases = File("src/test/resources/golden_model_input.jsonl").readLines().filter { it.isNotBlank() }
        assertTrue("expected hundreds of golden cases", cases.size > 300)
        val failures = mutableListOf<String>()
        for ((i, line) in cases.withIndex()) {
            val c = JSONObject(line)
            val sender = if (c.isNull("sender")) null else c.getString("sender")
            val got = input.build(c.getString("body"), sender)
            if (got != c.getString("expected")) {
                failures += "#$i\n  expected: ${c.getString("expected")}\n  got:      $got"
            } else if (input.chatPrompt(got) != c.getString("chat_prompt")) {
                failures += "#$i chat prompt differs"
            }
        }
        assertEquals("mismatches:\n" + failures.take(10).joinToString("\n"), 0, failures.size)
    }

    @Test
    fun levenshteinRespectsTheCap() {
        assertEquals(1, LinkAnalyzer.levenshtein("hdfcbamk", "hdfcbank", 1))
        assertEquals(2, LinkAnalyzer.levenshtein("abc", "xyzw", 1))
        assertEquals(0, LinkAnalyzer.levenshtein("same", "same", 2))
    }
}
