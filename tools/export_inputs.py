#!/usr/bin/env python3
"""Package exactly the verified input lock; exclude all unlisted local files."""
import argparse,json,subprocess,sys,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--inputs',type=Path,required=True);p.add_argument('output',type=Path);a=p.parse_args()
subprocess.run([sys.executable,str(ROOT/'build.py'),'--inputs',str(a.inputs),'--output',str(a.output.parent/'unused'),'--verify-inputs-only'],check=True)
lock=json.loads((ROOT/'inputs.lock.json').read_text())
with tarfile.open(a.output,'x:xz',preset=3) as archive:
    for name in sorted(lock['files']):
        source=a.inputs/name;entry=archive.gettarinfo(str(source),'build-inputs/'+name)
        entry.uid=entry.gid=0;entry.uname=entry.gname='';entry.mtime=1731024000;entry.pax_headers={}
        entry.mode=0o755 if name in {'sdk/aapt2','sdk/zipalign'} else 0o644
        with source.open('rb') as f:archive.addfile(entry,f)
print(a.output)
