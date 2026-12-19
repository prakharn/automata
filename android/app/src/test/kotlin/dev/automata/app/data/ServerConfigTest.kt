package dev.automata.app.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerConfigTest {
    @Test
    fun parseFullPairingLinkExtractsBaseUrlAndCode() {
        val parsed = ConnectionParser.parse("http://192.168.1.42:8786/pair?code=secret_123").getOrThrow()
        assertEquals("http://192.168.1.42:8786", parsed.baseUrl)
        assertEquals("secret_123", parsed.pairCode)
        assertEquals("http://192.168.1.42:8786/pair?code=secret_123", parsed.pairUrl)
    }

    @Test
    fun parseBareIpDefaultsToRemotePort() {
        val parsed = ConnectionParser.parse("100.88.10.5", "mycode").getOrThrow()
        assertEquals("http://100.88.10.5:8786", parsed.baseUrl)
        assertEquals("mycode", parsed.pairCode)
    }

    @Test
    fun parseHttpsTailscaleUrlKeepsHttpsWithoutAddingHttpPort() {
        val parsed = ConnectionParser.parse("https://desk.tail123.ts.net/pair?code=tok").getOrThrow()
        assertEquals("https://desk.tail123.ts.net", parsed.baseUrl)
        assertEquals("tok", parsed.pairCode)
    }

    @Test
    fun parseRejectsInvalidSchemeOrEmptyHost() {
        assertTrue(ConnectionParser.parse("").isFailure)
        assertTrue(ConnectionParser.parse("ftp://192.168.1.1:8786").isFailure)
    }
}
