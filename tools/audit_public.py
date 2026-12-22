#!/usr/bin/env python3
"""Audit a source/distribution tree for machine paths and private material.

Optional deployment-specific deny terms are read from an external file and are
never written into the repository or printed in findings. This is a release
check, not a replacement for manual review of new files and third-party notices.

In a source tree only the source files are read (see source_files.py). In any other
directory, such as a folder of release files, everything is.
"""
import argparse,json,re,sys,zipfile
from pathlib import Path
sys.dont_write_bytecode=True
from source_files import is_source_tree,source_files,warn_untracked
PATTERNS=[
    ('home-directory path',re.compile(rb'/(?:home|Users)/[A-Za-z0-9_.-]+/')),
    ('Windows profile path',re.compile(rb'[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/][^\s\\/]+')),
    ('home-relative personal directory',re.compile(rb'~/(?:Documents|Desktop|Downloads|Pictures)/')),
    ('hard-coded adb device',re.compile(rb'\badb[\x20\t]+-s[\x20\t]+[A-Za-z0-9]{8,}')),
    ('hard-coded USB serial',re.compile(rb'\biSerial[\x20\t]+(?!\$)[A-Za-z0-9]{6,}')),
    ('specific removable-volume ID',re.compile(rb'/(?:storage|mnt/media_rw)/[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}')),
]
PRIVATE_NAMES={'.git','.codex','.agents','__pycache__','.env','local.properties'}
PRIVATE_SUFFIXES={'.pyc','.log','.jks','.keystore','.pk8'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path)
    p.add_argument('--deny-file',type=Path,help='External newline-separated private terms')
    p.add_argument('--report',type=Path);a=p.parse_args();root=a.directory.resolve()
    deny=[] if not a.deny_file else [x.strip().encode() for x in a.deny_file.read_text().splitlines() if x.strip()]
    findings=[];count=0
    def scan(name,data):
        for label,pattern in PATTERNS:
            if pattern.search(data):findings.append({'file':name,'reason':label})
        if any(term.lower() in data.lower() for term in deny):findings.append({'file':name,'reason':'external private deny term'})
    if is_source_tree(root):files=source_files(root);warn_untracked(root)
    else:files=sorted(root.rglob('*'))
    for f in files:
        name=f.relative_to(root).as_posix();parts=f.relative_to(root).parts
        if '.git' in parts:continue
        if f.is_symlink():findings.append({'file':name,'reason':'symlink requires explicit review'});continue
        if PRIVATE_NAMES.intersection(parts) or any(Path(part).suffix in PRIVATE_SUFFIXES for part in parts):
            findings.append({'file':name,'reason':'private/generated file type'})
        if not f.is_file():continue
        count+=1;scan(name,name.encode())
        # Bound memory while retaining overlap for strings spanning read blocks.
        with f.open('rb') as stream:
            overlap=b''
            while block:=stream.read(4*1024*1024):
                scan(name,overlap+block);overlap=block[-4096:]
        if f.suffix in {'.zip','.apk'} and f.stat().st_size<64*1024*1024:
            with zipfile.ZipFile(f) as z:
                for entry in z.infolist():
                    if entry.file_size>64*1024*1024:raise SystemExit('Oversized nested file: '+name)
                    scan(name+'!'+entry.filename,z.read(entry))
    findings=list({(x['file'],x['reason']):x for x in findings}.values())
    result={'files_scanned':count,'passed':not findings,'findings':findings}
    if a.report:a.report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2));return bool(findings)
if __name__=='__main__':sys.exit(main())
