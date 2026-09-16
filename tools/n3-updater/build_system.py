#!/usr/bin/env python3
"""Compose the ROM from a pinned compatibility image and rebuilt components."""
import argparse, json, os, subprocess
from pathlib import Path
from release import ROOT, INPUTS, VERSION, DEVELOPMENT, sha
from stock_image_manifest import inventory

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('apk','output'): p.add_argument(name,type=Path)
    p.add_argument('--backend',type=Path,required=True)
    p.add_argument('--equalizer',type=Path,required=True)
    p.add_argument('--usb-bridge',type=Path,required=True)
    p.add_argument('--mtp-helper',type=Path,required=True)
    a=p.parse_args(); base=INPUTS/'base/system/system.img'
    assert sha(base)==DEVELOPMENT['system']
    out=a.output.resolve(); out.mkdir(parents=True,exist_ok=False)
    old=inventory(base,out/'baseline')
    prop=out/'build.prop'; text=(out/'baseline/tree/build.prop').read_text()
    assert 'ro.n3audio.silent_system=true' in text and 'ro.n3rom.version=' not in text
    # Generic build identity, independent of the developer's account or hostname.
    lines=[('ro.build.user=android' if x.startswith('ro.build.user=') else
            'ro.build.host=builder' if x.startswith('ro.build.host=') else x) for x in text.splitlines()]
    prop.write_text('\n'.join(lines)+'\nro.n3rom.version='+VERSION+'\n')
    files={
        '/priv-app/N3SystemUpdater/SystemUpdater.apk':a.apk.resolve(),
        '/priv-app/N3AudioSettings/N3AudioSettings.apk':a.backend.resolve(),
        '/app/Equalizer/Equalizer.apk':a.equalizer.resolve(),
        '/bin/n3-usbdac-bridge':a.usb_bridge.resolve(),
        '/framework/n3-mtp-storage.jar':a.mtp_helper.resolve(),
        '/etc/permissions/n3-updater.xml':ROOT/'tools/n3-updater/permissions.xml',
        '/build.prop':prop,
        '/etc/n3-platform/prepare.sh':ROOT/'tools/android11-platform-prepare.sh',
        '/etc/n3-device-defaults.sh':ROOT/'tools/android11-device-defaults.sh',
        '/etc/n3-silent-system.sh':ROOT/'tools/android11-silent-system.sh',
        '/etc/n3-usb-connection.sh':ROOT/'tools/n3-usb-connection.sh',
        '/etc/n3-usbdac.sh':ROOT/'tools/n3-usbdac.sh',
        '/etc/n3-user-apps/seed.sh':ROOT/'tools/android11-gramophone-seed.sh',
        '/etc/n3-user-apps/prepare-codecs.sh':ROOT/'tools/android11-gramophone-codecs.sh',
        '/etc/init/n3-device-defaults.rc':ROOT/'tools/android11-device-defaults.rc',
        '/etc/init/n3-silent-system.rc':ROOT/'tools/android11-silent-system.rc',
        '/etc/init/n3-usbdac.rc':ROOT/'tools/n3-usbdac.rc',
    }
    env=dict(os.environ,E2FSPROGS_FAKE_TIME='1731024000',E2FSCK_TIME='1731024000')
    def run(cmd,log):
        r=subprocess.run(list(map(str,cmd)),text=True,capture_output=True,env=env)
        (out/log).write_text(r.stdout+r.stderr)
        assert r.returncode==0,(cmd,r.stdout,r.stderr)
        return r
    image=out/'system.img'; run(['cp','--reflink=auto','--sparse=always',base,image],'copy.log')
    label=out/'system_file.label'; label.write_bytes(b'u:object_r:system_file:s0\0'); commands=[]
    def meta(path,mode):
        commands.extend([f'sif {path} mode {mode}',f'sif {path} uid 0',f'sif {path} gid 0',f'ea_set -f {label} {path} security.selinux'])
        for field in ('atime','mtime','ctime','crtime'): commands.append(f'sif {path} {field} 20241108000000')
    folder='/priv-app/N3SystemUpdater'; commands.append('mkdir '+folder); meta(folder,'040755')
    expected=[]
    for path,source in sorted(files.items()):
        assert source.is_file() and not any(c.isspace() or c in '\\"' for c in str(source))
        if path in old and old[path].get('sha256')==sha(source):continue
        expected.append(path)
        if path in old:commands.append('rm '+path)
        commands.append(f'write {source} {path}')
        meta(path,'0100755' if path.startswith('/bin/') else '0100644')
    commands+=['set_super_value wtime 20241108000000','set_super_value lastcheck 20241108000000']
    recipe=out/'edit.commands'; recipe.write_text('\n'.join(commands)+'\n')
    r=run(['debugfs','-w','-f',recipe,image],'edit.log'); assert len(r.stderr.strip().splitlines())==1,r.stderr
    run(['e2fsck','-f','-n',image],'fsck.log'); final=inventory(image,out/'inventory')
    added=set(final)-set(old)
    assert added=={folder,'/priv-app/N3SystemUpdater/SystemUpdater.apk','/etc/permissions/n3-updater.xml','/framework/n3-mtp-storage.jar'}
    changed=sorted(n for n in old if old[n]!=final[n])
    assert changed==sorted(set(expected)&set(old)),changed
    assert not set(old)-set(final)
    for path,source in files.items(): assert final[path]['sha256']==sha(source),path
    report={'system_sha256':sha(image),'base_sha256':DEVELOPMENT['system'],'version':VERSION,
            'added':sorted(added),'changed':changed,'all_other_files_and_metadata_preserved':True,
            'files_sha256':{n:sha(f) for n,f in files.items()}}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
