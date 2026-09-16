"""Parse Android v0 boot images, ramdisks and legacy boot signatures."""
import gzip,struct
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

def tlv(data, offset=0):
    start = offset
    tag, length = data[offset:offset + 2]
    offset += 2
    if length & 128:
        count = length & 127
        assert 0 < count <= 4
        length = int.from_bytes(data[offset:offset + count], "big")
        offset += count
    end = offset + length
    assert end <= len(data)
    return tag, data[offset:end], data[start:end], end


def children(data):
    result, offset = [], 0
    while offset < len(data):
        tag, body, full, offset = tlv(data, offset)
        result.append((tag, body, full))
    return result


def image(data):
    assert data[:8] == b"ANDROID!"
    kernel, ramdisk, second, page, extra = [struct.unpack_from("<I", data, x)[0]
                                          for x in [8, 16, 24, 36, 40]]
    assert page == 2048 and second == 0 and extra == 0
    aligned = lambda n: (n + page - 1) // page * page
    ramoff = page + aligned(kernel)
    end = ramoff + aligned(ramdisk)
    return dict(header=data[:page], kernel=data[page:page + kernel],
                ramdisk=data[ramoff:ramoff + ramdisk], body=data[:end],
                signature=data[end:])


def verify_signature(parts):
    tag, body, _, end = tlv(parts["signature"])
    assert tag == 0x30 and end == len(parts["signature"])
    fields = children(body)
    assert len(fields) == 5 and fields[0][0] == 2
    assert int.from_bytes(fields[0][1], "big") == 1
    cert = x509.load_der_x509_certificate(fields[1][2])
    assert fields[2][2].hex() == "300b06092a864886f70d01010b"
    attrs = children(fields[3][1])
    assert attrs[0][1] == b"/boot" and attrs[1][0] == 2
    assert int.from_bytes(attrs[1][1], "big") == len(parts["body"])
    assert fields[4][0] == 4
    cert.public_key().verify(fields[4][1], parts["body"] + fields[3][2],
                             padding.PKCS1v15(), hashes.SHA256())
    return cert


def cpio(data):
    result, offset = {}, 0
    while True:
        h = data[offset:offset + 110]
        assert h[:6] in (b"070701", b"070702")
        fields = [int(h[i:i + 8], 16) for i in range(6, 110, 8)]
        _, mode, uid, gid, _, _, size, _, _, _, _, namesize, _ = fields
        name = data[offset + 110:offset + 110 + namesize - 1].decode()
        offset = (offset + 110 + namesize + 3) // 4 * 4
        body = data[offset:offset + size]
        offset = (offset + size + 3) // 4 * 4
        if name == "TRAILER!!!":
            return result
        assert name not in result
        result[name] = dict(mode=mode, uid=uid, gid=gid, data=body)


