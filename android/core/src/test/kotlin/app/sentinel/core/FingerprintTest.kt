package app.sentinel.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotEquals

class FingerprintTest {
    @Test fun `whitespace and case do not change the fingerprint`() {
        assertEquals(Fingerprint.of("Rs.180 debited\n to RAHUL"), Fingerprint.of("  rs.180   debited to rahul "))
    }

    @Test fun `different messages differ`() {
        assertNotEquals(Fingerprint.of("Rs.180 debited"), Fingerprint.of("Rs.181 debited"))
        assertEquals(64, Fingerprint.of("x").length)
    }
}
