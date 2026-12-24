#!/tmp/busybox ash
# This script and constants are embedded in update-binary, never sourced from SD.
set -eu
umask 077
set -o pipefail
export PATH=/tmp/n3-bin
BB=/tmp/busybox
IO=/tmp/n3-io
UI=$1
ZIP=$2
. /tmp/n3-constants
INTERNAL=0
DATA_MOUNTED=0
LOCKED=0
PAYLOAD_CACHE=0
SOURCE_INVALID=0
say() { printf 'ui_print %s\nui_print\n' "$*" >&"$UI"; }
fail() { say "ERROR: $*"; say 'Keep the ZIP. Return to recovery to retry it or to use the restore ZIP.'; exit 1; }
hash() { "$BB" sha256sum "$1" | "$BB" cut -d ' ' -f 1; }
extract() {
 if [ "$PAYLOAD_CACHE" = 1 ]; then
  case "$1" in boot.img|userdata.sparse) "$BB" cat "$payload_cache/$1"; return;; esac
 fi
 [ "$SOURCE_INVALID" = 0 ] || fail 'Internal package is no longer available after data initialization'
 if [ "$INTERNAL" = 1 ]; then
  "$IO" read-map "$part/userdata" "$DATA_BYTES" < /cache/recovery/block.map | "$BB" unzip -p - "$1"
 else "$BB" unzip -p "$ZIP" "$1"; fi
}
match_payload() { actual=$(extract "$1" | "$BB" sha256sum | "$BB" cut -d ' ' -f 1) || fail "Cannot read $1"; [ "$actual" = "$2" ] || fail "Corrupt $1"; }
part=/dev/block/bootdevice/by-name
[ "$("$BB" id -u)" = 0 ] || fail 'Recovery root required'
"$BB" grep -qx 'ro.product.device=N3Ultra' /prop.default || fail 'Unsupported player'
# Stock recovery verifies @block.map before starting this binary. Stream that
# same bounded map: stock SELinux cannot traverse Android 11's data-root label.
cleanup() {
 if [ "$DATA_MOUNTED" = 1 ]; then "$BB" umount /data 2>/dev/null || true; fi
 if [ "$LOCKED" = 1 ]; then "$BB" rmdir /tmp/n3-install-lock; fi
}
trap cleanup EXIT
case "$ZIP" in
 @/cache/recovery/block.map)
  [ -f /cache/recovery/block.map ] || fail 'Recovery block map is missing'
  INTERNAL=1
 ;;
 @*) fail 'Unsupported recovery block map';;
esac
if [ "$INTERNAL" = 0 ]; then [ -f "$ZIP" ] || fail 'Package is no longer readable'; fi
[ "$(extract installer/manifest.json | "$BB" sha256sum | "$BB" cut -d ' ' -f 1)" = "$MANIFEST_SHA" ] || fail 'Manifest mismatch'
capacity=$("$BB" cat /sys/class/power_supply/cw2015/capacity)
case "$capacity" in ''|*[!0-9]*) fail 'Cannot read battery level';; esac
[ "$capacity" -ge 50 ] || fail 'Charge to at least 50 percent'
say 'Checking firmware and complete payloads...'
[ "$(hash "$part/vendor")" = "$VENDOR_SHA" ] || fail 'Unsupported vendor firmware; stock 1.40 required'
[ "$(hash "$part/recovery")" = "$RECOVERY_SHA" ] || fail 'Unsupported recovery'
aboot=$(hash "$part/aboot")
case " $ABOOT_HASHES " in *" $aboot "*) ;; *) fail 'Unsupported bootloader';; esac
for name in system boot userdata; do
 case "$name" in system) size=$SYSTEM_BYTES;; boot) size=$BOOT_BYTES;; userdata) size=$DATA_BYTES;; esac
 "$IO" size "$part/$name" "$size" >/dev/null || fail "Wrong $name partition geometry"
done
match_payload system.img "$SYSTEM_SHA"
match_payload boot.img "$BOOT_SHA"
if [ "$KIND" != update ]; then
 match_payload userdata.sparse "$DATA_SHA"
 extract userdata.sparse | "$IO" validate-sparse unused "$DATA_BYTES" || fail 'Invalid data layout'
fi
# No destination is opened for writing before the entire package passes.
"$BB" grep -q ' /cache ' /proc/mounts || "$BB" mount -t ext4 "$part/cache" /cache || fail 'Cannot mount cache'
journal=/cache/n3-update/journal
stage=none
REPLACE_UNFINISHED=0
if [ -f "$journal" ]; then
 old_id=$("$BB" sed -n '1p' "$journal"); old_stage=$("$BB" sed -n '2p' "$journal")
 if [ "$old_id" = "$MANIFEST_SHA" ]; then
  case "$old_stage" in started|system|data|complete) stage=$old_stage;; *) fail 'Invalid installation journal';; esac
 elif [ "$old_stage" != complete ]; then
  # Only a stock restore may take over an unfinished install.
  case "$old_stage" in started|system|data) ;; *) fail 'Invalid installation journal';; esac
  [ "$KIND" = restore ] || fail 'A different installation is incomplete. Retry its original ZIP or use the restore ZIP.'
  REPLACE_UNFINISHED=1
 fi
fi
system_now=$(hash "$part/system"); boot_now=$(hash "$part/boot")
# An interrupted install can leave firmware that matches no known pair, and a cache
# wipe removes the record of it. A stock restore is then the only way back. It may
# skip this check, and only this one, because it brings complete system and boot
# images and a fresh data layout, and needs nothing that is on the player.
if [ "$stage" = none ] && [ "$KIND" != restore ]; then
 case " $BASE_PAIRS " in *" $system_now:$boot_now "*) ;; *) fail 'This package does not support the installed firmware';; esac
elif [ "$stage" = complete ]; then
 [ "$system_now" = "$SYSTEM_SHA" ] && [ "$boot_now" = "$BOOT_SHA" ] || fail 'Completed installation has changed'
 say 'This package is already installed. Internal storage was not erased.'; exit 0
fi
# Preflight packages deliberately cannot reach a write.
if [ "$INSTALL_ENABLED" != 1 ]; then say 'Preflight passed. No firmware was written.'; exit 0; fi
say "$TITLE"
if [ "$REPLACE_UNFINISHED" = 1 ]; then say 'Replacing the unfinished installation.'; fi
"$BB" mkdir -p /cache/n3-update
# Serialize recovery invocations. A reboot removes this tmpfs lock.
"$BB" mkdir /tmp/n3-install-lock || fail 'Another installer is running'
LOCKED=1
# Stock Settings copies even microSD selections into userdata. Preserve the
# remaining payloads outside userdata before any firmware write or data reset.
# A failed/interrupted install is retried with the original signed microSD ZIP;
# cached payloads alone never authorize a new invocation.
payload_cache=/cache/n3-update/payload-$MANIFEST_SHA
# Only the run that cached payloads reads them. Also remove those an interrupted
# run left behind, or they could take the space a later installation needs.
clear_payload_caches() {
 for old_cache in /cache/n3-update/payload-*; do
  [ -d "$old_cache" ] || continue
  "$BB" rm -f "$old_cache/boot.img" "$old_cache/userdata.sparse" "$old_cache/boot.img.tmp" "$old_cache/userdata.sparse.tmp" && "$BB" rmdir "$old_cache" || true
 done
}
if [ "$INTERNAL" = 1 ] && [ "$KIND" != update ]; then
 [ "$DATA_FILE_BYTES" -gt 0 ] && [ "$DATA_FILE_BYTES" -le 16777216 ] || fail 'Unsupported data payload size'
 clear_payload_caches
 "$BB" mkdir -p "$payload_cache" || fail 'Cannot create payload cache'
 available=$("$BB" df -Pk /cache | "$BB" tail -n 1 | "$BB" awk '{print $4}')
 case "$available" in ''|*[!0-9]*) fail 'Cannot read free cache space';; esac
 [ "$available" -ge "$(( (BOOT_BYTES + DATA_FILE_BYTES + 1023) / 1024 + 16384 ))" ] || fail 'Insufficient cache space for internal installation'
 say 'Preserving installation payloads before resetting internal storage...'
 cache_payload() {
  name=$1; bytes=$2; expected=$3
  extract "$name" | "$BB" head -c "$((bytes + 1))" > "$payload_cache/$name.tmp" || fail "Cannot cache $name"
  [ "$("$BB" stat -c %s "$payload_cache/$name.tmp")" = "$bytes" ] || fail "Wrong cached $name length"
  [ "$(hash "$payload_cache/$name.tmp")" = "$expected" ] || fail "Cached $name verification failed"
  "$IO" sync "$payload_cache/$name.tmp" || fail "Cannot flush cached $name"
  "$BB" mv "$payload_cache/$name.tmp" "$payload_cache/$name" || fail "Cannot finish caching $name"
 }
 cache_payload boot.img "$BOOT_BYTES" "$BOOT_SHA"
 cache_payload userdata.sparse "$DATA_FILE_BYTES" "$DATA_SHA"
 "$IO" sync "$payload_cache" || fail 'Cannot flush payload cache directory'
 PAYLOAD_CACHE=1
fi
record() {
 printf '%s\n%s\n%s\n%s\n' "$MANIFEST_SHA" "$1" "$KIND" "$VERSION" > "$journal.tmp"
 "$IO" sync "$journal.tmp" || fail 'Cannot flush installation journal'
 "$BB" mv "$journal.tmp" "$journal"
 "$IO" sync /cache/n3-update || fail 'Cannot flush journal directory'
 stage=$1
}
for mountpoint in /system /data; do
 if "$BB" grep -q " $mountpoint " /proc/mounts; then "$BB" umount "$mountpoint" || fail "Cannot unmount $mountpoint"; fi
done
if [ "$stage" = none ]; then record started; fi
if [ "$system_now" != "$SYSTEM_SHA" ]; then
 say 'Installing system. Leave power connected.'
 extract system.img | "$IO" write "$part/system" "$SYSTEM_BYTES" || fail 'System write failed'
 [ "$(hash "$part/system")" = "$SYSTEM_SHA" ] || fail 'System readback failed'
fi
if [ "$stage" = started ]; then record system; fi
if [ "$KIND" != update ] && [ "$stage" = system ]; then
 say 'Creating fresh internal storage...'
 if [ "$INTERNAL" = 1 ]; then SOURCE_INVALID=1; fi
 extract userdata.sparse | "$IO" write-sparse "$part/userdata" "$DATA_BYTES" || fail 'Data initialization failed'
 extract userdata.sparse | "$IO" check-sparse "$part/userdata" "$DATA_BYTES" || fail 'Data readback failed'
fi
# Metadata is outside application storage and is preserved during later updates.
if [ "$stage" = system ]; then
 if [ "$KIND" = first-install ]; then
  "$BB" mount -t ext4 -o nosuid,nodev "$part/userdata" /data || fail 'Cannot mount new data layout'
  DATA_MOUNTED=1
  "$BB" mkdir -p /data/.n3-install
  "$BB" chmod 0700 /data/.n3-install
  printf 'N3ANDROID11:1\n' > /data/.n3-install/layout
  "$IO" sync /data/.n3-install/layout || fail 'Cannot flush data marker'
  "$BB" sync
  "$BB" umount /data || fail 'Cannot close data layout'
  DATA_MOUNTED=0
 fi
 record data
fi
if [ "$boot_now" != "$BOOT_SHA" ]; then
 say 'Installing signed boot image...'
 extract boot.img | "$IO" write "$part/boot" "$BOOT_BYTES" || fail 'Boot write failed'
 [ "$(hash "$part/boot")" = "$BOOT_SHA" ] || fail 'Boot readback failed'
fi
record complete
clear_payload_caches
if [ "$PAYLOAD_CACHE" = 1 ]; then "$IO" sync /cache/n3-update || fail 'Cannot flush payload cache cleanup'; fi
say 'Installation verified. Choose Reboot system now.'
