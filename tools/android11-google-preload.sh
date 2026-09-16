#!/system/bin/sh
# Verified ROM payload cache, mounted read-only before zygote/package scanning.
set -eu
BB=/sbin/busybox
SOURCE=/system/etc/n3-google
DIGEST=@PAYLOAD_SHA256@
BASE=/data/n3-google-payload
CACHE=$BASE/$DIGEST
exec > /dev/n3-google-preload.log 2>&1
echo N3_GOOGLE_PRELOAD_BEGIN
cd "$SOURCE"
$BB sha256sum -c payload.sha256
$BB mkdir -p "$BASE"
$BB chown 0:0 "$BASE"
$BB chmod 0700 "$BASE"
verify_cache() { (cd "$CACHE" && $BB sha256sum -c "$SOURCE/files.sha256"); }
if [ ! -d "$CACHE" ] || ! verify_cache; then
    $BB rm -rf "$CACHE.new"
    $BB mkdir "$CACHE.new"
    $BB tar -xJf "$SOURCE/payload.tar.xz" -C "$CACHE.new"
    (cd "$CACHE.new" && $BB sha256sum -c "$SOURCE/files.sha256")
    $BB chown -R 0:0 "$CACHE.new"
    /system/bin/chcon -R u:object_r:system_file:s0 "$CACHE.new"
    $BB rm -rf "$CACHE"
    $BB mv "$CACHE.new" "$CACHE"
fi
/system/bin/chcon -R u:object_r:system_file:s0 "$CACHE"
for APP in @APP_DIRS@; do
    [ -d /system/priv-app/$APP ]
    $BB mount -o bind "$CACHE/priv-app/$APP" /system/priv-app/$APP
    $BB mount -o remount,bind,ro /system/priv-app/$APP
done
echo N3_GOOGLE_PRELOAD_COMPLETE
