#!/system/bin/sh
# Migrate the generic GSI display name without overwriting user customization.
# Capture Binder command output in pipes; system_server cannot write /dev logs.
set -eu
exec > /dev/n3-device-defaults.log 2>&1
echo N3_DEVICE_DEFAULTS_BEGIN
current=$(settings get global device_name 2>&1)
case "$current" in
    null|""|phh|Phh|PHH|Phh-Treble\ vanilla)
        result=$(settings put global device_name 'Cayin N3 Ultra' 2>&1)
        test "$(settings get global device_name 2>&1)" = 'Cayin N3 Ultra'
        echo N3_DEVICE_NAME_MIGRATED
        ;;
    *) echo N3_CUSTOM_DEVICE_NAME_PRESERVED ;;
esac
echo N3_DEVICE_DEFAULTS_COMPLETE
