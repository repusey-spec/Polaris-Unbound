package com.note3.powermanager;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.provider.Settings;
import java.util.Calendar;

public class RebootAlarm extends BroadcastReceiver {
    private static final String ACTION = "com.note3.powermanager.REBOOT_WAKE";
    static void schedule(Context c) {
        AlarmManager am = (AlarmManager)c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = PendingIntent.getBroadcast(c, 120,
            new Intent(c, RebootAlarm.class).setAction(ACTION),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        if (am == null) return;
        am.cancel(pi);
        String s = Settings.Global.getString(c.getContentResolver(), "note3_power_v11_reboot");
        if (s == null) s = "0400";
        if (!s.matches("([01][0-9]|2[0-3])[0-5][0-9]")) return;
        Calendar t = Calendar.getInstance();
        t.set(Calendar.HOUR_OF_DAY, Integer.parseInt(s.substring(0,2)));
        t.set(Calendar.MINUTE, Integer.parseInt(s.substring(2)));
        t.set(Calendar.SECOND, 0);
        t.set(Calendar.MILLISECOND, 0);
        if (t.getTimeInMillis() <= System.currentTimeMillis()) t.add(Calendar.DAY_OF_YEAR, 1);
        am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, t.getTimeInMillis(), pi);
    }
    @Override public void onReceive(Context c, Intent i) {
        if (ACTION.equals(i.getAction())) {
            Intent service = new Intent(c, RebootWakeService.class);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(service);
            else c.startService(service);
        }
        schedule(c);
    }
}
