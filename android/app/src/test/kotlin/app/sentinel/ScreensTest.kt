package app.sentinel

import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextClearance
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.sentinel.core.model.Source
import app.sentinel.data.ThemeChoice
import app.sentinel.ui.MainActivity
import kotlinx.coroutines.runBlocking
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * Drives the real app UI (MainActivity + Compose) through every screen on a simulated phone
 * (412 x 915 dp, like a OnePlus) and saves a screenshot of each to docs/screenshots/android.
 */
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(application = TestApp::class, sdk = [34], qualifiers = "w412dp-h915dp-xhdpi")
class ScreensTest {
    @get:Rule val rule = createAndroidComposeRule<MainActivity>()

    private val app: TestApp get() = ApplicationProvider.getApplicationContext()
    private val dir = File(System.getProperty("screenshots.dir") ?: "build/screenshots", "android").apply { mkdirs() }

    /** All windows on screen (the activity, then dialogs / bottom sheets on top). */
    private fun windows(): List<View> {
        val cls = Class.forName("android.view.WindowManagerGlobal")
        val global = cls.getMethod("getInstance").invoke(null)
        val field = cls.getDeclaredField("mViews").apply { isAccessible = true }
        @Suppress("UNCHECKED_CAST")
        return (field.get(global) as List<View>).filter { it.isShown && it.width > 0 }
    }

    private fun shot(name: String) {
        rule.waitForIdle()
        val views = windows()
        val base = views.first()
        val bmp = Bitmap.createBitmap(base.width, base.height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bmp)
        views.forEachIndexed { i, v ->
            if (i > 0) canvas.drawColor(0x99000000.toInt()) // the dim behind a sheet or dialog
            val at = IntArray(2).also { v.getLocationOnScreen(it) }
            canvas.save(); canvas.translate(at[0].toFloat(), at[1].toFloat()); v.draw(canvas); canvas.restore()
        }
        File(dir, "$name.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    private fun tab(label: String) = rule.onNodeWithContentDescription(label, useUnmergedTree = true).performClick()

    @Test fun everyScreen() {
        rule.onNodeWithText("SENTINEL").assertExists()
        shot("01-setup")

        runBlocking {
            seedSampleMonth(app.repo)
            app.repo.capture("A/c *1234 debited Rs. 120.00 on 18-11-26 to SRI KRISHNA SWEETS. UPI:619600000777. - Indian Bank",
                "JD-INDBNK-S", Source.SMS, TestApp.NOW)
        }
        rule.waitUntil(5000) { rule.onAllNodesWithText("Hey, Arjun").fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("You spent ₹120 at Sri Krishna Sweets, right?").assertExists()
        shot("02-home")

        tab("Spends")
        rule.onNodeWithText("Chai Point").assertExists()
        shot("03-spends")
        rule.onNodeWithText("Search name, note, friend…").performTextInput("Geetham")
        rule.onAllNodesWithText("Geetham")[1].performClick()
        rule.onNodeWithText("Edit record").assertExists()
        shot("04-edit")
        rule.onNodeWithText("Cancel").performScrollTo().performClick()
        rule.onAllNodesWithText("Geetham")[0].performTextClearance()
        rule.waitUntil(3000) { rule.onAllNodesWithText("Edit record").fetchSemanticsNodes().isEmpty() }

        tab("Friends")
        rule.onNodeWithText("Friends & splits").assertExists()
        shot("05-friends")
        rule.onNodeWithText("Rahul").performClick()
        rule.onNodeWithText("You owe Rahul ₹200").assertExists()
        shot("06-friend")
        rule.onNodeWithText("Pay back ₹200").performClick()
        rule.waitUntil(5000) { rule.onAllNodesWithText("Paying Rahul back").fetchSemanticsNodes().isNotEmpty() }
        shot("07-pay-back")

        rule.onNodeWithText("Change").performClick()
        rule.onNodeWithText("Type UPI id").performClick()
        rule.onNodeWithText("UPI id").performTextInput("geetham.rest@okicici")
        rule.onNodeWithText("Next").performClick()
        rule.onNodeWithText("How much?").performTextInput("200")
        rule.onNodeWithText("YOU'LL STILL HAVE").assertExists()
        shot("08-scan-pay")

        rule.onNodeWithText("Change").performClick()
        rule.onNodeWithText("Mobile number").performClick()
        rule.onAllNodesWithText("Mobile number").onFirst().performTextInput("98765 43210")
        rule.onNodeWithText("Name (optional)").performTextInput("Karthik")
        rule.onNodeWithText("Next").performClick()
        rule.onNodeWithText("How much?").performTextInput("150")
        rule.onNodeWithText("Mobile +91 9876543210").assertExists()
        shot("08b-pay-mobile")

        tab("Settings")
        shot("09-settings")

        app.profiles.setTheme(ThemeChoice.JARVIS)
        tab("Home")
        rule.onAllNodesWithText("Hey, Arjun").onFirst().assertExists()
        shot("10-home-jarvis")
    }
}
