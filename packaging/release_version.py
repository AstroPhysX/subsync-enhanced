#!/usr/bin/env python3
"""Resolve and write release metadata without importing SubSync or its dependencies."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
APP_ID = 'io.github.subsync_enhanced.SubSync'
VERSION_PATTERN = r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)'


def validate(value):
    if not re.fullmatch(VERSION_PATTERN, value):
        raise ValueError('Expected a release version X.Y.Z (without v or leading zeroes)')
    return value


def resolve(explicit=None):
    if explicit is not None:
        return validate(explicit)
    tags = subprocess.check_output(
        ['git', 'tag', '--points-at', 'HEAD'], cwd=ROOT, text=True).splitlines()
    versions = sorted(tag[1:] for tag in tags if re.fullmatch('v' + VERSION_PATTERN, tag))
    if len(versions) != 1:
        raise ValueError('Expected exactly one vX.Y.Z tag at HEAD; for a local test supply X.Y.Z explicitly')
    return versions[0]


def write(version, root, flatpak=False):
    version = validate(version)
    root = Path(root)
    (root / 'subsync/version.py').write_text(
        'version = "{}"\nversion_short = "{}"\n'.format(version, version), encoding='utf-8')
    if flatpak:
        (root / 'packaging/release-version.txt').write_text(version + '\n', encoding='utf-8')
        path = root / 'packaging/flatpak' / (APP_ID + '.metainfo.xml')
        tree = ET.parse(path)
        release = tree.find('./releases/release')
        if release is None:
            raise ValueError('Missing release element in ' + str(path))
        release.set('version', version)
        release.set('date', datetime.now(timezone.utc).date().isoformat())
        # Keep the development designation until the public release policy is finalized.
        tree.write(path, encoding='utf-8', xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    get = sub.add_parser('resolve')
    get.add_argument('version', nargs='?')
    generate = sub.add_parser('write')
    generate.add_argument('version')
    generate.add_argument('--root', type=Path, default=ROOT)
    generate.add_argument('--flatpak', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'resolve':
            print(resolve(args.version))
        else:
            write(args.version, args.root, args.flatpak)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
