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
    sleep 1
done
