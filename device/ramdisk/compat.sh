#!/sbin/sh
exec > /dev/n3-compat.log 2>&1
set -e
echo N3_COMPAT_BEGIN
/sbin/busybox grep -q ' /dev/cpuctl cgroup .*cpu' /proc/mounts
/sbin/busybox grep -q ' /acct cgroup .*cpuacct' /proc/mounts
for group in background foreground top-app; do
    /sbin/busybox mkdir -p /dev/cpuctl/$group
    /sbin/busybox chown 1000:1000 /dev/cpuctl/$group /dev/cpuctl/$group/tasks /dev/cpuctl/$group/cgroup.procs
    /sbin/busybox chmod 0775 /dev/cpuctl/$group
    /sbin/busybox chmod 0664 /dev/cpuctl/$group/tasks /dev/cpuctl/$group/cgroup.procs
done
echo 52 > /dev/cpuctl/background/cpu.shares
echo 1024 > /dev/cpuctl/foreground/cpu.shares
echo 2048 > /dev/cpuctl/top-app/cpu.shares
# Kernel has CONFIG_RT_GROUP_SCHED: child groups default to zero RT allowance.
# Keep the original root 950000/1000000 budget and partition it among children.
echo 50000 > /dev/cpuctl/background/cpu.rt_runtime_us
echo 500000 > /dev/cpuctl/foreground/cpu.rt_runtime_us
echo 400000 > /dev/cpuctl/top-app/cpu.rt_runtime_us
/sbin/busybox mkdir -p /dev/cgroup_info
/sbin/busybox chmod 0711 /dev/cgroup_info
/sbin/busybox cp /n3/cgroup.rc /dev/cgroup_info/cgroup.rc
/sbin/busybox chmod 0644 /dev/cgroup_info/cgroup.rc
/system/bin/restorecon -R /dev/cgroup_info
# Seed per-device maps without overwriting later user customizations.
/sbin/busybox mkdir -p /data/system/devices/keylayout
/sbin/busybox chown 1000:1000 /data/system/devices /data/system/devices/keylayout
/sbin/busybox chmod 0755 /data/system/devices /data/system/devices/keylayout
for layout in qpnp_pon.kl Goodix-CTP.kl ring-keys.kl; do
    dest=/data/system/devices/keylayout/$layout
    if [ ! -e "$dest" ]; then
        /sbin/busybox cp /n3/keymap-$layout "$dest"
        /sbin/busybox chown 1000:1000 "$dest"
        /sbin/busybox chmod 0644 "$dest"
    fi
done
/system/bin/restorecon -RF /data/system/devices
for item in task_profiles.json mediacodec.policy; do
    /sbin/busybox cp /n3/$item /dev/n3-$item
    /sbin/busybox chmod 0644 /dev/n3-$item
    /system/bin/chcon u:object_r:system_file:s0 /dev/n3-$item
    target=/system/etc/$item
    if [ "$item" = mediacodec.policy ]; then target=/system/etc/seccomp_policy/$item; fi
    /sbin/busybox mount -o bind /dev/n3-$item $target
    /sbin/busybox mount -o remount,bind,ro $target
done
# Only platform-signed system applications can reach stock audio property triggers.
/n3/settings-policy --live "allow system_app audio_prop property_service set" "allow system_app audio_prop file { read open getattr map }"
echo N3_AUDIO_SETTINGS_POLICY_READY
echo N3_COMPAT_COMPLETE
