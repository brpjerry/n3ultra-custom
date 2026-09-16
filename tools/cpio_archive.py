"""Read and write deterministic newc ramdisk archives."""
def entries(data):
    result = []
    pos = 0
    while True:
        h = data[pos:pos + 110]
        assert h[:6] == b'070701'
        fields = [int(h[i:i + 8], 16) for i in range(6, 110, 8)]
        pos += 110
        name = data[pos:pos + fields[11] - 1].decode()
        pos = (pos + fields[11] + 3) & ~3
        body = data[pos:pos + fields[6]]
        pos = (pos + fields[6] + 3) & ~3
        if name == 'TRAILER!!!':
            assert not any(data[pos:])
            return result
        result.append((name, fields, body))


def archive(items):
    out = bytearray()
    for name, fields, data in items + [('TRAILER!!!', [0] * 13, b'')]:
        fields = fields.copy()
        encoded = name.encode() + b'\0'
        fields[6], fields[11] = len(data), len(encoded)
        out.extend(b'070701' + ''.join(f'{v:08x}' for v in fields).encode())
        out.extend(encoded)
        out.extend(b'\0' * (-len(out) % 4))
        out.extend(data)
        out.extend(b'\0' * (-len(out) % 4))
    out.extend(b'\0' * (-len(out) % 512))
    return bytes(out)


