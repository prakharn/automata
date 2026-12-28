package dev.automata.app.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.net.URLDecoder
import java.net.URLEncoder
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

data class ConnectionConfig(
    val baseUrl: String,
    val pairCode: String = "",
    /** The PC's other addresses, such as its Tailscale one. */
    val alternates: List<String> = emptyList(),
) {
    val addresses: List<String>
        get() = (listOf(baseUrl) + alternates).distinct()

    /** The same PC, opened through another of its addresses. */
    fun at(address: String): ConnectionConfig =
        copy(baseUrl = address, alternates = addresses - address)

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
    private const val MAX_ALTERNATES = 6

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
        val queryCode = queryParams(uri.rawQuery, "code").firstOrNull()
        val pairCode = queryCode?.takeIf { it.isNotBlank() } ?: extraCode.trim()
        // Each "alt" is a plain address, so this goes one level deep.
        val alternates = queryParams(uri.rawQuery, "alt").take(MAX_ALTERNATES)
            .mapNotNull { parse(it.substringBefore('?')).getOrNull()?.baseUrl }
            .distinct() - baseUrl
        return Result.success(ConnectionConfig(baseUrl, pairCode, alternates))
    }

    private fun isNumericLanHost(host: String): Boolean =
        host.all { it.isDigit() || it == '.' || it == ':' }

    private fun queryParams(rawQuery: String?, name: String): List<String> =
        rawQuery.orEmpty().split('&')
            .filter { URLDecoder.decode(it.substringBefore('='), "UTF-8") == name }
            .map { URLDecoder.decode(it.substringAfter('=', ""), "UTF-8") }
}

class ConnectionStore(context: Context) {
    private val prefs = context.getSharedPreferences("automata_prefs", Context.MODE_PRIVATE)

    fun load(): ConnectionConfig? {
        val base = prefs.getString(KEY_BASE_URL, null)?.trim().orEmpty()
        if (base.isEmpty()) return null
        val code = prefs.getString(KEY_PAIR_CODE, "").orEmpty()
        val alternates = prefs.getString(KEY_ALTERNATES, "").orEmpty().lines().filter { it.isNotBlank() }
        return ConnectionConfig(base, code, alternates)
    }

    fun save(config: ConnectionConfig) {
        val history = recentHosts().toMutableList().apply {
            remove(config.baseUrl)
            add(0, config.baseUrl)
        }.take(5)
        prefs.edit()
            .putString(KEY_BASE_URL, config.baseUrl)
            .putString(KEY_PAIR_CODE, config.pairCode)
            .putString(KEY_ALTERNATES, config.alternates.joinToString("\n"))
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
        private const val KEY_ALTERNATES = "alternates"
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
                            "Scan the code in Settings → Phone access on the PC."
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

/** What the paired PC answers to [nonce]: only something that knows the pairing code can compute it. */
internal fun pairProof(code: String, nonce: String): String {
    val mac = Mac.getInstance("HmacSHA256")
    mac.init(SecretKeySpec(code.toByteArray(), "HmacSHA256"))
    return mac.doFinal("automata-pair:$nonce".toByteArray()).joinToString("") { "%02x".format(it) }
}

/**
 * Whether the paired PC answers at this address. On another Wi-Fi, some other device can have the PC's
 * home address, and it must not be sent the pairing code.
 */
private suspend fun isPairedPc(config: ConnectionConfig): Boolean = withContext(Dispatchers.IO) {
    val nonce = ByteArray(16).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
    var conn: HttpURLConnection? = null
    try {
        conn = (URL("${config.baseUrl}/pair/check?n=$nonce").openConnection() as HttpURLConnection).apply {
            connectTimeout = 3000
            readTimeout = 3000
            instanceFollowRedirects = false
        }
        if (conn.responseCode != 200) return@withContext false
        val body = ByteArray(512)
        val length = conn.inputStream.use { it.read(body) }.coerceAtLeast(0)
        val proof = Regex("\"proof\"\\s*:\\s*\"([0-9a-f]{64})\"").find(String(body, 0, length))?.groupValues?.get(1)
        proof != null && MessageDigest.isEqual(proof.toByteArray(), pairProof(config.pairCode, nonce).toByteArray())
    } catch (_: IOException) {
        false
    } finally {
        conn?.disconnect()
    }
}

/** Addresses that also work away from home come first, and HTTPS before those. */
internal fun preferred(addresses: List<String>): List<String> = addresses.sortedBy {
    when {
        it.startsWith("https://") -> 0
        it.startsWith("http://100.") -> 1
        else -> 2
    }
}

/** The PC at the best of its addresses that answers, or null. */
suspend fun findPc(config: ConnectionConfig): ConnectionConfig? {
    if (config.pairCode.isBlank()) return null
    return coroutineScope {
        preferred(config.addresses).map { address ->
            async { config.at(address).takeIf { isPairedPc(it) } }
        }.awaitAll().firstOrNull { it != null }
    }
}

/** Opening the app: stay on the address used last while it works, since the page's saved data belongs to it. */
suspend fun reconnect(config: ConnectionConfig): ConnectionConfig = when {
    config.alternates.isEmpty() || isPairedPc(config) -> config
    else -> findPc(config) ?: config
}
