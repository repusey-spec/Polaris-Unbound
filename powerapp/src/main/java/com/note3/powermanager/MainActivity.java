package com.note3.powermanager;

import android.Manifest;
import android.app.Activity;
import android.app.TimePickerDialog;
import android.widget.CheckBox;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.util.Locale;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.SystemClock;
import java.text.SimpleDateFormat;
import java.util.Date;
import android.provider.Settings;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {

    private static final String KEY_AP = "note3_power_ap_limit";
    private static final String KEY_SAVER = "note3_power_saver_limit";
    

    private SeekBar apBar;
    private SeekBar saverBar;
    private SeekBar chargeBar;
    private SeekBar startBar;
    private TextView startValue;
    private CheckBox dailyReboot;
    private Button rebootTime;
    private TextView bootInfo;
    private int hour = 4, minute = 0;
    private boolean saving;
    private static final String KEY_RANGE = "note3_power_v11_charge_range";
    private static final String KEY_REBOOT = RebootAlarm.KEY;

    private TextView apValue;
    private TextView saverValue;
    private TextView chargeValue;
    private TextView status;

    private static final int AP_MIN = 1;
    private static final int SAVER_MIN = 1;
    private static final int CHARGE_MIN = 3;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(24), dp(20), dp(28));
        root.setBackgroundColor(Color.rgb(244, 246, 248));
        scroll.addView(root);

        TextView title = text("Note3 Power", 28, true, Color.rgb(28, 32, 36));
        root.addView(title);

        TextView subtitle = text("Galaxy Note 3 전원 관리 설정", 15, false, Color.rgb(90, 98, 108));
        subtitle.setPadding(0, dp(4), 0, dp(16));
        root.addView(subtitle);

        status = text("", 14, false, Color.rgb(60, 66, 74));
        status.setPadding(dp(14), dp(12), dp(14), dp(12));
        status.setBackground(bg(Color.rgb(232, 238, 245), 12));
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, -2);
        sp.bottomMargin = dp(16);
        root.addView(status, sp);

        Control ap = addControl(
                root,
                "AP 깨어있음 기준",
                "SOC가 이 값보다 높으면 Application Processor(AP) suspend를 막습니다. 100%는 사실상 해제입니다.",
                AP_MIN,
                100);
        apBar = ap.bar;
        apValue = ap.value;

        Control saver = addControl(
                root,
                "절전모드 기준",
                "외부전원이 없고 SOC가 이 값 미만이면 Android 절전모드를 켭니다.",
                SAVER_MIN,
                100);
        saverBar = saver.bar;
        saverValue = saver.value;

        Control start = addControl(root, "충전 시작", "SOC가 이 값 이하이면 케이블을 다시 꽂지 않아도 충전을 재개합니다.", 1, 99);
        startBar = start.bar;
        startValue = start.value;
        Control charge = addControl(
                root,
                "충전 중지",
                "SOC가 이 값 이상이면 충전을 중지합니다. 시작 기준까지 충전하지 않습니다.",
                CHARGE_MIN,
                100);
        chargeBar = charge.bar;
        chargeValue = charge.value;

        LinearLayout rebootCard = new LinearLayout(this);
        rebootCard.setOrientation(LinearLayout.VERTICAL);
        rebootCard.setPadding(dp(16), dp(16), dp(16), dp(16));
        rebootCard.setBackground(bg(Color.WHITE, 14));
        LinearLayout.LayoutParams rebootParams = new LinearLayout.LayoutParams(-1, -2);
        rebootParams.bottomMargin = dp(14);
        root.addView(rebootCard, rebootParams);
        dailyReboot = new CheckBox(this);
        dailyReboot.setText("매일 자동 재부팅");
        rebootCard.addView(dailyReboot);
        rebootTime = new Button(this);
        rebootTime.setAllCaps(false);
        rebootCard.addView(rebootTime);
        bootInfo = text("", 14, false, Color.rgb(60, 66, 74));
        bootInfo.setPadding(0, dp(8), 0, 0);
        rebootCard.addView(bootInfo);
        rebootTime.setOnClickListener(v -> new TimePickerDialog(this, (picker, h, m) -> {
            hour = h; minute = m; refreshTime();
        }, hour, minute, true).show());
        dailyReboot.setOnCheckedChangeListener((b, checked) -> rebootTime.setEnabled(checked));
        Button save = new Button(this);
        save.setText("설정 적용 / 데몬 설치");
        save.setTextSize(17);
        save.setAllCaps(false);
        save.setTextColor(Color.WHITE);
        save.setBackground(bg(Color.rgb(31, 111, 235), 12));
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-1, dp(58));
        bp.topMargin = dp(2);
        root.addView(save, bp);

        save.setOnClickListener(v -> saveValues());

        Button reload = new Button(this);
        reload.setText("현재값 다시 읽기");
        reload.setTextSize(15);
        reload.setAllCaps(false);
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, dp(52));
        rp.topMargin = dp(10);
        root.addView(reload, rp);
        reload.setOnClickListener(v -> {
            loadValues();
            updateStatus("현재 Global Settings 값을 다시 읽었습니다.");
        });

        TextView note = text("루트 데몬은 약 10초 간격으로 동작하며 재부팅 후 자동 시작합니다.", 13, false, Color.rgb(100, 106, 114));
        note.setGravity(Gravity.CENTER);
        note.setPadding(0, dp(12), 0, 0);
        root.addView(note);

        setContentView(scroll);
        loadValues();
        updateStatus(null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (apBar != null && !saving) {
            loadValues();
            updateStatus(null);
        }
    }

    private Control addControl(LinearLayout root, String titleText, String desc, int min, int max) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(16), dp(16), dp(16));
        card.setBackground(bg(Color.WHITE, 14));

        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(-1, -2);
        cp.bottomMargin = dp(14);
        root.addView(card, cp);

        card.addView(text(titleText, 18, true, Color.rgb(32, 36, 40)));

        TextView d = text(desc, 13, false, Color.rgb(92, 99, 108));
        d.setPadding(0, dp(6), 0, dp(12));
        card.addView(d);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        card.addView(row, new LinearLayout.LayoutParams(-1, -2));

        Button minus = smallButton("−");
        row.addView(minus, new LinearLayout.LayoutParams(dp(48), dp(48)));

        SeekBar bar = new SeekBar(this);
        bar.setMax(max - min);
        LinearLayout.LayoutParams barParams = new LinearLayout.LayoutParams(0, dp(48), 1f);
        barParams.leftMargin = dp(6);
        barParams.rightMargin = dp(6);
        row.addView(bar, barParams);

        Button plus = smallButton("+");
        row.addView(plus, new LinearLayout.LayoutParams(dp(48), dp(48)));

        TextView value = text("", 18, true, Color.rgb(31, 111, 235));
        value.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        value.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams vp = new LinearLayout.LayoutParams(dp(70), dp(48));
        vp.leftMargin = dp(6);
        row.addView(value, vp);

        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                value.setText((progress + min) + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar seekBar) { }
            @Override public void onStopTrackingTouch(SeekBar seekBar) { }
        });

        minus.setOnClickListener(v -> {
            if (bar.getProgress() > 0) {
                bar.setProgress(bar.getProgress() - 1);
            }
        });

        plus.setOnClickListener(v -> {
            if (bar.getProgress() < bar.getMax()) {
                bar.setProgress(bar.getProgress() + 1);
            }
        });

        return new Control(bar, value);
    }

    private void loadValues() {
        int ap = clamp(Settings.Global.getInt(getContentResolver(), KEY_AP, 50), AP_MIN, 100);
        int saver = clamp(Settings.Global.getInt(getContentResolver(), KEY_SAVER, 40), SAVER_MIN, 100);
        int charge = clamp(95, CHARGE_MIN, 100);

        setBar(apBar, apValue, ap, AP_MIN);
        setBar(saverBar, saverValue, saver, SAVER_MIN);
        int start = Math.min(70, charge - 1);
        String range = Settings.Global.getString(getContentResolver(), KEY_RANGE);
        if (range != null && range.matches("[0-9]{1,2}:[0-9]{1,3}")) {
            String[] parts = range.split(":");
            int lo = Integer.parseInt(parts[0]), hi = Integer.parseInt(parts[1]);
            if (lo >= 1 && lo < hi && hi >= CHARGE_MIN && hi <= 100) { start = lo; charge = hi; }
        }
        setBar(startBar, startValue, start, 1);
        setBar(chargeBar, chargeValue, charge, CHARGE_MIN);
        String reboot = RebootAlarm.configured(this);
        if (reboot == null || "null".equals(reboot)) reboot = "0400";
        boolean enabled = reboot != null && reboot.matches("([01][0-9]|2[0-3])[0-5][0-9]");
        if (enabled) { hour = Integer.parseInt(reboot.substring(0, 2)); minute = Integer.parseInt(reboot.substring(2)); }
        dailyReboot.setChecked(enabled);
        refreshTime();
        rebootTime.setEnabled(enabled);
        if (bootInfo != null) {
            long bootMs = System.currentTimeMillis() - SystemClock.elapsedRealtime();
            String when = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.getDefault()).format(new Date(bootMs));
            String result = getSharedPreferences("reboot", MODE_PRIVATE).getString("status", null);
            long next = getSharedPreferences("reboot", MODE_PRIVATE).getLong("next", 0);
            String nextText = enabled && next > System.currentTimeMillis() ? new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.getDefault()).format(new Date(next)) : "미등록";
            bootInfo.setText("마지막 실제 부팅: " + when + "\n예약 실행 상태: " + (result == null ? "기록 없음" : result) + "\n다음 알람: " + nextText);
        }
    }

    private void refreshTime() {
        rebootTime.setText(String.format(Locale.US, "%02d:%02d", hour, minute));
    }

    private static String quote(String s) {
        return "'" + s.replace("'", "'\\''") + "'";
    }

    private void saveValues() {
        if (saving) return;
        final int ap = apBar.getProgress() + AP_MIN;
        final int saver = saverBar.getProgress() + SAVER_MIN;
        final int low = startBar.getProgress() + 1;
        final int high = chargeBar.getProgress() + CHARGE_MIN;
        final String schedule = dailyReboot.isChecked() ? String.format(Locale.US, "%02d%02d", hour, minute) : "off";
        if (low >= high) {
            Toast.makeText(this, "충전 시작은 중지보다 낮아야 합니다.", Toast.LENGTH_LONG).show();
            return;
        }
        saving = true;
        updateStatus("Magisk 루트 권한 확인 및 제어 데몬 설치 중...");
        new Thread(() -> {
            String message;
            try {
                File f = new File(getCacheDir(), "note3-power-v11.sh");
                try (InputStream in = getAssets().open("note3-power-v11.sh"); FileOutputStream out = new FileOutputStream(f)) {
                    byte[] buf = new byte[8192]; int n;
                    while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
                }
                String target = "/data/adb/service.d/99-note3-power-v11.sh";
                String command = "set -e; test \"$(id -u)\" = 0; test -d /data/adb; " +
                    "settings put global note3_power_v11_reboot off; " +
                    "settings put global " + KEY_REBOOT + " " + schedule + "; " +
                    "test -w /sys/class/power_supply/battery/batt_slate_mode; " +
                    "test -f /sys/class/power_supply/battery/capacity; " +
                    "test -f /sys/class/power_supply/sec-charger/online; " +
                    "mkdir -p /data/adb/service.d /data/adb/note3-power-v11; " +
                    "cp " + quote(f.getAbsolutePath()) + " " + target + ".tmp; chmod 700 " + target + ".tmp; " +
                    "/system/bin/sh -n " + target + ".tmp; " +
                    "old=$(cat /data/adb/note3-power-v11/pid 2>/dev/null || true); " +
                    "case \"$old\" in ''|*[!0-9]*) ;; *) " +
                    "if [ \"$old\" -gt 1 ] && kill -0 \"$old\" 2>/dev/null && tr '\\\\000' ' ' < /proc/$old/cmdline | grep -q '99-note3-power-v11.sh'; then " +
                    "kill -TERM \"$old\"; n=0; while kill -0 \"$old\" 2>/dev/null && [ $n -lt 25 ]; do sleep 1; n=$((n+1)); done; ! kill -0 \"$old\" 2>/dev/null; fi;; esac; " +
                    "mv " + target + ".tmp " + target + "; " +
                    "settings put global " + KEY_AP + " " + ap + "; " +
                    "settings put global " + KEY_SAVER + " " + saver + "; " +
                    "settings put global " + KEY_RANGE + " " + low + ":" + high + "; " +
                    "settings put global " + KEY_REBOOT + " " + schedule + "; " +
                    "pm grant com.note3.powermanager android.permission.WRITE_SECURE_SETTINGS || true; " +
                    "nohup /system/bin/sh " + target + " </dev/null >/dev/null 2>&1 & " +
                    "n=0; while [ \"$(cat /data/adb/note3-power-v11/ready 2>/dev/null)\" != 1.3 ] && [ $n -lt 45 ]; do sleep 1; n=$((n+1)); done; test \"$(cat /data/adb/note3-power-v11/ready)\" = 1.3; " +
                    "p=$(cat /data/adb/note3-power-v11/pid); kill -0 $p; " +
                    "test \"$(settings get global " + KEY_RANGE + ")\" = " + low + ":" + high + "; test \"$(settings get global " + KEY_REBOOT + ")\" = " + schedule + "; echo NOTE3_OK";
                Process process = new ProcessBuilder("su", "-c", command).redirectErrorStream(true).start();
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                try (InputStream in = process.getInputStream()) {
                    byte[] buf = new byte[4096]; int n;
                    while ((n = in.read(buf)) != -1) { if (output.size() < 16384) output.write(buf, 0, n); }
                }
                int exit = process.waitFor();
                String result = output.toString("UTF-8");
                message = exit == 0 && result.contains("NOTE3_OK")
                    ? "설정 저장 및 데몬 실행 확인: " + low + "% 시작 / " + high + "% 중지"
                    : "데몬 설치 또는 실행 확인 실패 (" + exit + ")\n" + result;
            } catch (Exception e) {
                message = "루트 실행 오류: " + e.getClass().getSimpleName() + ": " + e.getMessage();
            }
            final String result = message;
            runOnUiThread(() -> {
                saving = false;
                RebootAlarm.schedule(this);
                loadValues();
                updateStatus(result);
                Toast.makeText(this, result, Toast.LENGTH_LONG).show();
            });
        }, "note3-power-install").start();
    }

    private Button smallButton(String s) {
        Button b = new Button(this);
        b.setText(s);
        b.setTextSize(20);
        b.setAllCaps(false);
        b.setPadding(0, 0, 0, 0);
        return b;
    }

    private void setBar(SeekBar bar, TextView value, int actual, int min) {
        bar.setProgress(actual - min);
        value.setText(actual + "%");
    }

    private void updateStatus(String msg) {
        boolean granted = checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS)
                == PackageManager.PERMISSION_GRANTED;

        String p = granted
                ? "설정 권한: 허용됨"
                : "설정 권한: 필요\nadb shell pm grant com.note3.powermanager android.permission.WRITE_SECURE_SETTINGS";

        status.setText(msg == null ? p : msg + "\n\n" + p);
    }

    private TextView text(String s, int size, boolean bold, int color) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return t;
    }

    private GradientDrawable bg(int color, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(radiusDp));
        return d;
    }

    private int clamp(int v, int min, int max) {
        return Math.max(min, Math.min(max, v));
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private static class Control {
        final SeekBar bar;
        final TextView value;
        Control(SeekBar bar, TextView value) {
            this.bar = bar;
            this.value = value;
        }
    }
}
