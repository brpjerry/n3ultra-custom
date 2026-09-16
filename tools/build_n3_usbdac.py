#!/usr/bin/env python3
"""Build the small Android 11 USB PCM receiver against pinned local link inputs."""
import argparse
import hashlib
import json
import subprocess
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
report = {'binary_sha256': sha(binary), 'inputs': {(str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f.relative_to(INPUTS))): sha(f) for f in (source, libc, aaudio)},
          'compiler': subprocess.check_output(['clang', '--version'], text=True), 'command': cmd}
(out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
print(binary, report['binary_sha256'])
