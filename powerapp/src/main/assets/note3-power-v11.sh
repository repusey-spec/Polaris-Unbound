#!/system/bin/sh
# Note3 Power 1.2: Magisk late-start daemon, independent from app lifecycle.
STATE=/data/adb/note3-power-v11
BAT=/sys/class/power_supply/battery
SLATE=$BAT/batt_slate_mode
ONLINE=/sys/class/power_supply/sec-charger/online
mkdir -p "$STATE" || exit 1
chmod 700 "$STATE"
# Prevent concurrent boot/install launches. A dead PID does not retain the lock.
if ! mkdir "$STATE/lock" 2>/dev/null; then
    sleep 1
    old=$(cat "$STATE/pid" 2>/dev/null)
    case "$old" in ''|*[!0-9]*) old=0;; esac
    if [ "$old" -gt 1 ] && kill -0 "$old" 2>/dev/null &&
        tr '\000' ' ' < "/proc/$old/cmdline" 2>/dev/null | grep -q '99-note3-power-v11.sh'; then
        exit 0
    fi
    rmdir "$STATE/lock" 2>/dev/null || exit 1
    mkdir "$STATE/lock" || exit 1
fi
echo $$ > "$STATE/pid"
rm -f "$STATE/ready"
exec > "$STATE/log" 2>&1
stopped=0
cleanup() {
    rm -f "$STATE/ready" "$STATE/pid"
    rmdir "$STATE/lock" 2>/dev/null
    echo note3_ap_hold > /sys/power/wake_unlock 2>/dev/null
    if [ "$stopped" = 1 ]; then
        echo 0 > "$SLATE" 2>/dev/null
        setprop ctl.start note3_powerd 2>/dev/null
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 5; done
[ -r "$BAT/capacity" ] && [ -w "$SLATE" ] && [ -r "$ONLINE" ] || exit 1
# Stop the original 2-percent-hysteresis controller before taking ownership.
setprop ctl.stop note3_powerd
n=0
while [ "$(getprop init.svc.note3_powerd)" = running ] && [ "$n" -lt 10 ]; do
    n=$((n+1)); sleep 1
done
case "$(getprop init.svc.note3_powerd)" in running|restarting|stopping) exit 1;; esac
stopped=1
echo note3_ap_hold > /sys/power/wake_unlock 2>/dev/null
held=0
BOOT_ID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
# Record actual kernel boot transition, not merely a reboot command.
if [ -r "$STATE/reboot-pending" ]; then
    read pday pboot pattempt ptime < "$STATE/reboot-pending"
    if [ -n "$BOOT_ID" ] && [ -n "$pboot" ] && [ "$pboot" != "$BOOT_ID" ]; then
        printf '%s\n' "$pday" > "$STATE/reboot-confirmed-day"
        settings put global note3_power_v12_reboot_status "예약 요청 후 새 부팅 확인: $(date '+%Y-%m-%d %H:%M:%S')"
        rm -f "$STATE/reboot-pending"
    fi
fi
printf '1.2\n' > "$STATE/ready"
echo "Note3 Power 1.2 ready $(date)"
valid_pct() {
    case "$1" in ''|*[!0-9]*) return 1;; esac
    [ "$1" -ge 0 ] && [ "$1" -le 100 ]
}
# Catch up within 60 minutes, but never carry yesterday's schedule into today.
# Retry once after 60 seconds if the same kernel is still running.
check_reboot() {
    schedule=$(settings get global note3_power_v11_reboot)
    [ "$schedule" = null ] && schedule=0400
    case "$schedule" in
        [01][0-9][0-5][0-9]|2[0-3][0-5][0-9]) ;;
        *) return ;;
    esac
    [ -n "$BOOT_ID" ] || return
    today=$(date +%Y%m%d)
    hh=$(date +%H); mm=$(date +%M)
    shh=${schedule%??}; smm=${schedule#??}
    nowmin=$(( ${hh#0} * 60 + ${mm#0} ))
    duemin=$(( ${shh#0} * 60 + ${smm#0} ))
    delta=$((nowmin-duemin))
    [ "$delta" -ge 0 ] && [ "$delta" -lt 60 ] || return
    [ "$(cat "$STATE/reboot-confirmed-day" 2>/dev/null)" != "$today" ] || return
    # Avoid repeating a request made by the old version on the upgrade day.
    [ "$(cat "$STATE/reboot-day" 2>/dev/null)" != "$today" ] || return
    nowsec=$(date +%s)
    case "$nowsec" in ''|*[!0-9]*) return;; esac
    count=0
    if [ -r "$STATE/reboot-pending" ]; then
        read pday pboot pattempt ptime < "$STATE/reboot-pending"
        if [ "$pday" = "$today" ]; then
            [ "$pboot" = "$BOOT_ID" ] || return
            case "$pattempt" in 1|2) count=$pattempt;; *) return;; esac
            case "$ptime" in ''|*[!0-9]*) return;; esac
            [ "$count" -lt 2 ] || return
            [ "$((nowsec-ptime))" -ge 60 ] || return
        fi
    fi
    count=$((count+1))
    if printf '%s %s %s %s\n' "$today" "$BOOT_ID" "$count" "$nowsec" > "$STATE/reboot-pending.tmp" &&
        mv "$STATE/reboot-pending.tmp" "$STATE/reboot-pending"; then
        settings put global note3_power_v12_reboot_status "재부팅 요청 $count/2: $(date '+%Y-%m-%d %H:%M:%S')"
        echo "$(date) scheduled reboot attempt=$count"
        sync
        /system/bin/reboot
        rc=$?
        echo "$(date) reboot command returned $rc"
        if [ "$rc" -ne 0 ]; then
            settings put global note3_power_v12_reboot_status "재부팅 명령 오류 $rc ($count/2)"
        fi
    fi
}
while true; do
    check_reboot
    soc=$(cat "$BAT/capacity" 2>/dev/null)
    if ! valid_pct "$soc"; then sleep 10; continue; fi
    ap=$(settings get global note3_power_ap_limit)
    saver=$(settings get global note3_power_saver_limit)
    valid_pct "$ap" || ap=50
    valid_pct "$saver" || saver=40
    range=$(settings get global note3_power_v11_charge_range)
    low=${range%:*}; high=${range#*:}
    if ! valid_pct "$low" || ! valid_pct "$high" || [ "$low" -ge "$high" ]; then low=70; high=95; fi
    mode=$(cat "$SLATE" 2>/dev/null)
    saved=$(cat "$STATE/charge-mode" 2>/dev/null)
    case "$saved" in 0|1) desired_mode=$saved;; *) desired_mode=0;; esac
    if [ "$soc" -le "$low" ]; then desired_mode=0
    elif [ "$soc" -ge "$high" ]; then desired_mode=1
    fi
    # Maintain the hysteresis even through reboot; correct unexpected mode resets.
    if [ "$mode" != "$desired_mode" ]; then
        if echo "$desired_mode" > "$SLATE" && [ "$(cat "$SLATE")" = "$desired_mode" ]; then
            echo "$(date) slate=$desired_mode SOC=$soc"
        fi
    fi
    if [ "$saved" != "$desired_mode" ] && [ "$(cat "$SLATE")" = "$desired_mode" ]; then
        printf '%s\n' "$desired_mode" > "$STATE/charge-mode.tmp" && mv "$STATE/charge-mode.tmp" "$STATE/charge-mode"
    fi
    # Preserve the old AP and low-power thresholds.
    if [ "$soc" -gt "$ap" ] && [ "$held" = 0 ]; then
        if echo note3_ap_hold > /sys/power/wake_lock 2>/dev/null; then held=1; fi
    elif [ "$soc" -le "$ap" ] && [ "$held" = 1 ]; then
        echo note3_ap_hold > /sys/power/wake_unlock 2>/dev/null
        held=0
    fi
    online=$(cat "$ONLINE" 2>/dev/null)
    # Unknown external-power state: do not force the saver setting.
    case "$online" in
        ''|*[!0-9]*) ;;
        *)
            desired=0
            if [ "$online" -eq 0 ] && [ "$soc" -lt "$saver" ]; then desired=1; fi
            if [ "$(settings get global low_power)" != "$desired" ]; then
                cmd power set-mode "$desired" >/dev/null 2>&1
            fi
            ;;
    esac
    sleep 10
done
