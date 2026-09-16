#!/system/bin/sh
# Physical cable presence remains stable while the USB gadget re-enumerates.
last=
while true; do
    present=$(cat /sys/class/power_supply/usb/present 2>/dev/null)
    case "$present" in 0|1) ;; *) present=unknown;; esac
    if [ "$present" != "$last" ]; then
        setprop sys.audio.hw.usb_cable_present "$present"
        last=$present
    fi
    # Only the trusted system MTP/media UID receives vold's full storage view. Watch
    # the actual namespace so provider restarts/remounts are repaired as well.
    case "$(getprop sys.usb.state)" in
        mtp|mtp,adb|ptp|ptp,adb)
            if [ "$(getprop sys.audio.hw.usb_dac)" != 1 ]; then
                for pid in $(pidof android.process.media); do
                    if ! grep -q ' /runtime/full /storage ' "/proc/$pid/mountinfo"; then
                        /system/bin/app_process -Djava.class.path=/system/framework/n3-mtp-storage.jar \
                            /system/bin org.n3ultra.mtp.StorageAccess "$pid" \
                            > /dev/n3-mtp-storage.log 2>&1 || sleep 4
                    fi
                done
            fi
            ;;
    esac
    sleep 1
done
