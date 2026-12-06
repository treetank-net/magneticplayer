package net.treetank.magneticplayer

import androidx.compose.runtime.Composable
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.ln

/** A Discover row in the rotating pool: [interestKey] ("g:<genre>", "p:<person>"…) and a [base] weight. */
class PoolRow(val key: String, val interestKey: String?, val base: Double, val content: @Composable () -> Unit)

/**
 * What the household opens (plan-navigation.md, decision 4; agent 1.36+, GET/POST /api/catalog/interest): a title page
 * opened sends its genres, first actors, director and "kids"; Discover orders its pool of rows by the sums, with a
 * draw that changes once a day.
 */
object CatalogInterest {
    /** Rows of the pool shown at once; the others come on other days or with other opens. */
    const val POOL_ROWS = 7

    fun keys(x: CatItem): List<String> = buildList {
        x.genres.forEach { add("g:$it") }
        x.cast.take(3).forEach { add("p:$it") }
        x.directors.take(1).forEach { add("d:$it") }
        if (x.fitsAge(7)) add("k:kids")
    }.filter { it.length <= 120 }

    /** A title page opened: counted on the title's server (agent 1.36+). */
    fun opened(scope: CoroutineScope, api: Api, x: CatItem) {
        if (!api.srv.catalogInterest) return
        val k = keys(x).takeIf { it.isNotEmpty() } ?: return
        scope.launch(Dispatchers.IO) {
            runCatching { api.request("POST", "/api/catalog/interest", JSONObject().put("keys", JSONArray(k)), 4000) }
        }
    }

    /** The household's counts, summed over the servers (on the IO dispatcher). */
    fun load(apis: List<Api>): Map<String, Double> {
        val out = HashMap<String, Double>()
        apis.distinctBy { it.srv.key }.filter { it.srv.catalogInterest }.forEach { a ->
            runCatching { JSONObject(a.request("GET", "/api/catalog/interest", null, 4000)).optJSONObject("keys") }.getOrNull()?.let { o ->
                o.keys().forEach { k -> out[k] = (out[k] ?: 0.0) + o.optDouble(k, 0.0) }
            }
        }
        return out
    }

    /** The pool in order: opens (log-scaled, so one favourite doesn't take every place), the base weight, the day's draw. */
    fun order(pool: List<PoolRow>, interest: Map<String, Double>, day: Long = System.currentTimeMillis() / 86_400_000L): List<PoolRow> =
        pool.sortedByDescending { r ->
            val n = r.interestKey?.let { interest[it] } ?: 0.0
            2.0 * ln(1.0 + n) + r.base + kotlin.random.Random((day * 1_000_003L) xor r.key.hashCode().toLong()).nextDouble()
        }.take(POOL_ROWS)
}
