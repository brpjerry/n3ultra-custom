#!/usr/bin/env python3
"""Expand pinned GSI codec policy includes for the stock vendor minijail parser."""
import argparse
import hashlib
import json
from pathlib import Path
from build_config import INPUTS, SDK, KEYS, R8

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    'mediacodec.policy': '44b1ecdb25c94c9940699fd24246f6e8c7d16b5de59df7c60ea4f49fe1a23e8b',
    'crash_dump.arm.policy': '44c91bd6187354ed039d63a5e536125597ed9e454b206722d9e525d54fb0a482',
    'code_coverage.arm.policy': 'c3e34b9e1a3a616155145dce3382ea640162f8d3c333f513c0660e5b0a73da7e',
}


def rules(text):
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith('#')]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--source', type=Path, required=True)
    a = p.parse_args()
    texts = {}
    for name, digest in EXPECTED.items():
        raw = (a.source / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest, name
        texts[name] = raw.decode()
    expanded = texts['mediacodec.policy']
    for name in ('crash_dump.arm.policy', 'code_coverage.arm.policy'):
        needle = '@include /system/etc/seccomp_policy/' + name
        assert expanded.count(needle) == 1 and '@include' not in texts[name]
        expanded = expanded.replace(needle, '# Begin expanded ' + name + '\n' + texts[name] + '# End expanded ' + name)
    assert '@include' not in expanded
    expected_rules = []
    for line in rules(texts['mediacodec.policy']):
        if line.startswith('@include '):
            expected_rules.extend(rules(texts[Path(line.split()[1]).name]))
        else:
            expected_rules.append(line)
    assert rules(expanded) == expected_rules
    a.output.mkdir(parents=True, exist_ok=False)
    (a.output / 'mediacodec-flat.policy').write_text(expanded)
    report = {'source_sha256': EXPECTED, 'ordered_rules_preserved': True,
              'rule_count': len(expected_rules),
              'sha256': hashlib.sha256(expanded.encode()).hexdigest()}
    (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
