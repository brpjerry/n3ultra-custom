#!/usr/bin/env python3
"""Build ROM components and signed installation ZIPs without accessing a device."""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT/'tools/n3-updater'),str(ROOT/'tools')]
from release import VERSION
from source_files import source_files

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def source_hashes(root):
    return {f.relative_to(root).as_posix():digest(f) for f in source_files(root)}

def unpublished_inputs(root):
    """Files the component builders could pick up although the source export leaves them out."""
    published=set(source_files(root))
    return [f.relative_to(root).as_posix() for folder in ['device','tools'] for f in sorted((root/folder).rglob('*'))
            if (f.is_symlink() or f.is_file()) and '__pycache__' not in f.relative_to(root).parts and f not in published]

def verify_inputs(inputs):
    lock=json.loads((ROOT/'inputs.lock.json').read_text())
    for name,record in lock['files'].items():
        p=inputs/name
        if not p.is_file() or p.stat().st_size!=record['bytes'] or digest(p)!=record['sha256']:
            raise SystemExit('Missing or different input: '+name)
    return lock

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--mode',choices=['preflight','candidate'],default='preflight',help='candidate enables recovery writes; preflight only verifies')
    p.add_argument('--verify-inputs-only',action='store_true')
    a=p.parse_args(); inputs=a.inputs.resolve();out=a.output.resolve()
    # debugfs command files do not support arbitrary host path quoting.
    for path in (ROOT,inputs,out):
        if any(c.isspace() or c in '\\"' for c in str(path)):p.error('Use paths without spaces, quotes or backslashes')
    if out==ROOT or ROOT in out.parents:p.error('Keep generated output outside the source repository')
    lock=verify_inputs(inputs)
    if a.verify_inputs_only:print('All pinned inputs verified.');return
    for tool in ['python3','java','javac','clang','ld.lld','cmake','ninja','debugfs','e2fsck','mke2fs','openssl','cp']:
        if shutil.which(tool) is None:p.error('Missing dependency: '+tool)
    extra=unpublished_inputs(ROOT)
    if extra:p.error('Not tracked by Git, so the published source would lack them. Add or move away: '+', '.join(extra))
    sources=source_hashes(ROOT)
    out.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,N3_INPUTS=str(inputs),PYTHONDONTWRITEBYTECODE='1',LC_ALL='C',TZ='UTC',SOURCE_DATE_EPOCH='1731024000')
    def run(name,args):
        print(name,flush=True)
        with (out/(name+'.log')).open('w') as log:
            result=subprocess.run(list(map(str,args)),cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:raise SystemExit('Failed: '+name+'; see build log')
    py=sys.executable
    run('updater-tests',[py,'-m','unittest','discover','-s','tools/n3-updater/tests','-v'])
    run('usb-tests',[py,'tools/tests/test_usbdac_bridge.py','-v'])
    run('dsp-configure',['cmake','-S','tools/n3-dsp','-B',out/'dsp','-G','Ninja'])
    run('dsp-build',['cmake','--build',out/'dsp','--parallel','4'])
    run('dsp-tests',['ctest','--test-dir',out/'dsp','--output-on-failure'])
    for name,script in [('backend','build_n3_audio_settings.py'),('equalizer','build_n3_equalizer.py'),('updater','build_n3_updater.py'),('usb','build_n3_usbdac.py'),('data','build_n3_persistent_data.py')]:
        run(name,[py,ROOT/'tools'/script,out/name])
    run('boot',[py,'tools/n3-updater/build_boot.py',out/'boot'])
    run('system',[py,'tools/n3-updater/build_system.py',out/'updater/SystemUpdater.apk',out/'system','--backend',out/'backend/N3AudioSettings.apk','--equalizer',out/'equalizer/Equalizer.apk','--usb-bridge',out/'usb/n3-usbdac-bridge','--mtp-helper',out/'usb/n3-mtp-storage.jar'])
    target={'system':digest(out/'system/system.img'),'boot':digest(out/'boot/boot-partition.img')}
    (out/'target.json').write_text(json.dumps(target,indent=2)+'\n')
    # Stock OTA boot is shorter than its partition; pad only with zero bytes.
    boot=(inputs/'stock/boot.img').read_bytes()
    (out/'stock-boot.img').write_bytes(boot.ljust(67108864,b'\0'))
    dist=out/'dist';dist.mkdir()
    packages={}
    for kind in ['first-install','update','restore']:
        stock=kind=='restore'
        cmd=[py,'tools/n3-updater/build_package.py',kind,inputs/'stock/system.img' if stock else out/'system/system.img',out/'stock-boot.img' if stock else out/'boot/boot-partition.img',out/kind,'--data',out/'data/userdata.sparse']
        if a.mode=='candidate':cmd.append('--hardware-test')
        if kind!='first-install':cmd.extend(['--baseline',out/'target.json'])
        run(kind,cmd)
        report=json.loads((out/kind/'report.json').read_text());name=report['package']
        shutil.copyfile(out/kind/name,dist/name)
        packages[kind]={'file':name,'sha256':report['sha256'],'bytes':report['bytes'],'writes_enabled':report['writes_enabled'],'hardware_qualified':report['public_release_qualified']}
    record={'version':VERSION,'mode':a.mode,'targets':target,'packages':packages,'input_lock_sha256':digest(ROOT/'inputs.lock.json'),'source_files':sources}
    (dist/'build-manifest.json').write_text(json.dumps(record,indent=2)+'\n')
    (dist/'SHA256SUMS').write_text(''.join(v['sha256']+'  '+v['file']+'\n' for v in packages.values()))
    for name in ['INSTALL.md','LICENSE','THIRD_PARTY.md']:shutil.copyfile(ROOT/name,dist/name)
    toolchain={}
    for name,args in [('python',[py,'--version']),('java',['java','-version']),('clang',['clang','--version']),('lld',['ld.lld','--version']),('e2fsprogs',['mke2fs','-V']),('openssl',['openssl','version']),('cmake',['cmake','--version'])]:
        result=subprocess.run(args,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=True)
        toolchain[name]=result.stdout.splitlines()[0]
    (dist/'toolchain.json').write_text(json.dumps(toolchain,indent=2)+'\n')
    print('Build complete:',dist)
if __name__=='__main__':main()
