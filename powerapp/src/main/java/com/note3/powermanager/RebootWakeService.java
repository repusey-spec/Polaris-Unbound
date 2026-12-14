package com.note3.powermanager;

import android.app.Service;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class RebootWakeService extends Service {
    private boolean running;
    @Override public int onStartCommand(Intent i, int flags, int id) {
        if (running) return START_NOT_STICKY;
        running = true;
        String channel = "note3_reboot";
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel(channel, "예약 재부팅", NotificationManager.IMPORTANCE_LOW));
        }
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, channel) : new Notification.Builder(this);
        startForeground(130, b.setSmallIcon(R.drawable.ic_power).setContentTitle("Note3 Power").setContentText("예약 재부팅 실행").build());
        PowerManager pm = (PowerManager)getSystemService(POWER_SERVICE);
        PowerManager.WakeLock lock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Note3Power:DirectReboot");
        lock.acquire(30000L);
        new Thread(() -> {
            String time = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.getDefault()).format(new Date());
            getSharedPreferences("reboot", MODE_PRIVATE).edit().putString("status", "재부팅 명령 요청: " + time).commit();
            try {
                Process p = new ProcessBuilder("su", "-c", "sync; /system/bin/reboot").redirectErrorStream(true).start();
                if (Build.VERSION.SDK_INT >= 26) {
                    if (!p.waitFor(20, java.util.concurrent.TimeUnit.SECONDS)) {
                        p.destroy();
                        throw new Exception("루트 명령 시간 초과");
                    }
                } else {
                    p.waitFor();
                }
                int rc = p.exitValue();
                getSharedPreferences("reboot", MODE_PRIVATE).edit().putString("status", rc == 0 ? "재부팅 명령 전달: " + time : "재부팅 명령 실패 (" + rc + "): " + time).commit();
            } catch (Exception e) {
                getSharedPreferences("reboot", MODE_PRIVATE).edit().putString("status", "재부팅 오류: " + e.getMessage()).commit();
            } finally {
                if (lock.isHeld()) lock.release();
                stopSelf();
            }
        }, "note3-direct-reboot").start();
        return START_NOT_STICKY;
    }
    @Override public IBinder onBind(Intent i) { return null; }
}
