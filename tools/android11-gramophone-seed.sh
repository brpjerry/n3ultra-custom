#!/system/bin/sh
# Seed normal user apps once. Completion is package-scoped, not ROM-version-scoped:
# uninstalling an app or updating the ROM must never silently reinstall it.
set -eu
umask 077
SOURCE=${N3_USER_APPS_SOURCE:-/system/etc/n3-user-apps}
STATE=${N3_USER_APPS_STATE:-/data/system/n3-user-apps}
mkdir -p "$STATE"
chmod 0700 "$STATE"
exec > "$STATE/last-run.log" 2>&1
PACKAGE=org.akanework.gramophone
DIGEST=fe36158a4ba3829f74aa43c50f3048c26f0a9e15635460b9d823cf01dbff034c
MARKER="$STATE/$PACKAGE.done"
if [ -f "$MARKER" ]; then
    echo "Already offered $PACKAGE; preserve installation or uninstall choice"
    exit 0
fi
# Capture Binder output: system_server cannot write directly to our private log.
present=$(pm list packages --user 0 "$PACKAGE" 2>&1) || exit 1
if printf '%s\n' "$present" | grep -Fxq "package:$PACKAGE"; then
    result=already-present
else
        actual=$(sha256sum "$SOURCE/Gramophone.apk")
        [ "${actual%% *}" = "$DIGEST" ] || { echo 'APK hash mismatch'; exit 1; }
        # No -r, -d, or -g: preserve existing versions and normal permission consent.
        result=$(pm install --user 0 "$SOURCE/Gramophone.apk" 2>&1) || {
            echo "$result"; exit 1;
        }
        echo "$result"
        present=$(pm list packages --user 0 "$PACKAGE" 2>&1) || exit 1
        printf '%s\n' "$present" | grep -Fxq "package:$PACKAGE" || exit 1
fi
printf '%s\n' "$result" > "$MARKER.new"
mv "$MARKER.new" "$MARKER"
echo "User app ready: $PACKAGE"
