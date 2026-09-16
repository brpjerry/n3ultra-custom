#!/usr/bin/env python3
"""Build stock-recovery ZIPs. Default packages verify only and cannot flash."""
import argparse,json,shlex,subprocess,zipfile,shutil
from pathlib import Path
from release import INPUTS, ROOT,VERSION,SIZES,FIXED,STOCK,FACTORY_STOCK,DEVELOPMENT,PREVIOUS_RELEASES,ABOOT,canonical,sha
from sign_recovery_zip import sign
from verify_prepared_boot import image,tlv,verify_signature

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('kind',choices=['first-install','update','restore']);p.add_argument('system',type=Path);p.add_argument('boot',type=Path);p.add_argument('output',type=Path)
 p.add_argument('--data',type=Path,required=True,help='Fresh userdata.sparse produced by build_n3_persistent_data.py')
 p.add_argument('--baseline',type=Path,action='append',default=[],help='Additional supported system/boot SHA-256 pair JSON (required for release restore)')
 p.add_argument('--hardware-test',action='store_true',help='Build an explicitly EXPERIMENTAL package permitting recovery writes. Does not install it.')
 p.add_argument('--qualification',type=Path,help='Passed hardware evidence for these exact target images')
 a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 assert not (a.hardware_test and a.qualification),'Choose hardware-test or qualified release mode'
 src=ROOT/'tools/n3-updater'
 sources={f.name:sha(f) for f in [src/'bootstrap.c',src/'io.c',src/'syscalls.h',src/'memory.c',src/'install.sh',src/'release.py',Path(__file__)]}
 assert a.system.stat().st_size==SIZES['system'] and a.boot.stat().st_size==SIZES['boot']
 targets={'system':sha(a.system),'boot':sha(a.boot)}
 if a.kind=='restore':assert targets==STOCK,'Restore accepts only original stock payloads'
 else:
  parts=image(a.boot.read_bytes());_,_,_,end=tlv(parts['signature']);assert not any(parts['signature'][end:])
  parts['signature']=parts['signature'][:end];verify_signature(parts)
 qualified=False
 files={'system.img':a.system.resolve(),'boot.img':a.boot.resolve()}
 data=a.data.resolve()
 if a.kind!='update':
  report=json.loads((data.parent/'report.json').read_text());assert sha(data)==report['sparse_sha256'] and report['partition_bytes']==SIZES['userdata'];files['userdata.sparse']=data
 # Explicit pairs prevent mixing a supported system with an unrelated boot.
 baselines=[FACTORY_STOCK,STOCK] if a.kind=='first-install' else [DEVELOPMENT]
 if a.kind=='update':
  for pair in [*PREVIOUS_RELEASES,targets]:
   if pair not in baselines:baselines.append(pair)
 for path in a.baseline:
  pair=json.loads(path.read_text());assert set(pair)=={'system','boot'}
  assert all(len(v)==64 and all(c in '0123456789abcdef' for c in v) for v in pair.values())
  if pair not in baselines:baselines.append(pair)
 if a.kind=='restore':assert a.baseline,'Restore needs the explicit release being restored from'
 qualification_inputs={'targets':targets,'kind':a.kind,'baselines':baselines,'sources':sources,'data_sha256':sha(data) if a.kind!='update' else None}
 if a.qualification:
  q=json.loads(a.qualification.read_text());assert q['inputs']==qualification_inputs,'Hardware evidence does not match this complete installer build'
  for check in ['stock_locked_boot','stock_recovery_full_write','sd_card_install','settings_update','interrupted_retry','stock_restore','preferences_preserved']:assert q[check] is True,check
  qualified=True
 manifest={'schema':1,'device':'N3Ultra','version':VERSION if a.kind!='restore' else '1.40.0','kind':a.kind,'qualified':qualified,'hardware_test':a.hardware_test,'internal_staging':True,'battery_minimum':50,'baselines':baselines,'fixed_partitions':FIXED,'partition_bytes':SIZES,'bootloaders':ABOOT,'payloads':{n:{'bytes':f.stat().st_size,'sha256':sha(f)} for n,f in files.items()}}
 meta=out/'manifest.json';meta.write_bytes(canonical(manifest))
 constants={'MANIFEST_SHA':sha(meta),'KIND':a.kind,'VERSION':manifest['version'],'TITLE':('EXPERIMENTAL: ' if not qualified else '')+('Restore stock firmware' if a.kind=='restore' else 'Install Android 11'),'INSTALL_ENABLED':int(qualified or a.hardware_test),'SYSTEM_SHA':targets['system'],'BOOT_SHA':targets['boot'],'SYSTEM_BYTES':SIZES['system'],'BOOT_BYTES':SIZES['boot'],'DATA_BYTES':SIZES['userdata'],'DATA_SHA':sha(data) if a.kind!='update' else '', 'DATA_FILE_BYTES':data.stat().st_size if a.kind!='update' else 0, 'VENDOR_SHA':FIXED['vendor'],'RECOVERY_SHA':FIXED['recovery'],'ABOOT_HASHES':' '.join(ABOOT),'BASE_PAIRS':' '.join(b['system']+':'+b['boot'] for b in baselines)}
 const=out/'constants';const.write_text(''.join(k+'='+shlex.quote(str(v))+'\n' for k,v in constants.items()))
 def cc(source,output,extra=()):
  subprocess.run(['clang','--target=aarch64-linux-gnu','-fuse-ld=lld','-nostdlib','-static','-fno-stack-protector','-fno-builtin','-ffunction-sections','-fdata-sections','-Os','-Wl,--gc-sections','-Wl,-e,_start',str(source),str(src/'memory.c'),*map(str,extra),'-o',str(output)],check=True)
 cc(src/'io.c',out/'io')
 with zipfile.ZipFile(INPUTS / 'Magisk-v30.7.apk') as z:(out/'busybox').write_bytes(z.read('lib/arm64-v8a/libbusybox.so'))
 assert sha(out/'busybox')=='4d60ab3f5a59ebb2ca863f2f514e6924401b581e9b64f602665c008177626651'
 assembly=['.section .rodata,"a",@progbits']
 for n,f in [('busybox',out/'busybox'),('helper',out/'io'),('script',src/'install.sh'),('constants',const)]:
  assert all(c not in str(f) for c in ['"','\n','\\'])
  assembly.extend(['.balign 16',f'.global {n}_start, {n}_end',f'{n}_start:',f'.incbin "{f}"',f'{n}_end:'])
 assembly.append('.section .note.GNU-stack,"",@progbits');(out/'payload.S').write_text('\n'.join(assembly)+'\n')
 cc(src/'bootstrap.c',out/'update-binary',[out/'payload.S'])
 files.update({'installer/manifest.json':meta,'META-INF/com/google/android/update-binary':out/'update-binary','META-INF/com/android/otacert':INPUTS / 'stock/otacert'})
 metadata=out/'metadata';metadata.write_text('ota-type=BLOCK\npre-device=N3Ultra\n');files['META-INF/com/android/metadata']=metadata
 unsigned=out/'unsigned.zip'
 with zipfile.ZipFile(unsigned,'w') as z:
  for name,f in sorted(files.items()):
   info=zipfile.ZipInfo(name,(2024,11,8,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
   with z.open(info,'w') as dst,f.open('rb') as source:shutil.copyfileobj(source,dst,1024*1024)
 suffix='' if qualified else '-EXPERIMENTAL' if a.hardware_test else '-PREFLIGHT-ONLY'
 package=out/f'N3Ultra-{manifest["version"]}-{a.kind}{suffix}.zip';sign(unsigned,package);unsigned.unlink()
 report={'package':package.name,'sha256':sha(package),'bytes':package.stat().st_size,'manifest':manifest,'targets':targets,'writes_enabled':bool(qualified or a.hardware_test),'public_release_qualified':qualified,'sources':sources,'qualification_inputs':qualification_inputs}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(package)
if __name__=='__main__':main()
