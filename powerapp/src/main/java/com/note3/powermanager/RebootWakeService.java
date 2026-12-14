package com.note3.powermanager;

import android.app.Service;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

public class RebootWakeService extends Service {
    private PowerManager.WakeLock lock;
    private final Handler handler = new Handler(Looper.getMainLooper());
    @Override public int onStartCommand(Intent i, int flags, int id) {
        String channel = "note3_reboot";
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel(channel, "예약 재부팅", NotificationManager.IMPORTANCE_LOW));
        }
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, channel) : new Notification.Builder(this);
        startForeground(120, b.setSmallIcon(R.drawable.ic_power).setContentTitle("Note3 Power").setContentText("예약 재부팅 확인 중").build());
        if (lock == null) {
            PowerManager pm = (PowerManager)getSystemService(POWER_SERVICE);
            lock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Note3Power:ScheduledReboot");
            lock.setReferenceCounted(false);
        }
        lock.acquire(150000L);
        handler.removeCallbacksAndMessages(null);
        handler.postDelayed(() -> stopSelf(), 135000L);
        return START_NOT_STICKY;
    }
    @Override public void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        if (lock != null && lock.isHeld()) lock.release();
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent i) { return null; }
}
