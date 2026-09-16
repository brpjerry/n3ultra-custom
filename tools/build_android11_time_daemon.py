#!/usr/bin/env python3
"""Fix the stock time daemon's uninitialized accept() address length."""
import argparse,hashlib,json
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--source',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
 src=a.source;original=src.read_bytes();assert sha(original)=='c51a046ae07523523944dcafa68f2ce9039117a04f7001a7a11667760deb5612'
 data=bytearray(original)
 # accept(fd, NULL, NULL): the caller never uses the peer address. Preserve fd,
 # the accept call, error handling, worker dispatch and every other byte.
 assert data[0x382c:0x383c].hex()=='e1430091a22301d1e003132a1cf8ff97'
 data[0x382c:0x3834]=bytes.fromhex('e1031faae2031faa')
 assert data[:0x382c]==original[:0x382c] and data[0x3834:]==original[0x3834:]
 (a.output/'time_daemon').write_bytes(data)
 report={'sha256':sha(data),'stock_sha256':sha(original),'offset':hex(0x382c),'original':original[0x382c:0x3834].hex(),'replacement':data[0x382c:0x3834].hex(),'recipe_sha256':sha(Path(__file__).read_bytes())}
 (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':main()
