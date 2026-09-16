#!/usr/bin/env python3
"""Build the small Android 11 USB PCM receiver against pinned local link inputs."""
import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
ROOT = Path(__file__).resolve().parents[1]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('output', type=Path)
a = p.parse_args()
out = a.output.resolve()
out.mkdir(parents=True, exist_ok=False)
source = ROOT / 'tools/n3-usbdac-bridge.c'
libc = INPUTS / 'native/libc.so'
aaudio = INPUTS / 'native/libaaudio.so'
binary = out / 'n3-usbdac-bridge'
cmd = ['clang', '--target=aarch64-linux-android30', '-fuse-ld=lld', '-nostdlib', '-fPIE', '-pie',
       '-fno-stack-protector', '-fno-builtin', '-Wall', '-Wextra', '-Werror', '-O2',
       '-Wl,-e,_start', '-Wl,--dynamic-linker=/system/bin/linker64', '-Wl,--allow-shlib-undefined',
       str(source), str(libc), str(aaudio), '-o', str(binary)]
r = subprocess.run(cmd, capture_output=True, text=True)
(out / 'build.log').write_text(r.stdout + r.stderr)
assert r.returncode == 0, r.stderr
classes = out / 'classes'
classes.mkdir()
mtp_source = ROOT / 'tools/n3-mtp/StorageAccess.java'
subprocess.run(['javac', '--release', '8', '-cp', str(SDK/'android.jar'),
                '-d', str(classes), str(mtp_source)], check=True)
dex = out / 'dex'
dex.mkdir()
subprocess.run(['java', '-cp', str(R8), 'com.android.tools.r8.D8', '--release',
                '--min-api', '30', '--lib', str(SDK/'android.jar'), '--output', str(dex),
                *map(str, sorted(classes.rglob('*.class')))], check=True)
with zipfile.ZipFile(out/'n3-mtp-storage.jar', 'w') as jar:
    entry = zipfile.ZipInfo('classes.dex', (2024,11,8,0,0,0))
    entry.external_attr = 0o100644 << 16
    entry.compress_type = zipfile.ZIP_DEFLATED
    jar.writestr(entry, (dex/'classes.dex').read_bytes())
report = {'binary_sha256': sha(binary), 'inputs': {(str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f.relative_to(INPUTS))): sha(f) for f in (source, libc, aaudio)},
          'compiler': subprocess.check_output(['clang', '--version'], text=True), 'command': cmd}
report['mtp_source_sha256'] = sha(mtp_source)
report['mtp_helper_sha256'] = sha(out/'n3-mtp-storage.jar')
(out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
print(binary, report['binary_sha256'])
