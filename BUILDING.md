# Building the firmware

## Host dependencies

Use an x86-64 Linux host with:

- Python 3.11 or newer and the Python `cryptography` package.
- OpenJDK 17 or newer (`java`, `javac`).
- Clang and LLD, including AArch64 cross-code generation.
- CMake 3.16 or newer, Ninja and a C++17 host compiler.
- e2fsprogs (`debugfs`, `mke2fs`, `e2fsck`), GNU coreutils and OpenSSL.
- Git, when building from a checkout instead of an unpacked source archive.
- The exact API-30 Android resource/compiler/signing tools listed in `inputs.lock.json`.

Allow at least 20 GB of free space for the input set and one build. Use a filesystem supporting sparse files. Build paths must not contain spaces, quotes or backslashes because the ext4 tooling consumes command files. Administrative privileges and USB access are not needed.

For example, install Python requirements in a virtual environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
```

The `.venv` folder stays local: the audit, the source export and the build manifest only cover source files. In a Git checkout those are the tracked files, so `git add` a new source file before building, auditing or exporting. The audit and the export warn about files that are neither tracked nor ignored, and the build stops when one of its source folders, `device` or `tools`, holds a file that Git does not track. In an unpacked source archive, `.venv`, `inputs`, `out`, `dist` and `__pycache__` are left out.

Host compiler and e2fsprogs versions affect output bytes. The release's toolchain fingerprint is recorded separately from source and input hashes; matching source/input hashes alone is not proof of reproducibility across different compiler versions.

## Binary inputs

Extract the accompanying `N3Ultra-build-inputs-11.1.0.tar.xz` outside this repository. It provides:

- A prepared Android 11 compatibility system image and sanitized compatibility boot image.
- Original stock 1.40 OTA system/boot and recovery certificate. The short OTA boot image is padded with zeros for stock restoration; no partition dump or unused device-tail bytes are distributed.
- API-30 `android.jar`, `aapt2`, `zipalign`, `apksigner.jar` and D8/R8.
- Public AOSP platform, verity and recovery test signing identities.
- Pinned link libraries and Magisk 30.7's BusyBox implementation for the recovery installer and isolated host tests. Magisk's application is not installed by this build.

The exact expected files, lengths and SHA-256 values are in `inputs.lock.json`. Input verification rejects missing or changed files. No device backup, account data, user presets, personal signing key or existing userdata image is an input. A fresh userdata filesystem is generated from source on every build.

The input archive is a separate binary dependency, not part of the source repository or covered by the project's MIT license. See `THIRD_PARTY.md` for origins and license boundaries. Building from these inputs is an image composition build, not a substitute for a complete kernel/platform source build.

## Build an installable candidate

Run from the repository root, substituting the actual input directory:

```sh
python3 build.py --inputs ../build-inputs --output ../build-candidate --mode candidate
```

The output directory must not already exist. All host installer tests, USB DAC bridge tests and native DSP tests run before image composition. The script rebuilds the Equalizer, Audio settings/backend, updater, USB receiver, boot helpers, fresh userdata template and recovery installer; checks ext4 metadata/content changes; verifies boot/ZIP signatures; and produces:

- `dist/N3Ultra-11.1.1-first-install-EXPERIMENTAL.zip`
- `dist/N3Ultra-11.1.1-update-EXPERIMENTAL.zip`
- `dist/N3Ultra-1.40.0-restore-EXPERIMENTAL.zip`
- `dist/SHA256SUMS` and `dist/build-manifest.json`

Use first-install only from stock. The restore ZIP is paired with the generated release, but installs over any system and boot image, because it may be the only way back from an interrupted installation. All its other checks still apply. Update packages accept the explicitly listed baseline pairs; they are not universal updates for arbitrary ports.

Without `--mode candidate`, packages are **PREFLIGHT-ONLY** and cannot write firmware. A fully qualified package requires evidence matching every installer input; the lower-level builder supports `--qualification`. Do not convert a candidate into a qualified release by renaming it or inventing qualification results.

## Verify and reproduce

```sh
python3 build.py --inputs ../build-inputs --output ../unused --verify-inputs-only
python3 tools/audit_public.py .
python3 build.py --inputs ../build-inputs --output ../build-repeat --mode candidate
(cd ../build-candidate/dist && sha256sum -c SHA256SUMS)
cmp ../build-candidate/dist/N3Ultra-11.1.1-first-install-EXPERIMENTAL.zip \
     ../build-repeat/dist/N3Ultra-11.1.1-first-install-EXPERIMENTAL.zip
```

Build logs and intermediate images belong outside the source repository. Distribute only the audited source archive, intended firmware ZIPs, checksums/manifests, user instructions and required third-party materials.

## Prepare distribution archives

The audit and export tools have their own tests, which need Git but none of the binary inputs. The command also runs the USB DAC bridge tests, which need Clang:

```sh
python3 -m unittest discover -s tools/tests
```

After auditing and verifying the build, export only the intended source and locked inputs:

```sh
python3 tools/export_source.py ../N3Ultra-11.1.1-source.tar.gz
python3 tools/export_inputs.py --inputs ../build-inputs ../N3Ultra-build-inputs-11.1.0.tar.xz
```

Both exporters normalize owner IDs/names and timestamps. The input exporter includes only files named in the hash lock; it never recursively archives a developer's input directory. Keep upstream notices and corresponding source packages with the binary release.
