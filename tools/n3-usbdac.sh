#!/system/bin/sh
# Own the temporary legacy audio gadget; normal USB settings survive every exit.
set -eu
usb=/sys/class/android_usb/android0
saved=/dev/n3-usbdac
fields='idVendor idProduct bDeviceClass bDeviceSubClass bDeviceProtocol functions MaxPower iProduct'
bridge=${2:-/system/bin/n3-usbdac-bridge}
prop=sys.audio.hw.usb_dac
child=
owner_gone=0
restore() {
    trap - EXIT HUP INT TERM
    set +e
    previous_status=$(getprop "$prop"_status)
    setprop "$prop" 0
    if [ -n "$child" ]; then
        kill -TERM "$child" 2>/dev/null
        n=0
        while kill -0 "$child" 2>/dev/null && [ "$n" -lt 3 ]; do sleep 1; n=$((n+1)); done
        kill -KILL "$child" 2>/dev/null
        wait "$child" 2>/dev/null
    fi
    if [ -f "$saved/complete" ]; then
        echo 0 > "$usb/enable"
        for field in $fields; do cat "$saved/$field" > "$usb/$field"; done
        echo 1 > "$usb/enable"
    fi
    rm -rf "$saved"
    if [ "$previous_status" = error ]; then setprop "$prop"_status error; else setprop "$prop"_status off; fi
    setprop "$prop"_input ''
    echo N3_USB_DAC_RESTORED
    if [ "$owner_gone" = 1 ]; then
        /system/bin/am broadcast --user 0 --include-stopped-packages -n org.n3ultra.audiosettings/.ControlReceiver --es key usb_dac_recover --es value true
    fi
}
if [ "${1:-run}" = recover ]; then
    # Init invokes this after the controller exits, including a SIGKILL/crash.
    if [ -f "$saved/pid" ] && kill -0 "$(cat "$saved/pid")" 2>/dev/null; then exit 0; fi
    if [ -f "$saved/child" ]; then child=$(cat "$saved/child"); fi
    owner=$(getprop "$prop"_owner)
    case "$owner" in ""|*[!0-9]*) ;; *) if ! kill -0 "$owner" 2>/dev/null; then owner_gone=1; fi;; esac
    restore
    exit 0
fi
exec > /dev/n3-usbdac.log 2>&1
umask 077
if ! mkdir "$saved"; then echo 'USB DAC controller already owns the gadget'; exit 1; fi
echo $$ > "$saved/pid"
trap 'result=$?; if [ "$result" -ne 0 ]; then setprop "$prop"_status error; fi; restore; exit "$result"' EXIT
trap 'exit 0' HUP INT TERM
setprop "$prop"_status starting
for field in $fields; do cat "$usb/$field" > "$saved/$field"; done
case "$(cat "$saved/functions")" in *audio*) setprop "$prop"_status error; exit 1;; esac
touch "$saved/complete"
echo 0 > "$usb/enable"
echo 2D87 > "$usb/idVendor"
echo 002A > "$usb/idProduct"
echo "N3 Ultra USB DAC" > "$usb/iProduct"
echo 239 > "$usb/bDeviceClass"
echo 2 > "$usb/bDeviceSubClass"
echo 1 > "$usb/bDeviceProtocol"
# Preserve ADB access while the computer sees a USB Audio Class device.
echo audio,adb,hidg > "$usb/functions"
echo 50 > "$usb/MaxPower"
echo 1 > "$usb/enable"
"$bridge" service 0 &
child=$!
echo "$child" > "$saved/child"
disconnected=0
connected=0
owner=$(getprop "$prop"_owner)
case "$owner" in *[!0-9]*) setprop "$prop"_status error; exit 1;; esac
while [ "$(getprop "$prop")" = 1 ]; do
    if [ -n "$owner" ] && ! kill -0 "$owner" 2>/dev/null; then owner_gone=1; break; fi
    if ! kill -0 "$child" 2>/dev/null; then setprop "$prop"_status error; break; fi
    case "$(cat "$usb/functions")" in audio,ffs,hidg|audio,adb,hidg) ;; *) break;; esac
    if [ "$(cat "$usb/state")" = CONFIGURED ]; then
        connected=1; disconnected=0
    else
        disconnected=$((disconnected+1))
        if [ "$connected" = 1 ] && [ "$disconnected" -ge 3 ]; then break; fi
    fi
    sleep 1
done
if [ "$(getprop "$prop"_status)" != error ]; then setprop "$prop"_status stopping; fi
