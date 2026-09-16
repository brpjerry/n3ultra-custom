#!/usr/bin/env python3
"""Sign a ZIP for this stock recovery using its public AOSP test-key identity."""
import argparse
import hashlib
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8
import struct
import subprocess
import tempfile
import zipfile

from cryptography import x509
from cryptography.hazmat.primitives import serialization

ROOT = Path(__file__).resolve().parents[1]


def sign(unsigned_path, output):
    key = INPUTS / 'keys/testkey.pk8'
    cert = INPUTS / 'stock/otacert'
    private = serialization.load_der_private_key(key.read_bytes(), None)
    public = x509.load_pem_x509_certificate(cert.read_bytes()).public_key()
    assert private.public_key().public_numbers() == public.public_numbers()
    source = unsigned_path.read_bytes()
    assert source[-22:-18] == b"PK\x05\x06" and source[-2:] == b"\0\0"
    with zipfile.ZipFile(unsigned_path) as archive:
        assert archive.testzip() is None
    with tempfile.TemporaryDirectory(prefix="n3ultra-sign-") as tmp:
        tmp = Path(tmp)
        content = tmp / "content"
        signature = tmp / "signature.p7"
        content.write_bytes(source[:-2])
        subprocess.run(["openssl", "cms", "-sign", "-binary", "-noattr", "-nosmimecap",
                        "-md", "sha1", "-in", str(content), "-signer", str(cert),
                        "-inkey", str(key), "-keyform", "DER", "-outform", "DER",
                        "-out", str(signature)], check=True)
        sig = signature.read_bytes()
        prefix = b"N3 Ultra recovery package\0"
        size = len(prefix) + len(sig) + 6
        assert size <= 65535
        comment = prefix + sig + struct.pack("<HHH", len(sig)+6, 65535, size)
        assert b"PK\x05\x06" not in comment
        result = source[:-2] + struct.pack("<H", size) + comment
        assert result[:-size-2] == content.read_bytes()
        subprocess.run(["openssl", "cms", "-verify", "-binary", "-inform", "DER",
                        "-in", str(signature), "-content", str(content), "-noverify",
                        "-out", "/dev/null"], check=True)
    with output.open("xb") as stream:
        stream.write(result)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
    checksum = hashlib.sha256(result).hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(checksum + "  " + output.name + "\n")
    print(checksum, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unsigned", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sign(args.unsigned, args.output)
