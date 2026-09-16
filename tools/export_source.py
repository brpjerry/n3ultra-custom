#!/usr/bin/env python3
"""Create an audited, deterministic source archive without host ownership data."""
import argparse,gzip,subprocess,sys,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args()
if a.output.resolve().is_relative_to(ROOT):p.error('Place the archive outside the repository')
subprocess.run([sys.executable,str(ROOT/'tools/audit_public.py'),str(ROOT)],check=True)
with a.output.open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',filename='',mtime=0) as zipped,tarfile.open(fileobj=zipped,mode='w|') as archive:
    for f in sorted(ROOT.rglob('*')):
        if not f.is_file() or '.git' in f.relative_to(ROOT).parts:continue
        entry=archive.gettarinfo(str(f),'n3ultra-rom/'+f.relative_to(ROOT).as_posix())
        entry.uid=entry.gid=0;entry.uname=entry.gname='';entry.mtime=1731024000;entry.mode=0o644;entry.pax_headers={}
        with f.open('rb') as source:archive.addfile(entry,source)
print(a.output)
