"""Read a stock ext4 image with debugfs; compare file bytes and Android metadata."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inventory(image, directory):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    tree = directory / 'tree'
    tree.mkdir()
    r = subprocess.run(['debugfs', '-R', f'rdump / {tree}', str(image)], check=True, capture_output=True, text=True)
    assert r.stderr.strip().startswith('debugfs ')
    # rdump attempts chown on the host, which is intentionally unprivileged.
    # Metadata is read from image inodes below, never from host ownership.
    diagnostics = r.stderr.strip().splitlines()[1:]
    assert all('while changing ownership of ' in s and ('Invalid argument' in s or 'Operation not permitted' in s) for s in diagnostics), r.stderr
    (directory / 'extraction.log').write_text(r.stdout + r.stderr)
    paths = ['/'] + sorted('/' + str(p.relative_to(tree)) for p in tree.rglob('*'))
    commands = directory / 'stat.commands'
    commands.write_text(''.join('stat ' + p + '\n' for p in paths))
    r = subprocess.run(['debugfs', '-f', str(commands), str(image)], check=True, capture_output=True, text=True)
    (directory / 'stat.txt').write_text(r.stdout)
    result = {}
    for section in r.stdout.split('debugfs: stat ')[1:]:
        path, text = section.split('\n', 1)
        kind, mode = re.search(r'Type: (\w+)\s+Mode:\s+(\d+)', text).groups()
        uid, gid = re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)', text).groups()
        attrs = dict(re.findall(r'^  ([\w.]+) \(\d+\) = (.*)$', text, re.M))
        entry = {'type': kind, 'mode': mode, 'uid': int(uid), 'gid': int(gid), 'xattrs': attrs}
        host = tree / path.lstrip('/')
        if kind == 'regular':
            assert host.stat().st_size == int(re.search(r'User:.*Size: (\d+)', text).group(1)), path
            entry.update(size=host.stat().st_size, sha256=sha(host))
        elif kind == 'symlink':
            entry['target'] = os.readlink(host)
        else:
            assert kind == 'directory', (path, kind)
        result[path] = entry
    assert len(result) == len(paths)
    (directory / 'manifest.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    return result
