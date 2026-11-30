package app.sentinel

import android.app.Application
import android.content.Context
import app.sentinel.data.ProfileStore
import app.sentinel.data.Repository
import app.sentinel.data.SentinelDb
import app.sentinel.notify.Notifier
import app.sentinel.notify.ReminderWorker
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/** Holds the single database, settings store and repository for the whole app. */
open class SentinelApp : Application() {
    val db by lazy { SentinelDb.open(this) }
    val profiles by lazy { ProfileStore(this) }
    val repo by lazy { Repository(db, profiles, ::now) }

    /** The current time. Tests replace it to get repeatable screenshots. */
    open fun now(): java.time.Instant = java.time.Instant.now()

    /** For short background jobs started by notifications (outlives any screen). */
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate() {
        super.onCreate()
        Notifier.createChannels(this)
        ReminderWorker.schedule(this)
    }
}

val Context.sentinel: SentinelApp get() = applicationContext as SentinelApp
