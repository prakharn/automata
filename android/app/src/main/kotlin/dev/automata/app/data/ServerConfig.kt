package dev.automata.app.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.net.URLDecoder
import java.net.URLEncoder

data class ConnectionConfig(
    val baseUrl: String,
    val pairCode: String = "",
) {
    val pairUrl: String
        get() = if (pairCode.isNotBlank()) {
            "$baseUrl/pair?code=${URLEncoder.encode(pairCode, "UTF-8")}"
        } else {
            "$baseUrl/"
        }

    val homeUrl: String
        get() = "$baseUrl/"

    val hostLabel: String
        get() = baseUrl.removePrefix("https://").removePrefix("http://")
}

sealed interface ProbeResult {
    data class Ready(val requiresPairing: Boolean) : ProbeResult
    data class Failed(val message: String) : ProbeResult
}

object ConnectionParser {
    const val DEFAULT_REMOTE_PORT = 8786

    fun parse(rawInput: String, extraCode: String = ""): Result<ConnectionConfig> {
        val trimmed = rawInput.trim()
        if (trimmed.isEmpty()) {
            return Result.failure(IllegalArgumentException("Enter your PC address or pairing link."))
        }
        val hasScheme = trimmed.contains("://")
        val candidate = if (hasScheme) trimmed else "http://$trimmed"
        val uri = try {
            URI.create(candidate)
        } catch (_: IllegalArgumentException) {
            return Result.failure(IllegalArgumentException("That doesn't look like a valid address or pairing link."))
        }
        val scheme = (uri.scheme ?: "").lowercase()
        if (scheme != "http" && scheme != "https") {
            return Result.failure(IllegalArgumentException("Use an http:// or https:// address."))
        }
        val host = uri.host
        if (host.isNullOrBlank()) {
            return Result.failure(IllegalArgumentException("Include the PC's IP address or hostname."))
        }
        val formattedHost = if (host.contains(':') && !host.startsWith("[")) "[$host]" else host
        val port = when {
            uri.port != -1 -> uri.port
            scheme == "http" && !hasScheme -> DEFAULT_REMOTE_PORT
            scheme == "http" && isNumericLanHost(host) -> DEFAULT_REMOTE_PORT
            else -> -1
        }
        val baseUrl = buildString {
            append(scheme).append("://").append(formattedHost)
            if (port != -1) append(':').append(port)
        }
        val queryCode = extractQueryParam(uri.rawQuery, "code")
        val pairCode = queryCode?.takeIf { it.isNotBlank() } ?: extraCode.trim()
        return Result.success(ConnectionConfig(baseUrl = baseUrl, pairCode = pairCode))
    }

    private fun isNumericLanHost(host: String): Boolean =
        host.all { it.isDigit() || it == '.' || it == ':' }

    private fun extractQueryParam(rawQuery: String?, name: String): String? {
        if (rawQuery.isNullOrBlank()) return null
        for (pair in rawQuery.split('&')) {
            val eq = pair.indexOf('=')
            val key = if (eq >= 0) pair.substring(0, eq) else pair
            if (URLDecoder.decode(key, "UTF-8") == name) {
                val value = if (eq >= 0) pair.substring(eq + 1) else ""
                return URLDecoder.decode(value, "UTF-8")
            }
        }
        return null
    }
}

class ConnectionStore(context: Context) {
    private val prefs = context.getSharedPreferences("automata_prefs", Context.MODE_PRIVATE)

    fun load(): ConnectionConfig? {
        val base = prefs.getString(KEY_BASE_URL, null)?.trim().orEmpty()
        if (base.isEmpty()) return null
        val code = prefs.getString(KEY_PAIR_CODE, "").orEmpty()
        return ConnectionConfig(baseUrl = base, pairCode = code)
    }

    fun save(config: ConnectionConfig) {
        val history = recentHosts().toMutableList().apply {
            remove(config.baseUrl)
            add(0, config.baseUrl)
        }.take(5)
        prefs.edit()
            .putString(KEY_BASE_URL, config.baseUrl)
            .putString(KEY_PAIR_CODE, config.pairCode)
            .putString(KEY_RECENT, history.joinToString("\n"))
            .apply()
    }

    fun recentHosts(): List<String> =
        prefs.getString(KEY_RECENT, "")
            .orEmpty()
            .lineSequence()
            .map { it.trim() }
            .filter { it.isNotEmpty() }
            .toList()

    companion object {
        private const val KEY_BASE_URL = "base_url"
        private const val KEY_PAIR_CODE = "pair_code"
        private const val KEY_RECENT = "recent_hosts"
    }
}

private fun errorMessage(conn: HttpURLConnection): String? = try {
    conn.errorStream?.bufferedReader()?.use { it.readText() }
        ?.let { Regex("\"error\"\\s*:\\s*\"([^\"]+)\"").find(it)?.groupValues?.get(1) }
        ?.trimEnd('.')
} catch (e: IOException) {
    null
}

suspend fun probeServer(config: ConnectionConfig): ProbeResult = withContext(Dispatchers.IO) {
    var conn: HttpURLConnection? = null
    try {
        conn = (URL("${config.baseUrl}/api/state").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 4500
            readTimeout = 4500
            instanceFollowRedirects = false
            setRequestProperty("Accept", "application/json")
            // The PC refuses /api/ requests without this header (it blocks cross-site requests).
            setRequestProperty("X-Automata", "1")
        }
        when (val code = conn.responseCode) {
            200 -> ProbeResult.Ready(requiresPairing = false)
            401 -> {
                if (config.pairCode.isNotBlank()) {
                    ProbeResult.Ready(requiresPairing = true)
                } else {
                    ProbeResult.Failed(
                        "PC answered at ${config.hostLabel}, but a pairing code is required. " +
                            "Copy the full /pair?code=... link from Settings → Phone access."
                    )
                }
            }
            // With Phone access off the PC doesn't listen on the phone port at all, so a 403 is
            // some other refusal: show the PC's own reason.
            403 -> ProbeResult.Failed(
                "PC answered at ${config.hostLabel} but refused the connection: " +
                    (errorMessage(conn) ?: "HTTP 403") + "."
            )
            else -> ProbeResult.Failed("PC returned HTTP $code at ${config.hostLabel}.")
        }
    } catch (e: IOException) {
        ProbeResult.Failed(
            "Couldn't reach ${config.hostLabel} (${e.message ?: "connection failed"}). " +
                "Check that Automata is running on the PC, Phone access is on, and both devices share Wi-Fi or Tailscale."
        )
    } finally {
        conn?.disconnect()
    }
}
