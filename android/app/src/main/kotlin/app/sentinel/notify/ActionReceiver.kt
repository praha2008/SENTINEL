package app.sentinel.notify

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import app.sentinel.core.guide.Guide
import app.sentinel.sentinel
import app.sentinel.widget.LeftWidget
import kotlinx.coroutines.launch

/** Handles the Yes / No buttons on "You spent ₹300 at Geetham, right?". */
class ActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getLongExtra(Notifier.EXTRA_TXN, -1)
        if (id <= 0) return
        val app = context.sentinel
        val done = goAsync()
        app.scope.launch {
            try {
                when (intent.action) {
                    YES -> {
                        app.repo.confirm(id)
                        val t = app.repo.txn(id)
                        if (t == null) Notifier.cancel(context, Notifier.askId(id))
                        else {
                            val s = app.repo.stateNow()
                            val notes = if (t.isExpense) Guide.nudges(s.sts, s.balances, s.peopleById, justSpent = true) else emptyList()
                            Notifier.afterConfirm(context, t, notes)
                        }
                    }
                    NO -> {
                        // "No" means it wasn't a payment of mine (or it's wrong): remove it.
                        app.repo.deleteTxn(id)
                        Notifier.cancel(context, Notifier.askId(id))
                    }
                }
                runCatching { LeftWidget.refresh(context, app.repo.stateNow()) }
            } finally {
                done.finish()
            }
        }
    }

    companion object {
        const val YES = "app.sentinel.YES"
        const val NO = "app.sentinel.NO"
    }
}
