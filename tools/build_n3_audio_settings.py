#!/usr/bin/env python3
"""Build the pinned API-30, AOSP-platform-signed N3Ultra audio companion offline."""
import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 src=ROOT/'tools/n3-audio-settings';sdk=INPUTS / 'sdk';key=INPUTS / 'keys'
 controls=json.loads((src/'controls.json').read_text());allkeys=[c['key'] for c in controls]+['lrbalance','dsd_compensate','max_volume','idle_minutes']
 arr=lambda x:'new String[]{'+','.join(json.dumps(v) for v in x)+'}'
 generated=out/'generated/org/n3ultra/audiosettings';generated.mkdir(parents=True)
 s='package org.n3ultra.audiosettings;\npublic final class Defaults {\npublic static final String[] CHOICES='+arr([c['key'] for c in controls])+';\npublic static final String[] KEYS='+arr(allkeys)+';\n'
 for meth,field,ret,default in [('values','values','String[]','new String[0]'),('labels','labels','String[]','new String[0]'),('title','title','String','key'),('group','group','String','"Levels"'),('fallback','default','String','"0"')]:
  s+='public static '+ret+' '+meth+'(String key){switch(key){\n'
  for c in controls:s+='case '+json.dumps(c['key'])+':return '+(arr(c[field]) if ret=='String[]' else json.dumps(c[field]))+';\n'
  if meth=='fallback':s+='case "max_volume":return "100";\n'
  s+='default:return '+default+';}}\n'
 (generated/'Defaults.java').write_text(s+'}\n')
 def run(cmd):
  r=subprocess.run(list(map(str,cmd)),text=True,capture_output=True)
  with (out/'build.log').open('a') as f:f.write(r.stdout+r.stderr)
  assert r.returncode==0,(cmd,r.stdout,r.stderr)
 res=out/'resources.zip';run([sdk/'aapt2','compile','--dir',src/'res','-o',res])
 unsigned=out/'resources.apk';run([sdk/'aapt2','link','-o',unsigned,'--manifest',src/'AndroidManifest.xml','-I',sdk/'android.jar','--java',out/'generated','--min-sdk-version','30','--target-sdk-version','30',res])
 classes=out/'classes';classes.mkdir();sources=sorted((src/'src').rglob('*.java'))+sorted((ROOT/'tools/n3-equalizer/shared').rglob('*.java'))+sorted((out/'generated').rglob('*.java'))
 run(['javac','--release','8','-cp',sdk/'android.jar','-d',classes,*sources])
 dex=out/'dex';dex.mkdir();run(['java','-cp',R8,'com.android.tools.r8.D8','--release','--min-api','30','--lib',sdk/'android.jar','--output',dex,*sorted(classes.rglob('*.class'))])
 # Normalize all timestamps and ordering before zip alignment and signing.
 normalized=out/'unsigned.apk'
 with zipfile.ZipFile(unsigned) as z,zipfile.ZipFile(normalized,'w') as target:
  files={n:z.read(n) for n in z.namelist()};files['classes.dex']=(dex/'classes.dex').read_bytes()
  for name,data in sorted(files.items()):
   info=zipfile.ZipInfo(name,(2024,11,8,0,0,0));info.compress_type=zipfile.ZIP_STORED if name=="resources.arsc" else zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;target.writestr(info,data)
 aligned=out/'aligned.apk';run([sdk/'zipalign','-f','4',normalized,aligned]);apk=out/'N3AudioSettings.apk'
 run(['java','-jar',sdk/'lib/apksigner.jar','sign','--key',key/'platform.pk8','--cert',key/'platform.x509.pem','--v1-signing-enabled','false','--v2-signing-enabled','true','--v3-signing-enabled','false','--v4-signing-enabled','false','--out',apk,aligned])
 run(['java','-jar',sdk/'lib/apksigner.jar','verify','--verbose','--print-certs',apk]);run([sdk/'zipalign','-c','4',apk])
 report={'apk_sha256':sha(apk),'source_sha256':{str(f.relative_to(ROOT)):sha(f) for f in sorted(src.rglob('*')) if f.is_file()},'shared_source_sha256':{str(f.relative_to(ROOT)):sha(f) for f in sorted((ROOT/'tools/n3-equalizer/shared').rglob('*.java'))},'build_recipe_sha256':sha(Path(__file__)),'tools_sha256':{str(f.relative_to(INPUTS)):sha(f) for f in [sdk/'android.jar',sdk/'aapt2',sdk/'zipalign',sdk/'lib/apksigner.jar',R8]},'min_sdk':30,'target_sdk':30,'platform_cert_sha256':'c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(apk,report['apk_sha256'])
if __name__=='__main__':main()
