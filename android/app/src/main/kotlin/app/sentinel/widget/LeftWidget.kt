package app.sentinel.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import app.sentinel.R
import app.sentinel.core.guide.Guide
import app.sentinel.data.AppState
import app.sentinel.data.ThemeChoice
import app.sentinel.notify.Notifier
import app.sentinel.sentinel
import app.sentinel.ui.MainActivity
import kotlinx.coroutines.launch
import java.time.format.DateTimeFormatter

/**
 * Home-screen widget: "Can spend in November · ₹2,140 · ₹95 a day for 13 days".
 * The figure is worked out from the current budget month every time, so it starts again on the
 * 1st (or your cycle day). It refreshes when records change, when you answer a notification, and
 * every hour from the background job.
 */
class LeftWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        val app = context.sentinel
        val done = goAsync()
        app.scope.launch {
            try { refresh(context, app.repo.stateNow()) } finally { done.finish() }
        }
    }

    companion object {
        private val monthFmt = DateTimeFormatter.ofPattern("MMMM")

        fun ids(ctx: Context): IntArray = runCatching {
            AppWidgetManager.getInstance(ctx).getAppWidgetIds(ComponentName(ctx, LeftWidget::class.java))
        }.getOrDefault(IntArray(0))

        /** Redraws every SENTINEL widget on the home screen (does nothing if there are none). */
        fun refresh(ctx: Context, s: AppState) {
            val ids = ids(ctx)
            if (ids.isEmpty()) return
            AppWidgetManager.getInstance(ctx).updateAppWidget(ids, views(ctx, s))
        }

        fun views(ctx: Context, s: AppState): RemoteViews {
            val app = ctx.sentinel
            val v = RemoteViews(ctx.packageName, R.layout.widget_left)
            if (!app.profiles.onboarded.value) {
                v.setTextViewText(R.id.w_label, "SENTINEL")
                v.setTextViewText(R.id.w_amount, "Set up")
                v.setTextViewText(R.id.w_sub, "Open the app to set your monthly limit")
            } else {
                val (title, body) = Guide.hourly(s.sts, s.balances, s.peopleById, s.unconfirmed.size)
                val over = s.sts.leftNow.isNegative
                // The month named is the one the period mostly falls in (its last day).
                v.setTextViewText(R.id.w_label, if (over) "Over the limit in ${s.period.end.format(monthFmt)}"
                    else "Can spend in ${s.period.end.format(monthFmt)}")
                v.setTextViewText(R.id.w_amount, title.substringBefore(' '))
                v.setTextViewText(R.id.w_sub, body)
                v.setTextColor(R.id.w_amount, if (over) 0xFFFF6B6B.toInt() else 0xFFFFFFFF.toInt())
            }
            val jarvis = app.profiles.theme.value == ThemeChoice.JARVIS
            v.setInt(R.id.w_root, "setBackgroundResource", if (jarvis) R.drawable.widget_bg_jarvis else R.drawable.widget_bg_spider)
            v.setTextColor(R.id.w_label, if (jarvis) 0xFF4FD8FF.toInt() else 0xFFFF5A5F.toInt())
            val open = PendingIntent.getActivity(ctx, 7_000,
                Intent(ctx, MainActivity::class.java).putExtra(Notifier.EXTRA_TAB, "home")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            v.setOnClickPendingIntent(R.id.w_root, open)
            return v
        }

        /** Asks the launcher to add the widget ("Add to home screen" in Settings). */
        fun requestPin(ctx: Context): Boolean {
            val m = AppWidgetManager.getInstance(ctx)
            if (!m.isRequestPinAppWidgetSupported) return false
            return m.requestPinAppWidget(ComponentName(ctx, LeftWidget::class.java), null, null)
        }
    }
}
