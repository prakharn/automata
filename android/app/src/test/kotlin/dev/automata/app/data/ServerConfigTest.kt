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
    fun parseKeepsEveryAddressFromTheCode() {
        val parsed = ConnectionParser.parse(
            "http://192.168.1.42:8786/pair?code=tok&alt=http%3A%2F%2F100.88.1.2%3A8786" +
                "&alt=https%3A%2F%2Fdesk.tail1.ts.net&alt=ftp%3A%2F%2Fbad&alt=http%3A%2F%2F192.168.1.42%3A8786",
        ).getOrThrow()
        assertEquals("tok", parsed.pairCode)
        assertEquals(listOf("http://100.88.1.2:8786", "https://desk.tail1.ts.net"), parsed.alternates)
        assertEquals(
            listOf("https://desk.tail1.ts.net", "http://100.88.1.2:8786", "http://192.168.1.42:8786"),
            preferred(parsed.addresses),
        )
        val moved = parsed.at("https://desk.tail1.ts.net")
        assertEquals("https://desk.tail1.ts.net/pair?code=tok", moved.pairUrl)
        assertEquals(parsed.addresses.toSet(), moved.addresses.toSet())
    }

    @Test
    fun proofMatchesWhatThePcSends() {
        // hmac.new(b"tok", b"automata-pair:" + b"0123456789abcdef" * 2, "sha256") in Python
        assertEquals("37d8222f47a8ab11579cb0d5c8a19645e85220086ca696bf08b45d9804faf44f", pairProof("tok", "0123456789abcdef0123456789abcdef"))
    }

    @Test
    fun parseRejectsInvalidSchemeOrEmptyHost() {
        assertTrue(ConnectionParser.parse("").isFailure)
        assertTrue(ConnectionParser.parse("ftp://192.168.1.1:8786").isFailure)
    }
}
