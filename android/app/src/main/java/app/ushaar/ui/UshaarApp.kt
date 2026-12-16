package app.ushaar.ui

import android.app.Application
import app.ushaar.sms.Notifications

class UshaarApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Notifications.createChannels(this)
    }
}
