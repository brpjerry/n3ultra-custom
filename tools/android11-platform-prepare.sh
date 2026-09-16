#!/system/bin/sh
# N3Ultra's old vold does not prepare the Android 11 Wi-Fi CE APEX directory.
set -eu
BB=/sbin/busybox
SOURCE=/system/etc/n3-platform
exec > /dev/n3-platform-prepare.log 2>&1
echo N3_PLATFORM_PREPARE_BEGIN
cd "$SOURCE"
$BB sha256sum -c files.sha256
# vold creates this container as system:misc. On a fresh unencrypted install,
# CE setup has not run yet: mkdir -p alone would create it as root, causing
# UserDataPreparer to reject its serial-number xattr and remove user 0's data.
$BB mkdir -p /data/misc_ce/0
$BB chown 1000:9998 /data/misc_ce/0
$BB chmod 01771 /data/misc_ce/0
/system/bin/restorecon /data/misc_ce/0
$BB mkdir -p /data/misc_ce/0/apexdata/com.android.wifi
$BB chown 0:0 /data/misc_ce/0/apexdata
$BB chmod 0711 /data/misc_ce/0/apexdata
/system/bin/chcon u:object_r:apex_module_data_file:s0 /data/misc_ce/0/apexdata
$BB chown 1000:1000 /data/misc_ce/0/apexdata/com.android.wifi
$BB chmod 0771 /data/misc_ce/0/apexdata/com.android.wifi
/system/bin/chcon u:object_r:apex_wifi_data_file:s0 /data/misc_ce/0/apexdata/com.android.wifi
# Both sources live on the verified read-only system filesystem. These binds
# retain the vendor partition bytes and the daemon's original SELinux domain.
$BB mount -o bind "$SOURCE/time_daemon" /vendor/bin/time_daemon
$BB mount -o remount,bind,ro /vendor/bin/time_daemon
$BB mount -o bind "$SOURCE/TimeService.apk" /vendor/app/TimeService/TimeService.apk
$BB mount -o remount,bind,ro /vendor/app/TimeService/TimeService.apk
echo N3_PLATFORM_PREPARE_COMPLETE
