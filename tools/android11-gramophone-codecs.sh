#!/system/bin/sh
set -eu
# Keep the retained vendor partition unchanged; use the verified XML at boot.
# Only OMX.google.flac.decoder was uncommented in this otherwise identical file.
/system/bin/mount -o bind /system/etc/n3-user-apps/media_codecs_google_audio.xml /vendor/etc/media_codecs_google_audio.xml
