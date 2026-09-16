"""Pinned inputs and deterministic package/boot signing for the N3 release."""
import hashlib, json, struct
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from verify_prepared_boot import image, children, tlv, verify_signature
from stock_image_manifest import sha
from build_config import INPUTS, SDK, KEYS, R8

VERSION = '11.1.1'
# Released system/boot pairs accepted for data-preserving updates.
PREVIOUS_RELEASES = [
 {'system':'8feec9503288fb6d4792912f38efb942e866be284f8ebc68b8524d061de88270',
  'boot':'24e94f6d830b629b551479dc4799dc72db2cb658b56c3020bc476ce4a4178a3d'},
]
SIZES = {'system':1610612736, 'boot':67108864, 'userdata':11741404672}
FIXED = {
 'vendor':'17f86c0f622599570177706d6895d47530736c0284220f21c0782c9c57514b8d',
 'recovery':'4a9f66c52cf552789b1b49780ea5f800bd19ecdb0aa48c17e4deb4a6976718a3',
}
STOCK = {'system':'6b1d05be5cb6c6026902cfa69d6a762aa4c34ebc82a41d8f70a30ae6a04c5df3',
         'boot':'7e77b722eaf468e9f75578f89085b377b4fb18432ba622e89315de91f4251f57'}
# Factory partitions can retain nonzero unused tail bytes after the signed OTA image.
FACTORY_STOCK = dict(STOCK,boot='28c4789de7339c60fa9ffcd4da200b5b88e488c3bc55acfe3eddcff29c841a9c')
DEVELOPMENT = {'system':'5f66c24935c650d352e43c012e9df23a71b9266255cdfcc04886c811491ff209',
               'boot':'e1bc1027111914be81b86e531978dbdbea40dcc18cbd53ef30793cbefcb8dc07'}
ABOOT = ['87ecbf0a0aa8eb3c3547be8e5304562e66596b90d8a23743797588f40eadb3bb']

def canonical(value):return (json.dumps(value,sort_keys=True,separators=(',',':'))+'\n').encode()
def der(tag, value):
 n=len(value);length=bytes([n]) if n<128 else bytes([128+(n.bit_length()+7)//8])+n.to_bytes((n.bit_length()+7)//8,'big')
 return bytes([tag])+length+value
def integer(n):
 raw=n.to_bytes(max(1,(n.bit_length()+7)//8),'big')
 return der(2,(b'\0' if raw[0]&128 else b'')+raw)
def sign_boot(raw):
 parts=image(raw);assert len(parts['body'])<SIZES['boot']-4096
 stock=image((INPUTS / 'stock/boot.img').read_bytes())
 fields=children(tlv(stock['signature'])[1]);cert=x509.load_der_x509_certificate(fields[1][2])
 key=serialization.load_der_private_key((INPUTS / 'keys/verity.pk8').read_bytes(),None)
 assert key.public_key().public_numbers()==cert.public_key().public_numbers()
 attrs=der(0x30,der(0x13,b'/boot')+integer(len(parts['body'])))
 sig=key.sign(parts['body']+attrs,padding.PKCS1v15(),hashes.SHA256())
 result=parts['body']+der(0x30,fields[0][2]+fields[1][2]+fields[2][2]+attrs+der(4,sig))
 assert verify_signature(image(result)).fingerprint(hashes.SHA256())==cert.fingerprint(hashes.SHA256())
 return result
