#!/usr/bin/env python3
import sys,unittest,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from release import ROOT,sign_boot,INPUTS
from verify_prepared_boot import image,verify_signature
class BootTests(unittest.TestCase):
 def test_sign_unsigned_and_reject_tampering(self):
  raw=(INPUTS / 'base/boot.img').read_bytes();signed=sign_boot(raw)
  self.assertEqual(signed,sign_boot(raw));self.assertEqual(image(signed)['body'],image(raw)['body']);verify_signature(image(signed))
  altered=bytearray(signed);altered[4096]^=1
  with self.assertRaises(Exception):verify_signature(image(altered))
 def test_reject_invalid_header(self):
  with self.assertRaises(Exception):sign_boot(b'not an Android boot image')
if __name__=='__main__':unittest.main()
