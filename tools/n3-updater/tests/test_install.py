#!/usr/bin/env python3
"""Execute the production installer shell with filesystem/command test adapters.
No device nodes are used; the real I/O helper is HOST_TEST-restricted to /tmp.
"""
import hashlib,json,os,shlex,shutil,struct,subprocess,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
import sys
sys.path.insert(0,str(ROOT/"tools"))
from build_config import INPUTS
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# While the fixture has a cuts folder, every command that changes a partition or
# the cache leaves a copy of both from before, halfway through (partition writes)
# and after it: what a power cut at that moment leaves behind.
RECORDER='''
def recorded(name,target,command):
 import shutil
 cuts=r/'cuts'
 def snapshot(moment,half=None):
  at=cuts/('%03d-%s-%s'%(len(list(cuts.iterdir())),moment,name));shutil.copytree(r/'parts',at/'parts');shutil.copytree(r/'cache',at/'cache')
  if half is not None:(at/'parts'/target).write_bytes(half)
 before=(r/'parts'/target).read_bytes() if target else None
 snapshot('before');result=subprocess.call(command)
 if target:
  written=(r/'parts'/target).read_bytes();middle=len(before)//2;snapshot('halfway',written[:middle]+before[middle:])
 snapshot('after');sys.exit(result)
'''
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
  realbb=self.r/'busybox-real'
  with zipfile.ZipFile(INPUTS / 'Magisk-v30.7.apk') as z:realbb.write_bytes(z.read('lib/x86_64/libbusybox.so'))
  realbb.chmod(0o755)
  # Only commands the adapter changes start Python; a run needs dozens of others,
  # and the tests that cut the power need hundreds of runs.
  bb=self.r/'busybox';bb.write_text('''#!/bin/sh
PATH=/usr/bin:/bin
case "$1" in
 id) echo 0; exit;;
 unzip) exec "${0%/*}/busybox-real" "$@";;
 df|head|mount|umount) exec "$0-adapter" "$@";;
 mkdir|mv|rm|rmdir) [ ! -e "${0%/*}/cuts" ] || exec "$0-adapter" "$@";;
esac
exec "$@"
''');bb.chmod(0o755)
  adapter=self.r/'busybox-adapter';adapter.write_text('''#!/usr/bin/python3 -IS
import os,sys,subprocess
from pathlib import Path
os.environ['PATH']='/usr/bin:/bin'
a=sys.argv[1:]
r=Path(__file__).parent;data=str(r/'data');cache=str(r/'cache');mounts=r/'mounts'
if a[0]=='df':
 if '-Pk' not in a:sys.exit('BusyBox wraps long device paths without POSIX format')
 full=(r/'cache-full').exists() or (r/'cache-fits-one-package').exists() and any((r/'cache/n3-update').glob('payload-*/*'))
 print('Filesystem 1K-blocks Used Available Use% Mounted on')
 print('fixture 1048576 0 '+('0' if full else '1048576')+' 0% '+cache);sys.exit(0)
if a[0]=='head' and (r/'cache-short-write').exists():
 sys.stdout.buffer.write(sys.stdin.buffer.read(1));sys.exit(1)
if a[0] in ['mount','umount']:
 target=a[-1]
 if target not in (data,cache):sys.exit('Recovery refuses this mount point')
 lines=[line for line in mounts.read_text().splitlines() if line.split()[1]!=target]
 if a[0]=='mount':lines.append('fixture '+target+' ext4 rw 0 0')
 mounts.write_text('\\n'.join(lines)+'\\n');sys.exit(0)
'''+RECORDER+'''
if a[0] in ['mkdir','mv','rm','rmdir']:recorded(a[0],None,a)
sys.exit(subprocess.call(a))
''');adapter.chmod(0o755)
  # Only a recorded run uses this in place of the real helper.
  self.recording_io=self.r/'recording-io';self.recording_io.write_text('''#!/usr/bin/python3 -IS
import sys,subprocess
from pathlib import Path
a=sys.argv[1:];r=Path(__file__).parent;command=[str(r/'real-io')]+a
'''+RECORDER+'''
if a[0] in ['write','write-sparse']:recorded(a[0],Path(a[1]).name,command)
if a[0]=='sync':recorded(a[0],None,command)
sys.exit(subprocess.call(command))
''');self.recording_io.chmod(0o755)
  (self.r/'prop.default').write_text('ro.product.device=N3Ultra\n');(self.r/'battery').write_text('90\n');(self.r/'mounts').write_text('cache '+str(self.cache)+' ext4 rw 0 0\n')
  source=(ROOT/'tools/n3-updater/install.sh').read_text()
  source=source.replace('/tmp/busybox',str(bb)).replace('/tmp/n3-io',str(helper)).replace('/tmp/n3-constants',str(self.r/'constants')).replace('/tmp/n3-',str(self.scratch/'n3-'))
  source=source.replace('/dev/block/bootdevice/by-name',str(self.parts)).replace('/cache',str(self.cache)).replace('/prop.default',str(self.r/'prop.default')).replace('/sys/class/power_supply/cw2015/capacity',str(self.r/'battery')).replace('/proc/mounts',str(self.r/'mounts'))
  source=source.replace('/data',str(self.data))
  # Earlier replacements include the fixture root; keep the /tmp prefix intact.
  source=source.replace(str(self.scratch/'n3-')+'updater-test-', '/tmp/n3-updater-test-')
  self.script=self.r/'install.sh';self.script.write_text(source)
  self.constants={'MANIFEST_SHA':hashlib.sha256(self.manifest).hexdigest(),'KIND':'update','VERSION':'11.1.0','TITLE':'Test','INSTALL_ENABLED':1,'SYSTEM_SHA':hashlib.sha256(self.target).hexdigest(),'BOOT_SHA':hashlib.sha256(self.boot).hexdigest(),'SYSTEM_BYTES':4096,'BOOT_BYTES':4096,'DATA_BYTES':4096,'DATA_SHA':hashlib.sha256(self.sparse).hexdigest(),'VENDOR_SHA':self.original['vendor'],'RECOVERY_SHA':self.original['recovery'],'ABOOT_HASHES':self.original['aboot'],'BASE_PAIRS':self.original['system']+':'+self.original['boot']}
  self.pristine=(self.state(),self.sparse,dict(self.constants))
 def tearDown(self):self.tmp.cleanup()
 def run_install(self,corrupt=None,internal=False):
  if internal and self.constants['KIND']!='update':
   # The ZIP itself occupies userdata. Formatting must erase its source bytes,
   # and the subsequent sparse readback and boot write must use cached files.
   self.sparse=struct.pack('<IHHHHIIII',0xed26ff3a,1,0,28,12,512,32,1,0)+struct.pack('<HHII',0xcac2,0,32,16)+b'\0'*4
  self.constants.setdefault('DATA_FILE_BYTES',len(self.sparse))
  self.constants['DATA_SHA']=hashlib.sha256(self.sparse).hexdigest()
  (self.r/'constants').write_text(''.join(k+'='+shlex.quote(str(v))+'\n' for k,v in self.constants.items()))
  with zipfile.ZipFile(self.zip,'w') as z:
   for name,content in {'installer/manifest.json':self.manifest,'system.img':self.target,'boot.img':self.boot,'userdata.sparse':self.sparse}.items():z.writestr(name,b'bad' if name==corrupt else content)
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
 def assert_refused(self,r,reason,before):
  """It stopped for this reason, and the player is as it was."""
  self.assertNotEqual(r.returncode,0);self.assertIn('ui_print ERROR: '+reason+'\n',(self.r/'ui.log').read_text());self.assertEqual(self.state(),before)
 def unchanged(self):self.assertEqual({p.name:sha(p) for p in self.parts.iterdir()},self.original)
 def install_package(self,kind,name,system,boot,supports):
  """Make run_install use the ZIP of another package."""
  self.manifest=json.dumps({'fixture':name}).encode();self.target=system*4096;self.boot=boot*4096
  self.constants.update(KIND=kind,MANIFEST_SHA=hashlib.sha256(self.manifest).hexdigest(),SYSTEM_SHA=hashlib.sha256(self.target).hexdigest(),BOOT_SHA=hashlib.sha256(self.boot).hexdigest(),
   BASE_PAIRS=' '.join(hashlib.sha256(s*4096).hexdigest()+':'+hashlib.sha256(b*4096).hexdigest() for s,b in supports))
 def stock_restore(self,name='restore'):self.install_package('restore',name,b'K',b'k',[(b'T',b'B')])
 def state(self,root=None):
  """Everything that survives a power cut, by file name."""
  root=root or self.r
  return {str(p.relative_to(root)):p.read_bytes() for folder in ['parts','cache'] for p in sorted((root/folder).rglob('*')) if p.is_file()}
 def power_cut(self,state):
  """Put the player in a saved state; recovery starts with fresh mounts and an empty /tmp. An empty cache is not mounted yet."""
  for folder in [self.parts,self.cache,self.scratch,self.data]:shutil.rmtree(folder);folder.mkdir()
  for name,content in state.items():(self.r/name).parent.mkdir(parents=True,exist_ok=True);(self.r/name).write_bytes(content)
  (self.r/'mounts').write_text('cache '+str(self.cache)+' ext4 rw 0 0\n' if any(name.startswith('cache/') for name in state) else '')
 def interruptions(self,**run):
  """Run a complete install and return each different state a power cut could leave."""
  cuts=self.r/'cuts';cuts.mkdir();script=self.script.read_text()
  self.script.write_text(script.replace(str(self.io),str(self.recording_io)))
  try:self.assert_ok(self.run_install(**run));found={at.name:self.state(at) for at in sorted(cuts.iterdir())}
  finally:self.script.write_text(script);shutil.rmtree(cuts)
  return self.unique(found.items())
 @staticmethod
 def unique(states):
  result=[]
  for name,state in states:
   if all(state!=other for _,other in result):result.append((name,state))
  return result
 def wiped(self,states):
  """The states that are left when the cache is wiped as well."""
  return self.unique((name+', cache wiped',{file:content for file,content in state.items() if not file.startswith('cache/')}) for name,state in states)
 @staticmethod
 def journal(state):return state.get('cache/n3-update/journal',b'').decode().split('\n')
 def unfinished(self,states):
  result=[(name,state) for name,state in states if self.journal(state)[1:2] not in ([],['complete'])]
  self.assertEqual({self.journal(state)[1] for _,state in result},{'started','system','data'})
  return result
 def assert_stock(self):
  self.assertEqual((self.parts/'system').read_bytes(),b'K'*4096);self.assertEqual((self.parts/'boot').read_bytes(),b'k'*4096)
  self.assertEqual(set((self.parts/'userdata').read_bytes()),{0})
  self.assertEqual(self.journal(self.state()),[self.constants['MANIFEST_SHA'],'complete','restore',self.constants['VERSION'],''])
  self.assertIn(' '+str(self.cache)+' ',(self.r/'mounts').read_text(),'The record is lost unless the cache is mounted')
 def assert_no_cached_payloads(self):self.assertFalse(list((self.cache/'n3-update').glob('payload-*')))
 # The unfinished installs a restore must get out of: package, installed firmware, source.
 UNFINISHED={
  'update':(('update','update',b'T',b'B',[(b's',b'b')]),(b's',b'b'),{}),
  'first install':(('first-install','first-install',b'T',b'B',[(b'K',b'k')]),(b'K',b'k'),{}),
  'internal first install':(('first-install','first-install',b'T',b'B',[(b'K',b'k')]),(b'K',b'k'),{'internal':True}),
  'restore of another release':(('restore','other-restore',b'K',b'k',[(b's',b'b')]),(b's',b'b'),{}),
 }
 def cut_install(self,name):
  """Every state a power cut can leave during this install, from before its first write until after its last."""
  package,(system,boot),run=self.UNFINISHED[name];state,self.sparse,constants=self.pristine
  self.power_cut(state);self.constants=dict(constants)
  (self.parts/'system').write_bytes(system*4096);(self.parts/'boot').write_bytes(boot*4096)
  self.install_package(*package);return self.interruptions(**run)
 def interrupted_install(self,name):return self.unfinished(self.cut_install(name))
 def halfway(self,name,partitions):
  """The states halfway through each of the partition writes."""
  result=[(step,state) for step,state in self.interrupted_install(name) if 'halfway' in step]
  self.assertEqual(len(result),partitions);return result
 def test_update_preserves_data(self):
  self.assert_ok(self.run_install());self.assertEqual((self.parts/'system').read_bytes(),self.target);self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
  self.assert_ok(self.run_install());self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
 def test_internal_update_preserves_data(self):
  self.assert_ok(self.run_install(internal=True));self.assertEqual((self.parts/'system').read_bytes(),self.target);self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
  self.assertNotIn(str(self.data),(self.r/'mounts').read_text())
  self.assertFalse((self.data/'.n3-install').exists(),'Updates must never mount or rewrite data metadata')
 def test_internal_failure_releases_data_mount(self):
  self.assertNotEqual(self.run_install(corrupt='system.img',internal=True).returncode,0);self.unchanged()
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
 def test_bad_payload_no_writes(self):self.assertNotEqual(self.run_install(corrupt='system.img').returncode,0);self.unchanged()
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
 # Bugs caught: 0, False positives: 0
 def test_restore_replaces_an_install_cut_at_any_step_also_after_a_cache_wipe(self):
  for name in self.UNFINISHED:
   cuts=self.cut_install(name)
   for step,state in self.unique(cuts+self.wiped(cuts)):
    with self.subTest(install=name,step=step):
     self.power_cut(state);self.stock_restore();self.assert_ok(self.run_install());self.assert_stock();self.assert_no_cached_payloads()
 # Bugs caught: 0, False positives: 0
 def test_other_versions_are_refused_after_an_install_interrupted_at_any_step(self):
  for name in self.UNFINISHED:
   for step,state in self.interrupted_install(name):
    self.power_cut(state)
    for kind in ['update','first-install']:
     with self.subTest(install=name,step=step,kind=kind):
      # Supporting the firmware on the player must not be enough.
      self.install_package(kind,'another version',b'U',b'u',[(b's',b'b'),(b'K',b'k'),(b'T',b'B')])
      self.assertNotEqual(self.run_install().returncode,0);self.assertEqual(self.state(),state)
 # Bugs caught: 0, False positives: 0
 def test_only_the_restore_accepts_half_written_firmware_after_a_cache_wipe(self):
  whole=[(b's',b'b'),(b'K',b'k'),(b'T',b'B')]
  for name,(package,_,_) in self.UNFINISHED.items():
   broken=[(step,state) for step,state in self.wiped(self.cut_install(name)) if all((state['parts/system'],state['parts/boot'])!=(s*4096,b*4096) for s,b in whole)]
   self.assertGreaterEqual(len(broken),3,'Halfway through system, between system and boot, halfway through boot')
   others=[(kind,'another version',b'U',b'u',whole) for kind in ['update','first-install']]
   if package[0]!='restore':others.append(package) # Not even the ZIP that was being installed.
   for step,state in broken:
    for other in others:
     with self.subTest(install=name,step=step,package=other[:2]):
      self.power_cut(state);self.install_package(*other)
      self.assert_refused(self.run_install(),'This package does not support the installed firmware',state)
 # Bugs caught: 0, False positives: 0
 def test_update_cut_before_or_after_its_writes_still_works_after_a_cache_wipe(self):
  # As the package builder does, the update also supports the firmware it installs.
  update=('update','update',b'T',b'B',[(b's',b'b'),(b'T',b'B')]);cuts=self.wiped(self.cut_install('update'))
  for step,state in [cuts[0],cuts[-1]]:
   with self.subTest(step=step):
    self.power_cut(state);self.install_package(*update);self.assert_ok(self.run_install())
    self.assertEqual((self.parts/'system').read_bytes(),self.target);self.assertEqual((self.parts/'boot').read_bytes(),self.boot)
    self.assertEqual(sha(self.parts/'userdata'),self.original['userdata'])
 # Bugs caught: 0, False positives: 0
 def test_a_completed_restore_run_again_erases_data_only_without_its_record(self):
  self.stock_restore();self.assert_ok(self.run_install());(self.parts/'userdata').write_bytes(b'P'*4096);used=self.state()
  self.assert_ok(self.run_install());self.assertEqual(self.state(),used)
  for step,state in self.wiped([('used',used)]):self.power_cut(state);self.assert_ok(self.run_install());self.assert_stock()
 # Bugs caught: 0, False positives: 0
 def test_restore_interrupted_at_any_step_while_replacing_an_install_can_be_retried(self):
  # Halfway through the boot write, all three partitions need the restore.
  broken=self.halfway('first install',3)[-1:]
  for run in [{},{'internal':True}]:
   cuts=[]
   for _,start in broken+self.wiped(broken):self.power_cut(start);self.stock_restore();cuts+=self.interruptions(**run)
   for step,state in self.unique(cuts+self.wiped(cuts)):
    with self.subTest(restore=step,**run):
     # The retry reads the microSD copy: resetting userdata erased an internal one.
     self.power_cut(state);self.assert_ok(self.run_install());self.assert_stock()
     # After a cut between the completed journal and the cleanup, the next internal
     # install removes the payloads: a retry has nothing left to do.
     if self.journal(state)[1:2]!=['complete']:self.assert_no_cached_payloads()
 # Bugs caught: 0, False positives: 0
 def test_restore_over_half_written_firmware_keeps_every_other_check(self):
  halves=self.halfway('update',2);self.stock_restore();good=dict(self.constants);sparse=self.sparse
  constants=[
   ('Manifest mismatch',{'MANIFEST_SHA':'0'*64}),
   ('Unsupported vendor firmware; stock 1.40 required',{'VENDOR_SHA':'0'*64}),
   ('Unsupported recovery',{'RECOVERY_SHA':'0'*64}),
   ('Unsupported bootloader',{'ABOOT_HASHES':'0'*64}),
   *(('Wrong '+name+' partition geometry',{size:8192}) for name,size in [('system','SYSTEM_BYTES'),('boot','BOOT_BYTES'),('userdata','DATA_BYTES')])]
  player=[
   ('Unsupported player','prop.default','ro.product.device=N3Pro\n'),
   ('Charge to at least 50 percent','battery','49\n'),
   ('Cannot read battery level','battery','\n')]
  for step,state in halves+self.wiped(halves):
   self.power_cut(state)
   for reason,change in constants:
    with self.subTest(step=step,check=reason):self.constants=dict(good,**change);self.assert_refused(self.run_install(),reason,state)
   self.constants=dict(good)
   for reason,name,content in player:
    with self.subTest(step=step,check=reason):
     file=self.r/name;before=file.read_text();file.write_text(content)
     try:self.assert_refused(self.run_install(),reason,state)
     finally:file.write_text(before)
   for name in ['system.img','boot.img','userdata.sparse']:
    with self.subTest(step=step,check=name):self.assert_refused(self.run_install(corrupt=name),'Corrupt '+name,state)
   with self.subTest(step=step,check='data layout'):
    self.sparse=b'not sparse'
    try:self.assert_refused(self.run_install(),'Invalid data layout',state)
    finally:self.sparse=sparse
   with self.subTest(step=step,check='preflight only'):self.constants['INSTALL_ENABLED']=0;self.assert_ok(self.run_install());self.assertEqual(self.state(),state)
 # Bugs caught: 0, False positives: 0
 def test_payloads_cached_by_an_interrupted_install_do_not_block_an_internal_restore(self):
  step,state=self.interrupted_install('internal first install')[0]
  self.assertTrue(any('/payload-' in name for name in state));self.power_cut(state)
  (self.r/'cache-fits-one-package').touch();self.stock_restore();self.assert_ok(self.run_install(internal=True));self.assert_stock();self.assert_no_cached_payloads()
 # Bugs caught: 0, False positives: 0
 def test_only_the_restore_installs_over_unknown_firmware(self):
  known=[(b'K',b'k'),(b'T',b'B')];journal='cache/n3-update/journal'
  for record in [{},{journal:b'a'*64+b'\ncomplete\nupdate\n11.1.0\n'}]:
   state=dict(self.state(),**record)
   for kind in ['update','first-install']:
    with self.subTest(record=record,kind=kind):
     self.power_cut(state);self.install_package(kind,'another version',b'U',b'u',known)
     self.assert_refused(self.run_install(),'This package does not support the installed firmware',state)
   with self.subTest(record=record,kind='restore'):self.power_cut(state);self.stock_restore();self.assert_ok(self.run_install());self.assert_stock()
   self.power_cut(self.pristine[0])
 # Bugs caught: 0, False positives: 0
 def test_restore_refuses_an_invalid_record(self):
  self.stock_restore();journal=self.cache/'n3-update/journal';journal.parent.mkdir()
  for content in ['a'*64+'\nunknown\nupdate\n11.1.0\n','a'*64+'\n','']:
   with self.subTest(journal=content):journal.write_text(content);self.assert_refused(self.run_install(),'Invalid installation journal',self.state());self.unchanged()
if __name__=='__main__':unittest.main()
