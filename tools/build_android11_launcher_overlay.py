#!/usr/bin/env python3
"""Hide the unavailable global Search widget while retaining Launcher3 app search."""
import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--target-apk',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 sdk=INPUTS / 'sdk';key=INPUTS / 'keys'
 assert sha(key/'testkey.pk8')=='495675d32e89a149d5abe191f4e9c0e218b9068714e9b53a7c91e164a0741a23'
 assert sha(INPUTS/'stock/otacert')=='a4384ba815b9499a5ce349b4e33c1755278873fe2eac150a068823f526e6dbde'
 manifest=out/'AndroidManifest.xml';manifest.write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.n3ultra.launcher.config" android:versionCode="1" android:versionName="1.0"><uses-sdk android:minSdkVersion="30" android:targetSdkVersion="30"/><overlay android:targetPackage="com.android.launcher3" android:isStatic="true" android:priority="100"/><application android:hasCode="false" android:label="N3 Launcher configuration"/></manifest>\n')
 layout=out/'res/layout';layout.mkdir(parents=True);(layout/'search_container_workspace.xml').write_text('<com.android.launcher3.qsb.QsbContainerView xmlns:android="http://schemas.android.com/apk/res/android" android:layout_width="match_parent" android:layout_height="0dp" android:visibility="gone"/>\n')
 def run(cmd):
  r=subprocess.run(list(map(str,cmd)),text=True,capture_output=True)
  with (out/'build.log').open('a') as f:f.write(r.stdout+r.stderr)
  assert r.returncode==0,(cmd,r.stdout,r.stderr)
 run([sdk/'aapt2','compile','--dir',out/'res','-o',out/'resources.zip'])
 run([sdk/'aapt2','link','-o',out/'resources.apk','--manifest',manifest,'-I',sdk/'android.jar','-I',a.target_apk,'--min-sdk-version','30','--target-sdk-version','30',out/'resources.zip'])
 with zipfile.ZipFile(out/'resources.apk') as z,zipfile.ZipFile(out/'normalized.apk','w') as target:
  for name in sorted(z.namelist()):
   info=zipfile.ZipInfo(name,(2024,11,8,0,0,0));info.compress_type=zipfile.ZIP_STORED if name=='resources.arsc' else zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;target.writestr(info,z.read(name))
 run([sdk/'zipalign','-f','4',out/'normalized.apk',out/'aligned.apk'])
 apk=out/'N3LauncherConfig.apk';run(['java','-jar',sdk/'lib/apksigner.jar','sign','--key',key/'testkey.pk8','--cert',INPUTS/'stock/otacert','--v1-signing-enabled','false','--v2-signing-enabled','true','--v3-signing-enabled','false','--v4-signing-enabled','false','--out',apk,out/'aligned.apk'])
 run(['java','-jar',sdk/'lib/apksigner.jar','verify','--verbose','--print-certs',apk])
 report={'apk_sha256':sha(apk),'recipe_sha256':sha(Path(__file__)),'resource':'com.android.launcher3:layout/search_container_workspace','value':'hidden; app drawer search unchanged'}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':main()
