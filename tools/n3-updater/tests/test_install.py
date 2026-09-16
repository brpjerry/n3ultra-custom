#!/usr/bin/env python3
"""Execute the production installer shell with filesystem/command test adapters.
No device nodes are used; the real I/O helper is HOST_TEST-restricted to /tmp.
"""
import hashlib,json,os,shlex,struct,subprocess,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
import sys
sys.path.insert(0,str(ROOT/"tools"))
from build_config import INPUTS
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class InstallTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='n3-updater-test-');self.r=Path(self.tmp.name)
  self.parts=self.r/'parts';self.parts.mkdir();self.cache=self.r/'cache';self.cache.mkdir();self.scratch=self.r/'scratch';self.scratch.mkdir()
  self.data=self.r/'data';self.data.mkdir()
  for n in ['system','boot','userdata','vendor','recovery','aboot']:(self.parts/n).write_bytes((n[0].encode())*4096)
  self.original={n:sha(p) for n,p in ((p.name,p) for p in self.parts.iterdir())}
  self.target=b'T'*4096;self.boot=b'B'*4096
  self.sparse=struct.pack('<IHHHHIIII',0xed26ff3a,1,0,28,12,512,8,1,0)+struct.pack('<HHII',0xcac2,0,8,16)+b'\0'*4
  self.manifest=b'{"fixture":true}\n';self.zip=self.r/'update.zip'
  self.io=self.r/'real-io';subprocess.run(['clang','-DHOST_TEST','-O2',str(ROOT/'tools/n3-updater/io.c'),'-o',str(self.io)],check=True)
  helper=self.io
  # Use the pinned shell's actual streaming ZIP reader, not host unzip (which
  # requires seeking and does not accept a ZIP on stdin).
  realbb=self.r/'real-busybox'
  with zipfile.ZipFile(INPUTS / 'Magisk-v30.7.apk') as z:realbb.write_bytes(z.read('lib/x86_64/libbusybox.so'))
  realbb.chmod(0o755)
  bb=self.r/'busybox';bb.write_text('''#!/usr/bin/python3
import os,sys,subprocess
from pathlib import Path
os.environ['PATH']='/usr/bin:/bin'
a=sys.argv[1:]
r=Path(__file__).parent;data=str(r/'data');cache=str(r/'cache');mounts=r/'mounts'
if a[0]=='id': print('0');sys.exit(0)
if a[0]=='df':
 if '-Pk' not in a:sys.exit('BusyBox wraps long device paths without POSIX format')
 print('Filesystem 1K-blocks Used Available Use% Mounted on')
 print('fixture 1048576 0 '+('0' if (r/'cache-full').exists() else '1048576')+' 0% '+cache);sys.exit(0)
if a[0]=='head' and (r/'cache-short-write').exists():
 sys.stdout.buffer.write(sys.stdin.buffer.read(1));sys.exit(1)
if a[0] in ['mount','umount']:
 target=a[-1]
 if target not in (data,cache):sys.exit('Recovery refuses this mount point')
 lines=[line for line in mounts.read_text().splitlines() if line.split()[1]!=target]
 if a[0]=='mount':lines.append('fixture '+target+' ext4 rw 0 0')
 mounts.write_text('\\n'.join(lines)+'\\n');sys.exit(0)
if a[0]=='unzip':os.execv(str(r/'real-busybox'),['busybox']+a)
sys.exit(subprocess.call(a))
''');bb.chmod(0o755)
  (self.r/'prop.default').write_text('ro.product.device=N3Ultra\n');(self.r/'battery').write_text('90\n');(self.r/'mounts').write_text('cache '+str(self.cache)+' ext4 rw 0 0\n')
  source=(ROOT/'tools/n3-updater/install.sh').read_text()
  source=source.replace('/tmp/busybox',str(bb)).replace('/tmp/n3-io',str(helper)).replace('/tmp/n3-constants',str(self.r/'constants')).replace('/tmp/n3-',str(self.scratch/'n3-'))
  source=source.replace('/dev/block/bootdevice/by-name',str(self.parts)).replace('/cache',str(self.cache)).replace('/prop.default',str(self.r/'prop.default')).replace('/sys/class/power_supply/cw2015/capacity',str(self.r/'battery')).replace('/proc/mounts',str(self.r/'mounts'))
  source=source.replace('/data',str(self.data))
  # Earlier replacements include the fixture root; keep the /tmp prefix intact.
  source=source.replace(str(self.scratch/'n3-')+'updater-test-', '/tmp/n3-updater-test-')
  self.script=self.r/'install.sh';self.script.write_text(source)
  self.constants={'MANIFEST_SHA':hashlib.sha256(self.manifest).hexdigest(),'KIND':'update','VERSION':'11.1.0','TITLE':'Test','INSTALL_ENABLED':1,'SYSTEM_SHA':hashlib.sha256(self.target).hexdigest(),'BOOT_SHA':hashlib.sha256(self.boot).hexdigest(),'SYSTEM_BYTES':4096,'BOOT_BYTES':4096,'DATA_BYTES':4096,'DATA_SHA':hashlib.sha256(self.sparse).hexdigest(),'VENDOR_SHA':self.original['vendor'],'RECOVERY_SHA':self.original['recovery'],'ABOOT_HASHES':self.original['aboot'],'BASE_PAIRS':self.original['system']+':'+self.original['boot']}
 def tearDown(self):self.tmp.cleanup()
 def run_install(self,corrupt=False,internal=False):
  if internal and self.constants['KIND']!='update':
   # The ZIP itself occupies userdata. Formatting must erase its source bytes,
   # and the subsequent sparse readback and boot write must use cached files.
   self.sparse=struct.pack('<IHHHHIIII',0xed26ff3a,1,0,28,12,512,32,1,0)+struct.pack('<HHII',0xcac2,0,32,16)+b'\0'*4
  self.constants.setdefault('DATA_FILE_BYTES',len(self.sparse))
  self.constants['DATA_SHA']=hashlib.sha256(self.sparse).hexdigest()
  (self.r/'constants').write_text(''.join(k+'='+shlex.quote(str(v))+'\n' for k,v in self.constants.items()))
  with zipfile.ZipFile(self.zip,'w') as z:
   z.writestr('installer/manifest.json',self.manifest);z.writestr('system.img',b'bad' if corrupt else self.target);z.writestr('boot.img',self.boot);z.writestr('userdata.sparse',self.sparse)
  if internal:
   payload=self.zip.read_bytes();blocks=(len(payload)+4095)//4096;disk_blocks=blocks
   if self.constants['KIND']!='update':
    self.assertLessEqual(blocks,4);disk_blocks=4
   disk=self.parts/'userdata';disk.write_bytes(payload.ljust(disk_blocks*4096,b'\0'))
   self.constants['DATA_BYTES']=disk.stat().st_size;self.original['userdata']=sha(disk)
   (self.r/'constants').write_text(''.join(k+'='+shlex.quote(str(v))+'\n' for k,v in self.constants.items()))
   folder=self.cache/'recovery';folder.mkdir(exist_ok=True)
   (folder/'block.map').write_text(f'{disk}\n{len(payload)} 4096\n1\n0 {blocks}\n')
  with (self.r/'ui.log').open('w') as ui:
   return subprocess.run(['/bin/bash',str(self.script),str(ui.fileno()),'@'+str(self.cache/'recovery/block.map') if internal else str(self.zip)],pass_fds=(ui.fileno(),),capture_output=True)
 def assert_ok(self,r):self.assertEqual(r.returncode,0,r.stderr.decode()+(self.r/'ui.log').read_text())
 def unchanged(self):self.assertEqual({p.name:sha(p) for p in self.parts.iterdir()},self.original)
 def test_update_preserves_data(self):
  self.assert_ok(self.run_install());self.assertEqual((self.parts/'system').read_bytes(),self.target);self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
  self.assert_ok(self.run_install());self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
 def test_internal_update_preserves_data(self):
  self.assert_ok(self.run_install(internal=True));self.assertEqual((self.parts/'system').read_bytes(),self.target);self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
  self.assertNotIn(str(self.data),(self.r/'mounts').read_text())
  self.assertFalse((self.data/'.n3-install').exists(),'Updates must never mount or rewrite data metadata')
 def test_internal_failure_releases_data_mount(self):
  self.assertNotEqual(self.run_install(corrupt=True,internal=True).returncode,0);self.unchanged()
  self.assertNotIn(str(self.data),(self.r/'mounts').read_text())
 def test_internal_first_install_survives_source_erasure(self):
  self.constants['KIND']='first-install';self.assert_ok(self.run_install(internal=True))
  self.assertEqual((self.parts/'system').read_bytes(),self.target)
  self.assertEqual((self.parts/'boot').read_bytes(),self.boot)
  self.assertEqual((self.parts/'userdata').read_bytes(),b'\0'*16384)
  self.assertEqual((self.data/'.n3-install/layout').read_text(),'N3ANDROID11:1\n')
  self.assertFalse(list((self.cache/'n3-update').glob('payload-*')))
  # Retrying the original external ZIP must not format now-populated data.
  (self.parts/'userdata').write_bytes(b'P'*16384)
  self.assert_ok(self.run_install());self.assertEqual((self.parts/'userdata').read_bytes(),b'P'*16384)
 def test_internal_restore_survives_source_erasure(self):
  self.constants['KIND']='restore';self.assert_ok(self.run_install(internal=True))
  self.assertEqual((self.parts/'boot').read_bytes(),self.boot)
  self.assertEqual((self.parts/'userdata').read_bytes(),b'\0'*16384)
  self.assertFalse((self.data/'.n3-install').exists())
 def test_internal_first_install_cache_full_no_firmware_writes(self):
  self.constants['KIND']='first-install';(self.r/'cache-full').touch()
  self.assertNotEqual(self.run_install(internal=True).returncode,0);self.unchanged()
  self.assertFalse((self.cache/'n3-update/journal').exists())
 def test_internal_first_install_cache_copy_failure_no_firmware_writes(self):
  self.constants['KIND']='first-install';(self.r/'cache-short-write').touch()
  self.assertNotEqual(self.run_install(internal=True).returncode,0);self.unchanged()
  self.assertFalse((self.cache/'n3-update/journal').exists())
 def test_internal_first_install_wrong_cached_length_no_firmware_writes(self):
  self.constants.update(KIND='first-install',DATA_FILE_BYTES=1)
  self.assertNotEqual(self.run_install(internal=True).returncode,0);self.unchanged()
  self.assertFalse((self.cache/'n3-update/journal').exists())
 def test_internal_first_install_preflight_leaves_no_payload_cache(self):
  self.constants.update(KIND='first-install',INSTALL_ENABLED=0)
  self.assert_ok(self.run_install(internal=True));self.unchanged()
  self.assertFalse((self.cache/'n3-update').exists())
 def test_bad_payload_no_writes(self):self.assertNotEqual(self.run_install(True).returncode,0);self.unchanged()
 def test_low_battery_no_writes(self):(self.r/'battery').write_text('49');self.assertNotEqual(self.run_install().returncode,0);self.unchanged()
 def test_unknown_baseline_no_writes(self):self.constants['BASE_PAIRS']='0:0';self.assertNotEqual(self.run_install().returncode,0);self.unchanged()
 def test_preflight_no_writes(self):self.constants['INSTALL_ENABLED']=0;self.assert_ok(self.run_install());self.unchanged()
 def test_first_install_then_retry_never_wipes_again(self):
  self.constants['KIND']='first-install';self.assert_ok(self.run_install());self.assertEqual((self.parts/'userdata').read_bytes(),b'\0'*4096)
  (self.parts/'userdata').write_bytes(b'P'*4096);self.assert_ok(self.run_install());self.assertEqual((self.parts/'userdata').read_bytes(),b'P'*4096)
 def test_resume_partial_system(self):
  j=self.cache/'n3-update';j.mkdir();(j/'journal').write_text(self.constants['MANIFEST_SHA']+'\nstarted\nupdate\n11.1.0\n')
  (self.parts/'system').write_bytes(b'broken'.ljust(4096,b'\0'));self.assert_ok(self.run_install())
 def test_resume_after_data_never_reformats(self):
  self.constants['KIND']='first-install'
  j=self.cache/'n3-update';j.mkdir();(j/'journal').write_text(self.constants['MANIFEST_SHA']+'\n'+'data\nfirst-install\n11.1.0\n')
  (self.parts/'system').write_bytes(self.target);(self.parts/'boot').write_bytes(b'broken'.ljust(4096,b'\0'));(self.parts/'userdata').write_bytes(b'P'*4096)
  self.assert_ok(self.run_install());self.assertEqual((self.parts/'userdata').read_bytes(),b'P'*4096)
 def test_wrong_vendor_no_writes(self):self.constants['VENDOR_SHA']='0'*64;self.assertNotEqual(self.run_install().returncode,0);self.unchanged()
 def test_completed_changed_boot_refuses(self):
  self.assert_ok(self.run_install());(self.parts/'boot').write_bytes(b'X'*4096);self.assertNotEqual(self.run_install().returncode,0)
 def test_restore_installs_without_input(self):
  self.constants['KIND']='restore';self.assert_ok(self.run_install())
  self.assertEqual((self.parts/'system').read_bytes(),self.target)
  self.assertEqual((self.parts/'boot').read_bytes(),self.boot)
  self.assertEqual((self.parts/'userdata').read_bytes(),b'\0'*4096)
 def test_foreign_incomplete_journal(self):
  j=self.cache/'n3-update';j.mkdir();(j/'journal').write_text('foreign\nstarted\n');self.assertNotEqual(self.run_install().returncode,0);self.unchanged()
if __name__=='__main__':unittest.main()
