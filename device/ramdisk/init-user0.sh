#!/sbin/sh
exec > /dev/n3-user0.log 2>&1
echo N3_INIT_USER0_BEGIN
/system/bin/vdc --wait cryptfs init_user0
result=$?
echo "vdc exit=$result"
if [ "$result" -ne 0 ] || [ ! -d /data/user_de/0 ]; then
    echo N3_INIT_USER0_FAILED
    /system/bin/setprop sys.powerctl reboot,bootloader
    exit 1
fi
/sbin/busybox ls -ld /data/user_de/0 /data/system_de/0 /data/misc_de/0
echo N3_INIT_USER0_COMPLETE
