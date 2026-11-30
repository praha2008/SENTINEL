package app.sentinel.core.sms

import app.sentinel.core.money.Money
import app.sentinel.core.money.Paise
import java.time.Instant
import java.time.ZoneOffset
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** Same cases as the server's tests/test_sms_parser.py, so both parsers behave identically. */
class SmsParserTest {
    private val now: Instant = Instant.parse("2026-11-30T10:00:00Z")
    private fun parse(text: String, sender: String? = null) = SmsParser.parse(text, sender, now)
    private fun rs(s: String) = Paise.parse(s)

    @Test fun `spec example message`() {
        val p = parse("Your A/c XX1234 is debited by Rs.180.00 on 30-Nov-26 through UPI to RAHUL@OKAXIS. Avl Bal: Rs.2820.")
        assertEquals(MessageType.DEBIT, p.type)
        assertEquals(rs("180"), p.amount)
        assertEquals(Direction.DEBIT, p.direction)
        assertEquals("Rahul", p.counterparty)
        assertEquals("rahul@okaxis", p.upiId)
        assertEquals("1234", p.accountMask)
        assertEquals("2026-11-30", p.occurredAt!!.toLocalDate().toString())
        assertEquals(rs("2820"), p.availableBalance)
        assertEquals("upi", p.paymentMethod)
        assertTrue(p.confidence >= 0.6)
    }

    private data class Case(val text: String, val sender: String, val amount: String, val dir: Direction,
                            val party: String, val ref: String, val bank: String)

    @Test fun `bank templates`() {
        val cases = listOf(
            Case("Sent Rs.180.00 From HDFC Bank A/C *1234 To RAHUL KUMAR On 30/11/26 Ref 433512345678 Not You? Call 18002586161",
                "VM-HDFCBK", "180.00", Direction.DEBIT, "Rahul Kumar", "433512345678", "HDFC Bank"),
            Case("Credit Alert! Rs.3000.00 credited to HDFC Bank A/c XX1234 on 01-11-26 from VPA dad@oksbi (UPI 433512345670)",
                "HDFCBK", "3000.00", Direction.CREDIT, "Dad", "433512345670", "HDFC Bank"),
            Case("Dear UPI user A/C X1234 debited by 180.0 on date 30Nov26 trf to RAHUL KUMAR Refno 433512345678. If not u? call 1800111109. -SBI",
                "SBIUPI", "180.00", Direction.DEBIT, "Rahul Kumar", "433512345678", "State Bank of India"),
            Case("ICICI Bank Acct XX234 debited for Rs 250.00 on 29-Nov-26; SWIGGY credited. UPI:433512345679. Call 18002662",
                "ICICIB", "250.00", Direction.DEBIT, "Swiggy", "433512345679", "ICICI Bank"),
            Case("INR 499.00 debited A/c no. XX1234 30-11-26 10:15:20 UPI/P2M/433512345680/NETFLIX Not you? Axis Bank",
                "AXISBK", "499.00", Direction.DEBIT, "Netflix", "433512345680", "Axis Bank"),
            Case("Sent Rs.120.00 from Kotak Bank AC X1234 to rapido@ybl on 30-11-26.UPI Ref 433512345681.",
                "KOTAKB", "120.00", Direction.DEBIT, "Rapido", "433512345681", "Kotak Bank"),
            // Indian Bank formats (from real messages; account numbers and names changed).
            Case("Your A/c *1234 is credited with Rs.3000.00 on 30-11-26 by R K SURESH. RRN 977500000611. Available balance is Rs. 3630.28 - Indian Bank",
                "AD-INDBNK", "3000.00", Direction.CREDIT, "R K Suresh", "977500000611", "Indian Bank"),
            Case("A/c *1234 debited Rs. 20.00 on 15-07-26 to ANNAI STORES. UPI:619600000194. Not you? SMS BLOCK to 9289592895, Dial 1930 for Cyber Fraud - Indian Bank",
                "AD-INDBNK", "20.00", Direction.DEBIT, "Annai Stores", "619600000194", "Indian Bank"),
            Case("Sent Rs.182.00 from A/c *1234 on 21-07-26 to MURUGAN CATERERS AND CREATORS.RRN 656800000370.Avl Bal Rs.1558.70.Not you?SMS BLOCK to 9289592895-Indian Bank",
                "JD-INDBNK-S", "182.00", Direction.DEBIT, "Murugan Caterers And Creators", "656800000370", "Indian Bank"),
        )
        for (c in cases) {
            val p = parse(c.text, c.sender)
            assertEquals(rs(c.amount), p.amount, c.text)
            assertEquals(c.dir, p.direction, c.text)
            assertEquals(c.party, p.counterparty, c.text)
            assertEquals(c.ref, p.reference, c.text)
            assertEquals(c.bank, p.bank, c.text)
            assertNotNull(p.template, c.text)
            assertTrue(p.confidence >= 0.9, "${p.confidence} for ${c.text}")
        }
    }

    @Test fun `message classification`() {
        val cases = mapOf(
            "123456 is your OTP for transaction of Rs.500 at Amazon. Do not share it with anyone." to MessageType.OTP,
            "Congratulations! You are pre-approved for an instant loan of Rs.50,000. Apply now!" to MessageType.PROMO,
            "Your transaction of Rs.250.00 to SWIGGY has failed. Amount if debited will be refunded." to MessageType.FAILED,
            "Refund of Rs.799.00 for your Amazon order has been credited to your A/c XX1234 on 28-11-26." to MessageType.REFUND,
            "Rs.180.00 debited on 25-11-26 has been reversed and credited back to your A/c XX1234." to MessageType.REVERSAL,
            "The available balance in your A/c XX1234 is Rs.2,820.00 as on 30-11-26." to MessageType.BALANCE,
            "Your payment of Rs.300 to priya@okicici is pending. It will be credited within 24 hrs." to MessageType.PENDING,
            "Hi! Your college fest starts tomorrow, see you there." to MessageType.UNKNOWN,
        )
        for ((text, expected) in cases) assertEquals(expected, SmsParser.classify(text), text)
    }

    @Test fun `otp and promo never yield amounts`() {
        for (text in listOf("482913 is your OTP for Rs.95.00. Do not share. -SBI",
            "Get cashback up to Rs.500 on your next recharge! Click here")) {
            val p = parse(text)
            assertFalse(p.isTransaction)
            assertNull(p.amount)
        }
    }

    @Test fun `refund and failed details`() {
        val p = parse("Refund of Rs.799.00 for your Amazon order has been credited to your A/c XX1234 on 28-11-26. Ref 433512345690")
        assertEquals(MessageType.REFUND, p.type)
        assertEquals(Direction.CREDIT, p.direction)
        assertEquals(rs("799"), p.amount)
        assertEquals("Amazon", p.counterparty)
        val f = parse("Your transaction of Rs.250.00 to SWIGGY has failed.")
        assertEquals(MessageType.FAILED, f.type)
        assertEquals(rs("250"), f.amount)
    }

    @Test fun `balance amount is not mistaken for transaction amount`() {
        val p = parse("A/c XX1234 debited Rs.50.00 on 29-11-26 to canteen@ybl. Avl Bal Rs.12,345.67")
        assertEquals(rs("50"), p.amount)
        assertEquals(rs("12345.67"), p.availableBalance)
    }

    @Test fun `indian amount formatting`() {
        val p = parse("Rs.1,25,000.00 credited to your A/c XX4321 on 01-11-26 from ACME TECHNOLOGIES PVT LTD (salary). Ref 123456789012")
        assertEquals(rs("125000"), p.amount)
        assertEquals(Direction.CREDIT, p.direction)
    }

    @Test fun `missing date uses receive time with warning`() {
        val p = parse("Paid ₹60 to Campus Canteen")
        assertEquals(rs("60"), p.amount)
        assertEquals("Campus Canteen", p.counterparty)
        assertTrue("date_not_found_used_receive_time" in p.warnings)
        assertEquals(now.atZone(ZoneOffset.UTC).toLocalDate(), p.occurredAt!!.toLocalDate())
    }

    @Test fun `absurd amount rejected`() {
        val p = parse("A/c XX1234 debited by Rs.999999999.00 on 30-11-26 to someone@ybl")
        assertNull(p.amount)
        assertEquals(0.0, p.confidence)
    }

    @Test fun `name from upi`() {
        assertEquals("Rahul Kumar", SmsParser.nameFromUpi("rahul.kumar99@okaxis"))
        assertEquals("Swiggy", SmsParser.nameFromUpi("swiggy.stores@icici"))
    }

    @Test fun `indian bank balance and account`() {
        val p = parse("Sent Rs.182.00 from A/c *1234 on 21-07-26 to MURUGAN CATERERS AND CREATORS.RRN 656800000370.Avl Bal Rs.1558.70.Not you?SMS BLOCK to 9289592895-Indian Bank")
        assertEquals("1234", p.accountMask)
        assertEquals(rs("1558.70"), p.availableBalance)
        assertEquals("2026-07-21", p.occurredAt!!.toLocalDate().toString())
        val c = parse("Your A/c *1234 is credited with Rs.3000.00 on 30-11-26 by R K SURESH. RRN 977500000611. Available balance is Rs. 3630.28 - Indian Bank")
        assertEquals(rs("3630.28"), c.availableBalance)
    }

    /** Formats published online (names and numbers changed). No bank template: the generic rules must cope. */
    @Test fun `other banks via generic rules`() {
        data class G(val text: String, val amount: String, val dir: Direction, val party: String, val ref: String?)
        val cases = listOf(
            G("A/c X0298 debited INR 80.00 Dt 20-05-26 21:25:48 to RAVI thru UPI:650600000182.Bal INR 165.00 Not u?Fwd this SMS to 9264092640 to block UPI.-PNB",
                "80.00", Direction.DEBIT, "Ravi", "650600000182"),
            G("A/c X0298 credited for INR 593.00 on 30-05-26 19:01:10 by ARUN KUMAR thru UPI.AvlBal INR 856.50 -PNB",
                "593.00", Direction.CREDIT, "Arun Kumar", null),
            G("Dear Customer, Acct XX280 is credited with Rs 21000.00 on 04-May-26 from ARUN KUMAR. UPI:122500000796-ICICI Bank.",
                "21000.00", Direction.CREDIT, "Arun Kumar", "122500000796"),
            G("Rs.500.00 debited from a/c **1234 on 14-MAY-26 at MERCHANT STORE. Avl bal Rs.12,540",
                "500.00", Direction.DEBIT, "Merchant Store", null),
        )
        for (c in cases) {
            val p = parse(c.text)
            assertEquals(rs(c.amount), p.amount, c.text)
            assertEquals(c.dir, p.direction, c.text)
            assertEquals(c.party, p.counterparty, c.text)
            if (c.ref != null) assertEquals(c.ref, p.reference, c.text)
            assertTrue(p.confidence >= 0.6, "${p.confidence} for ${c.text}")
        }
    }

    @Test fun `money formatting`() {
        assertEquals("₹20", Money.format(Paise.rupees(20)))
        assertEquals("₹12.50", Money.format(Paise.parse("12.5")!!))
        assertEquals("₹1,23,456", Money.format(Paise.rupees(123456)))
        assertEquals("-₹2,600", Money.format(Paise.rupees(-2600)))
        assertEquals(listOf(Paise(334), Paise(333), Paise(333)), Paise(1000).splitEvenly(3))
        assertNull(Paise.parse("12.345"))
        assertNull(Paise.parse("abc"))
    }

    @Test fun `money received from someone, in bank SMS and payment-app alerts`() {
        val cases = listOf(
            Triple("AD-INDBNK", "Your A/c *1234 is credited with Rs.20.00 on 30-11-26 by UPI/RAHUL K. RRN 977500000612 - Indian Bank", "Rahul K"),
            Triple("AD-INDBNK", "Rs.20.00 credited to your A/c *1234 by UPI from RAHUL K on 30-11-26. UPI Ref 123456789012 -Indian Bank", "Rahul K"),
            Triple("VM-SBIUPI", "Dear SBI User, your A/c X1234-credited by Rs.20.00 on 30Nov26 transfer from RAHUL K Ref No 123456789012 -SBI", "Rahul K"),
            Triple("AX-HDFCBK", "Rs.20.00 credited to a/c **1234 on 30-11-26 by a/c linked to VPA rahul@okaxis (UPI Ref No 123456789012).", "Rahul"),
            Triple("Google Pay", "Rahul K paid you ₹20.00", "Rahul K"),
            Triple("Google Pay", "₹20.00 received from Rahul K", "Rahul K"),
            Triple("Navi", "Payment received. You've received ₹20 from RAHUL K", "Rahul K"),
            Triple("PhonePe", "Received ₹20 from Rahul K", "Rahul K"),
        )
        for ((sender, text, party) in cases) {
            val p = parse(text, sender)
            assertEquals(Direction.CREDIT, p.direction, text)
            assertEquals(rs("20"), p.amount, text)
            assertEquals(party, p.counterparty, text)
            assertTrue(p.confidence >= 0.5, text)
        }
        val navi = parse("Payment successful. You've paid ₹30 to Hotel Geetham", "Navi")
        assertEquals(Direction.DEBIT, navi.direction)
        assertEquals("Hotel Geetham", navi.counterparty)
    }
}
