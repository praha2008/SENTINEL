package app.sentinel.ui.theme

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/*
 * The animated backgrounds. Everything is drawn with Canvas (no images), so it is original
 * artwork, tiny, and crisp at any screen size.
 *  Spider: a corner web that sways gently, with a small spider bobbing on its thread.
 *  JARVIS: slowly turning HUD rings.
 */

@Composable
fun SkinBackground(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val skin = LocalSkin.current
    val t = rememberInfiniteTransition(label = "bg")
    val sway by t.animateFloat(0f, 1f, infiniteRepeatable(tween(6000, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "sway")
    val spin by t.animateFloat(0f, 360f, infiniteRepeatable(tween(40000, easing = LinearEasing)), label = "spin")
    Box(modifier.fillMaxSize().background(skin.bg)) {
        Canvas(Modifier.fillMaxSize()) {
            if (skin.choice == app.sentinel.data.ThemeChoice.SPIDER) {
                val r = min(size.width, size.height) * 0.95f
                drawWeb(Offset(size.width + r * 0.05f, -r * 0.05f), r, skin.web.copy(alpha = 0.09f), startDeg = 90f, sweepDeg = 90f,
                    spokes = 9, rings = 9, sway = (sway - 0.5f) * 3f)
                drawWeb(Offset(-r * 0.1f, size.height + r * 0.05f), r * 0.55f, skin.web.copy(alpha = 0.05f), startDeg = 270f, sweepDeg = 90f,
                    spokes = 7, rings = 6, sway = (0.5f - sway) * 2f)
                // A small spider hanging from the big web.
                val anchor = Offset(size.width * 0.90f, 0f)
                val drop = size.height * (0.09f + 0.03f * sway)
                drawLine(skin.web.copy(alpha = 0.18f), anchor, Offset(anchor.x, drop), strokeWidth = 1.2f)
                drawSpider(Offset(anchor.x, drop), 9f, skin.accent.copy(alpha = 0.55f))
            } else {
                val c = Offset(size.width * 0.85f, size.height * 0.12f)
                val base = min(size.width, size.height) * 0.42f
                for (i in 0 until 4) {
                    val rad = base * (0.45f + i * 0.2f)
                    rotate(if (i % 2 == 0) spin else -spin * 1.5f, c) {
                        drawArc(skin.web.copy(alpha = 0.10f - i * 0.015f), 0f, 220f - i * 30f, false,
                            topLeft = Offset(c.x - rad, c.y - rad), size = androidx.compose.ui.geometry.Size(rad * 2, rad * 2),
                            style = Stroke(width = if (i == 0) 6f else 2f, cap = StrokeCap.Round))
                    }
                }
                val step = 48f
                var y = step / 2
                while (y < size.height) {
                    var x = step / 2
                    while (x < size.width) { drawCircle(skin.web.copy(alpha = 0.05f), 1.4f, Offset(x, y)); x += step }
                    y += step
                }
            }
        }
        content()
    }
}

/** A radial web: spokes from [center], joined by sagging threads. Angles in degrees, y down. */
fun DrawScope.drawWeb(
    center: Offset, radius: Float, color: Color, startDeg: Float = 0f, sweepDeg: Float = 360f,
    spokes: Int = 12, rings: Int = 7, sway: Float = 0f, stroke: Float = 1.3f,
) {
    val full = sweepDeg >= 360f
    val n = if (full) spokes else spokes + 1
    val angles = List(n) { i -> Math.toRadians((startDeg + sway + sweepDeg * i / (if (full) spokes else spokes)).toDouble()) }
    fun pt(a: Double, r: Float) = Offset(center.x + (cos(a) * r).toFloat(), center.y + (sin(a) * r).toFloat())
    angles.forEach { a -> drawLine(color, center, pt(a, radius), strokeWidth = stroke) }
    for (k in 1..rings) {
        val r = radius * k / (rings + 0.5f)
        val path = Path()
        val count = if (full) n + 1 else n
        for (i in 0 until count) {
            val a = angles[i % n]
            val p = pt(a, r)
            if (i == 0) path.moveTo(p.x, p.y) else {
                val prev = angles[(i - 1) % n]
                val mid = (prev + if (full && i == n) a + 2 * PI else a) / 2
                val c = pt(mid, r * 0.86f) // sag towards the centre
                path.quadraticTo(c.x, c.y, p.x, p.y)
            }
        }
        drawPath(path, color, style = Stroke(width = stroke))
    }
}

private fun DrawScope.drawSpider(at: Offset, s: Float, color: Color) {
    drawCircle(color, s, at)
    drawCircle(color, s * 0.6f, Offset(at.x, at.y + s * 1.3f))
    for (side in listOf(-1f, 1f)) for (i in 0 until 4) {
        val y = at.y - s * 0.4f + i * s * 0.45f
        val knee = Offset(at.x + side * s * 1.6f, y - s * 0.8f + i * s * 0.25f)
        val foot = Offset(at.x + side * s * 2.4f, y + s * 0.6f + i * s * 0.3f)
        drawLine(color, Offset(at.x + side * s * 0.6f, y), knee, strokeWidth = 2f, cap = StrokeCap.Round)
        drawLine(color, knee, foot, strokeWidth = 2f, cap = StrokeCap.Round)
    }
}

/**
 * "Web shot": a web that bursts open from a point and fades. Call [fire] (e.g. after confirming
 * a spend); place [WebBurstLayer] above the content.
 */
class WebBurst {
    internal var center by mutableStateOf<Offset?>(null)
    internal var shots by mutableStateOf(0)
    fun fire(at: Offset? = null) { center = at; shots++ }
}

@Composable
fun rememberWebBurst() = remember { WebBurst() }

@Composable
fun WebBurstLayer(burst: WebBurst, modifier: Modifier = Modifier) {
    val skin = LocalSkin.current
    val progress = remember { Animatable(1f) }
    LaunchedEffect(burst.shots) {
        if (burst.shots == 0) return@LaunchedEffect
        progress.snapTo(0f)
        progress.animateTo(1f, tween(900, easing = FastOutSlowInEasing))
    }
    val p = progress.value
    if (p >= 1f) return
    Canvas(modifier.fillMaxSize()) {
        val c = burst.center ?: Offset(size.width / 2, size.height * 0.35f)
        val r = min(size.width, size.height) * (0.15f + 0.55f * p)
        val alpha = (1f - p) * 0.8f
        if (skin.choice == app.sentinel.data.ThemeChoice.SPIDER) {
            drawWeb(c, r, skin.web.copy(alpha = alpha), spokes = 12, rings = 5, sway = p * 20f, stroke = 2f)
        } else {
            for (i in 1..3) drawCircle(skin.web.copy(alpha = alpha / i), r * i / 3f, c, style = Stroke(width = 3f))
        }
    }
}

/*
 * Touch webs: wherever you touch, a small web shoots open under your finger and fades, like it
 * caught the tap. Taps are only observed (never consumed), so every button works as normal.
 */
class TapWebs {
    internal data class Tap(val id: Long, val at: Offset)
    internal val taps = androidx.compose.runtime.mutableStateListOf<Tap>()
    private var next = 0L
    fun add(at: Offset) {
        taps += Tap(next++, at)
        if (taps.size > 6) taps.removeAt(0)
    }
}

@Composable
fun rememberTapWebs() = remember { TapWebs() }

fun Modifier.catchTaps(webs: TapWebs): Modifier = pointerInput(webs) {
    awaitPointerEventScope {
        while (true) {
            val e = awaitPointerEvent(PointerEventPass.Initial)
            e.changes.forEach { c -> if (c.pressed && !c.previousPressed) webs.add(c.position) }
        }
    }
}

@Composable
fun TapWebLayer(webs: TapWebs) {
    webs.taps.toList().forEach { tap ->
        androidx.compose.runtime.key(tap.id) { TapWeb(tap) { webs.taps.remove(tap) } }
    }
}

@Composable
private fun TapWeb(tap: TapWebs.Tap, done: () -> Unit) {
    val skin = LocalSkin.current
    val p = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        p.animateTo(1f, tween(800, easing = LinearEasing))
        done()
    }
    Canvas(Modifier.fillMaxSize()) {
        val t = p.value
        // Shoots open fast with a little overshoot, holds, then fades.
        val open = (t / 0.3f).coerceAtMost(1f)
        val scale = if (open < 1f) open * 1.12f else 1.12f - 0.12f * ((t - 0.3f) / 0.7f).coerceIn(0f, 1f)
        val alpha = if (t < 0.55f) 0.85f else 0.85f * (1f - (t - 0.55f) / 0.45f)
        val r = 30.dp.toPx() * scale
        val c = skin.web.copy(alpha = alpha.coerceIn(0f, 1f))
        if (skin.choice == app.sentinel.data.ThemeChoice.SPIDER) {
            drawWeb(tap.at, r, c, spokes = 8, rings = 3, sway = t * 12f, stroke = 1.5f)
            // Anchor threads that "catch" the tap.
            for (i in 0 until 4) {
                val a = Math.toRadians((45.0 + 90.0 * i) + t * 12f)
                val from = Offset(tap.at.x + (cos(a) * r).toFloat(), tap.at.y + (sin(a) * r).toFloat())
                val to = Offset(tap.at.x + (cos(a) * r * 1.7f).toFloat(), tap.at.y + (sin(a) * r * 1.7f).toFloat())
                drawLine(c, from, to, strokeWidth = 1.2f)
            }
            drawCircle(skin.accent.copy(alpha = alpha * 0.9f), 2.5.dp.toPx(), tap.at)
        } else {
            drawCircle(c, r, tap.at, style = Stroke(width = 2f))
            drawCircle(c.copy(alpha = c.alpha * 0.5f), r * 0.6f, tap.at, style = Stroke(width = 1.5f))
        }
    }
}
