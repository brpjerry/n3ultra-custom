#!/system/bin/sh
# N3Ultra Android 11 development bridge for the stock balance jack switch.
# IAudioService transaction 64 is verified against this exact framework.jar.
set -u
BB=/sbin/busybox
[ "$(getprop ro.build.version.sdk)" = 30 ] || exit 2
n3_digest=$($BB sha256sum /system/framework/framework.jar) || exit 3
[ "${n3_digest%% *}" = aada374c65da937621bce5e09a5ddc26975a98f6cdbacf6f5fd23261537caf55 ] || exit 4
[ -r /sys/class/switch/balance/state ] || exit 5
n3_last=unknown
n3_server_last=
echo N3_BALANCED_WATCH_BEGIN
while :; do
    if [ "$(getprop sys.boot_completed)" = 1 ]; then
        n3_server=$($BB pidof system_server)
        if [ "$n3_server" != "$n3_server_last" ]; then
            n3_last=unknown
            n3_server_last=$n3_server
        fi
        n3_state=$($BB cat /sys/class/switch/balance/state)
        case "$n3_state" in
            0|1)
                if [ "$n3_state" != "$n3_last" ]; then
                    n3_reply=$(/system/bin/service call audio 64 i32 8 i32 "$n3_state" s16 Balance s16 Balance s16 n3-balanced-jack 2>&1)
                    if echo "$n3_reply" | $BB grep -Fq 'Parcel(00000000'; then
                        echo "balance=$n3_state $n3_reply"
                        n3_last=$n3_state
                    else
                        echo "retry balance=$n3_state $n3_reply"
                    fi
                fi
                ;;
        esac
    fi
    $BB sleep 1
done
