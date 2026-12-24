# N3 Ultra ROM

Android 11 firmware for the **Cayin N3 Ultra**, with a standalone parametric equalizer, hardware audio controls, a music player, and on-device firmware installation and stock restoration.

## Features

- Equalizer with shared **Both** and independent **Left / Right** adjustments, response graph, inline filter controls and APO text presets in a selectable storage folder.
- Up to 31 effective filters per channel, additive preamps, automatic headroom and click-free configuration changes.
- Hardware volume with 100 steps; tube/transistor modes, timbre, gain, filter and output controls.
- USB PCM DAC mode and Gramophone music player.
- USB MTP file transfer to internal storage and microSD.
- System notification, alarm, lock, touch and other system sounds disabled to avoid waking the audio hardware. Media playback remains available.
- First installation from the stock firmware's local updater, updates and stock restoration from the Android 11 updater. No bootloader unlock is required.

## Install

See [INSTALL.md](INSTALL.md). **First installation and stock restoration erase internal storage.** Copy the appropriate signed ZIP to a FAT32 microSD card and back up internal files first. Updates preserve internal storage.

Candidate packages have `EXPERIMENTAL` in their filenames. They permit installation but are not declared fully hardware-qualified. Preflight packages verify only and cannot install. Previously tested versions completed the stock-updater → Android 11 → stock-updater round trip. Source cleanup and packaging changes require their own final hardware checks, including interrupted-install retry.

## Build

See [BUILDING.md](BUILDING.md) for dependencies, pinned inputs, tests and commands. The build runs without a connected player and never flashes a device.

This is a reproducible firmware composition project, not a complete source build of Android or the vendor kernel. The standard pipeline rebuilds the project's APKs, USB bridge, boot helpers, data template and recovery installer. It composes them with an exact, hash-locked compatibility system/boot input set. Framework/DSP changes and the pinned Android source manifest are included for separate platform rebuilding; see [FRAMEWORK.md](FRAMEWORK.md).

## Limitations

- Onboard playback currently uses the retained 48 kHz compatibility path. Native-rate and bit-perfect playback are not claimed.
- USB DAC mode supports PCM through that playback path; native DSD/DoP output is unsupported.
- Wi-Fi behavior depends on the retained vendor implementation. Bluetooth and external USB output coverage is incomplete.
- This is an Android 11 userdebug-based port with development root access and unencrypted internal storage. It retains public AOSP test signing identities for compatibility. It is not a hardened or vendor-supported security build.
- The exact stock 1.40 firmware baseline and original recovery/vendor partitions are required. The installer validates these before writing; only the restore ZIP accepts any installed system and boot image.

## Source layout

| Path | Contents |
| --- | --- |
| `build.py` | Input verification, host tests and complete ZIP build |
| `tools/n3-equalizer/` | Ordinary-UID editor, shared APO model and assets |
| `tools/n3-audio-settings/` | Privileged hardware controls and EQ backend |
| `tools/n3-dsp/` | DSP/parser sources and native tests |
| `tools/n3-framework/` | Patches and integration sources for the pinned Android framework |
| `tools/n3-updater/` | Android updater and validated stock-recovery installer |
| `tools/` | Component builders, image/signature helpers and runtime scripts |
| `device/ramdisk/` | Device boot configuration and compatibility scripts |
| `upstream/` | Immutable platform source manifest and baseline ABI hashes |
| `inputs.lock.json` | Exact hashes and sizes of external build inputs |

Original project code is [MIT-licensed](LICENSE). Third-party code, artwork, applications and firmware retain their own licenses; see [THIRD_PARTY.md](THIRD_PARTY.md).
