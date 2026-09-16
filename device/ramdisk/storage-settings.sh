#!/system/bin/sh
# User-approved legacy shared storage for the N3Ultra's sdcardfs stack.
# init sets persist.sys.isolated_storage=false before system_server starts.
# Keep Settings' boot-time refresh consistent with that ROM configuration.
set -eu
exec > /dev/n3-storage-settings.log 2>&1
echo N3_STORAGE_SETTINGS_BEGIN
# cmd passes stdout/stderr to system_server over Binder. Pipe both streams
# instead of passing the /dev log FD, which system_server cannot use.
current=$(settings get global isolated_storage_local 2>&1)
if [ "$current" != -1 ]; then
    result=$(settings put global isolated_storage_local -1 2>&1)
fi
# A local Settings write alone does not invoke the remote-settings observer.
setprop persist.sys.isolated_storage false
current=$(settings get global isolated_storage_local 2>&1)
test "$current" = -1
test "$(getprop persist.sys.isolated_storage)" = false
test "$(getprop sys.isolated_storage_snapshot)" = false
echo N3_LEGACY_SHARED_STORAGE_READY
