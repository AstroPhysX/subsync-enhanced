#!/usr/bin/env python3
"""Verify all platform artifacts before staging a release (stdlib only)."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil


def collect(version, incoming, output):
    if not re.fullmatch(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)', version):
        raise ValueError('Expected version X.Y.Z')
    stem = f'SubSync-Enhanced-{version}'
    expected = [
        ('appimage', f'{stem}-linux-x86_64.AppImage'),
        ('flatpak', f'{stem}-linux-x86_64.flatpak'),
        ('windows', f'{stem}-windows-x86_64.msi'),
        ('windows', f'{stem}-windows-x86_64-portable.exe'),
    ]
    verified = []
    for group, name in expected:
        file = incoming / group / name
        if not file.is_file() or not file.stat().st_size:
            raise ValueError(f'Missing or empty package: {file}')
        checksum = file.with_name(name + '.sha256').read_text(encoding='ascii').strip()
        match = re.fullmatch(r'([0-9a-fA-F]{64})  ' + re.escape(name), checksum)
        if not match:
            raise ValueError(f'Invalid checksum file for {name}')
        digest = hashlib.sha256()
        with file.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        actual = digest.hexdigest()
        if actual != match.group(1).lower():
            raise ValueError(f'Checksum mismatch: {name}')
        verified.append((file, actual))
    output.mkdir(parents=True, exist_ok=False)
    for file, _ in verified:
        shutil.copyfile(file, output / file.name)
    (output / 'SHA256SUMS.txt').write_text(
        ''.join(f'{digest}  {file.name}\n' for file, digest in verified), encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version')
    parser.add_argument('incoming', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    collect(args.version, args.incoming, args.output)
