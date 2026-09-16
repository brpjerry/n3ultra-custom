#!/usr/bin/env python3
"""Exercise actual block writer/parser against isolated regular files."""
import unittest,tempfile,subprocess,struct,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
class IOTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory(prefix='n3-updater-test-');cls.root=Path(cls.tmp.name);cls.io=cls.root/'io'
  subprocess.run(['clang','-DHOST_TEST','-O2',str(ROOT/'tools/n3-updater/io.c'),'-o',str(cls.io)],check=True)
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def setUp(self):self.dest=self.root/'disk';self.dest.write_bytes(b'X'*4096)
 def call(self,mode,data=b'',size=4096,path=None):return subprocess.run([str(self.io),mode,str(path or self.dest),str(size)],input=data,capture_output=True).returncode
 def sparse(self,chunks,blocks=8):
  return struct.pack('<IHHHHIIII',0xed26ff3a,1,0,28,12,512,blocks,len(chunks),0)+b''.join(struct.pack('<HHII',k,0,n,12+len(b))+b for k,n,b in chunks)
 def test_exact_write(self):self.assertEqual(self.call('write',b'A'*4096),0);self.assertEqual(self.dest.read_bytes(),b'A'*4096)
 def test_wrong_geometry_is_untouched(self):self.assertNotEqual(self.call('write',b'A'*2048,2048),0);self.assertEqual(self.dest.read_bytes(),b'X'*4096)
 def test_short_input_fails(self):self.assertNotEqual(self.call('write',b'A'*4000),0)
 def test_extra_input_fails(self):self.assertNotEqual(self.call('write',b'A'*4097),0)
 def test_forbidden_destination(self):self.assertNotEqual(self.call('write',b'A'*4096,path='/dev/null'),0)
 def test_sparse_roundtrip_and_skips(self):
  p=self.sparse([(0xcac1,2,b'A'*1024),(0xcac3,2,b''),(0xcac2,4,b'\0'*4)])
  self.assertEqual(self.call('validate-sparse',p),0);self.assertEqual(self.call('write-sparse',p),0)
  self.assertEqual(self.dest.read_bytes(),b'A'*1024+b'X'*1024+b'\0'*2048);self.assertEqual(self.call('check-sparse',p),0)
  with self.dest.open('r+b') as f:f.write(b'B')
  self.assertNotEqual(self.call('check-sparse',p),0)
 def test_sparse_rejects_bad_formats(self):
  good=self.sparse([(0xcac1,8,b'A'*4096)])
  for data in [good[:20],good[:-1],good+b'X',self.sparse([(0xcac3,9,b'')]),self.sparse([(0xcac3,7,b'')]),self.sparse([(0xcac4,8,b'\0'*4)]),self.sparse([(0xcac2,8,b'A'*4)])]:
   with self.subTest(length=len(data)):self.assertNotEqual(self.call('validate-sparse',data),0)
  self.assertEqual(self.dest.read_bytes(),b'X'*4096)
 def test_sparse_empty_and_overflow(self):
   for p in [self.sparse([]),self.sparse([(0xcac1,0xffffffff,b'')]),self.sparse([(0xcac3,0,b'')])]:self.assertNotEqual(self.call('validate-sparse',p),0)
 def test_block_map_streams_fragmented_zip_without_padding(self):
  data=b'A'*4096+b'B'*4096+b'C'*4096+b'D'*4096;self.dest.write_bytes(data)
  mapping=f'{self.dest}\n5000 4096\n2\n3 4\n1 2\n'.encode()
  r=subprocess.run([str(self.io),'read-map',str(self.dest),str(len(data))],input=mapping,capture_output=True)
  self.assertEqual(r.returncode,0);self.assertEqual(r.stdout,b'D'*4096+b'B'*904);self.assertEqual(self.dest.read_bytes(),data)
 def test_block_map_rejects_malformed_ranges_before_output(self):
  self.dest.write_bytes(b'X'*16384)
  for body in ['4096 4096\n1\n4 5\n','4096 4096\n1\n0 0\n','4096 512\n1\n0 8\n',
               '8192 4096\n2\n0 1\n0 1\n','8192 4096\n1\n0 1\n','4096 4096\n1\n0 1\nextra',
               '4096 4096\n1\n-1 0\n','4096 4096\n4097\n','4096 4096\n1\n0 1\n\0hidden']:
   with self.subTest(body=body):
    r=subprocess.run([str(self.io),'read-map',str(self.dest),'16384'],input=(str(self.dest)+'\n'+body).encode(),capture_output=True)
    self.assertNotEqual(r.returncode,0);self.assertEqual(r.stdout,b'')
  self.assertEqual(self.dest.read_bytes(),b'X'*16384)
if __name__=='__main__':unittest.main()
