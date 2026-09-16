#!/usr/bin/env python3
"""Prepare a fresh ext4 image, writing all allocated metadata while preserving free ranges.

The sparse download contains RAW/FILL for every allocated filesystem block, including
zero inode tables and journal blocks. DONT_CARE applies only to free ext4 blocks.
This initializes a new filesystem; it is not a secure erase of old free-space bytes.
"""
import argparse,hashlib,json,os,struct,subprocess
from pathlib import Path
SIZE=11741404672
UUID='73208721-37cb-4e35-87da-a011da7a0001'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
 raw=a.output/'userdata.ext4';fs_size=(SIZE-16384)//4096*4096
 with raw.open('xb') as f:f.truncate(fs_size)
 env=dict(os.environ,E2FSPROGS_FAKE_TIME='1731024000')
 cmd=['mke2fs','-F','-t','ext4','-b','4096','-I','256','-N','131072','-m','0','-U',UUID,'-L','n3-android11',
      '-O','none,has_journal,ext_attr,filetype,extent,sparse_super,large_file,huge_file,dir_nlink,extra_isize',
      '-E','lazy_itable_init=0,lazy_journal_init=0,root_owner=1000:1000,hash_seed='+UUID,str(raw)]
 r=subprocess.run(cmd,env=env,capture_output=True,check=True);(a.output/'mke2fs.log').write_bytes(r.stdout+r.stderr)
 r=subprocess.run(['e2fsck','-fn',str(raw)],capture_output=True,check=True);(a.output/'e2fsck.log').write_bytes(r.stdout+r.stderr)
 with raw.open('rb') as f:
  f.seek(1024);sb=f.read(1024)
  blocks=struct.unpack_from('<I',sb,4)[0];first=struct.unpack_from('<I',sb,20)[0];log=struct.unpack_from('<I',sb,24)[0];per=struct.unpack_from('<I',sb,32)[0]
  assert first==0 and log==2 and blocks*4096==fs_size and not (struct.unpack_from('<I',sb,96)[0]&0x80)
  groups=(blocks+per-1)//per;f.seek(4096);desc=f.read(groups*32)
  allocated=set()
  for g in range(groups):
   bitmap=struct.unpack_from('<I',desc,g*32)[0];assert 0<bitmap<blocks
   f.seek(bitmap*4096);bits=f.read(4096)
   for j in range(min(per,blocks-g*per)):
    if bits[j//8]&(1<<(j%8)):allocated.add(g*per+j)
  assert len(allocated)==blocks-struct.unpack_from('<I',sb,12)[0]
  # Group consecutive free, zero allocated, and nonzero allocated blocks.
  runs=[];payload=bytearray();kind=None;count=0;start=0
  def flush():
   if count:runs.append((start,kind,count,bytes(payload)))
  for i in range(blocks):
   if i not in allocated:k=0xcac3;data=b''
   else:
    f.seek(i*4096);data=f.read(4096);k=0xcac1 if any(data) else 0xcac2
   if kind!=k or (k==0xcac1 and len(payload)>=32*1024*1024):flush();start=i*4096;kind=k;count=0;payload=bytearray()
   count+=8
   if k==0xcac1:payload.extend(data)
  flush()
  runs.append((fs_size,0xcac2,(SIZE-fs_size)//512,b''))
 chunks=[]
 for start,k,n,data in runs:
  data=data if k==0xcac1 else (b'\0'*4 if k==0xcac2 else b'')
  chunks.append(struct.pack('<HHII',k,0,n,12+len(data))+data)
 sparse=struct.pack('<IHHHHIIII',0xed26ff3a,1,0,28,12,512,SIZE//512,len(chunks),0)+b''.join(chunks)
 (a.output/'userdata.sparse').write_bytes(sparse)
 # Independent parse into an existing-data simulation. Poison selected free
 # blocks to prove skipped bytes need not be zero for e2fsck correctness.
 simulated=a.output/'simulated.img'
 with simulated.open('xb') as dst:
  dst.truncate(SIZE)
  free_samples=[i for i in range(0,blocks,127) if i not in allocated]
  for i in free_samples:dst.seek(i*4096);dst.write(b'\xa5'*4096)
  cursor=28;logical=0;written=[]
  for _ in range(len(chunks)):
   k,res,n,length=struct.unpack_from('<HHII',sparse,cursor);assert res==0
   size=n*512;data=sparse[cursor+12:cursor+length]
   if k==0xcac1:
    assert len(data)==size;dst.seek(logical);dst.write(data);written.append((logical,size))
   elif k==0xcac2:
    assert data==b'\0'*4;dst.seek(logical)
    left=size
    while left:take=min(left,1048576);dst.write(b'\0'*take);left-=take
    written.append((logical,size))
   else:assert k==0xcac3 and not data
   logical+=size;cursor+=length
  assert logical==SIZE and cursor==len(sparse)
 with raw.open('rb') as src,simulated.open('rb') as dst:
  for i in allocated:
   src.seek(i*4096);dst.seek(i*4096);assert src.read(4096)==dst.read(4096)
 r=subprocess.run(['e2fsck','-fn',str(simulated)],capture_output=True,check=True);(a.output/'simulated-e2fsck.log').write_bytes(r.stdout+r.stderr)
 report={'partition_bytes':SIZE,'filesystem_bytes':fs_size,'uuid':UUID,'allocated_blocks_written':len(allocated),'raw_or_zero_ranges':written,'sparse_bytes':len(sparse),'sparse_sha256':hashlib.sha256(sparse).hexdigest(),'all_allocated_blocks_verified':True,'nonzero_free_space_simulation_e2fsck_clean':True,'former_encryption_footer_zeroed':True,'secure_erase':False}
 (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='raw_or_zero_ranges'},indent=2))
if __name__=='__main__':main()
