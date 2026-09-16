# Android framework and DSP sources

The compatibility image uses PHH v313, based on Android 11 (`android-11.0.0_r48`), with the stock device kernel/vendor implementation. `upstream/phh-v313.xml` pins every platform project to an immutable revision. The AV framework revision is `4f6797017b45624bcbdbf0e158482ee1b93985a1`.

The standard firmware build retains the pinned compatibility image's framework binaries. To rebuild or modify the platform independently, use the pinned Android source tree and its own bundled compiler/toolchain. This is substantially larger than the image-composition build.

```sh
python3 tools/n3-framework/prepare.py upstream/phh-v313.xml ../platform --sync
cd ../platform/source
(cd device/phh/treble && bash generate.sh)
. build/envsetup.sh
lunch treble_arm64_bvS-userdebug
m -j4 audioserver libaudioflinger libaudiopolicyservice libaudiopolicymanagerdefault
```

Before patching, compare the four stripped outputs under `out/target/product/phhgsi_arm64_ab/system/` against `upstream/audio-baseline.json`; the unchanged build must match. Product output naming is controlled by the pinned PHH product definitions.

From the ROM source directory, apply the patches in order:

```sh
python3 tools/n3-framework/apply_eq.py ../platform/source upstream/audio-baseline.json ../eq.patch
python3 tools/n3-framework/apply_volume.py ../platform/source ../volume-patch
python3 tools/n3-framework/apply_silent_system.py ../platform/source ../silent-patch
```

Rebuild the four targets plus `libn3dsp`. The patches enforce source hashes, retain the AudioFlinger class layout, insert managed stereo DSP, add route-scoped hardware volume and reject system sounds before opening an output. The DSP's host tests are under `tools/n3-dsp`; Android definitions are in `Android.bp`.

Changes to platform binaries require a new compatibility-image input and updated hash lock, followed by ABI, playback and device qualification. Do not substitute unverified framework binaries into a release. This repository does not contain the vendor kernel source or claim a complete from-source rebuild of proprietary firmware.
