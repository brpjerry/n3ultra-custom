#!/usr/bin/env python3
"""Build the persistent N3 Quick Settings carrier-area overlay."""
import argparse,hashlib,json,subprocess,zipfile,shutil
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--target-apk',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 sdk=INPUTS / 'sdk';key=INPUTS / 'keys'
 manifest=out/'AndroidManifest.xml';manifest.write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.n3ultra.systemui.config" android:versionCode="2" android:versionName="1.1"><uses-sdk android:minSdkVersion="30" android:targetSdkVersion="30"/><overlay android:targetPackage="com.android.systemui" android:isStatic="false" android:priority="100"/><application android:hasCode="false" android:label="N3 Quick Settings configuration"/></manifest>\n')
 shutil.copytree(ROOT/'tools/n3-systemui-overlay/res',out/'res')
 target_apk=a.target_apk
 assert sha(target_apk)=='6fb1830ec147e77699393d95de92d04ef99deac02e32e19576f19e93a1389d16'
 def run(cmd):
  r=subprocess.run(list(map(str,cmd)),text=True,capture_output=True)
  with (out/'build.log').open('a') as f:f.write(r.stdout+r.stderr)
  assert r.returncode==0,(cmd,r.stdout,r.stderr)
 run([sdk/'aapt2','compile','--dir',out/'res','-o',out/'resources.zip'])
 # SystemUI uses 0x7f. Its qualified references must remain distinct from this
 # overlay's resource IDs, including IDs for views retained by the controllers.
 run([sdk/'aapt2','link','--package-id','0x80','--no-resource-deduping','--no-resource-removal','-o',out/'resources.apk','--manifest',manifest,'-I',sdk/'android.jar','-I',target_apk,'--min-sdk-version','30','--target-sdk-version','30',out/'resources.zip'])
 with zipfile.ZipFile(out/'resources.apk') as z,zipfile.ZipFile(out/'normalized.apk','w') as target:
  for name in sorted(z.namelist()):
   info=zipfile.ZipInfo(name,(2024,11,8,0,0,0));info.compress_type=zipfile.ZIP_STORED if name=='resources.arsc' else zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;target.writestr(info,z.read(name))
 run([sdk/'zipalign','-f','4',out/'normalized.apk',out/'aligned.apk'])
 apk=out/'N3SystemUIConfig.apk';run(['java','-jar',sdk/'lib/apksigner.jar','sign','--key',key/'platform.pk8','--cert',key/'platform.x509.pem','--v1-signing-enabled','false','--v2-signing-enabled','true','--v3-signing-enabled','false','--v4-signing-enabled','false','--out',apk,out/'aligned.apk'])
 run(['java','-jar',sdk/'lib/apksigner.jar','verify','--verbose','--print-certs',apk])
 report={'apk_sha256':sha(apk),'recipe_sha256':sha(Path(__file__)),'target_sha256':sha(target_apk),'resources':{str(f.relative_to(out/'res')):sha(f) for f in sorted((out/'res').rglob('*.xml'))},'value':'hide Quick Settings carrier area and volume ringer toggle; preserve IDs and view types'}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':main()
