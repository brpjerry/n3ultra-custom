#!/usr/bin/env python3
"""Build a signed release boot from the currently verified boot; no device I/O."""
import argparse,gzip,struct,subprocess,hashlib,json
from pathlib import Path
from release import INPUTS, ROOT,DEVELOPMENT,SIZES,sign_boot,sha
from verify_prepared_boot import image,cpio
from cpio_archive import entries,archive

def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 original=INPUTS / 'base/boot.img'
 assert sha(original)==DEVELOPMENT['boot']
 subprocess.run(['clang','--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-stack-protector','-fno-builtin','-Os','-DN3_RELEASE','-Wl,-e,_start',str(ROOT/'tools/n3_persistent_guard.c'),str(ROOT/'tools/n3-updater/memory.c'),'-o',str(out/'guard')],check=True)
 subprocess.run(['clang','--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-stack-protector','-fno-builtin','-Os','-DN3_RELEASE','-Wl,-e,_start',str(ROOT/'tools/n3_boot_watchdog.c'),str(ROOT/'tools/n3-updater/memory.c'),'-o',str(out/'watchdog')],check=True)
 parts=image(original.read_bytes());old=cpio(gzip.decompress(parts['ramdisk']));items=entries(gzip.decompress(parts['ramdisk']))
 rc=old['init.rc']['data'].decode().replace('/n3/watchdog 300','/n3/watchdog 600');rc+='\non property:sys.boot_completed=1\n    start n3_install_complete\n\nservice n3_install_complete /system/bin/sh /n3/install-complete.sh\n    user root\n    group root system\n    seclabel u:r:su:s0\n    disabled\n    oneshot\n'
 # RecoverySystem/uncrypt reads the same fstab as vold. Recovery-only entries
 # expose block mappings without asking mount_all to mount or format userdata.
 fstab=old['n3/fstab.qcom']['data']+b'/dev/block/bootdevice/by-name/userdata /data ext4 nosuid,nodev recoveryonly\n/dev/block/bootdevice/by-name/misc /misc emmc defaults recoveryonly\n'
 compat=old['n3/compat.sh']['data']
 assert b'echo N3_COMPAT_COMPLETE' in compat
 compat=compat.replace(b'echo N3_COMPAT_COMPLETE', b'/n3/settings-policy --live "allow system_app ota_package_file dir { search read open getattr write add_name remove_name }" "allow system_app ota_package_file file { create read write open getattr setattr rename unlink map }"\necho N3_COMPAT_COMPLETE')
 changes={'n3/guard':(out/'guard').read_bytes(),'n3/watchdog':(out/'watchdog').read_bytes(),'init.rc':rc.encode(),'n3/fstab.qcom':fstab,'n3/compat.sh':compat}
 # These source files are included in the repository for review and modification.
 for source in sorted((ROOT/'device/ramdisk').iterdir()):
  if source.is_file():
   name='n3/'+source.name
   if name not in changes and old[name]['data']!=source.read_bytes():changes[name]=source.read_bytes()
 assert b'${ro.serialno}' in changes.get('n3/init.usb.qcom.rc',old['n3/init.usb.qcom.rc']['data'])
 items=[(n,f,changes.get(n,d)) for n,f,d in items]
 inode=max(f[0] for _,f,_ in items)+1
 items.append(('n3/install-complete.sh',[inode,0o100644,0,0,1,1731024000,0,0,0,0,0,0,0],(ROOT/'tools/n3-updater/finish.sh').read_bytes()))
 ram=gzip.compress(archive(items),mtime=0);header=bytearray(parts['header']);struct.pack_into('<I',header,16,len(ram))
 cmd=header[64:576].split(b'\0',1)[0].replace(b'n3.android11dev=1',b'n3.android11release=1');header[64:576]=cmd.ljust(512,b'\0')
 digest=hashlib.sha1()
 for data in (parts['kernel'],ram):digest.update(data);digest.update(struct.pack('<I',len(data)))
 digest.update(struct.pack('<I',0));header[576:608]=digest.digest().ljust(32,b'\0')
 pad=lambda b:b+b'\0'*(-len(b)%2048)
 signed=sign_boot(bytes(header)+pad(parts['kernel'])+pad(ram));(out/'boot.img').write_bytes(signed)
 (out/'boot-partition.img').write_bytes(signed.ljust(SIZES['boot'],b'\0'))
 new=cpio(gzip.decompress(image(signed)['ramdisk']))
 assert image(signed)['kernel']==parts['kernel'] and new['init']==old['init']
 assert [n for n in old if old[n]!=new[n]]==[n for n in old if n in changes]
 report={'boot_sha256':sha(out/'boot.img'),'boot_partition_sha256':sha(out/'boot-partition.img'),'base_partition_sha256':DEVELOPMENT['boot'],'stock_signature_verified':True,'stock_kernel_preserved':True,'changed':sorted(changes),'added':['n3/install-complete.sh'],'locked_boot_hardware_verified':False,'boot_failure_destination':'stock recovery after 600 seconds without boot completion','misc':'writable for the signature-protected Android recovery BCB service'}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
