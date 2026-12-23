"""Run the audit and source export on copies of this tree that hold local files."""
import json,shutil,subprocess,sys,tarfile,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from build import source_hashes,unpublished_inputs
from source_files import source_files

def git(tree,*args):subprocess.run(['git','-C',str(tree),*args],check=True,stdout=subprocess.DEVNULL)

def add_local_files(tree):
    """What following BUILDING.md leaves behind, with content that the audit rejects."""
    for name in ['.venv/bin/activate','tools/__pycache__/release.pyc','out/build.txt']:
        path=tree/name;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text('/ho'+'me/someone/project')
    (tree/'.venv/lib64').symlink_to('lib')

class SourceFilesTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory(prefix='n3-source-');self.addCleanup(directory.cleanup)
        self.work=Path(directory.name)
        self.archive=self.work/'archive'
        for f in source_files(ROOT):
            copy=self.archive/f.relative_to(ROOT);copy.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,copy)
        self.checkout=self.work/'checkout';shutil.copytree(self.archive,self.checkout)
        git(self.checkout,'init','--quiet');git(self.checkout,'add','--all')

    def run_tool(self,tree,name,*args):
        return subprocess.run([sys.executable,str(tree/'tools'/name),*map(str,args)],capture_output=True,text=True)

    def audit(self,tree):
        result=self.run_tool(self.checkout,'audit_public.py',tree)
        return json.loads(result.stdout),result.stderr

    # Bugs caught: 0, False positives: 0
    def test_local_files_do_not_change_the_audit_export_or_hashes(self):
        for tree in [self.checkout,self.archive]:
            with self.subTest(tree=tree.name):
                clean,dirty=self.work/(tree.name+'-clean.tar.gz'),self.work/(tree.name+'-dirty.tar.gz')
                self.assertEqual(self.run_tool(tree,'export_source.py',clean).returncode,0)
                hashes=source_hashes(tree);add_local_files(tree)
                report,warnings=self.audit(tree)
                self.assertTrue(report['passed'],report['findings']);self.assertEqual(warnings,'')
                self.assertEqual(self.run_tool(tree,'export_source.py',dirty).returncode,0)
                self.assertEqual(clean.read_bytes(),dirty.read_bytes())
                self.assertEqual(source_hashes(tree),hashes)

    # Bugs caught: 0, False positives: 0
    def test_checkout_and_unpacked_archive_hold_the_same_source(self):
        output=self.work/'source.tar.gz'
        self.assertEqual(self.run_tool(self.checkout,'export_source.py',output).returncode,0)
        with tarfile.open(output) as archive:archive.extractall(self.work)
        unpacked=self.work/'n3ultra-rom'
        (unpacked/'other/.git').mkdir(parents=True);(unpacked/'other/.git/config').touch()
        self.assertEqual(source_hashes(unpacked),source_hashes(self.checkout))

    # Bugs caught: 0, False positives: 0
    def test_new_file_is_named_until_it_is_tracked(self):
        (self.checkout/'tools/new_tool.py').write_text('/ho'+'me/someone/project')
        report,warnings=self.audit(self.checkout)
        self.assertTrue(report['passed']);self.assertIn('tools/new_tool.py',warnings)
        git(self.checkout,'add','tools/new_tool.py')
        report,warnings=self.audit(self.checkout)
        self.assertEqual([x['file'] for x in report['findings']],['tools/new_tool.py']);self.assertEqual(warnings,'')

    # Bugs caught: 0, False positives: 0
    def test_build_input_missing_from_the_export_is_found(self):
        for tree in [self.checkout,self.archive]:
            add_local_files(tree);self.assertEqual(unpublished_inputs(tree),[])
        for name in ['tools/n3-equalizer/src/New.java','tools/n3-equalizer/res/ignored.log']:
            with self.subTest(name=name):
                (self.checkout/name).touch()
                self.assertEqual(unpublished_inputs(self.checkout),[name])
                self.assertNotIn(name,source_hashes(self.checkout))
                git(self.checkout,'add','--force',name)
                self.assertEqual(unpublished_inputs(self.checkout),[])
                self.assertIn(name,source_hashes(self.checkout))

    # Bugs caught: 0, False positives: 0
    def test_release_folder_is_audited_completely(self):
        release=self.work/'release';add_local_files(release)
        shutil.copyfile(ROOT/'inputs.lock.json',release/'inputs.lock.json');git(release,'init','--quiet')
        report,_=self.audit(release)
        found={x['file'] for x in report['findings']}
        self.assertLessEqual({'.venv/bin/activate','.venv/lib64','out/build.txt','tools/__pycache__/release.pyc'},found)

if __name__=='__main__':unittest.main()
