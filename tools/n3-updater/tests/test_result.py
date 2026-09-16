"""Exercise the Java result matcher without an Android device."""
import subprocess,tempfile,unittest
from pathlib import Path

class ResultTests(unittest.TestCase):
 def test_pending_install_cannot_reuse_old_success(self):
  source=Path(__file__).resolve().parents[1]/'src/org/n3ultra/updater/InstallResult.java'
  with tempfile.TemporaryDirectory(prefix='n3-result-') as directory:
   root=Path(directory);test=root/'ResultTest.java'
   test.write_text('''package org.n3ultra.updater;
public class ResultTest {
 static void check(boolean value) { if(!value) throw new AssertionError(); }
 public static void main(String[] args) {
  String old=new String(new char[64]).replace('\\0','a');
  String pending=new String(new char[64]).replace('\\0','b');
  String success=old+"\\ncomplete\\nfirst-install\\n11.1.0\\n";
  check(InstallResult.describe(pending,success).startsWith("Update did not complete"));
  check(InstallResult.describe(pending,"").startsWith("Update did not complete"));
  check(InstallResult.describe(pending,"malformed").startsWith("Update did not complete"));
  check(InstallResult.describe(pending,pending+"\\ncomplete\\nupdate\\n11.1.0\\n").equals("Installed successfully: 11.1.0"));
  check(InstallResult.describe(pending,pending+"\\nsystem\\nupdate\\n11.1.0\\n").contains("stopped at system"));
  check(InstallResult.describe("",success).equals("Installed successfully: 11.1.0"));
  check(InstallResult.describe("","malformed")==null);
 }
}
''')
   subprocess.run(['javac','--release','8','-d',str(root),str(source),str(test)],check=True)
   subprocess.run(['java','-cp',str(root),'org.n3ultra.updater.ResultTest'],check=True)

if __name__=='__main__':unittest.main()
