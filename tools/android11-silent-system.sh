#!/system/bin/sh
# Persistent silent defaults for this music-only ROM, including existing installs.
# The native audio-policy gate is active before boot and does not depend on these
# settings. Disable callers too, so UI/notification events do not request audio.
set -eu
exec > /dev/n3-silent-system.log 2>&1
echo N3_SILENT_SYSTEM_BEGIN
put() {
    namespace=$1
    key=$2
    value=$3
    result=$(settings --user 0 put "$namespace" "$key" "$value" 2>&1)
    test "$(settings --user 0 get "$namespace" "$key" 2>&1)" = "$value"
}
for key in sound_effects_enabled lockscreen_sounds_enabled dtmf_tone; do
    put system "$key" 0
done
for key in power_sounds_enabled dock_sounds_enabled dock_sounds_enabled_when_accessbility emergency_tone; do
    put global "$key" 0
done
put secure charging_sounds_enabled 0
# Missing tone URIs mean Silent; the *_set markers prevent MediaProvider from
# choosing a bundled ringtone again during a later media scan.
for key in notification_sound ringtone alarm_alert; do
    result=$(settings --user 0 delete system "$key" 2>&1)
    test "$(settings --user 0 get system "$key" 2>&1)" = null
    put system "${key}_set" 1
done
for key in lock_sound unlock_sound trusted_sound low_battery_sound charging_started_sound wireless_charging_started_sound car_dock_sound car_undock_sound desk_dock_sound desk_undock_sound; do
    result=$(settings delete global "$key" 2>&1)
    test "$(settings get global "$key" 2>&1)" = null
done
setprop persist.sys.bootanim.play_sound false
echo N3_SILENT_SYSTEM_COMPLETE
