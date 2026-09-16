#!/usr/bin/env python3
"""Replace obsolete private System.arraycopy calls in the stock clock bridge."""
import argparse,hashlib,json,subprocess,zipfile
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--source',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
 src=a.source;sdk=INPUTS / 'sdk';key=INPUTS / 'keys'
 assert sha(src)=='a43b43b44e74ec2980c9876ac0882bcb101a9746f696f154fef9b3b13330fdff'
 def run(cmd):
  r=subprocess.run(list(map(str,cmd)),text=True,capture_output=True)
  with (out/'build.log').open('a') as f:f.write(r.stdout+r.stderr)
  assert r.returncode==0,(cmd,r.stdout,r.stderr)
 run(['apktool','d','-r',src,'-o',out/'decoded'])
 code=out/'decoded/smali/com/qualcomm/timeservice/TimeServiceBroadcastReceiver$SendData.smali';s=code.read_text();old='Ljava/lang/System;->arraycopy([BI[BII)V';new='Ljava/lang/System;->arraycopy(Ljava/lang/Object;ILjava/lang/Object;II)V';assert s.count(old)==6;code.write_text(s.replace(old,new))
 run(['apktool','b',out/'decoded','-o',out/'rebuilt.apk'])
 with zipfile.ZipFile(src) as original,zipfile.ZipFile(out/'rebuilt.apk') as rebuilt,zipfile.ZipFile(out/'normalized.apk','w') as target:
  for name in sorted(original.namelist()):
   if name.startswith('META-INF/'):continue
   data=rebuilt.read(name) if name=='classes.dex' else original.read(name)
   info=zipfile.ZipInfo(name,(2024,11,8,0,0,0));info.compress_type=zipfile.ZIP_STORED if name=='resources.arsc' else zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;target.writestr(info,data)
 run([sdk/'zipalign','-f','4',out/'normalized.apk',out/'aligned.apk'])
 apk=out/'TimeService.apk';run(['java','-jar',sdk/'lib/apksigner.jar','sign','--min-sdk-version','30','--key',key/'platform.pk8','--cert',key/'platform.x509.pem','--v1-signing-enabled','false','--v2-signing-enabled','true','--v3-signing-enabled','false','--v4-signing-enabled','false','--out',apk,out/'aligned.apk'])
 run(['java','-jar',sdk/'lib/apksigner.jar','verify','--min-sdk-version','30','--verbose','--print-certs',apk])
 with zipfile.ZipFile(src) as original,zipfile.ZipFile(apk) as final:
  names=[n for n in original.namelist() if not n.startswith('META-INF/')]
  assert set(final.namelist())==set(names)
  changed=[n for n in names if original.read(n)!=final.read(n)];assert changed==['classes.dex'],changed
 report={'apk_sha256':sha(apk),'stock_apk_sha256':sha(src),'recipe_sha256':sha(Path(__file__)),'changed_entries':changed,'replacement_count':6}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':main()
