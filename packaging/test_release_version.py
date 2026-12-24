import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import release_version as rv


class ReleaseVersionTests(unittest.TestCase):
    def test_explicit(self):
        self.assertEqual(rv.resolve('0.2.1'), '0.2.1')
        for value in ('v0.2.1', '0.2', '01.2.3', '0.2.1.0', '0.2.1-rc1', ''):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rv.resolve(value)

    @patch('release_version.subprocess.check_output', return_value='0.17\nv0.2.1\n')
    def test_exact_tag(self, git):
        self.assertEqual(rv.resolve(), '0.2.1')
        self.assertEqual(git.call_args[0][0], ['git', 'tag', '--points-at', 'HEAD'])

    def test_missing_or_ambiguous_tag(self):
        for tags in ('', '0.17\n', 'v0.1.0\nv0.2.0\n'):
            with self.subTest(tags=tags), patch('release_version.subprocess.check_output', return_value=tags):
                with self.assertRaises(ValueError):
                    rv.resolve()

    def test_generated_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'subsync').mkdir()
            flatpak = root / 'packaging/flatpak'
            flatpak.mkdir(parents=True)
            xml = flatpak / (rv.APP_ID + '.metainfo.xml')
            xml.write_text('<component><releases><release version="0.1.0" type="development" date="2026-12-23"/></releases></component>')
            rv.write('1.2.3', root, flatpak=True)
            namespace = {}
            exec((root / 'subsync/version.py').read_text(), namespace)
            self.assertEqual(namespace['version'], '1.2.3')
            self.assertEqual(namespace['version_short'], '1.2.3')
            self.assertEqual((root / 'packaging/release-version.txt').read_text(), '1.2.3\n')
            release = ET.parse(xml).find('./releases/release')
            self.assertEqual(release.get('version'), '1.2.3')
            self.assertEqual(release.get('type'), 'development')
            self.assertRegex(release.get('date'), r'^\d{4}-\d{2}-\d{2}$')


    def test_flatpak_version_check_with_module_shadowing(self):
        manifest = Path(__file__).parent / 'flatpak' / (rv.APP_ID + '.json')
        modules = json.loads(manifest.read_text())['modules']
        commands = next(m['build-commands'] for m in modules if m['name'] == 'subsync-enhanced')
        command = next(c for c in commands if c.startswith('expected='))
        argv = shlex.split(command)
        code = argv[argv.index('-c') + 1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'subsync').mkdir()
            (root / 'outside').mkdir()
            (root / 'subsync/__init__.py').write_text(
                'def version():\n    from .version import version, version_short\n'
                '    return version_short, version\n')
            (root / 'subsync/version.py').write_text('version = version_short = "1.2.3"\n')
            (root / 'gizmo.py').touch()
            (root / 'wx.py').write_text('def version(): return "test"\n')
            env = dict(os.environ, PYTHONPATH=str(root))
            for value, succeeds in [('1.2.3', True), ('1.2.4', False)]:
                with self.subTest(value=value):
                    result = subprocess.run([sys.executable, '-c', code, value],
                                            cwd=root / 'outside', env=env,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, succeeds, result.stderr)


if __name__ == '__main__':
    unittest.main()
