#!/system/bin/sh
# Record successful boot independently of the updater Activity's lifetime.
set -eu
test "$(cat /data/.n3-install/layout)" = N3ANDROID11:1
umask 077
printf '%s\n' "$(getprop ro.n3rom.version)" > /data/.n3-install/booted.tmp
sync
mv /data/.n3-install/booted.tmp /data/.n3-install/booted
sync
if [ -f /cache/n3-update/journal ]; then
    app=/data/user_de/0/org.n3ultra.updater
    test -d "$app"
    owner=$(stat -c %u "$app")
    test "$owner" -eq 1000
    mkdir -p "$app/files"
    cp /cache/n3-update/journal "$app/files/last-install"
    chown "$owner:$owner" "$app/files" "$app/files/last-install"
    chmod 0700 "$app/files"
    chmod 0600 "$app/files/last-install"
    restorecon -RF "$app/files"
    sync
fi
