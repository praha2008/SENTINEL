package app.sentinel.core

import app.sentinel.core.CapturePolicy.Verdict
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

class CapturePolicyTest {
    private val gpay = "com.google.android.apps.nbu.paisa.user"
    private val sms = "com.google.android.apps.messaging"

    @Test fun `bank debit SMS from a DLT sender is queued as sms`() {
        val d = CapturePolicy.decide(sms, "AX-HDFCBK", "Rs.180.00 debited from A/c XX1234 on 30-11-26 to VPA rahul@okaxis (UPI Ref 433512345678)")
        assertTrue(d.shouldQueue)
        assertEquals("sms", d.channel)
    }

    @Test fun `payment app notification is queued as notification`() {
        val d = CapturePolicy.decide(gpay, "Payment successful", "₹250 paid to Swiggy")
        assertTrue(d.shouldQueue)
        assertEquals("notification", d.channel)
    }

    @Test fun `personal SMS from a contact never leaves the phone even if it mentions money`() {
        val d = CapturePolicy.decide(sms, "Mom", "I sent Rs 500 to your account, did you get it?")
        assertEquals(Verdict.UNTRUSTED_SOURCE, d.verdict)
        assertFalse(d.shouldQueue)
        assertNull(d.channel)
    }

    @Test fun `apps outside the allowlist are ignored`() {
        assertFalse(CapturePolicy.decide("com.whatsapp", "Rahul", "paid Rs.200 for pizza").shouldQueue)
    }

    @Test fun `OTPs are dropped on device`() {
        assertEquals(Verdict.OTP, CapturePolicy.classifyText("482913 is your OTP for a transaction of Rs.95.00. Do not share it."))
    }

    @Test fun `promotions are dropped even when they mention an amount`() {
        assertEquals(Verdict.PROMOTION, CapturePolicy.classifyText("Get cashback up to Rs.100 when you pay your bill with PhonePe! Offer valid today."))
        assertEquals(Verdict.PROMOTION, CapturePolicy.classifyText("You are pre-approved for a personal loan. Apply now!"))
    }

    @Test fun `balance enquiry alone is not a transaction`() {
        assertEquals(Verdict.BALANCE_ONLY, CapturePolicy.classifyText("Available balance in A/c XX1234 is Rs.2,820.00 as on 30-11-26"))
    }

    @Test fun `failed payments are still forwarded so the server can mark a pending txn failed`() {
        assertEquals(Verdict.CANDIDATE, CapturePolicy.classifyText("Your transaction of Rs.120.00 to rapido@ybl has failed."))
    }

    @Test fun `refunds and credits are candidates`() {
        assertEquals(Verdict.CANDIDATE, CapturePolicy.classifyText("Refund of Rs.799.00 for your Amazon order has been credited to A/c XX1234"))
        assertEquals(Verdict.CANDIDATE, CapturePolicy.classifyText("INR 3,000.00 credited to A/c XX1234 by DAD"))
    }

    @Test fun `bank sender IDs are recognised`() {
        assertTrue(CapturePolicy.isBankSender("VM-SBIUPI"))
        assertTrue(CapturePolicy.isBankSender("jd-icicit-s"))
        assertFalse(CapturePolicy.isBankSender("+919876543210"))
        assertFalse(CapturePolicy.isBankSender("Rahul"))
        assertFalse(CapturePolicy.isBankSender("Rahul K"))
        assertTrue(CapturePolicy.isBankSender("INDBNK"))
        assertTrue(CapturePolicy.isBankSender("JD-INDBNK-S"))
    }
}
